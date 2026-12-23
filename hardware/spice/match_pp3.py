"""EL84 push-pull stand-in, two parts: a J201 pair with heavy source degeneration (a straight middle) driving a soft limiter
(two diode-connected J201 gate junctions back to back across the pair's drains through Rl), fitted to the valve curve with the
middle's slope weighted. Pure Python on the J201 model the plugin runs (since 2.2 the smooth-cutoff card, j201_ps.py), so the search is fast;
the winner is then checked in ngspice."""
import numpy as np, itertools, json, sys
Is, VT = 114.5e-15, 0.025852
# the J201's channel: the measured-knee card (j201_ps.py's ids_measured, the numpy twin of j201_ps.lib's J201MX and of rootstock::dsp::j201::kMeasured,
# which the plug-in runs); until 2.2 the vendor level-1 square law
from j201_ps import ids_measured as _ids
def jid(vgs, vds): return float(_ids(vgs, vds))
def pair(x, Rd, Rs, Rt, vb, Vp=24.0):
    # balanced drive x (g1 = vb + x/2, g2 = vb - x/2): solve the tail by bisection, each side by bisection
    def side(g, t):
        lo, hi = 0.0, Vp / Rd
        for _ in range(60):
            m = 0.5 * (lo + hi); s = t + Rs * m
            if jid(g - s, Vp - Rd * m - s) > m: lo = m
            else: hi = m
        return 0.5 * (lo + hi)
    lo, hi = 0.0, Vp
    for _ in range(60):
        t = 0.5 * (lo + hi)
        if side(vb + x / 2, t) + side(vb - x / 2, t) > t / Rt: lo = t
        else: hi = t
    t = 0.5 * (lo + hi); i1 = side(vb + x / 2, t); i2 = side(vb - x / 2, t)
    return Rd * (i2 - i1)   # d1 - d2
if __name__ == "__main__":
    pp = np.loadtxt("pp_valve.txt"); xt = 2 * pp[:, 0]; yt = pp[:, 1]; sel = slice(None, None, 4); xt, yt = xt[sel], yt[sel]
    st = np.gradient(yt, xt); mid = np.abs(xt) < 0.3 * np.abs(xt).max()
    best = None
    for Rd, Rs, Rt, vb in itertools.product([2.2e3, 3.3e3, 4.7e3, 6.8e3, 10e3], [220, 470, 1000, 2200, 4700], [1.5e3, 2.2e3, 3.3e3, 4.7e3, 6.8e3], [4, 6, 8]):
        xs = np.linspace(-8, 8, 161); ys = np.array([pair(v, Rd, Rs, Rt, vb) for v in xs]) - pair(0, Rd, Rs, Rt, vb)
        for a in np.geomspace(0.01, 0.3, 30):
            yj = np.interp(xt * a, xs, ys, left=np.nan, right=np.nan)
            if np.isnan(yj).any(): continue
            b = np.dot(yj, yt) / np.dot(yj, yj); ev = np.sqrt(np.mean((b * yj - yt) ** 2)) / np.ptp(yt)
            sj = np.gradient(b * yj, xt); es = np.sqrt(np.mean((sj[mid] - st[mid]) ** 2)) / np.abs(st[mid]).max()
            e = ev + es
            if best is None or e < best[0]: best = (e, ev, es, Rd, Rs, Rt, vb, a, b)
    e, ev, es, Rd, Rs, Rt, vb, a, b = best
    print(f"degenerated pair: Rd {Rd/1e3:g}k Rs {Rs:g} tail {Rt/1e3:g}k gates {vb} V | input x{a:.4f} output x{b:.1f} | shape {100*ev:.2f}%, middle slope {100*es:.2f}%")
    json.dump(dict(Rd=Rd, Rs=Rs, Rt=Rt, vb=vb, a=a, b=b, shape=ev, slope=es), open("pair_matches_pp3.json", "w"), indent=1)
