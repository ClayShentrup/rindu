"""Match a J201 differential pair (drain resistors Rd, per-side source degeneration Rs, tail resistor Rt to ground, gates
biased at Vb) to a valve stage's static transfer curve (shape only: input scale a, output scale b). 24 V supply."""
import numpy as np, subprocess, tempfile, os, itertools, json, sys
from multiprocessing import Pool
E6 = [1.0, 1.5, 2.2, 3.3, 4.7, 6.8]
# the J201 card: the measured-knee Parker-Skellern J201MX (j201_ps.lib, what the plug-in runs since 2.2); set_model("level1") for the
# vendor level-1 card the fits were first made with
LIB, J, MOD = "j201_ps.lib", "XJ", "J201MX"
def set_model(m):
    global LIB, J, MOD
    LIB, J, MOD = ("j201.lib", "J", "J201") if m == "level1" else ("j201_ps.lib", "XJ", "J201MX")
def pair_curve(args):
    rd, rs, rt, vb, vdd = args
    net = f""".include {LIB}
VD dd 0 {vdd}
VB b 0 {vb}
VX x 0 0
E1 g1 b x 0 1.0
E2 g2 b x 0 0.0
{J}1 d1 g1 s1 {MOD}
{J}2 d2 g2 s2 {MOD}
RD1 dd d1 {rd}
RD2 dd d2 {rd}
RS1 s1 t {rs}
RS2 s2 t {rs}
RT t 0 {rt}
.options gmin=1e-12 itl1=500 itl2=200
.dc VX -4 4 0.01
.control
run
wrdata OUTFILE v(d1) v(d2)
.endc
.end"""
    d = tempfile.mkdtemp(); f = os.path.join(d, "c.cir"); o = os.path.join(d, "o.txt")
    open(f, "w").write(net.replace("OUTFILE", o))
    try: subprocess.run(["ngspice", "-b", f], capture_output=True, timeout=5)
    except subprocess.TimeoutExpired: return None
    try: a = np.loadtxt(o)
    except Exception: return None
    x = a[:, 0]; d1 = a[:, 1]; d2 = a[:, 3]; i0 = np.argmin(abs(x))
    if not (2 < d1[i0] < vdd - 2): return None
    return (args, x, (d1 - d2) - (d1[i0] - d2[i0]))
def fit(target_x, target_y, cands):
    best = None
    for c in cands:
        if c is None: continue
        args, xj, yj = c
        for a in np.geomspace(0.005, 0.5, 40):
            yji = np.interp(target_x * a, xj, yj, left=np.nan, right=np.nan)
            if np.isnan(yji).any(): continue
            b = np.dot(yji, target_y) / np.dot(yji, yji); e = np.sqrt(np.mean((b * yji - target_y) ** 2)) / np.ptp(target_y)
            if best is None or e < best[0]: best = (e, args, a, b)
    return best
if __name__ == "__main__":
    vdd = 24
    grid = [(rd, rs, rt, vb, vdd) for rd in [m * 1e3 for m in (10, 15, 22, 33, 47, 68)] for rs in (47, 220, 1000)
            for rt in [m * 1e3 for m in (6.8, 10, 15, 22, 33, 47)] for vb in (4, 6, 8, 10, 12)]
    with Pool(5) as p: cands = p.map(pair_curve, grid, chunksize=4)
    print(f"{sum(c is not None for c in cands)} of {len(grid)} pairs simulated", flush=True)
    out = {}
    lt = np.loadtxt("ltp_valve.txt"); x = lt[:, 0]; y = (lt[:, 1] - lt[:, 2]); y = y - np.interp(0, x, y)
    pp = np.loadtxt("pp_valve.txt"); xp = 2 * pp[:, 0]; yp = pp[:, 1]   # differential grid drive (each side +/- v)
    for name, tx, ty in (("phase inverter (AC30 LTP), one-sided drive", x, y),):
        e, (rd, rs, rt, vb, _), a, b = fit(tx, ty, cands)
        print(f"{name}: J201 pair Rd {rd/1e3:g}k, Rs {rs:g} per side, tail {rt/1e3:g}k, gates at {vb} V | input scale {a:.4f}, output x{b:.1f} | shape error {100*e:.2f}%", flush=True)
        out[name] = dict(rd=rd, rs=rs, rt=rt, vb=vb, a=float(a), b=float(b), err=float(e))
    json.dump(out, open("pair_matches_ltp2.json", "w"), indent=1)
