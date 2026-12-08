"""(builder 11, the lead's ruling 2026-12-07) the refit at 0.85 on the 4.0 search, and every constraint that binds the taper: the
context, its feature, its max c (uncensored means max c <= 3.75)"""
import json, sys, numpy as np, taperfit as TF
import keyguard; res = keyguard.load(sys.argv[1]); out = {}
for st, cm, fk in (("off", 4.0, "master"), ("on", 4.0, "volume")):
    names = [n for n, o in res.items() if o["state"] == st]; mc = np.array([res[n]["maxc"] for n in names]); b = 0.85 * mc
    fv = np.array([TF.feats(res[n]["knobs"])[fk] for n in names]); rho = __import__("scipy.stats").stats.spearmanr(fv, mc).correlation
    par, mean = TF.fit(fv, b, cm, 1 if rho >= 0 else -1, TF.MINW[fk]); g = TF.taper(par, fv)
    print(f"== pedal {st}: {fk} taper lo {par[0]:.3f} hi {par[1]:.3f} between {par[2]:.3f} and {par[3]:.3f}; mean cap {mean:.3f}")
    tight = [(names[i], fv[i], mc[i], g[i]) for i in range(len(names)) if g[i] >= b[i] - 2e-3]
    for n, f, m, gg in sorted(tight, key=lambda q: q[1]):
        print(f"   binds: {n} ({fk} {f:.2f}): max c {m:.2f}{' CENSORED-NEAR' if m > 3.75 else ''}, cap there {gg:.3f} = 0.85 x {m:.2f}")
    # the lo plateau and hi plateau: which contexts are the tightest in each region
    for lab, msk in (("lo plateau", fv <= par[2] if par[3] > par[2] else fv >= par[2]), ("hi plateau", fv >= par[3] if par[3] > par[2] else fv <= par[3]), ("transition", (fv > min(par[2], par[3])) & (fv < max(par[2], par[3])))):
        if msk.any():
            i = int(np.argmin(np.where(msk, b - g, np.inf))); print(f"   {lab}: tightest {names[i]} ({fk} {fv[i]:.2f}) max c {mc[i]:.2f}, slack {b[i] - g[i]:.3f}")
    out[st] = {"feature": fk, "par": list(par)}
json.dump(out, open("taper_c4.json", "w"), indent=1)
