"""(builder 11, the lead's ruling 2026-12-07) pedal-out cap laws, C1, at most 0.85 x every pooled context's max c, the low plateau held
at the monotone bound (0.85 x the pool's least max c: s4242 0's 1.657; the smoothstep may not pull it lower):
  cap = lo + (hi(sag) - lo) S((f - f0) / (f1 - f0)),  hi(sag) = hA + (hB - hA) S((sag - s0) / (s1 - s0)),  hB <= hA (1-D: hA = hB)
f = Master (knob) or PDrive (the power stage's drive, dB: Rindu.h kCapPDrive). Fitted for the most range (the mean cap over the pool).
Pedal in: Volume alone, the same rules (lo at the monotone bound).
  taperfit2.py RES.json [RES.json ...] [--write taper2.json]   (the result files merged: the pool)"""
import sys, json, argparse, itertools, numpy as np, taperfit as TF
from scipy.optimize import linprog
S = TF.S
def cap(par, f, s):
    lo, hA, hB, f0, f1, s0, s1 = par; hi = hA + (hB - hA) * S((np.asarray(s, float) - s0) / (s1 - s0)); return lo + (hi - lo) * S((np.asarray(f, float) - f0) / (f1 - f0))
def fit(f, s, b, cmax, minw, sag, nf=41):
    lo = float(b.min()); best = None
    fg = np.unique(np.r_[np.round(np.quantile(f, np.linspace(0, 1, nf)), 3), np.linspace(f.min() - minw, f.max() + minw, nf)])
    sg = [(0.0, 10.0)] if not sag else [(a, c) for a, c in itertools.combinations(np.linspace(-2, 12, 29), 2) if c - a >= 2.0]
    for (i, j) in itertools.combinations(range(len(fg)), 2):
        f0, f1 = fg[i], fg[j]
        if f1 - f0 < minw: continue
        m = S((f - f0) / (f1 - f0))
        for s0, s1 in sg:
            w = S((s - s0) / (s1 - s0)) if sag else np.zeros_like(s)
            # cap_i = lo (1 - m) + m ((1 - w) hA + w hB) <= b_i;  maximise sum;  lo <= hB <= hA <= 0.85 cmax
            A = np.c_[m * (1 - w), m * w]; ub = b - lo * (1 - m)
            if sag: c = [-np.sum(A[:, 0]), -np.sum(A[:, 1])]; Aub = A.tolist() + [[-1, 1]]; bub = list(ub) + [0]; bnds = [(lo, 0.85 * cmax), (lo, 0.85 * cmax)]
            else: c = [-np.sum(m)]; Aub = m[:, None].tolist(); bub = list(ub); bnds = [(lo, 0.85 * cmax)]
            r = linprog(c, A_ub=Aub, b_ub=bub, bounds=bnds, method="highs")
            if not r.success: continue
            hA, hB = (r.x[0], r.x[1]) if sag else (r.x[0], r.x[0]); par = (lo, float(hA), float(hB), float(f0), float(f1), float(s0), float(s1))
            mean = float(np.mean(cap(par, f, s)))
            if best is None or mean > best[1] + 1e-9: best = (par, mean)
    return best
ROWS = [("crunch (vol 6.41) m7", dict(volume=6.41)), ("full (vol 10) m7", dict(volume=10)), ("low master v7.4 m4", dict(volume=7.4, master=4)),
        ("crunch m9 treble 0", dict(volume=6.41, master=9, treble=0)), ("crunch m9 body 10", dict(volume=6.41, master=9, body=10)),
        ("crunch m9 cut 0", dict(volume=6.41, master=9, cut=0)), ("crunch m9 glass 10", dict(volume=6.41, master=9, glass=10)),
        ("crunch m3", dict(volume=6.41, master=3)), ("lead m8 treble 0", dict(volume=9.15, master=8, treble=0)), ("lead m8 bass 10", dict(volume=9.15, master=8, bass=10)),
        ("lead m8 body 10", dict(volume=9.15, master=8, body=10)), ("lead m3", dict(volume=9.15, master=3)), ("lead m8 volume 5", dict(volume=5, master=8)), ("volume 10 master 10", dict(volume=10, master=10))]
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("res", nargs="+"); ap.add_argument("--write"); ap.add_argument("--nf", type=int, default=41); a = ap.parse_args()
    import keyguard; res = keyguard.load(*a.res)
    print(f"pool: {len(res)} contexts ({sum(o['state'] == 'off' for o in res.values())} pedal out)"); rs = {n: o for n, o in res.items() if o["state"] == "off"}; names = list(rs)
    mc = np.array([rs[n]["maxc"] for n in names]); b = 0.85 * mc; K = [dict(TF.BASE, **rs[n]["knobs"]) for n in names]
    sv = np.array([k["sag"] for k in K]); out = {}
    for fk in ("master", "pdrive"):
        fv = np.array([TF.feats(rs[n]["knobs"])[fk] for n in names])
        for sag in (False, True):
            par, mean = fit(fv, sv, b, 4.0, TF.MINW[fk], sag, a.nf); g = cap(par, fv, sv); key = fk + ("+sag" if sag else "")
            print(f"== {key}: lo {par[0]:.3f}, hi {par[1]:.3f} (sag low) / {par[2]:.3f} (sag high), {fk} {par[3]:.3f} -> {par[4]:.3f}" + (f", sag {par[5]:.2f} -> {par[6]:.2f}" if sag else "") + f"; mean cap {mean:.3f}")
            for i in np.argsort(b - g)[:6]:
                n = names[i]; bd = rs[n]["binding"]
                print(f"   {'BINDS' if b[i] - g[i] < 2e-3 else 'near '} {n:40s} {fk} {fv[i]:7.2f} sag {sv[i]:4.1f} max c {mc[i]:.2f}{' CENSORED' if mc[i] > 3.75 else ''} cap {g[i]:.3f} slack {b[i] - g[i]:+.3f}" + (f" ({bd['row']})" if bd else ""))
            rc = [(lab, float(cap(par, [TF.feats(k)[fk]], [dict(TF.BASE, **k)["sag"]])[0])) for lab, k in ROWS]
            print("   suite FAIL rows' caps: " + "; ".join(f"{l} {c:.2f}" for l, c in rc))
            out[key] = {"feature": fk, "sag": sag, "par": list(par), "mean": mean}
    ro = {n: o for n, o in res.items() if o["state"] == "on"}; nn = list(ro); mo = np.array([ro[n]["maxc"] for n in nn]); bo = 0.85 * mo
    fo = np.array([dict(TF.BASE, **ro[n]["knobs"])["volume"] for n in nn]); so = np.zeros_like(fo)
    par, mean = fit(fo, so, bo, 4.0, TF.MINW["volume"], False, a.nf); g = cap(par, fo, so)
    print(f"== pedal in, volume: lo {par[0]:.4f}, hi {par[1]:.4f}, volume {par[3]:.3f} -> {par[4]:.3f}; mean cap {mean:.3f}")
    for i in np.argsort(bo - g)[:5]:
        n = nn[i]; bd = ro[n]["binding"]
        print(f"   {'BINDS' if bo[i] - g[i] < 2e-3 else 'near '} {n:40s} volume {fo[i]:5.2f} max c {mo[i]:.2f}{' CENSORED' if mo[i] > 3.75 else ''} cap {g[i]:.3f} slack {bo[i] - g[i]:+.3f}" + (f" ({bd['row']})" if bd else ""))
    out["on"] = {"feature": "volume", "sag": False, "par": list(par), "mean": mean}
    if a.write: json.dump(out, open(a.write, "w"), indent=1)
