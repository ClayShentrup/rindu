"""(builder 11) what binds: per position, and the rule sets with and without the new pdl rows at Line / Cab / SM57, from poscap's
stored rows (each context at its evaluated c only: max c here = the largest evaluated c passing at c and c/2 when both were rendered)"""
import json, sys, numpy as np, poscap as P
res = json.load(open(sys.argv[1]))
def t_of(ev, W, drop):
    rr = [q for q in P.rules(ev["rows"], W) if not any(q[0].endswith(d) for d in drop)]
    return max(abs(v) / L for _, v, L in rr)
for st, cm in (("off", 2.0), ("on", 1.0)):
    rs = {n: o for n, o in res.items() if o["state"] == st}
    for nm, drop in (("all rules, all positions", []), ("no pdl@line", ["|pdl@line", "mean pdl@line"]), ("no new pdl (pdl only at classic)", ["|pdl@line", "mean pdl@line", "|pdl@cab", "mean pdl@cab", "|pdl@sm57", "mean pdl@sm57"]),
                     ("old rules (lu classic+line, pdl classic)", ["|pdl@line", "mean pdl@line", "|pdl@cab", "mean pdl@cab", "|pdl@sm57", "mean pdl@sm57", "|lu@cab", "|lu@sm57"])):
        mc = []
        for n, o in rs.items():
            ev = {float(k): v for k, v in o["evals"].items()}; T = {c: t_of(v, o["W"], drop) for c, v in ev.items()}
            ok = [c for c in T if T[c] <= 0.9 and (c / 2 not in T or T[c / 2] <= 0.9)]
            mc.append(max(ok) if ok else 0.0)
        mc = np.array(mc); print(f"pedal {st}, {nm}: at the ceiling {int(np.sum(mc >= cm - 1e-9))}/{len(mc)}, min {mc.min():.2f}, 5th pct {np.quantile(mc, 0.05):.2f}")
    bp = {}
    for n, o in rs.items():
        if o["binding"]: p = o["binding"]["row"].split("@")[-1]; k = o["binding"]["row"].split("|")[-1].split("@")[0]; bp[(k, p)] = bp.get((k, p), 0) + 1
    print(f"  binding rows (pedal {st}): {bp}")
