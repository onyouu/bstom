"""One spending cap for all visitor tables together, on top of each browser's credits.

Credits limit one browser, but a new browser (or a private window) gets a fresh grant, so they cannot bound the
total. This cap adds up the real reported cost of every model call made by metered (visitor) tables. Once it reaches
the limit no new judgment or line starts on any visitor table until the operator raises the limit, resets it, or the
next period starts. A line already streaming finishes, so the total can pass the limit by a few calls.

Limit and cycle live in data/meta/spend_cap.json and developer mode changes them; the env values (SPEND_CAP_USD,
SPEND_CAP_CYCLE) are only the first defaults. 0 = no cap. The developer's own tables and this PC are not counted.
"""
import json
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
CYCLES = ("total", "day", "month")


def period_of(cycle, now=None):
    moment = datetime.fromtimestamp(now if now is not None else time.time(), KST)
    return {"day": moment.strftime("%Y-%m-%d"), "month": moment.strftime("%Y-%m")}.get(cycle, "total")


class SpendCap:
    def __init__(self, path, limit=0.0, cycle="total"):
        self.path = Path(path)
        self.lock = threading.Lock()
        self.data = {"limit": float(limit), "cycle": cycle if cycle in CYCLES else "total",
                     "period": None, "spent": 0.0, "since": time.time()}
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = None
        if isinstance(saved, dict):
            for key in ("limit", "spent", "since"):
                if isinstance(saved.get(key), (int, float)):
                    self.data[key] = float(saved[key])
            if saved.get("cycle") in CYCLES:
                self.data["cycle"] = saved["cycle"]
            self.data["period"] = saved.get("period")
        if self.data["period"] is None:
            self.data["period"] = period_of(self.data["cycle"])

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(".tmp")
            temp.write_text(json.dumps(self.data), encoding="utf-8")
            temp.replace(self.path)
        except OSError:
            pass

    def roll(self):
        """A new day or month starts the count again (a "total" cap never rolls)."""
        current = period_of(self.data["cycle"])
        if current != self.data["period"]:
            self.data.update(period=current, spent=0.0, since=time.time())
            self.save()

    def add(self, cost):
        if not isinstance(cost, (int, float)) or cost <= 0:
            return
        with self.lock:
            self.roll()
            self.data["spent"] += float(cost)
            self.save()

    def reached(self):
        with self.lock:
            self.roll()
            return self.data["limit"] > 0 and self.data["spent"] >= self.data["limit"]

    def configure(self, limit=None, cycle=None, reset=False):
        with self.lock:
            if cycle is not None and cycle in CYCLES and cycle != self.data["cycle"]:
                self.data.update(cycle=cycle, period=period_of(cycle))
                reset = True
            if limit is not None:
                self.data["limit"] = max(0.0, float(limit))
            if reset:
                self.data.update(spent=0.0, since=time.time(), period=period_of(self.data["cycle"]))
            self.save()
        return self.view()

    def view(self):
        with self.lock:
            self.roll()
            limit, spent = self.data["limit"], self.data["spent"]
            return {"limit": limit, "cycle": self.data["cycle"], "spent": round(spent, 4),
                    "remaining": round(max(0.0, limit - spent), 4) if limit > 0 else None,
                    "reached": limit > 0 and spent >= limit, "since": self.data["since"]}
