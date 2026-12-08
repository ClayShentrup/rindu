import json, sys, numpy as np, poscap as P
import keyguard; r = keyguard.load(sys.argv[1]); print(len(r), "contexts")
for st in ("off", "on"):
    rs = {n: o for n, o in r.items() if o["state"] == st}
    rows = []
    for n, o in rs.items():
        best = None
        for c, v in o["evals"].items():
            rr = P.rules(v["rows"], o["W"]); b = max(rr, key=lambda q: abs(q[1]) / q[2]); t = abs(b[1]) / b[2]
            if best is None or t > best[0]: best = (t, float(c), b)
        rows.append((best[0], n, best[1], best[2], o))
    rows.sort(key=lambda q: -q[0]); fails = [q for q in rows if q[0] > 0.9]; near = [q for q in rows if 0.85 <= q[0] <= 0.9]
    print(f"pedal {st}: {len(rs)} contexts, failures {len(fails)}, near-misses (t 0.85-0.9) {len(near)}: " + ", ".join(f"{q[1]} t {q[0]:.2f}" for q in near))
    for t, n, c, b, o in fails + rows[len(fails):len(fails) + 3]:
        k = o["knobs"]; print(f"  {'FAIL' if t > 0.9 else 'pass'} {n}: t {t:.2f} at c {c:.3f} (cap {o['cap']:.3f}) {b[0]} {b[1]:+.2f} (limit {b[2]:.2f}); V {k['volume']} M {k['master']} Tr {k['treble']} B {k['bass']} Bo {k['body']} Cut {k['cut']} G {k['glass']} Sag {k['sag']}" + (f" D {k.get('drive')} F {k.get('fuzz')} L {k.get('level')}" if st == "on" else ""))
    R = [o["evals"][[k for k in o["evals"] if abs(float(k) - o["cap"]) < 1e-6][0]]["R"] for o in rs.values()]
    print(f"  R at the cap: quartiles {np.quantile(R, .25):.3f} / {np.median(R):.3f} / {np.quantile(R, .75):.3f}, min {min(R):.3f}; inaudible (R >= 0.985) {sum(x >= 0.985 for x in R)}/{len(R)}")
