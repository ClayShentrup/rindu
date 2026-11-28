"""One amp, three loves. (1) Fit the speaker/mic filters so that the amp at its centre setting matches the average of the
three families of captures (AC30, JC-120, Orange clean; each family weighted equally). (2) For every capture, search the
knobs for the setting that comes closest (long-term 1/6-octave spectrum, shape only, plus playing dynamics). (3) `lean`
(v2.2): refit the current filters (kCab) a fraction LAMBDA of the way from where the amp is toward the Orange family's average,
held near the current values (a penalty on each parameter's move), so the change is smooth and small."""
import numpy as np, soundfile as sf, subprocess, os, sys, json, itertools
from multiprocessing import Pool
from scipy.signal import welch, freqz
from scipy.optimize import least_squares
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); CLI = f"{R}/build/rindu_cli"
TMP = f"{R}/samples/tmp/fit"; os.makedirs(TMP, exist_ok=True)
DI = f"{R}/samples/src/puzzle_lead_DI.wav"; SEG = (2.0, 32.0)   # 30 s of the part, the same span in every file
FAM = {"ac30": ["ac30_cleanclass", "ac30_clvx30", "ac30_uk30"], "jc": ["jc_cljazz", "jc_traditional"], "or": ["or_cl120", "or_washing"]}
fc = 70 * 2 ** (np.arange(0, 7.5, 1 / 6)); W = (fc > 90) & (fc < 9000)
def load(f):
    x, sr = sf.read(f); x = x.mean(1) if x.ndim > 1 else x; return x[int(SEG[0] * sr):int(SEG[1] * sr)], sr
def spec(x, sr):
    fr, p = welch(x, sr, nperseg=16384)
    return np.array([10 * np.log10(p[(fr >= c * 2 ** (-1/12)) & (fr < c * 2 ** (1/12))].mean() + 1e-30) for c in fc])
