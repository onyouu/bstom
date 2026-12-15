import json, statistics as st, sys, glob, tempfile
d = json.load(open(r"C:/Users/PC/AppData/Local/Temp/claude/s/700134590163/scratchpad/cost/data.json", encoding="utf-8"))
def fit2(rows):  # cost = a*x + b*y, least squares
    sxx = sum(x*x for x,y,c in rows); syy = sum(y*y for x,y,c in rows); sxy = sum(x*y for x,y,c in rows)
    sxc = sum(x*c for x,y,c in rows); syc = sum(y*c for x,y,c in rows)
    det = sxx*syy - sxy*sxy
    return (sxc*syy - syc*sxy)/det, (syc*sxx - sxc*sxy)/det
sp = [c for c in d["calls"] if c["kind"] == "speech" and c["cost"] and c["prompt"] and not c["cached"]]
a, b = fit2([(c["prompt"], c["out"], c["cost"]) for c in sp])
print("speech uncached-in $/M", round(a*1e6, 3), "out $/M", round(b*1e6, 3), "n", len(sp))
err = [abs(a*c["prompt"] + b*c["out"] - c["cost"]) / c["cost"] for c in sp]; print("  fit err mean", round(st.mean(err), 4))
ca = [c for c in d["calls"] if c["kind"] == "speech" and c["cost"] and c["cached"]]
r = [(c["cost"] - a*(c["prompt"] - c["cached"]) - b*c["out"]) / c["cached"] for c in ca]
print("speech cached $/M p50", round(st.median(r)*1e6, 3), "mean", round(st.mean(r)*1e6, 3), "n", len(ca))
for c in ca[:0]: pass
de = [c for c in d["calls"] if c["kind"] == "decision" and c["cost"] and c["prompt"] and c["out"]]
a2, b2 = fit2([(c["prompt"], c["out"], c["cost"]) for c in de])
print("decision in $/M", round(a2*1e6, 4), "out $/M", round(b2*1e6, 4), "n", len(de))
err = [abs(a2*c["prompt"] + b2*c["out"] - c["cost"]) / c["cost"] for c in de]; print("  fit err mean", round(st.mean(err), 4))
json.dump({"speech_in": a, "speech_out": b, "speech_cached": st.median(r), "jev_in": a2, "jev_out": b2},
          open(r"C:/Users/PC/AppData/Local/Temp/claude/s/700134590163/scratchpad/cost/prices.json", "w"))
