"""pick_level.py: the plug-in against the netlist on hard picks into the amp turned up, pedal out (2.2.2).
SPDX-License-Identifier: AGPL-3.0-or-later

verify_rindu.py compares tone bursts. This takes the hardest picks of the four recordings in tests/reference/signals (six, no more than
two from one), brings each to a peak of 0 dBFS, plays it at -12 to +6 dBFS through the netlist (ngspice) and through the plug-in's circuit
(plugin_nodes) at the same 384 kHz, and compares the level at the follower and the speaker over the first 20 ms, 20 to 100 and 100 to 200.
Every knob goes to both. The limit is 0.3 dB. (2.2.1 left the Top Boost gate's current out and was up to 0.6 dB off here.)

    pick_level.py [volume=10 master=10 ...]      without arguments: Volume 10, Master 10 and Volume 6.5, Master 8, the tone at its defaults
"""
import os, shutil, subprocess, sys, tempfile
import numpy as np, soundfile as sf
from scipy.signal import resample_poly
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
import fresh, ngrun, verify_rindu as V
SIG = os.path.join(H, "..", "..", "tests", "reference", "signals"); FS = 384000; SR = 48000
DEF = dict(volume=3, treble=5, bass=2, body=3, cut=2, master=7, clip=0, glass=2, sag=0); LIMIT = 0.3
GAINS = (-12, -6, 0, 6); WIN = ((0, .02), (.02, .1), (.1, .2)); PRE = .005


def picks(n=6, each=2):
    """[(name, samples)]: the largest rises of the 5 ms level over the 20 ms before it, by the level they reach"""
    out = []
    for f in sorted(os.listdir(SIG)):
        x, sr = sf.read(os.path.join(SIG, f), always_2d=True); x = x[:, 0]; assert sr == SR
        q = int(.005 * SR); m = len(x) // q; e = np.sqrt((x[:m * q].reshape(m, q) ** 2).mean(1)); c = []
        for k in range(5, m - 45):
            if e[k] > 2 * e[k - 5:k - 1].max(): c.append((e[k:k + 4].max(), k))
        took = []
        for lv, k in sorted(c, reverse=True):
            if all(abs(k - t) > 60 for t in took): took.append(k); out.append((lv, f.rsplit(".", 1)[0], k * q))
            if len(took) == each: break
        out[-len(took):] = out[-len(took):] if took else []
    r = []
    for lv, f, o in sorted(out, reverse=True)[:n]:
        x = sf.read(os.path.join(SIG, f + ".flac"), always_2d=True)[0][:, 0]; w = x[max(0, o - int(PRE * SR)):o + int((WIN[-1][1] + .005) * SR)].copy()
        w[:100] *= np.linspace(0, 1, 100); r.append((f"{f} {o / SR:.2f} s", w / np.abs(w).max()))
    return r


def both(x, k):
    d = tempfile.mkdtemp(prefix="pick_level_")
    try:
        ngrun.table(os.path.join(d, "in.pwl"), np.arange(len(x)) / FS, x); open(os.path.join(d, "r.cir"), "w").write(V.build_net(tend=(len(x) - 40) / FS, **k))
        s = ngrun.tran("r.cir", d, timeout=3600)[:, 1::2]; np.asarray(x, float).tofile(os.path.join(d, "in.f64")); exe = os.path.join(H, "plugin_nodes"); fresh.require(exe)
        subprocess.run([exe, os.path.join(d, "in.f64"), os.path.join(d, "p.f64")] + [str(k[q]) for q in ("volume", "treble", "bass", "body", "cut", "master", "clip", "glass", "sag")], check=True)
        p = np.fromfile(os.path.join(d, "p.f64")).reshape(-1, 11)
    finally: shutil.rmtree(d, ignore_errors=True)
    n = min(len(s), len(p)); return s[:n], p[:n]


def main():
    a = {q.split("=")[0]: float(q.split("=")[1]) for q in sys.argv[1:]}; assert all(q in DEF for q in a), "an unknown knob"
    P = picks(); worst = 0
    for k in ([dict(DEF, **a)] if a else [dict(DEF, volume=10, master=10), dict(DEF, volume=6.5, master=8)]):
        print("Volume {volume:g}, Master {master:g}, ".format(**k) + ", ".join(f"{q} {v:g}" for q, v in k.items() if q not in ("volume", "master"))); w_ = 0
        for nm, w in P:
            u = resample_poly(w, 8, 1); R = []
            for g in GAINS:
                s, p = both(1.6 * 10 ** (g / 20) * u, k); r = []
                for col, pc in ((1, 1), (9, 8)):   # the follower; the speaker (rindu.cir.tmpl's wrdata against plugin_nodes' probe)
                    y, z = s[:, col] - s[0, col], p[:, pc] - p[0, pc]
                    if pc == 8 and g == GAINS[0] and np.corrcoef(y, z)[0, 1] < .9: raise SystemExit("the speaker columns don't match")
                    r.append([20 * np.log10(np.sqrt(np.mean(z[int((PRE + i) * FS):int((PRE + j) * FS)] ** 2) / np.mean(y[int((PRE + i) * FS):int((PRE + j) * FS)] ** 2))) for i, j in WIN])
                R.append(r)
            R = np.array(R); w_ = max(w_, np.abs(R).max())
            print(f"  {nm:42s} plug-in less netlist, inputs {GAINS}: follower {np.abs(R[:, 0]).max():.2f} dB at most; speaker " + " | ".join(" ".join(f"{v:+.2f}" for v in R[:, 1, i]) for i in range(3)), flush=True)
        print(f"  worst {w_:.2f} dB (limit {LIMIT}): {'PASS' if w_ <= LIMIT else 'FAIL'}"); worst = max(worst, w_)
    print(f"pick level: {'PASS' if worst <= LIMIT else 'FAIL'}, worst {worst:.2f} dB over {len(P)} picks"); return int(worst > LIMIT)


if __name__ == "__main__": sys.exit(main())