def dyn(x, sr):   # dB between loud and quiet passages (50 ms RMS, 95th vs 20th percentile)
    h = int(0.05 * sr); e = np.sqrt(np.convolve(x ** 2, np.ones(h) / h, "valid"))[::h // 2]; e = 20 * np.log10(e + 1e-9); e = e[e > e.max() - 40]
    return np.percentile(e, 95) - np.percentile(e, 20)
def render(args, tag):
    o = f"{TMP}/{tag}.wav"; subprocess.run([CLI, DI, o] + args + ["chorus=0", "delaymix=0", "hallmix=0", "swell=0"], check=True, capture_output=True); return load(o)
def shape(s): return s - s[W].mean()
REF = {t: load(f"{R}/samples/refs/ref_{t}.wav") for ts in FAM.values() for t in ts}
RS = {t: shape(spec(*v)) for t, v in REF.items()}; RD = {t: dyn(*v) for t, v in REF.items()}
CENTRE = dict(volume=3, treble=6, bass=4, body=3, cut=3, master=7, glass=2)
def kv(d): return [f"{k}={v}" for k, v in d.items()]

if sys.argv[1] == "cab":
    T = np.mean([np.mean([RS[t] for t in ts], axis=0) for ts in FAM.values()], axis=0)
    P = shape(spec(*render(kv(CENTRE) + ["cab=0"], "pre")))
    FS = 384000
    def prewarp(f): w = 2 * np.pi * f; return w / np.tan(w / (2 * FS))
    def so(n0, n1, n2, d0, d1, d2, K):
        n = d0 + d1 * K + d2 * K * K
        return [(n0 + n1 * K + n2 * K * K) / n, (2 * n0 - 2 * n2 * K * K) / n, (n0 - n1 * K + n2 * K * K) / n], [1, (2 * d0 - 2 * d2 * K * K) / n, (d0 - d1 * K + d2 * K * K) / n]
    def hp2(f, Q): w = 2 * np.pi * f; return so(0, 0, 1, w * w, w / Q, 1, prewarp(f))
    def lp2(f, Q): w = 2 * np.pi * f; return so(w * w, 0, 0, w * w, w / Q, 1, prewarp(f))
    def peak(f0, g, q):
        A = 10 ** (g / 40); w = 2 * np.pi * f0 / FS; al = np.sin(w) / (2 * q); a0 = 1 + al / A
        return [(1 + al * A) / a0, -2 * np.cos(w) / a0, (1 - al * A) / a0], [1, -2 * np.cos(w) / a0, (1 - al / A) / a0]
    def resp(t):
        hf, hq, f1, g1, q1, f2, g2, q2, f3, g3, q3, f4, g4, q4, l1, lq1, l2, lq2 = t; tot = np.zeros(len(fc))
        for b, a in [hp2(hf, hq), peak(f1, g1, q1), peak(f2, g2, q2), peak(f3, g3, q3), peak(f4, g4, q4), lp2(l1, lq1), lp2(l2, lq2)]:
            _, h = freqz(b, a, worN=fc, fs=FS); tot += 20 * np.log10(np.abs(h) + 1e-12)
        return tot
    w = np.ones(len(fc)); w[fc > 9000] = 0.4; w[fc < 90] = 0.6
    def res(x): return w * (P + resp(x[:-1]) + x[-1] - T)
    lo = [40, 0.4, 100, -20, 0.3, 500, -20, 0.3, 1800, -20, 0.4, 800, -20, 0.5, 1500, 0.4, 2500, 0.4, -200]
    hi = [250, 2.0, 900, 20, 4, 2500, 20, 4, 7000, 20, 5, 2500, 20, 6, 9000, 2.5, 14000, 2.5, 200]
    best = None
    for s in range(40):
        rng = np.random.default_rng(s); xs = np.array([l + (h - l) * rng.random() for l, h in zip(lo, hi)]); xs[-1] = 0
        r = least_squares(res, np.clip(xs, lo, hi), bounds=(lo, hi))
        if best is None or r.cost < best.cost: best = r
    d = P + resp(best.x[:-1]) + best.x[-1] - T
    print("cab fit to the three-family average: rms %.2f dB" % np.sqrt(np.mean(d[W] ** 2)))
    print("kCab = {" + ", ".join(f"{v:.4f}" for v in best.x[:-1]) + "}")
    json.dump(list(best.x[:-1]), open(f"{R}/tools/fit/cab_fusion.json", "w"))

if sys.argv[1] == "match":
    RANGES = dict(treble=[2, 4, 6, 8, 10], bass=[1, 3, 5, 7, 9], body=[0, 2, 3, 5, 7, 10], cut=[0, 3, 6, 9], glass=[0, 3, 6, 10], volume=[2, 3, 5, 7, 9], master=[4, 7, 10])
    def score(args):
        tag, d = args; x, sr = render(kv(d), tag); s = shape(spec(x, sr)); dd = dyn(x, sr); return s, dd
    def dist(t, s, dd): e = s - RS[t]; return np.sqrt(np.mean((e[W] - e[W].mean()) ** 2)) + 0.25 * abs(dd - RD[t])
    out = {}
    with Pool(8) as pool:
        for t in RS:
            cur = dict(CENTRE); best = None
            for sweep in range(3):
                for k, vals in RANGES.items():
                    jobs = [(f"{t}_{k}_{v}", {**cur, k: v}) for v in vals]
                    res = pool.map(score, jobs)
                    sc = [dist(t, s, dd) for s, dd in res]; i = int(np.argmin(sc)); cur[k] = vals[i]
                    if best is None or sc[i] < best[0]: best = (sc[i], dict(cur), res[i])
            sc, d, (s, dd) = best; e = s - RS[t]; rms = np.sqrt(np.mean((e[W] - e[W].mean()) ** 2))
            out[t] = dict(settings=d, spec_rms=float(rms), dyn=float(dd), ref_dyn=float(RD[t]))
            print(f"{t:16s} spectrum within {rms:.2f} dB rms, dynamics {dd:.1f} vs {RD[t]:.1f} dB  <- " + ", ".join(f"{k} {v}" for k, v in d.items()), flush=True)
    json.dump(out, open(f"{R}/tools/fit/fusion_match.json", "w"), indent=1)

if sys.argv[1] == "lean":
    LAMBDA = float(sys.argv[2]) if len(sys.argv) > 2 else 0.25
    KCAB = [184.0982, 1.6024, 899.9862, 7.6785, 0.3000, 1126.8211, -8.9982, 4.0000, 5558.4514, 12.9129, 2.1364, 1660.7148, -11.9755, 2.7108, 1715.0519, 1.6549, 3779.9146, 2.5000]   # v2.1
    FS = 384000
    def prewarp(f): w = 2 * np.pi * f; return w / np.tan(w / (2 * FS))
    def so(n0, n1, n2, d0, d1, d2, K):
        n = d0 + d1 * K + d2 * K * K
        return [(n0 + n1 * K + n2 * K * K) / n, (2 * n0 - 2 * n2 * K * K) / n, (n0 - n1 * K + n2 * K * K) / n], [1, (2 * d0 - 2 * d2 * K * K) / n, (d0 - d1 * K + d2 * K * K) / n]
    def hp2(f, Q): w = 2 * np.pi * f; return so(0, 0, 1, w * w, w / Q, 1, prewarp(f))
    def lp2(f, Q): w = 2 * np.pi * f; return so(w * w, 0, 0, w * w, w / Q, 1, prewarp(f))
    def peak(f0, g, q):
        A = 10 ** (g / 40); w = 2 * np.pi * f0 / FS; al = np.sin(w) / (2 * q); a0 = 1 + al / A
        return [(1 + al * A) / a0, -2 * np.cos(w) / a0, (1 - al * A) / a0], [1, -2 * np.cos(w) / a0, (1 - al / A) / a0]
    def resp(t):
        hf, hq, f1, g1, q1, f2, g2, q2, f3, g3, q3, f4, g4, q4, l1, lq1, l2, lq2 = t; tot = np.zeros(len(fc))
        for b, a in [hp2(hf, hq), peak(f1, g1, q1), peak(f2, g2, q2), peak(f3, g3, q3), peak(f4, g4, q4), lp2(l1, lq1), lp2(l2, lq2)]:
            _, h = freqz(b, a, worN=fc, fs=FS); tot += 20 * np.log10(np.abs(h) + 1e-12)
        return tot
    P = shape(spec(*render(kv(CENTRE) + ["cab=0"], "pre")))   # the amp before the cab (run with the v2.1 kCab's engine or later: the pre-cab amp is the same)
    old = P + resp(KCAB); orange = np.mean([RS[t] for t in FAM["or"]], axis=0)
    T = shape(old) + LAMBDA * (orange - shape(old))
    w = np.ones(len(fc)); w[fc > 9000] = 0.4; w[fc < 90] = 0.6
    lo = [40, 0.4, 100, -20, 0.3, 500, -20, 0.3, 1800, -20, 0.4, 800, -20, 0.5, 1500, 0.4, 2500, 0.4]
    hi = [250, 2.0, 900, 20, 4, 2500, 20, 4, 7000, 20, 5, 2500, 20, 6, 9000, 2.5, 14000, 2.5]
    x0 = np.array(KCAB); scale = np.array([20, 0.2, 50, 1, 0.1, 50, 1, 0.3, 200, 1, 0.2, 50, 1, 0.2, 100, 0.1, 200, 0.1])
    def res(x): return np.concatenate([w * (P + resp(x[:-1]) + x[-1] - T) * W, 0.15 * (x[:-1] - x0) / scale])
    lo_ = [max(l, v - 6 * s_) for l, v, s_ in zip(lo, x0, scale)] + [-200]; hi_ = [min(h, v + 6 * s_) for h, v, s_ in zip(hi, x0, scale)] + [200]
    r = least_squares(res, np.clip(list(x0) + [float(np.mean((T - P - resp(x0))[W]))], lo_, hi_), bounds=(lo_, hi_))
    new = P + resp(r.x[:-1]); rms = lambda d: np.sqrt(np.mean((d[W] - d[W].mean()) ** 2))
    print(f"lean {LAMBDA}: distance to the Orange captures {rms(old - orange):.2f} -> {rms(new - orange):.2f} dB rms")
    print("kCab = {" + ", ".join(f"{v:.4f}" for v in r.x[:-1]) + "}")
