import json, sys, glob, tempfile, statistics as st, collections
sys.path.insert(0, r"C:/Users/PC/OneDrive/Desktop/과학고/BSTOM/tools"); sys.argv = ["x"]
import prompt_profile as pp
from bstom.config import Settings
SR = r"C:/Users/PC/AppData/Local/Temp/claude/s/700134590163/scratchpad/server_records/"
cuts = [3, 6, 11, 21, 41, 81, 161, 321]
res = collections.defaultdict(lambda: collections.defaultdict(list))
for variant, extra in (("full", dict(speech_context="full", jev_short_ids=False)), ("lean", {})):
    s = Settings(_env_file=None, data_dir=tempfile.mkdtemp(), jev_api_key="x", **extra)
    for p in glob.glob(SR + "*.json"):
        rec = json.load(open(p, encoding="utf-8"))
        n = len([m for m in rec["messages"] if m.get("text")])
        for k in cuts:
            if k > n: continue
            jev, sp = pp.profile(rec, k, s)
            cached = sp["system (cached prefix)"]
            res[variant][k].append((cached, sum(sp.values()) - cached, sum(jev.values()), sp.get("recent chat", 0), sp.get("turn instructions", 0)))
for variant in res:
    for k in cuts:
        v = res[variant][k]
        if v: print(variant, k, "n", len(v), "cachedB", round(st.mean(x[0] for x in v)), "uncachedB p50", st.median(x[1] for x in v),
                    "p90", sorted(x[1] for x in v)[int(.9*len(v))], "jevB p50", st.median(x[2] for x in v), "chatB", round(st.mean(x[3] for x in v)), "instrB", round(st.mean(x[4] for x in v)))
