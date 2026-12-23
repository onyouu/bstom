"""Limits that keep one address from using up what everybody shares (the AI budget, the server's memory).

Credits belong to a browser, and a private window is a new browser, so credits alone do not stop someone who opens
hundreds of them. These counters go by network address. They live in memory only and are gone after a restart: the
privacy page says addresses are not written down.

Addresses inside a private network (this PC, a school LAN, Docker's gateway) are not counted: there one address can
stand for everybody. Every limit is a setting (GUARD_*); 0 turns it off.
"""
import ipaddress
import time

MAX_KEYS = 20000


def address_of(conn):
    """What a connection counts as: its IPv4 address or its IPv6 /64 (one home or phone), or None when not counted."""
    try:
        ip = ipaddress.ip_address(conn.client.host if conn.client else "")
    except ValueError:
        return None
    ip = getattr(ip, "ipv4_mapped", None) or ip
    if not ip.is_global:
        return None
    return str(ip) if ip.version == 4 else str(ipaddress.ip_network(f"{ip}/64", strict=False))


class Limiter:
    """How often something happened lately: {(what, who): {item: time}}."""

    def __init__(self):
        self.seen = {}
        self.count = 0

    def recent(self, what, who, window, now=None):
        now = now or time.time()
        items = self.seen.get((what, who), {})
        for item in [i for i, at in items.items() if now - at >= window]:
            del items[item]
        return items

    def full(self, what, who, limit, window, now=None):
        return bool(limit) and who is not None and len(self.recent(what, who, window, now)) >= limit

    def allow(self, what, who, limit, window, item=None, now=None):
        """Count one more and say whether it is still within the limit. The same `item` counts once."""
        if not limit or who is None:
            return True
        now = now or time.time()
        items = self.recent(what, who, window, now)
        if item is None:
            self.count += 1
            item = self.count
        if item not in items and len(items) >= limit:
            return False
        if (what, who) not in self.seen and len(self.seen) >= MAX_KEYS:
            # Forget whoever was quiet longest; the counters are a brake, not a record.
            quiet = sorted(self.seen, key=lambda key: max(self.seen[key].values(), default=0))
            for key in quiet[:MAX_KEYS // 10]:
                del self.seen[key]
        self.seen.setdefault((what, who), items)[item] = now
        return True
