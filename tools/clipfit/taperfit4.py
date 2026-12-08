"""(builder 11, the lead's procedure step 3) the predictor of each pooled context's Clip ceiling (poscap.py's max c) and the taper.
Features: Master (knob), Volume (knob), and the power stage's drive (dB: the Volume network's law at the effective Volume, the
pedal's push included, times Master's taper; Rindu.h lawVolume, clipVeff, taperMaster). For each state and feature: Spearman's rho
with max c, and the best monotone C1 lower envelope (a smoothstep from lo to hi between f0 and f1, constant outside) under
0.85 x every context's max c, chosen to give back the most range (the mean cap); the worst-case slack; and R at the cap
(interpolated over the evaluated c) against the constant cap that clears everything and the old caps (1.5 / 0.5).
  taperfit.py poscap_pool_k0.json [--write taper.json]"""
import sys, os, json, argparse, itertools, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import veff_law as VL
from scipy.optimize import linprog
from scipy.stats import spearmanr
VR = VL.VR
def taper_master(x): return 0.1 + 1.8 * (x - 0.5) if x >= 0.7 else 0.46 * 10 ** (2.0 * (x - 0.7)) * min(1.0, x / 0.1)
BASE = {"treble": 5, "bass": 2, "body": 3, "cut": 2, "master": 7, "glass": 2, "sag": 0, "volume": 3, "drive": 0, "fuzz": 0, "level": 5}
def feats(ck):
    k = dict(BASE, **ck); kv, s = VL.veff(k["volume"], k["drive"], k["fuzz"], k["level"])
    pdrive = 20 * np.log10(max(VR.lawVolume(min(max(kv / 10, 0), 1)), 1e-6)) + 20 * np.log10(max(taper_master(k["master"] / 10), 1e-6))
    return {"master": float(k["master"]), "volume": float(k["volume"]), "pdrive": float(pdrive)}
def S(t): t = np.clip(t, 0, 1); return t * t * (3 - 2 * t)
def taper(par, f): lo, hi, f0, f1 = par; return lo + (hi - lo) * S((np.asarray(f, float) - f0) / (f1 - f0))
MINW = {"master": 2.0, "volume": 2.0, "pdrive": 6.0}   # a taper, not a step: the transition spans at least this much of its feature
def fit(f, b, cmax, sign, minw=0.0):
    """the best smoothstep under b at every f (increasing if sign > 0, else decreasing): (lo, hi, f0, f1), mean cap"""
    f = np.asarray(f, float) * sign; b = np.asarray(b, float); best = None
    grid = np.unique(np.r_[np.round(np.quantile(f, np.linspace(0, 1, 41)), 4), np.linspace(f.min() - minw, f.max() + minw, 41)])
    for i, j in itertools.combinations(range(len(grid)), 2):
        f0, f1 = grid[i], grid[j]
        if f1 - f0 < max(1e-6, minw): continue
        s_ = S((f - f0) / (f1 - f0))
        # maximise sum(lo (1 - s) + hi s) s.t. lo (1 - s_i) + hi s_i <= b_i, 0 <= lo <= hi <= 0.85 cmax
        r = linprog([-np.sum(1 - s_), -np.sum(s_)], A_ub=np.c_[1 - s_, s_].tolist() + [[1, -1]], b_ub=list(b) + [0], bounds=[(0, 0.85 * cmax), (0, 0.85 * cmax)], method="highs")
        if not r.success: continue
        lo, hi = r.x; m = float(np.mean(lo * (1 - s_) + hi * s_))
        if best is None or m > best[1] + 1e-9: best = ((float(lo), float(hi), float(f0 * sign), float(f1 * sign)), m)
    return best
def R_at(o, c):
    cs = sorted([(0.0, 1.0)] + [(float(k), v["R"]) for k, v in o["evals"].items()]); x = [q[0] for q in cs]; y = [q[1] for q in cs]
    return float(np.interp(c, x, y))
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("res"); ap.add_argument("--write"); a = ap.parse_args()
    res = json.load(open(a.res)); out = {}
    for st, cmax, old in (("off", 4.0, 1.70), ("on", 4.0, 0.85)):
        rs = {n: o for n, o in res.items() if o["state"] == st}
        if not rs: continue
        names = list(rs); mc = np.array([rs[n]["maxc"] for n in names]); F = {n: feats(rs[n]["knobs"]) for n in names}; b = 0.85 * mc
        print(f"\n== pedal {st}: {len(rs)} contexts; max c: min {mc.min():.2f}, median {np.median(mc):.2f}, at the ceiling {cmax:g}: {int(np.sum(mc >= cmax - 1e-9))}")
        cconst = float(b.min()); best = None
        for fk in ("master", "volume", "pdrive"):
            fv = np.array([F[n][fk] for n in names]); rho = spearmanr(fv, mc).correlation; sign = 1 if rho >= 0 else -1
            par, mean = fit(fv, b, cmax, sign, MINW[fk]); g = taper(par, fv)
            print(f"  {fk:7s}: rho {rho:+.2f}; taper lo {par[0]:.3f} hi {par[1]:.3f} between {par[2]:.2f} and {par[3]:.2f}: mean cap {mean:.3f} (constant {cconst:.3f}); worst ratio cap / max c {np.max(g / np.maximum(mc, 1e-9)):.3f}, least slack {np.min(mc - g):.3f}")
            if best is None or mean > best[2]: best = (fk, par, mean, rho)
        fk, par, mean, rho = best; fv = np.array([F[n][fk] for n in names]); g = taper(par, fv)
        Rt = np.array([R_at(rs[n], gi) for n, gi in zip(names, g)]); Rc = np.array([R_at(rs[n], cconst) for n in names]); Ro = np.array([R_at(rs[n], min(old, cmax)) for n in names])
        q = lambda R: f"R quartiles {np.quantile(R, 0.25):.3f} / {np.median(R):.3f} / {np.quantile(R, 0.75):.3f}, min {R.min():.3f}; inaudible (R >= 0.985) {int(np.sum(R >= 0.985))}/{len(R)}"
        print(f"  best: {fk} ({par}); at the taper: {q(Rt)}\n        constant {cconst:.3f}: {q(Rc)}\n        old {old:g}: {q(Ro)}")
        order = np.argsort(g / np.maximum(mc, 1e-9))[::-1][:5]
        for i in order: n = names[i]; bd = rs[n]["binding"]; print(f"    tightest: {n}: {fk} {fv[i]:.2f}, max c {mc[i]:.2f}, taper {g[i]:.3f} (ratio {g[i] / max(mc[i], 1e-9):.3f})" + (f"; binds {bd['row']} {bd['v']:+.2f} at c {bd['c']:.2f}" if bd else ""))
        out[st] = {"feature": fk, "par": par, "mean": mean, "rho": rho, "const": cconst}
    if a.write: json.dump(out, open(a.write, "w"), indent=1)
