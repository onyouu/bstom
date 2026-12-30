"""A door for other people's AI assistants (OpenClaw and the like), apart from the one people use.

An assistant opens a table for its owner, reads what the friends say, adds lines and takes the summary home, over plain
HTTP without cookies. It never counts as a visitor: it has its own spending cap, its own daily number of tables and its
own label ("agent") in the records, so a crowd of assistants can neither use up the visitors' budget nor blur how
many people came back. Its tables remember nobody else's talks, and nobody else's tables remember them.

Closed until it gets a budget: AGENT_SPEND_CAP_USD, or a limit set in developer mode.
"""
import hmac
import secrets

from .spendcap import SpendCap

MAX_SAYS = 12        # lines an assistant may add to one table
MAX_TALKING = 4      # assistant tables talking at the same time
MAX_WAIT = 25        # seconds one read may wait for news
NOTICE = ("BSTOM keeps the topic, every line and the summary on its server, its operator can read them, and they are "
          "sent to OpenRouter and AI model companies to write the friends' lines. Do not send secrets or anyone's "
          "private details.")


class DoorCap(SpendCap):
    """Unlike the visitors' cap, a limit of 0 means closed, not unlimited."""

    def reached(self):
        with self.lock:
            self.roll()
            return self.data["spent"] >= self.data["limit"]

    def view(self):
        return {**super().view(), "reached": self.reached()}


class AgentTables:
    """Which table belongs to which key. In memory only: after a restart an assistant opens a new table."""

    def __init__(self):
        self.keys, self.says = {}, {}

    def add(self, table):
        self.keys[table], self.says[table] = secrets.token_urlsafe(24), 0
        return self.keys[table]

    def opens(self, table, key):
        return table in self.keys and hmac.compare_digest(self.keys[table].encode(), (key or "").encode())

    def forget_closed(self, open_tables):
        for table in [t for t in self.keys if t not in open_tables]:
            del self.keys[table], self.says[table]


def state_of(session):
    """talking: more lines are coming. summing_up: the summary is being written. waiting: the friends finished this
    round; add a line to go on, or end. paused / ended: nothing more comes by itself."""
    if session.outcome_task and not session.outcome_task.done():
        return "summing_up"
    if session.status == "ended":
        return "ended"
    if session.status == "paused":
        return "paused"
    return "waiting" if session.awaiting_user else "talking"


def view_of(session, after=0):
    lines, upto = [], after
    for n, message in enumerate(session.messages[after:], after):
        if not message.finished and not message.interrupted:
            if n == len(session.messages) - 1:
                break  # still being said: it comes with the next read
        elif message.text.strip() and not message.flag:
            lines.append({"n": n, "who": "you" if message.speaker == "user" else message.name, "text": message.text})
        upto = n + 1
    state = state_of(session)
    out = {"table": session.id, "topic": session.topic, "state": state, "lines": lines, "next": upto}
    if state == "paused":
        out["reason"] = session.pause_reason
    done = session.outcome if state in ("waiting", "ended") and (session.concluded or state == "ended") else None
    if done:
        out["summary"] = {"text": done.get("deliverable") or done.get("text") or "",
                          **{key: done.get(key) or [] for key in ("insights", "open", "next_steps")}}
    return out
