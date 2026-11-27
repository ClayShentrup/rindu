"""Rindu: translate each valve stage of the Top Boost front end into a J201 stage with the same transfer-curve shape
(SPICE DC sweeps of both; Koren 12AX7, vendor J201). Interstage dividers absorb the level scale factors a and b."""
import numpy as np, itertools, json, sys
from tube_stage import tube_curve, jfet_curve
E12 = [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2]
RDs = [m * 10 ** e for e in (3, 4, 5) for m in E12 if 2.2e3 <= m * 10 ** e <= 150e3]
RSs = [m * 10 ** e for e in (2, 3) for m in E12 if 100 <= m * 10 ** e <= 8.2e3]
def match(name, rp, rk, bp, byp, vdd):
    xt, yt, _, _ = tube_curve(rp, rk, bp, byp); best = None
    for rd, rs in itertools.product(RDs, RSs):
        try: xj, yj, vd, vs = jfet_curve(rd, rs, vdd, byp)
        except Exception: continue
        if not (0.15 * vdd < vd < 0.85 * vdd): continue
        for a in np.geomspace(0.01, 0.6, 30):
            yji = np.interp(xt * a, xj, yj); b = np.dot(yji, yt) / np.dot(yji, yji)
            e = np.sqrt(np.mean((b * yji - yt) ** 2)) / np.ptp(yt)
            if best is None or e < best[0]: best = (e, rd, rs, a, b, vd, vs)
    e, rd, rs, a, b, vd, vs = best
    print(f"{name}: J201 Rd {rd/1e3:g}k, Rs {rs:g} {'(bypassed)' if byp else '(unbypassed)'} at {vdd} V, drain {vd:.1f} V | input scale {a:.3f}, output 1/{b:.1f} | shape error {100*e:.2f}%", flush=True)
    return dict(name=name, rd=rd, rs=rs, bypassed=byp, vdd=vdd, a=float(a), b=float(b), vd=float(vd), err=float(e))
vdd = float(sys.argv[1]) if len(sys.argv) > 1 else 24
# AC30 Brilliant V1: 220k plate, the two halves share 1.5k || 25u, so the working half sees ~3k for its bias; Top Boost gain stage 100k, 1.5k || 25u
res = [match("V1 (Brilliant input)", 220e3, 3000, 290, True, vdd), match("Top Boost gain stage", 100e3, 1500, 290, True, vdd)]
json.dump(res, open(f"stage_matches_{int(vdd)}V.json", "w"), indent=1)
