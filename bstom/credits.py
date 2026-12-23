"""Credits and coupons: how many friend lines a visitor may still get, and codes that add more.

One credit is one friend line that reached the screen (the user's own lines, the idea map, memory and the
end-of-table calls cost nothing). Every visitor gets a grant that refills at the start of each cycle, a day or a
month (Korean time), and does not carry over; coupon credits come on top and keep until used. The grant is spent
first. Amount and cycle live in data/meta/credits.json and the developer view changes them, so nothing here is fixed.

There are no plans yet: every visitor gets the same grant. Plans can later set a different grant per wallet without
changing how lines are charged.
"""
import json
import re
import secrets
import threading
import time
from pathlib import Path

KST = 9 * 3600
CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I, so a code read aloud is not mistyped
MAX_FAILED_REDEEMS = 8          # wrong codes per visitor per hour before redeeming is refused for a while
FAILED_WINDOW = 3600


CYCLES = ("day", "month")


def period(now=None, cycle="month"):
    """The day or month a grant belongs to, in Korean time: "2026-12-16" or "2026-12"."""
    return time.strftime("%Y-%m-%d" if cycle == "day" else "%Y-%m", time.gmtime((now or time.time()) + KST))


def next_reset(now=None, cycle="month"):
    """Epoch seconds of the next refill: the next 00:00 (day) or the next 1st, 00:00 (month), Korean time."""
    import calendar
    year, month, mday = time.gmtime((now or time.time()) + KST)[:3]
    if cycle == "day":
        return calendar.timegm((year, month, mday, 0, 0, 0)) + 86400 - KST
    year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return calendar.timegm((year, month, 1, 0, 0, 0)) - KST


def normalize(code):
    return re.sub(r"[^A-Z0-9]", "", (code or "").upper())


def new_code():
    raw = "".join(secrets.choice(CODE_CHARS) for _ in range(8))
    return f"{raw[:4]}-{raw[4:]}"


