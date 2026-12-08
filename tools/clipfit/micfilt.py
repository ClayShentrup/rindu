"""(builder 11) The output switch's Cab and Mic (SM57) paths offline: Rindu.h's Dcab and D57 (MIC_MODEL 4.1, the peaks matched as
Biquad::mpeak, the shelves bilinear with the corner prewarped) applied to a Mic (classic) render, so one render gives all three mic
positions (the switch is linear, after the last nonlinearity). cab(y) -> Dcab(y), sm57(y) -> D57(Dcab(y)); trims are left out (every
rule here is a difference against Clip 0 at the same position); positions() applies the trims as the engine does."""
import numpy as np
from scipy.signal import lfilter
KDCAB = [67.8582, -5.3653, 0.5251, 2954.2966, -2.6075, 1.0000, 493.6031, 5.2199, 0.6918, 7504.4931, -4.1339, 0.9771]
KD57 = [299.7145, 4.0850, 0.9976, 2091.9377, 5.0617, 0.6058, 1088.5537, 3.6005, 1.0612, 7035.1611, 9.6935, 0.6506]
TRIM_DB = {"line": 6.0, "cab": -2.9, "classic": 0.0, "sm57": -5.9}   # (Rindu.h kCabTrimDb; r25 cabtrim4.py)
def nyq(f, fs): return min(f, 0.45 * fs)
def prewarp(f, fs): w = 2 * np.pi * f; return w / np.tan(w / (2 * fs))
def second_order(n0, n1, n2, d0, d1, d2, K):
    n = d0 + d1 * K + d2 * K * K
    return [(n0 + n1 * K + n2 * K * K) / n, (2 * n0 - 2 * n2 * K * K) / n, (n0 - n1 * K + n2 * K * K) / n], [1.0, (2 * d0 - 2 * d2 * K * K) / n, (d0 - d1 * K + d2 * K * K) / n]
def low_shelf(f, db, Q, fs):
    f = nyq(f, fs); A = 10 ** (db / 40); w = 2 * np.pi * f; sA = np.sqrt(A)
    return second_order(A * A * w * w, A * sA / Q * w, A, w * w, sA / Q * w, A, prewarp(f, fs))
def high_shelf(f, db, Q, fs):
    f = nyq(f, fs); A = 10 ** (db / 40); w = 2 * np.pi * f; sA = np.sqrt(A)
    return second_order(A * w * w, A * sA / Q * w, A * A, A * w * w, sA / Q * w, 1, prewarp(f, fs))
def matched(f0, Q, fs):
    f0 = nyq(f0, fs); w0 = 2 * np.pi * f0 / fs; z = 1 / (2 * Q)
    a1 = -2 * np.exp(-z * w0) * (np.cos(np.sqrt(1 - z * z) * w0) if z <= 1 else np.cosh(np.sqrt(z * z - 1) * w0)); a2 = np.exp(-2 * z * w0)
    A0 = (1 + a1 + a2) ** 2; A1 = (1 - a1 + a2) ** 2; A2 = -4 * a2; p1 = np.sin(w0 / 2) ** 2; p0 = 1 - p1; p2 = 4 * p0 * p1
    return a1, a2, A0, A1, A2, p0, p1, p2
def mpeak(f0, gdb, q, fs):
    A = 10 ** (gdb / 40); G = A * A; a1, a2, A0, A1, A2, p0, p1, p2 = matched(f0, A * q, fs)
    R1 = (A0 * p0 + A1 * p1 + A2 * p2) * G * G; R2 = (-A0 + A1 + 4 * (p0 - p1) * A2) * G * G
    B0 = A0; B2 = (R1 - R2 * p1 - B0) / (4 * p1 * p1); B1 = R2 + B0 + 4 * (p1 - p0) * B2
    W = 0.5 * (np.sqrt(B0) + np.sqrt(B1)); c0 = 0.5 * (W + np.sqrt(W * W + B2))
    return [c0, 0.5 * (np.sqrt(B0) - np.sqrt(B1)), -B2 / (4 * c0)], [1.0, a1, a2]
def fade(f, db, fs): u = min(max((0.45 - f / fs) / 0.10, 0.0), 1.0); return db * u * u * (3 - 2 * u)   # (Rindu.h nyqFade)
def sections(c, fs): return [low_shelf(c[0], fade(c[0], c[1], fs), c[2], fs), high_shelf(c[3], fade(c[3], c[4], fs), c[5], fs), mpeak(c[6], fade(c[6], c[7], fs), c[8], fs), mpeak(c[9], fade(c[9], c[10], fs), c[11], fs)]
def run(y, secs):
    y = np.asarray(y, float)
    for b, a in secs: y = lfilter(b, a, y, axis=0)
    return y
_C = {}
def _secs(fs):
    if fs not in _C: _C[fs] = (sections(KDCAB, fs), sections(KD57, fs))
    return _C[fs]
def cab(y, fs=48000): return run(y, _secs(fs)[0])
def sm57(y, fs=48000): return run(run(y, _secs(fs)[0]), _secs(fs)[1])
def positions(y_classic, y_line, fs=48000):
    """the four positions' signals as the engine puts them out, from one Mic (classic) render and one Line render (the Line render
    as the engine makes it, its trim in): Cab and SM57 with their trims (the BS.1770 gate's absolute -70 LUFS makes loudness not
    quite level-free)"""
    k = cab(y_classic, fs)
    return {"line": np.asarray(y_line, float), "cab": k * 10 ** (TRIM_DB["cab"] / 20), "classic": np.asarray(y_classic, float), "sm57": run(k, _secs(fs)[1]) * 10 ** (TRIM_DB["sm57"] / 20)}

# (the lead's ruling 2026-12-05) Line's loudness is judged through a deliberately bright speaker band: a 2nd-order Butterworth high-pass
# at 60 Hz and a 4th-order low-pass at 8 kHz (more top than any real guitar speaker or IR passes: conservative)
from scipy.signal import butter, sosfilt
_LB = {}
def lineband(y, fs=48000):
    if fs not in _LB: _LB[fs] = np.vstack([butter(2, 60, "highpass", fs=fs, output="sos"), butter(4, 8000, "lowpass", fs=fs, output="sos")])
    return sosfilt(_LB[fs], np.asarray(y, float), axis=0)
