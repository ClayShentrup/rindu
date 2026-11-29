"""EL84 push-pull stand-in in two parts: a heavily degenerated J201 pair (straight middle) and a soft limiter across its drains
(n J201 gate junctions in series each way, back to back, through Rl). Fitted to the valve curve, value + middle slope.
The J201 equations the plugin runs (since 2.2 the smooth-cutoff card, through match_pp3); the winner gets checked in ngspice."""
import numpy as np, itertools, json
from match_pp3 import pair
Is, VT = 114.5e-15, 0.025852
from scipy.special import lambertw
def limited(vopen, Rth, n, Rl):
    # back-to-back strings of n junctions in series with Rl across a Thevenin source (vopen, Rth): exact via Lambert W
    av = abs(vopen); nvt = n * VT; rt = Rth + Rl; k = rt * Is
    if av == 0: return 0.0
    lnz = np.log(k / nvt) + (av + k) / nvt
    w = np.real(lambertw(np.exp(lnz))) if lnz < 700 else lnz - np.log(lnz)
    x = min(av + k - nvt * w, av)                       # junction-string voltage
    i = (av - x) / rt
    return np.sign(vopen) * (av - i * Rth)
if __name__ == "__main__":
    pp = np.loadtxt("pp_valve.txt"); xt = 2 * pp[:, 0]; yt = pp[:, 1]; sel = slice(None, None, 4); xt, yt = xt[sel], yt[sel]
    st = np.gradient(yt, xt); mid = np.abs(xt) < 0.3 * np.abs(xt).max()
    best = None
    for Rd, Rs, Rt, vb in itertools.product([4.7e3, 6.8e3, 10e3, 15e3], [1000, 2200, 4700], [2.2e3, 4.7e3, 6.8e3], [4, 6]):
        xs = np.linspace(-8, 8, 161); y0 = np.array([pair(v, Rd, Rs, Rt, vb) for v in xs]) - pair(0, Rd, Rs, Rt, vb)
        for n, Rl in itertools.product([1, 2, 3, 4, 6], [0, 1e3, 4.7e3, 22e3]):
            ys = np.array([limited(v, 2 * Rd, n, Rl) for v in y0])
            for a in np.geomspace(0.01, 0.4, 30):
                yj = np.interp(xt * a, xs, ys, left=np.nan, right=np.nan)
                if np.isnan(yj).any(): continue
                b = np.dot(yj, yt) / np.dot(yj, yj); ev = np.sqrt(np.mean((b * yj - yt) ** 2)) / np.ptp(yt)
                sj = np.gradient(b * yj, xt); es = np.sqrt(np.mean((sj[mid] - st[mid]) ** 2)) / np.abs(st[mid]).max()
                if best is None or ev + es < best[0]: best = (ev + es, ev, es, Rd, Rs, Rt, vb, n, Rl, a, b)
    e, ev, es, Rd, Rs, Rt, vb, n, Rl, a, b = best
    print(f"pair Rd {Rd/1e3:g}k Rs {Rs:g} tail {Rt/1e3:g}k gates {vb} V + limiter {n} junctions each way through {Rl/1e3:g}k | input x{a:.4f} output x{b:.1f} | shape {100*ev:.2f}%, middle slope {100*es:.2f}%")
    json.dump(dict(Rd=Rd, Rs=Rs, Rt=Rt, vb=vb, n=n, Rl=Rl, a=a, b=b, shape=ev, slope=es), open("pair_matches_pp4.json", "w"), indent=1)
