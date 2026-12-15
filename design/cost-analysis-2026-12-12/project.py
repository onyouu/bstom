"""Session cost projections (estimate) from measured prices, measured prompt growth, measured pace."""
import random, statistics as st, json
random.seed(7)
P = dict(s_in=0.75e-6, s_out=3.75e-6, s_cached=0.075e-6, jev=0.042e-6)   # measured fits
TPB_S, TPB_J = 0.25, 0.36                                                   # tokens per byte, calibrated on measured calls
# lean profiler, p50 / p90 uncached speech bytes and p50 JEV bytes by line index (server tables, 3 friends)
CUTS = [3, 6, 11, 21, 41, 81]
UNC50 = [2412, 2810, 3496, 3965, 4186, 4653]; UNC90 = [2799, 3307, 3978, 4848, 5401, 5973]
JEVB = [23977, 25530, 26560, 26737, 26938, 27324]
FULL_UNC50 = [3716, 4382, 5133, 5567, 5858, 6414]; FULL_CACHED = 8214; FULL_JEVB = [24795, 27189, 28706, 29070, 29250, 29886]
def interp(xs, ys, i):
    if i <= xs[0]: return ys[0]
    for (x0, y0), (x1, y1) in zip(zip(xs, ys), zip(xs[1:], ys[1:])):
        if i <= x1: return y0 + (y1 - y0) * (i - x0) / (x1 - x0)
    return ys[-1]   # plateau: logs show prompt tokens flat after ~40-80 lines (speech p50 3225/3278/3237/3322)
def line_cost(i, n_agents=3, hi=False, variant="lean", cache_hit=True, out=29, dec=1.09):
    if variant == "lean":
        cached_b = 10080 + 584 * (n_agents - 3); unc_b = interp(CUTS, UNC90 if hi else UNC50, i); jev_b = interp(CUTS, JEVB, i) + 3970 * (n_agents - 3)
    else:
        cached_b = FULL_CACHED + 580 * (n_agents - 3); unc_b = interp(CUTS, FULL_UNC50, i); jev_b = interp(CUTS, FULL_JEVB, i) + 3970 * (n_agents - 3)
    ct = cached_b * 0.235; ut = unc_b * TPB_S
    speech = (ct * (P["s_cached"] if cache_hit else P["s_in"])) + ut * P["s_in"] + out * P["s_out"]
    jev = jev_b * TPB_J * P["jev"] * dec
    return speech, jev
if __name__ == "__main__":
    print("per-line cost (lean, 3 friends): i, speech, jev, total")
    for i in (1, 5, 10, 20, 40, 80, 200):
        s, j = line_cost(i); print(i, round(s, 6), round(j, 6), round(s + j, 6), "| hi", round(sum(line_cost(i, hi=True, out=47, dec=1.29)), 6),
                                   "| cache miss", round(sum(line_cost(i, cache_hit=False)), 6), "| full(Phase3)", round(sum(line_cost(i, variant="full", out=33)), 6))
    print("agents at plateau:", {n: round(sum(line_cost(100, n_agents=n)), 6) for n in (1, 2, 3, 5, 8)})
    # pace (friend lines per active minute): normal measured per table (n=7, mean 8.23, sd 1.13, 6.2..9.6);
    # fast measured on old pacing 2.7-2.8 s gap (formula floor 1.8 s, generation-bound) ~21/min; slow formula 16.8-25 s ~3.3/min (estimate)
    NORMAL = [8.9, 9.1, 6.2, 7.7, 7.2, 9.6, 8.9]
    SPEEDS = {"slow": lambda: random.uniform(2.6, 3.6), "normal": lambda: random.choice(NORMAL) * random.uniform(.95, 1.05),
              "fast": lambda: random.uniform(17, 23)}
    CAP_LINES = 383   # session_max_calls 800 / 2.09 calls per line
    def session(minutes, speed, n_agents=3, watcher=False, per_table_cap=True):
        rate = SPEEDS[speed](); lines = int(rate * minutes)
        dec = random.choice([1.03, 1.05, 1.07, 1.09, 1.09, 1.10, 1.12, 1.16, 1.29])   # per-table decisions/line, server measured
        if watcher: lines = min(lines, random.choice([40, 40, 80]))
        cost = 0; i = 0
        for k in range(lines):
            i = i + 1
            if per_table_cap and i > CAP_LINES: i = 1      # table ends at the call cap; the user opens a new table
            s, j = line_cost(i, n_agents, dec=dec, out=random.choice([22, 26, 29, 33, 47]))
            cost += (s + j) * random.uniform(.93, 1.07)
        return cost, lines
    res = {}
    for speed in ("slow", "normal", "fast"):
        for minutes in (5, 10, 15, 30, 60, 120, 240):
            v = [session(minutes, speed) for _ in range(3000)]
            c = sorted(x[0] for x in v); l = [x[1] for x in v]
            res[(speed, minutes)] = dict(lines=round(st.mean(l)), mean=st.mean(c), sd=st.pstdev(c), p90=c[int(.9 * len(c))], max=c[-1])
            print(speed, minutes, "lines", round(st.mean(l)), "mean $%.4f sd %.4f p90 %.4f max %.4f" % (st.mean(c), st.pstdev(c), c[int(.9*len(c))], c[-1]))
    print("watcher (never speaks), normal:", ["%d min $%.3f max %.3f" % (m, st.mean(x[0] for x in vv), max(x[0] for x in vv)) for m in (5, 10, 60) for vv in [[session(m, "normal", watcher=True) for _ in range(2000)]]])
    for n in (5, 8):
        v = sorted(session(60, "normal", n_agents=n)[0] for _ in range(2000)); print("agents", n, "normal 60 min mean $%.3f max %.3f" % (st.mean(v), v[-1]))
