"""(builder 11, the lead's rulings 2026-12-07) pedal-out cap laws on the merged pool, C1, at most 0.85 x every context's max c:
  cap = lo(g) + (hi(sag) - lo(g)) S((f - f0) / (f1 - f0))
  lo(g)   = lA + (lB - lA) S((g - l0) / (l1 - l0)), g = Volume or Sag (or constant: the low plateau may depend on a second feature)
  hi(sag) = hA + (hB - hA) S((sag - s0) / (s1 - s0)), hB <= hA (or constant)
  f = Master (knob) or PDrive (the power stage's drive, dB: Rindu.h kCapPDrive); the cap never falls with f: min(hA, hB) >= max(lA, lB);
  lA, lB >= the pool's floor (0.85 x its least max c: the monotone bound, so the ramp can't pull the plateau under it).
Fitted for the most range (the mean cap over the pool). Pedal in: Volume alone (lo at its floor).
  taperfit3.py RES.json [...] [--write laws.json] [--nf 21] [--forms master,master+sag,...]"""
import sys, json, argparse, itertools, numpy as np, taperfit as TF
from scipy.optimize import linprog
from multiprocessing import Pool
S = TF.S
def law(par, f, s, g):
    lA, lB, l0, l1, hA, hB, f0, f1, s0, s1 = par
    lo = lA + (lB - lA) * S((np.asarray(g, float) - l0) / (l1 - l0)); hi = hA + (hB - hA) * S((np.asarray(s, float) - s0) / (s1 - s0))
    return lo + (hi - lo) * S((np.asarray(f, float) - f0) / (f1 - f0))
KN = [(a, c) for a, c in itertools.combinations(np.arange(-2.0, 12.01, 1.0), 2) if c - a >= 2.0]
_G = {}
def work(fp):
    f, s, g, b, floor, top, hs, lg = _G["a"]; f0, f1 = fp; m = S((f - f0) / (f1 - f0)); best = None
    for s0, s1 in (KN if hs else [(0.0, 10.0)]):
        w = S((s - s0) / (s1 - s0)) if hs else np.zeros_like(s)
        for l0, l1 in (KN if lg else [(0.0, 10.0)]):
            u = S((g - l0) / (l1 - l0)) if lg else np.zeros_like(g)
            # x = (lA, lB, hA, hB); cap_i = (1 - m)((1 - u) lA + u lB) + m((1 - w) hA + w hB)
            A = np.c_[(1 - m) * (1 - u), (1 - m) * u, m * (1 - w), m * w]
            ub = [[1, 0, -1, 0], [0, 1, -1, 0], [1, 0, 0, -1], [0, 1, 0, -1], [0, 0, -1, 1]]   # lo <= hi everywhere; hB <= hA
            if not lg: ub += [[1, -1, 0, 0], [-1, 1, 0, 0]]
            if not hs: ub += [[0, 0, 1, -1]]
            r = linprog(-A.sum(0), A_ub=np.r_[A, ub], b_ub=np.r_[b, np.zeros(len(ub))], bounds=[(floor, top)] * 4, method="highs")
            if not r.success: continue
            mean = -r.fun / len(b)
            if best is None or mean > best[1] + 1e-9: best = ((r.x[0], r.x[1], l0, l1, r.x[2], r.x[3], f0, f1, s0, s1), mean)
    return best
def init(a): _G["a"] = a
def fit(f, s, g, b, floor, top, minw, hs, lg, nf, jobs):
    fg = np.unique(np.r_[np.round(np.quantile(f, np.linspace(0, 1, nf)), 3), np.linspace(f.min() - minw, f.max() + minw, nf)])
    fps = [(fg[i], fg[j]) for i, j in itertools.combinations(range(len(fg)), 2) if fg[j] - fg[i] >= minw]
    with Pool(jobs, initializer=init, initargs=((f, s, g, b, floor, top, hs, lg),)) as p: rs = [q for q in p.map(work, fps, chunksize=4) if q]
    return max(rs, key=lambda q: q[1])
