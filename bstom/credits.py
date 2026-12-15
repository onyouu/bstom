"""Credits and coupons: how many friend lines a visitor may still get, and codes that add more.

One credit is one friend line that reached the screen (the user's own lines, the idea map, memory and the
end-of-table calls cost nothing). Every visitor gets a monthly grant that refills at the start of each month
(Korean time) and does not carry over; coupon credits come on top and keep until used. The monthly grant is
spent first. Amounts live in data/meta/credits.json and the developer view changes them, so nothing here is fixed.

There are no plans yet: every visitor gets the same monthly grant. Plans can later set a different grant per
wallet without changing how lines are charged.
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


def period(now=None):
    """The month a grant belongs to, in Korean time: "2026-12"."""
    return time.strftime("%Y-%m", time.gmtime((now or time.time()) + KST))


def next_reset(now=None):
    """Epoch seconds of the next monthly refill (the 1st, 00:00 Korean time)."""
    year, month = time.gmtime((now or time.time()) + KST)[:2]
    year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    import calendar
    return calendar.timegm((year, month, 1, 0, 0, 0)) - KST


def normalize(code):
    return re.sub(r"[^A-Z0-9]", "", (code or "").upper())


def new_code():
    raw = "".join(secrets.choice(CODE_CHARS) for _ in range(8))
    return f"{raw[:4]}-{raw[4:]}"


class CreditBook:
    """Wallets and coupons in one small JSON file (written whole after each change)."""

    def __init__(self, path, monthly=300):
        self.path = Path(path)
        self.default_monthly = int(monthly)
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
    @property
    def monthly(self):
        value = self.data["config"].get("monthly")
        return int(value) if isinstance(value, int) and value >= 0 else self.default_monthly

    def set_monthly(self, value):
        with self.lock:
            self.data["config"]["monthly"] = max(0, int(value))
            self.save()

    # ---- wallets ------------------------------------------------------------------------------------------
    def wallet(self, visitor, now=None):
        """The visitor's wallet, refilled when a new month began since it was last used."""
        wallets = self.data["wallets"]
        entry = wallets.get(visitor)
        month = period(now)
        if not isinstance(entry, dict):
            entry = wallets[visitor] = {"period": month, "used": 0, "bonus": 0, "redeemed": [], "lines": 0}
        if entry.get("period") != month:
            entry["period"], entry["used"] = month, 0
        return entry

    def remaining(self, visitor):
        with self.lock:
            entry = self.wallet(visitor)
            return max(0, self.monthly - entry["used"]) + max(0, entry["bonus"])

    def spend(self, visitor, amount=1):
        """Take credits for lines already shown: the monthly grant first, then coupon credits. Never below zero
        in total; a line that was already on screen is not taken back."""
        with self.lock:
            entry = self.wallet(visitor)
            monthly_left = max(0, self.monthly - entry["used"])
            from_monthly = min(amount, monthly_left)
            entry["used"] += from_monthly
            entry["bonus"] = max(0, entry["bonus"] - (amount - from_monthly))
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

    def view_of(self, visitor, entry):
        monthly_left = max(0, self.monthly - entry["used"])
        return {"enabled": True, "remaining": monthly_left + max(0, entry["bonus"]), "monthly": self.monthly,
                "monthly_left": monthly_left, "bonus": max(0, entry["bonus"]), "period": entry["period"],
                "resets_at": next_reset(), "per_line": 1}

    def view(self, visitor):
        with self.lock:
            return self.view_of(visitor, self.wallet(visitor))

    # ---- coupons ------------------------------------------------------------------------------------------
    def create_coupon(self, credits, max_uses=1, expires_days=0, note="", code=None, now=None):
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
                      "created": round(now), "note": note.strip()[:80], "disabled": False}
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

    def redeem(self, visitor, code, now=None):
        """Add a coupon's credits to the visitor's wallet. Returns the wallet view, or raises ValueError with
        coupon_not_found / coupon_expired / coupon_used_up / coupon_already_used / coupon_too_many_tries."""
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
            elif key in self.wallet(visitor, now).get("redeemed", []):
                error = "coupon_already_used"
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