class CreditBook:
    """Wallets and coupons in one small JSON file (written whole after each change)."""

    def __init__(self, path, grant=100, cycle="day"):
        self.path = Path(path)
        self.default_grant = int(grant)
        self.default_cycle = cycle if cycle in CYCLES else "day"
        self.lock = threading.Lock()
        self.failed = {}  # visitor -> [times of wrong codes]; memory only
        self.data = {"config": {}, "wallets": {}, "coupons": {}}
        self.load()

    # ---- storage ------------------------------------------------------------------------------------------
    def load(self):
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        if isinstance(saved, dict):
            for key in ("config", "wallets", "coupons"):
                if isinstance(saved.get(key), dict):
                    self.data[key] = saved[key]

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(".tmp")
            temp.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
            temp.replace(self.path)
        except OSError:
            pass

    # ---- settings -----------------------------------------------------------------------------------------
    # An older book may still hold "monthly" (the grant when every cycle was a month); it is no longer read, so the
    # grant and cycle the server starts with apply until the developer view sets them.
    @property
    def grant_size(self):
        value = self.data["config"].get("grant")
        return int(value) if isinstance(value, int) and value >= 0 else self.default_grant

    @property
    def cycle(self):
        value = self.data["config"].get("cycle")
        return value if value in CYCLES else self.default_cycle

    def configure(self, grant=None, cycle=None):
        with self.lock:
            if grant is not None:
                self.data["config"]["grant"] = max(0, int(grant))
            if cycle is not None:
                if cycle not in CYCLES:
                    raise ValueError("cycle_invalid")
                self.data["config"]["cycle"] = cycle
            self.save()

    # ---- wallets ------------------------------------------------------------------------------------------
    def wallet(self, visitor, now=None):
        """The visitor's wallet, refilled when a new cycle (day or month) began since it was last used."""
        wallets = self.data["wallets"]
        entry = wallets.get(visitor)
        current = period(now, self.cycle)
        if not isinstance(entry, dict):
            entry = wallets[visitor] = {"period": current, "used": 0, "bonus": 0, "redeemed": [], "lines": 0}
        if entry.get("period") != current:
            entry["period"], entry["used"] = current, 0
        return entry

    def peek(self, visitor, now=None):
        """The wallet for looking only: a browser that has not used anything yet is not written to the book."""
        if visitor in self.data["wallets"]:
            return self.wallet(visitor, now)
        return {"period": period(now, self.cycle), "used": 0, "bonus": 0, "redeemed": [], "lines": 0}

    def remaining(self, visitor):
        with self.lock:
            entry = self.peek(visitor)
            return max(0, self.grant_size - entry["used"]) + max(0, entry["bonus"])

    def spend(self, visitor, amount=1):
        """Take credits for lines already shown: the grant first, then coupon credits. Never below zero in total;
        a line that was already on screen is not taken back."""
        with self.lock:
            entry = self.wallet(visitor)
            grant_left = max(0, self.grant_size - entry["used"])
            from_grant = min(amount, grant_left)
            entry["used"] += from_grant
            entry["bonus"] = max(0, entry["bonus"] - (amount - from_grant))
            entry["lines"] = entry.get("lines", 0) + amount
            entry["last_used"] = round(time.time())
            self.save()
            return self.view_of(visitor, entry)

    def grant(self, visitor, amount):
        """Developer grant (or take back, with a negative amount) of coupon-type credits."""
        with self.lock:
            entry = self.wallet(visitor)
            entry["bonus"] = max(0, entry["bonus"] + int(amount))
            self.save()
            return self.view_of(visitor, entry)

    def merge(self, source, target):
        """A guest signed in: its wallet goes into the account's and is gone afterwards. What both used today counts
        together (one person, one daily grant), and a coupon the account already had does not pay twice."""
        with self.lock:
            if source == target or source not in self.data["wallets"]:
                return
            guest, account = dict(self.wallet(source)), self.wallet(target)
            mine = account.setdefault("redeemed", [])
            twice = [key for key in guest.get("redeemed", []) if key in mine]
            again = sum(self.data["coupons"].get(key, {}).get("credits", 0) for key in twice)
            account["bonus"] = max(0, account["bonus"]) + max(0, guest["bonus"] - again)
            account["used"] = min(self.grant_size, account["used"] + guest["used"])
            account["lines"] = account.get("lines", 0) + guest.get("lines", 0)
            mine += [key for key in guest.get("redeemed", []) if key not in mine]
            del self.data["wallets"][source]
            self.save()

    def view_of(self, visitor, entry):
        grant_left = max(0, self.grant_size - entry["used"])
        return {"enabled": True, "remaining": grant_left + max(0, entry["bonus"]), "grant": self.grant_size,
                "grant_left": grant_left, "cycle": self.cycle, "bonus": max(0, entry["bonus"]), "period": entry["period"],
                "resets_at": next_reset(cycle=self.cycle), "per_line": 1}

    def view(self, visitor):
        with self.lock:
            return self.view_of(visitor, self.peek(visitor))

    # ---- coupons ------------------------------------------------------------------------------------------
    def create_coupon(self, credits, max_uses=1, expires_days=0, note="", code=None, now=None, welcome=False):
        now = now or time.time()
        with self.lock:
            key = normalize(code) if code else None
            if code and (not key or len(key) < 4 or len(key) > 32):
                raise ValueError("coupon_code_invalid")
            while key is None or key in self.data["coupons"]:
                if code and key in self.data["coupons"]:
                    raise ValueError("coupon_code_taken")
                key = normalize(new_code())
            label = code.strip().upper() if code else f"{key[:4]}-{key[4:]}"
            coupon = {"code": label, "credits": int(credits), "max_uses": int(max_uses), "uses": 0,
                      "expires": round(now + expires_days * 86400) if expires_days else None,
                      "created": int(now), "note": note.strip()[:80], "disabled": False}
            if welcome:
                coupon["welcome"] = True
            self.data["coupons"][key] = coupon
            self.save()
            return dict(coupon)

    def disable_coupon(self, code):
        with self.lock:
            coupon = self.data["coupons"].get(normalize(code))
            if not coupon:
                return False
            coupon["disabled"] = True
            self.save()
            return True

    def coupons(self):
        with self.lock:
            return sorted((dict(c) for c in self.data["coupons"].values()), key=lambda c: -c["created"])

    # A welcome coupon is for browsers that first came after it was made. The page offers it in a window; the code
    # also works when typed. Someone who signs in keeps one per person: merge() does not pay the same coupon twice.
    def is_welcome(self, code):
        with self.lock:
            return bool(self.data["coupons"].get(normalize(code), {}).get("welcome"))

    def welcome_for(self, visitor, first_seen=None, now=None):
        """{"code", "credits"} of the newest welcome coupon this visitor can still take, or None."""
        now = now or time.time()
        with self.lock:
            redeemed = self.peek(visitor, now).get("redeemed", [])
            for key, c in sorted(self.data["coupons"].items(), key=lambda item: -item[1]["created"]):
                if (c.get("welcome") and not c.get("disabled") and not (c.get("expires") and now >= c["expires"])
                        and not (c["max_uses"] and c["uses"] >= c["max_uses"]) and key not in redeemed
                        and (first_seen is None or first_seen >= c["created"])):
                    return {"code": c["code"], "credits": c["credits"]}
        return None

    def redeem(self, visitor, code, now=None, first_seen=None):
        """Add a coupon's credits to the visitor's wallet. Returns the wallet view, or raises ValueError with
        coupon_first_visit_only / coupon_not_found / coupon_expired / coupon_used_up / coupon_already_used / coupon_too_many_tries."""
        now = now or time.time()
        with self.lock:
            tries = [t for t in self.failed.get(visitor, []) if now - t < FAILED_WINDOW]
            self.failed[visitor] = tries
            if len(tries) >= MAX_FAILED_REDEEMS:
                raise ValueError("coupon_too_many_tries")
            key = normalize(code)
            coupon = self.data["coupons"].get(key)
            error = None
            if not coupon or coupon.get("disabled"):
                error = "coupon_not_found"
            elif coupon.get("expires") and now >= coupon["expires"]:
                error = "coupon_expired"
            elif key in self.peek(visitor, now).get("redeemed", []):
                error = "coupon_already_used"
            elif coupon.get("welcome") and first_seen is not None and first_seen < coupon["created"]:
                error = "coupon_first_visit_only"
            elif coupon["max_uses"] and coupon["uses"] >= coupon["max_uses"]:
                error = "coupon_used_up"
            if error:
                if error == "coupon_not_found":
                    tries.append(now)
                raise ValueError(error)
            entry = self.wallet(visitor, now)
            entry["bonus"] = max(0, entry["bonus"]) + coupon["credits"]
            entry.setdefault("redeemed", []).append(key)
            coupon["uses"] += 1
            self.save()
            return {**self.view_of(visitor, entry), "added": coupon["credits"]}

    def wallets(self):
        with self.lock:
            return {visitor: self.view_of(visitor, self.wallet(visitor)) | {"lines": entry.get("lines", 0),
                                                                            "last_used": entry.get("last_used")}
                    for visitor, entry in list(self.data["wallets"].items())}


class Wallet:
    """One table's handle on its owner's credits (what the engine sees)."""

    def __init__(self, book, visitor):
        self.book, self.visitor = book, visitor

    def remaining(self):
        return self.book.remaining(self.visitor)

    def spend(self, amount=1):
        return self.book.spend(self.visitor, amount)

    def view(self):
        return self.book.view(self.visitor)