ROWS = [("crunch m7", dict(volume=6.41)), ("full m7", dict(volume=10)), ("low master m4", dict(volume=7.4, master=4)), ("between", dict(volume=3.78)), ("edge", dict(volume=4.62)),
        ("crunch m9", dict(volume=6.41, master=9)), ("crunch m3", dict(volume=6.41, master=3)), ("lead m8", dict(volume=9.15, master=8)), ("lead m3", dict(volume=9.15, master=3)),
        ("lead m8 vol 5", dict(volume=5, master=8)), ("vol 10 m10", dict(volume=10, master=10))]
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("res", nargs="+"); ap.add_argument("--write"); ap.add_argument("--nf", type=int, default=21); ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--forms", default="master,master+sag,pdrive,pdrive+sag"); ap.add_argument("--lo", default="none,volume,sag"); a = ap.parse_args()
    import keyguard; res = keyguard.load(*a.res)
    rs = {n: o for n, o in res.items() if o["state"] == "off"}; names = list(rs); mc = np.array([rs[n]["maxc"] for n in names]); b = 0.85 * mc
    K = [dict(TF.BASE, **rs[n]["knobs"]) for n in names]; sv = np.array([k["sag"] for k in K]); floor = float(b.min())
    print(f"pool {len(res)} contexts, {len(rs)} pedal out; floor 0.85 x {mc.min():.2f} = {floor:.4f} ({names[int(np.argmin(mc))]})", flush=True); out = {}
    for form in a.forms.split(","):
        fk = form.split("+")[0]; hs = form.endswith("+sag"); fv = np.array([TF.feats(rs[n]["knobs"])[fk] for n in names])
        for lgk in a.lo.split(","):
            gv = np.array([k[lgk] for k in K]) if lgk != "none" else np.zeros(len(K))
            par, mean = fit(fv, sv, gv, b, floor, 0.85 * 4.0, TF.MINW[fk], hs, lgk != "none", a.nf, a.jobs); g = law(par, fv, sv, gv); key = f"{form}|lo:{lgk}"
            print(f"== {key}: lo {par[0]:.3f}->{par[1]:.3f}" + (f" over {lgk} {par[2]:g}->{par[3]:g}" if lgk != "none" else "") + f"; hi {par[4]:.3f}" + (f"->{par[5]:.3f} over sag {par[8]:g}->{par[9]:g}" if hs else "") + f"; {fk} {par[6]:.3f}->{par[7]:.3f}; mean cap {mean:.3f}", flush=True)
            for i in np.argsort(b - g)[:6]:
                n = names[i]; bd = rs[n]["binding"]
                print(f"   {'BINDS' if b[i] - g[i] < 2e-3 else 'near '} {n:40s} {fk} {fv[i]:7.2f} V {K[i]['volume']:5} sag {sv[i]:4.1f} max c {mc[i]:.2f}{' CENSORED' if mc[i] > 3.75 else ''} cap {g[i]:.3f} slack {b[i] - g[i]:+.3f}" + (f" ({bd['row']})" if bd else ""))
            rc = [(lab, float(law(par, [TF.feats(k)[fk]], [dict(TF.BASE, **k)["sag"]], [dict(TF.BASE, **k)[lgk] if lgk != "none" else 0])[0])) for lab, k in ROWS]
            print("   suite rows' caps: " + "; ".join(f"{l} {c:.2f}" for l, c in rc), flush=True)
            out[key] = {"feature": fk, "lo_feature": lgk, "sag_top": hs, "par": [float(x) for x in par], "mean": mean}
    ro = {n: o for n, o in res.items() if o["state"] == "on"}; nn = list(ro); bo = 0.85 * np.array([ro[n]["maxc"] for n in nn]); fo = np.array([dict(TF.BASE, **ro[n]["knobs"])["volume"] for n in nn])
    par, mean = fit(fo, np.zeros_like(fo), np.zeros_like(fo), bo, float(bo.min()), 0.85 * 4.0, TF.MINW["volume"], False, False, a.nf, a.jobs); g = law(par, fo, np.zeros_like(fo), np.zeros_like(fo))
    print(f"== pedal in, volume: lo {par[0]:.4f} hi {par[4]:.4f}, volume {par[6]:.3f}->{par[7]:.3f}; mean cap {mean:.3f}")
    for i in np.argsort(bo - g)[:5]: n = nn[i]; print(f"   {'BINDS' if bo[i] - g[i] < 2e-3 else 'near '} {n:40s} volume {fo[i]:5.2f} max c {bo[i] / 0.85:.2f} cap {g[i]:.3f} slack {bo[i] - g[i]:+.3f}" + (f" ({ro[n]['binding']['row']})" if ro[n]['binding'] else ""))
    out["on"] = {"feature": "volume", "lo_feature": "none", "sag_top": False, "par": [float(x) for x in par], "mean": mean}
    if a.write: json.dump(out, open(a.write, "w"), indent=1)
