"""(builder 11, the lead's request 2026-12-07) pool contexts whose hold t curve is flat: t (the single-c evaluation, interpolated over
the evaluated c) moves less than 0.1 between c 1.0 and 4.0. Information only.  flatt.py RES.json [...]"""
import sys, json, numpy as np
import keyguard; res = keyguard.load(*sys.argv[1:])
rows = []; skipped = []
for n, o in res.items():
    ev = sorted((float(k), v["t"]) for k, v in o["evals"].items()); c = [q[0] for q in ev]; t = [q[1] for q in ev]
    if not c or c[0] > 1.0 + 1e-9 or c[-1] < 4.0 - 1e-9: skipped.append(n); continue
    t1, t4 = float(np.interp(1.0, c, t)), float(np.interp(4.0, c, t)); tmin, tmax = min(np.interp(np.linspace(1, 4, 61), c, t)), max(np.interp(np.linspace(1, 4, 61), c, t))
    if tmax - tmin < 0.1: rows.append((n, o, t1, t4, tmin, tmax))
print(f"{len(res)} contexts; {len(rows)} flat (t range < 0.1 over c 1..4); {len(skipped)} without evaluations spanning 1..4 (their t is not known there)")
for n, o, t1, t4, a, b in sorted(rows, key=lambda q: -q[5]):
    k = o["knobs"]; bd = o.get("binding")
    print(f"  {n:42s} [{o['state']}] max c {o['maxc']:.2f}; t {t1:.2f} at 1.0, {t4:.2f} at 4.0 (range {a:.2f}-{b:.2f}); V {k.get('volume')} M {k.get('master', 7)} Sag {k.get('sag', 0)}" + (f"; binds {bd['row']}" if bd else ""))
print("no span (first evaluated c > 1 or last < 4):", ", ".join(skipped[:40]) + (" ..." if len(skipped) > 40 else ""))
