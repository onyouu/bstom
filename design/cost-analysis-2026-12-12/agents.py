"""Prompt bytes vs number of friends: clones of the three roster friends under new ids (local, no model call)."""
import json, sys, glob, tempfile, statistics as st
sys.path.insert(0, r"C:/Users/PC/OneDrive/Desktop/과학고/BSTOM/tools"); sys.argv = ["x"]
import prompt_profile as pp
from bstom import characters as ch
from bstom.config import Settings
from bstom.engine import Session, Message
base = ["naru", "sol", "mio"]
for k in range(4, 9):
    src = base[(k - 1) % 3]; new = f"f{k}"
    for name in dir(ch):
        obj = getattr(ch, name)
        if isinstance(obj, dict) and src in obj and new not in obj:
            v = obj[src]
            obj[new] = (v[0] + str(k),) + tuple(v[1:]) if isinstance(v, tuple) and isinstance(v[0], str) else (v + str(k) if isinstance(v, str) and name.startswith("NAMES") else v)
SR = r"C:/Users/PC/AppData/Local/Temp/claude/s/700134590163/scratchpad/server_records/"
s = Settings(_env_file=None, data_dir=tempfile.mkdtemp(), jev_api_key="x")
recs = [json.load(open(p, encoding="utf-8")) for p in glob.glob(SR + "*.json")]
recs = [r for r in recs if len([m for m in r["messages"] if m.get("text")]) >= 41]
def sess(record, upto, ids):
    se = Session(record.get("topic", ""), None, s, agent_ids=ids, conversation_style=record.get("conversation_style") or "focused",
                 drift=record.get("drift") or "balanced", language="ko")
    for m in [m for m in record["messages"] if m.get("text")][:upto]:
        se.messages.append(Message(m["speaker"], m.get("name", ""), m["text"], finished=True, id=m.get("id")))
    return se
orig = pp.table_session
for n in (1, 2, 3, 4, 5, 6, 8):
    ids = (base + [f"f{k}" for k in range(4, 9)])[:n]
    pp.table_session = lambda record, upto, settings, ids=ids: sess(record, upto, ids)
    out = []
    for r in recs:
        try:
            jev, sp = pp.profile(r, 21, s)
        except StopIteration:
            continue
        out.append((sum(jev.values()), sp["system (cached prefix)"], sum(sp.values()) - sp["system (cached prefix)"]))
    print(n, "tables", len(out), "jevB", round(st.mean(x[0] for x in out)), "cachedB", round(st.mean(x[1] for x in out)), "uncachedB", round(st.mean(x[2] for x in out)))
