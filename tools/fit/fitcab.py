"""Fit each voice's speaker/mic filters (HP2, three peaks, two LP2s at the 384 kHz inner rate) so that
pre-cab spectrum + filters matches the average long-term spectrum of reference captures of the same DI."""
import numpy as np, soundfile as sf, json, sys, os
from scipy.signal import welch, freqz
from scipy.optimize import least_squares
FS = 384000
fc = 70 * 2 ** (np.arange(0, 7.5, 1 / 6))   # 70 Hz .. ~12.6 kHz, 1/6 octave
def spec(f):
    x, sr = sf.read(f); x = x.mean(1) if x.ndim > 1 else x
    fr, p = welch(x, sr, nperseg=16384)
    return np.array([10 * np.log10(p[(fr >= c * 2 ** -(1/12)) & (fr < c * 2 ** (1/12))].mean()) for c in fc])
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
    hf, hq, f1, g1, q1, f2, g2, q2, f3, g3, q3, f4, g4, q4, l1, lq1, l2, lq2 = t
    tot = np.zeros(len(fc))
    for b, a in [hp2(hf, hq), peak(f1, g1, q1), peak(f2, g2, q2), peak(f3, g3, q3), peak(f4, g4, q4), lp2(l1, lq1), lp2(l2, lq2)]:
        _, h = freqz(b, a, worN=fc, fs=FS); tot += 20 * np.log10(np.abs(h) + 1e-12)
    return tot
voice, pre, refs = sys.argv[1], sys.argv[2], sys.argv[3:]
P = spec(pre); T = np.mean([spec(r) for r in refs], axis=0)
w = np.ones(len(fc)); w[fc > 9000] = 0.4; w[fc < 90] = 0.6
def res(x):
    d = P + resp(x[:-1]) + x[-1] - T
    return w * d
x0 = [90, 0.8, 300, 0, 1, 1100, 0, 1, 3000, 0, 1.5, 1600, 0, 2, 4500, 0.9, 7000, 0.7, T.mean() - P.mean()]
lo = [40, 0.4, 100, -20, 0.3, 500, -20, 0.3, 1800, -20, 0.4, 800, -20, 0.5, 1500, 0.4, 2500, 0.4, -200]
hi = [250, 2.0, 900, 20, 4, 2500, 20, 4, 7000, 20, 5, 2500, 20, 6, 9000, 2.5, 14000, 2.5, 200]
best = None
for s in range(30):
    rng = np.random.default_rng(s); xs = np.array(x0) if s == 0 else np.array([l + (h - l) * rng.random() for l, h in zip(lo, hi)])
    xs[-1] = T.mean() - P.mean(); xs = np.clip(xs, lo, hi)
    r = least_squares(res, xs, bounds=(lo, hi))
    if best is None or r.cost < best.cost: best = r
d = P + resp(best.x[:-1]) + best.x[-1] - T
print(voice, "rms err %.2f dB" % np.sqrt(np.mean(d[(fc > 90) & (fc < 9000)] ** 2)), "max %.1f" % np.abs(d[(fc > 90) & (fc < 9000)]).max())
print(" ".join(f"{c:.0f}:{e:+.1f}" for c, e in zip(fc[::3], d[::3])))
json.dump({"voice": voice, "x": list(best.x[:-1])}, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), f"cab_{voice}.json"), "w"))
print([round(v, 3) for v in best.x[:-1]])
