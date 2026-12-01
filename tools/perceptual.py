#!/usr/bin/env python3
"""perceptual: psychoacoustic measures for judging an amp's distortion by ear-like numbers (numpy + scipy; pyloudnorm for
BS.1770 if installed). Written for the amp-sanity clip_character check (2026-11-28): a Clip knob that holds the amount of
apparent distortion fixed while it changes how the distortion is made needs "apparent distortion" measured perceptually,
not as THD (a hard clipper has more high harmonics than a soft one at equal THD, and is heard as more distorted).

Measures
  rnonlin(ref, y)      Tan, Moore, Zacharov & Mattila (2004), "Predicting the perceived quality of nonlinearly distorted
                       music and speech signals", JAES 52(7/8) 699-711. Both signals through an outer/middle-ear weighting
                       and 40 fourth-order gammatone filters 1 ERB_N wide (50 Hz - 19.7 kHz, equally spaced on the ERB_N
                       scale); 30 ms frames; in every frame and filter the normalized cross-correlation of the distorted
                       output's frame against the reference's three frames around it, maximised over lags of -10..+10 ms;
                       across filters each frame's maxima are weighted by the filter's output level (full weight within 40
                       dB of the frame's loudest filter, none 80 dB down, linear in dB between) and averaged; Rnonlin is the
                       mean over frames. 1 = no distortion. Implementation follows the description and equations in
                       de Santis (2007), "Perception & thresholds of nonlinear distortion using complex signals", AAU
                       master's thesis, section 3.2 (MATLAB code reproducing the paper). Our additions, documented here:
                       (1) frames whose reference is more than 40 dB under its loudest frame are left out (the paper's
                       stimuli were continuous music; a guitar part has gaps where only the noise floor would correlate);
                       (2) the outer/middle-ear filter is the ITU-R BS.1387 (PEAQ) outer- and middle-ear weighting
                       W(f) = -2.184 f^-0.8 + 6.5 exp(-0.6 (f - 3.3)^2) - 0.001 f^3.6 dB (f in kHz), applied zero-phase,
                       in place of the paper's 4097-tap FIR fit of Glasberg & Moore (2002), which has the same shape
                       (passes 0.5-5 kHz, rolls off below and above).
  pdl_db(R)            "perceived distortion level": 10 log10(1/R^2 - 1) dB. For an output that is the reference plus
                       uncorrelated distortion of power N, the normalized correlation is 1/sqrt(1 + N/S), so this inverts
                       Rnonlin to the auditory-filter-weighted distortion-to-signal ratio in dB. It is a monotone map of
                       Rnonlin that does not saturate near R = 1 or R = 0, so steps along it are comparable at clean and
                       at high-gain settings (a dB scale, like loudness). Used by clip_character as "apparent distortion".
  predicted_rating(R)  the fitted rating curve (a + b R^c)/(a + R^c), 1 (very distorted) .. ~9 (undistorted), with de
                       Santis' fit to his listening test, a = 0.1674, b = 9.063, c = 10.1 (it saturates at 1 for anything
                       a guitar amp calls crunch, so the check uses pdl_db; the rating is reported for orientation).
  gedlee_gm(T)         Geddes & Lee (2003), "Auditory perception of nonlinear distortion - theory", AES 115th convention:
                       Gm = sqrt( integral_-1^1 cos^2(pi x / 2) (T''(x))^2 dx ) for a static transfer curve T on [-1, 1].
                       Only meaningful for a memoryless nonlinearity: used to validate the model on known curves.
  lufs(y)              ITU-R BS.1770-4 integrated loudness (pyloudnorm; falls back to an in-module K-weighting + gating).
  specific_loudness    a Zwicker-type model (Zwicker & Fastl, Psychoacoustics, ch. 8): 0.1-Bark bands from the spectrum
                       (Zwicker's critical-band rate, Traunmuller's formula), excitation spread with Terhardt's slopes
                       (27 dB/Bark below, 24 + 230/f - 0.155 L dB/Bark above: Terhardt's
                       0.2 L refit so the model reproduces the sone scale, 1 / 3.8 / 15 / 74 sone at 40 / 60 / 80 / 100 dB), threshold in quiet (Terhardt 1979), specific
                       loudness N' = 0.08 (E_TQ/E_0)^0.23 [(0.5 + 0.5 E/E_TQ)^0.23 - 1] sone/Bark. Calibrated so a 1 kHz
                       tone at 40 dB SPL is 1 sone. Levels: a full-scale sine is 100 dB SPL after the signal has been set
                       to LISTEN_LUFS (-20 LUFS, about 80 dB SPL: loud practice level), so the texture numbers do not
                       depend on the plug-in's output level.
  sharpness(y)         DIN 45692 (g(z) = 1 up to 15.8 Bark, 0.85 + 0.15 exp(0.42 (z - 15.8)) above) and Aures (1985)
                       (N' weighted by exp(0.171 z), over ln(0.05 N + 1)), in acum, both calibrated so 1 kHz critical-band
                       noise (920-1080 Hz) at 60 dB SPL is 1.00 acum; per 100 ms frame, loudness-weighted mean over the
                       frames within 20 dB of the loudest.
  roughness(y)         an estimate after Daniel & Weber (1997), "Psychoacoustical roughness: implementation of an optimized
                       model", Acustica 83: 47 gammatone bands 0.5 Bark apart, each band's Hilbert envelope through a
                       modulation band-pass peaking at 70 Hz, modulation depth m = rms of the filtered envelope over the
                       envelope's mean (capped at 1), specific roughness (g(z) m k_{i-2} k_i)^2 with k the correlation of
                       neighbouring bands' filtered envelopes, summed; calibrated so a 1 kHz tone at 60 dB, 100 % amplitude
                       modulated at 70 Hz, is 1.00 asper. Simplified (one modulation filter for all bands, smooth g(z)),
                       so it is an estimate: reported, not gated.
  (texture, for clip_character: crest_db, harmonic_spread_db, note_attack_db, roughness and sharpness on the cab-on output,
   and difference_R, the audibility of the difference between two outputs; below are waveform measures kept for reference
   that do not survive a cab's filtering)
  flat_top(y, f)       flat-topping of a steady sine's output: the share of each cycle within 10 % (of peak-to-peak) of
                       the cycle's extreme, averaged over both polarities. A sine is 0.205, a soft clipper rises toward
                       ~0.4, a hard clipper toward 0.5 (a square).
  high_harmonic_db     the share of the harmonic power (harmonics 2..N up to 10 kHz) carried by harmonics 5 and above, dB.
                       A hard clipper's harmonics fall as 1/k, a soft clipper's much faster, at equal total.

Validation: `perceptual.py --selftest` runs the known cases (tanh at rising drive; a hard and a soft clipper set to equal
THD; Gm of x + x^3; the loudness/sharpness/roughness calibration points) and prints PASS/FAIL. What it checks, and why, is
in selftest() below.
"""

import numpy as np
from functools import lru_cache
from scipy.signal import lfilter, butter, sosfilt, hilbert

LISTEN_LUFS = -20.0       # every signal is set to this loudness before the loudness-model texture measures
FS_SINE_SPL = 100.0       # a full-scale sine (peak 1.0) = this many dB SPL in the texture measures

# ------------------------------------------------------------------ helpers
def erb_n(f): return 24.7 * (4.37 * f / 1000 + 1)                       # Glasberg & Moore (1990)
def erb_rate(f): return 21.4 * np.log10(4.37 * f / 1000 + 1)
def erb_rate_inv(e): return (10 ** (e / 21.4) - 1) * 1000 / 4.37
def bark(f): return 26.81 * f / (1960 + f) - 0.53                        # Traunmuller (1990)
def bark_inv(z): return 1960 * (z + 0.53) / (26.28 - z)

def peaq_weight_db(f):
    """ITU-R BS.1387 outer- and middle-ear weighting (dB), f in Hz"""
    k = np.maximum(np.asarray(f, float), 10.0) / 1000
    return -0.6 * 3.64 * k ** -0.8 + 6.5 * np.exp(-0.6 * (k - 3.3) ** 2) - 1e-3 * k ** 3.6

def zero_phase_eq(y, sr, gain_db_fn):
    n = len(y); N = 1 << int(np.ceil(np.log2(n + 1)))
    Y = np.fft.rfft(y, N); f = np.fft.rfftfreq(N, 1 / sr)
    return np.fft.irfft(Y * 10 ** (gain_db_fn(f) / 20), N)[:n]

def gammatone_bank(y, sr, fcs, order=4):
    """4th-order gammatone filters 1.019 ERB_N wide, as a cascade of complex one-pole filters (Hohmann 2002, Acta Acustica
    88: numerically stable at any centre frequency; scipy's expanded polynomial form is not at 50 Hz). Unity gain at fc;
    the real output is 2 Re of the analytic band signal."""
    y = np.asarray(y, float); out = np.empty((len(fcs), len(y)))
    for i, fc in enumerate(fcs):
        bw = 1.019 * erb_n(fc); p = np.exp(-2 * np.pi * bw / sr) * np.exp(2j * np.pi * fc / sr)
        z = y.astype(complex)
        for _ in range(order): z = lfilter([1 - abs(p)], [1, -p], z)
        out[i] = 2 * z.real
    return out

def rnonlin_fcs(n=40, lo=50.0, hi=19739.0):
    return erb_rate_inv(np.linspace(erb_rate(lo), erb_rate(hi), n))

# ------------------------------------------------------------------ Rnonlin
def rnonlin(ref, y, sr=48000, frame_ms=30.0, lag_ms=10.0, n_filters=40, gate_db=40.0, detail=False):
    """Tan et al. (2004) Rnonlin of the distorted y against the undistorted ref (same length, time aligned)."""
    ref = np.asarray(ref, float); y = np.asarray(y, float); n = min(len(ref), len(y)); ref, y = ref[:n], y[:n]
    hi = min(19739.0, 0.45 * sr)
    fcs = rnonlin_fcs(n_filters, 50.0, hi)
    X = gammatone_bank(zero_phase_eq(ref, sr, peaq_weight_db), sr, fcs)
    Yb = gammatone_bank(zero_phase_eq(y, sr, peaq_weight_db), sr, fcs)
    L = int(round(frame_ms * sr / 1000)); lag = int(round(lag_ms * sr / 1000)); nf = n // L
    if nf < 3: raise ValueError("signal too short for Rnonlin")
    # reference level per frame (all filters): the gate
    fr_lvl = 10 * np.log10(np.mean(ref[:nf * L].reshape(nf, L) ** 2, 1) + 1e-30)
    use = np.flatnonzero(fr_lvl > fr_lvl.max() - gate_db); use = use[(use >= 1) & (use < nf - 1)]
    N = 1 << int(np.ceil(np.log2(3 * L + L)))
    Xmax = np.zeros((len(fcs), len(use))); Lev = np.zeros_like(Xmax)
    for j in range(len(fcs)):
        x = X[j]; yy = Yb[j]
        segx = np.stack([x[(i - 1) * L:(i + 2) * L] for i in use])           # three frames around frame i
        segy = np.stack([yy[i * L:(i + 1) * L] for i in use])
        # cross-correlation c[eta] = sum_m y(m) x(m + L + eta), m over the frame: lags -lag..+lag
        C = np.fft.irfft(np.fft.rfft(segx, N, axis=1) * np.conj(np.fft.rfft(segy, N, axis=1)), N, axis=1)
        etas = np.arange(-lag, lag + 1); C = C[:, L + etas]
        cs = np.concatenate([np.zeros((len(use), 1)), np.cumsum(segx ** 2, 1)], 1)
        ex = cs[:, L + etas + L] - cs[:, L + etas]                               # energy of x over the shifted window
        ey = np.sum(segy ** 2, 1, keepdims=True)
        r = C / np.sqrt(ex * ey + 1e-300)
        Xmax[j] = np.max(r, 1)
        Lev[j] = 10 * np.log10(ey[:, 0] / L + 1e-30)
    rel = Lev - Lev.max(0, keepdims=True)
    w = np.clip((rel + 80.0) / 40.0, 0.0, 1.0)
    per_frame = np.sum(w * np.clip(Xmax, 0, 1), 0) / np.maximum(np.sum(w, 0), 1e-12)
    R = float(np.mean(per_frame))
    if detail: return R, per_frame, fcs, Xmax
    return R

def pdl_db(R):
    R = float(np.clip(R, 1e-6, 1 - 1e-12)); return 10 * np.log10(1 / R ** 2 - 1)

def predicted_rating(R, a=0.1674, b=9.063, c=10.1):
    Rc = max(R, 0) ** c; return (a + b * Rc) / (a + Rc)

# ------------------------------------------------------------------ GedLee
def gedlee_gm(T, n=20001):
    x = np.linspace(-1, 1, n); h = x[1] - x[0]; t = T(x)
    d2 = np.gradient(np.gradient(t, h), h)
    return float(np.sqrt(np.trapezoid(np.cos(np.pi * x / 2) ** 2 * d2 ** 2, x)))

# ------------------------------------------------------------------ loudness (BS.1770)
def lufs(y, sr=48000):
    y = np.asarray(y, float)
    try:
        import pyloudnorm
        v = pyloudnorm.Meter(sr).integrated_loudness(y)
        return float(v) if np.isfinite(v) else -200.0
    except ImportError:
        pass
    # BS.1770-4 K-weighting (pre-filter + RLB) at 48 kHz coefficients, recomputed for sr by the bilinear designs below
    from scipy.signal import bilinear
    def shelf(fc, G, Q):
        A = 10 ** (G / 40); w = 2 * np.pi * fc / sr; al = np.sin(w) / (2 * Q); c = np.cos(w)
        b = [A * ((A + 1) + (A - 1) * c + 2 * np.sqrt(A) * al), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - 2 * np.sqrt(A) * al)]
        a = [(A + 1) - (A - 1) * c + 2 * np.sqrt(A) * al, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - 2 * np.sqrt(A) * al]
        return np.array(b) / a[0], np.array(a) / a[0]
    b1, a1 = shelf(1681.97, 3.99984, 0.7071752)
    z = lfilter(b1, a1, y); z = sosfilt(butter(2, 38.13547, "hp", fs=sr, output="sos"), z)
    if z.ndim == 2: z = z
    blk = int(0.4 * sr); hop = int(0.1 * sr); ms = np.array([np.mean(z[i:i + blk] ** 2, axis=0).sum() if z.ndim == 2 else np.mean(z[i:i + blk] ** 2) for i in range(0, len(z) - blk + 1, hop)])
    l = -0.691 + 10 * np.log10(ms + 1e-30); g = ms[l > -70]
    if not len(g): return -200.0
    rel = -0.691 + 10 * np.log10(g.mean()) - 10; g2 = ms[(l > -70) & (l > rel)]
    return float(-0.691 + 10 * np.log10(g2.mean()))

def kweighted_level(y, sr=48000):
    """(2026-11-30) the ungated K-weighted level, -0.691 + 10 log10 of the mean square (summed over channels): BS.1770 without its
    gates, for output under the -70 LUFS absolute gate, where gated loudness is undefined"""
    y = np.asarray(y, float)
    from scipy.signal import lfilter, sosfilt, butter
    A = 10 ** (3.99984 / 40); w = 2 * np.pi * 1681.97 / sr; al = np.sin(w) / (2 * 0.7071752); c = np.cos(w)
    b = np.array([A * ((A + 1) + (A - 1) * c + 2 * np.sqrt(A) * al), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - 2 * np.sqrt(A) * al)])
    a = np.array([(A + 1) - (A - 1) * c + 2 * np.sqrt(A) * al, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - 2 * np.sqrt(A) * al])
    z = sosfilt(butter(2, 38.13547, "hp", fs=sr, output="sos"), lfilter(b / a[0], a / a[0], y, axis=0), axis=0)
    ms = np.mean(z ** 2, axis=0); ms = float(np.sum(ms)) if np.ndim(ms) else float(ms)
    return -0.691 + 10 * np.log10(ms + 1e-30)

LUFS_GATE = -70.0
def loudness(y, sr=48000):
    """(gated BS.1770 loudness, or -200 under the absolute gate; the ungated K-weighted level)"""
    return (lufs(y, sr), kweighted_level(y, sr))

def loud_delta(a, b):
    """(2026-11-30) a - b for two loudness() pairs: the gated loudness difference, or, where either is under the -70 LUFS absolute
    gate, the ungated K-weighted levels' difference (still catching a level mismatch in near-silent output); NaN stays NaN"""
    (ga, ua), (gb, ub) = a, b
    if ga > LUFS_GATE and gb > LUFS_GATE: return ga - gb
    return ua - ub

def set_lufs(y, target=LISTEN_LUFS, sr=48000):
    l = lufs(y, sr); return y * 10 ** ((target - l) / 20) if l > -150 else y

# ------------------------------------------------------------------ Zwicker-type specific loudness
DZ = 0.1
Z = np.arange(DZ / 2, 24.0, DZ)            # band centres, Bark

def threshold_quiet_db(f):
    k = np.maximum(np.asarray(f, float), 20.0) / 1000
    return 3.64 * k ** -0.8 - 6.5 * np.exp(-0.6 * (k - 3.3) ** 2) + 1e-3 * k ** 4

def _band_power(Y2, fr):
    """power per 0.1-Bark band (linear, SPL-calibrated intensity re 1e-12)"""
    zb = bark(np.maximum(fr, 1.0)); idx = np.floor(zb / DZ).astype(int); ok = (idx >= 0) & (idx < len(Z)) & (fr >= 20)
    P = np.zeros(Y2.shape[:-1] + (len(Z),))
    if Y2.ndim == 1: np.add.at(P, idx[ok], Y2[ok])
    else:
        for r in range(Y2.shape[0]): np.add.at(P[r], idx[ok], Y2[r, ok])
    return P

def _spread(P):
    """excitation (intensity) per band from band powers, Terhardt slopes"""
    fz = bark_inv(Z); L = 10 * np.log10(P + 1e-30)
    dz = Z[None, :] - Z[:, None]                                           # [source, target]
    out = np.zeros_like(P)
    for r in range(P.shape[0]) if P.ndim == 2 else [None]:
        p = P if r is None else P[r]; l = L if r is None else L[r]
        up = (24 + 230 / fz - SLOPE_K * np.maximum(l, 0))[:, None]          # dB per Bark, falling, above the source
        att = np.where(dz >= 0, up * dz, 27.0 * (-dz))
        e = (p[:, None] * 10 ** (-np.maximum(att, 0) / 10)).sum(0)
        if r is None: out = e
        else: out[r] = e
    return out

SLOPE_K = 0.155    # Terhardt's 0.2 dB/Bark per dB, refit so the model gives Zwicker's sone scale (1/3.8/15/74 sone at 40/60/80/100 dB)
_NCAL = [1.0]
def _nprime(E):
    etq = 10 ** (threshold_quiet_db(bark_inv(Z)) / 10)
    n = 0.08 * etq ** 0.23 * ((0.5 + 0.5 * E / etq) ** 0.23 - 1)
    return np.maximum(n, 0) * _NCAL[0]

def _spectra(y, sr, frame_s=0.1):
    """per-frame power spectra in SPL-calibrated intensity units (a full-scale sine = FS_SINE_SPL dB)"""
    n = int(frame_s * sr); k = max(1, len(y) // n); fr = np.fft.rfftfreq(n, 1 / sr)
    seg = y[:k * n].reshape(k, n) * np.hanning(n)
    Y2 = np.abs(np.fft.rfft(seg, axis=1)) ** 2 * (2 / (np.sum(np.hanning(n) ** 2) * n)) * n   # mean-square per bin
    Y2 = Y2 / 0.5 * 10 ** (FS_SINE_SPL / 10)                                # sine of peak 1 (ms 0.5) -> FS_SINE_SPL
    return Y2, fr

def specific_loudness(y, sr=48000, frame_s=0.1, calibrated=True):
    Y2, fr = _spectra(np.asarray(y, float), sr, frame_s)
    return _nprime(_spread(_band_power(Y2, fr)))

def total_loudness(Np): return Np.sum(-1) * DZ

def _g_din(z): return np.where(z < 15.8, 1.0, 0.85 + 0.15 * np.exp(0.42 * (z - 15.8)))
_SCAL = {"din": 1.0, "aures": 1.0}

def _sharp_frames(Np, kind):
    N = total_loudness(Np)
    if kind == "din": s = 0.11 * (Np * _g_din(Z) * Z).sum(-1) * DZ / np.maximum(N, 1e-9)
    else: s = 0.11 * 0.078 * (Np * np.exp(0.171 * Z)).sum(-1) * DZ / np.log(0.05 * np.maximum(N, 1e-9) + 1)
    return s * _SCAL[kind], N

def sharpness(y, sr=48000, kind="din", level_set=True):
    """loudness-weighted mean sharpness (acum) over the frames within 20 dB (in sone: 1/4) of the loudest"""
    y = set_lufs(np.asarray(y, float), LISTEN_LUFS, sr) if level_set else np.asarray(y, float)
    s, N = _sharp_frames(specific_loudness(y, sr), kind)
    use = N > 0.25 * N.max()
    return float(np.sum(s[use] * N[use]) / np.sum(N[use]))

def loudness_sone(y, sr=48000, level_set=False):
    y = set_lufs(np.asarray(y, float), LISTEN_LUFS, sr) if level_set else np.asarray(y, float)
    N = total_loudness(specific_loudness(y, sr)); return float(np.median(N[N > 0.25 * N.max()]))

def _tone(f, spl, dur=1.0, sr=48000):
    t = np.arange(int(dur * sr)) / sr; return 10 ** ((spl - FS_SINE_SPL) / 20) * np.sin(2 * np.pi * f * t)

def _cb_noise(lo, hi, spl, dur=1.0, sr=48000, seed=3):
    rng = np.random.default_rng(seed); n = int(dur * sr); X = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / sr)
    X[(f < lo) | (f > hi)] = 0; x = np.fft.irfft(X, n); x *= np.sqrt(0.5) / np.sqrt(np.mean(x ** 2))
    return x * 10 ** ((spl - FS_SINE_SPL) / 20)

@lru_cache(None)
def _calibrate():
    _NCAL[0] = 1.0
    n1 = total_loudness(specific_loudness(_tone(1000, 40))).mean(); _NCAL[0] = 1.0 / n1
    _SCAL["din"] = _SCAL["aures"] = 1.0
    ref = _cb_noise(920, 1080, 60)
    for k in ("din", "aures"):
        _SCAL[k] = 1.0 / sharpness(ref, level_set=False, kind=k)
    return dict(n_cal=_NCAL[0], s_cal=dict(_SCAL))

# ------------------------------------------------------------------ roughness (estimate)
_RCAL = [1.0]
def _rough_raw(y, sr=48000):
    zc = np.arange(0.5, 24.0, 0.5); fcs = bark_inv(zc); fcs = fcs[fcs < 0.45 * sr]; zc = zc[:len(fcs)]
    B = gammatone_bank(y, sr, fcs)
    env = np.abs(hilbert(B, axis=1))
    sos = butter(2, [32.0, 150.0], "bandpass", fs=sr, output="sos")            # modulation band-pass, peak near 70 Hz
    cut = int(0.1 * sr)
    fe = sosfilt(sos, env, axis=1)[:, cut:]; em = env[:, cut:].mean(1)
    m = np.minimum(np.sqrt(np.mean(fe ** 2, 1)) * np.sqrt(2) / np.maximum(em, 1e-12), 1.0)
    # (only bands carrying sound: an envelope 60 dB under the loudest band adds nothing)
    lv = 20 * np.log10(em + 1e-30); m = np.where(lv > lv.max() - 60, m, 0.0)
    def corr(a, b):
        a = a - a.mean(); b = b - b.mean(); return float(np.sum(a * b) / np.sqrt(np.sum(a * a) * np.sum(b * b) + 1e-300))
    k = np.ones(len(zc))
    for i in range(len(zc)):
        ka = corr(fe[i], fe[i - 2]) if i >= 2 else 1.0
        kb = corr(fe[i], fe[i + 2]) if i + 2 < len(zc) else 1.0
        k[i] = max(ka, 0) * max(kb, 0)
    g = np.interp(zc, [0, 2.5, 6, 10, 14, 18, 24], [0.6, 0.8, 1.0, 1.0, 0.9, 0.75, 0.6])
    return float(np.sum((g * m * k) ** 2) * 0.5)

def roughness(y, sr=48000, level_set=True):
    y = set_lufs(np.asarray(y, float), LISTEN_LUFS, sr) if level_set else np.asarray(y, float)
    return _rough_raw(y, sr) * _RCAL[0]

@lru_cache(None)
def _calibrate_rough():
    t = np.arange(48000) / 48000
    x = 10 ** ((60 - FS_SINE_SPL) / 20) * (1 + np.cos(2 * np.pi * 70 * t)) / 1.0 * np.sin(2 * np.pi * 1000 * t) / np.sqrt(1.5)
    _RCAL[0] = 1.0 / _rough_raw(x)
    return _RCAL[0]

# ------------------------------------------------------------------ waveform texture
FLAT_TOL = 0.03   # flat-topping: the share of each cycle within 3 % of peak-to-peak of its extremes (see calibrate_texture)
def _steady(y, sr, t0=0.6, t1=1.6):
    y = np.asarray(y, float)[int(t0 * sr):int(t1 * sr)]; return y - y.mean()

def flat_top(y, f, sr=48000, tol=FLAT_TOL):
    """share of each cycle within tol (of peak-to-peak) of the cycle's extreme, both polarities averaged; per cycle"""
    y = _steady(y, sr); P = sr / f; nc = int(len(y) / P) - 1; vals = []
    for c in range(nc):
        s = y[int(round(c * P)):int(round((c + 1) * P))]
        hi, lo = s.max(), s.min(); pp = hi - lo
        if pp <= 0: continue
        vals.append(0.5 * (np.mean(s > hi - tol * pp) + np.mean(s < lo + tol * pp)))
    return float(np.median(vals)) if vals else 0.0

def harmonics(y, f, sr=48000, fmax=10000.0):
    y = _steady(y, sr); Y = np.abs(np.fft.rfft(y * np.blackman(len(y)))) ** 2; fr = np.fft.rfftfreq(len(y), 1 / sr)
    return np.array([Y[np.abs(fr - k * f) < 5].sum() for k in range(1, int(min(fmax, sr / 2 - 10) / f) + 1)])

def high_harmonic_db(y, f, sr=48000, k0=5):
    H = harmonics(y, f, sr); return float(10 * np.log10(H[k0 - 1:].sum() / max(H[1:].sum(), 1e-30) + 1e-30))

def thd_db(y, f, sr=48000):
    H = harmonics(y, f, sr); return float(10 * np.log10(H[1:].sum() / H[0] + 1e-30))


def led_clip(v, c, k=0.05):
    """an asymmetric diode-type clipper (two LED drops on the positive swing, one on the negative): a sharp exponential knee
    k (in units of c) into a flat top, like a diode shunt into a low impedance"""
    hi, lo = 2 * c, -c; kk = k * c
    up = np.maximum(v - (hi - kk), 0); dn = np.maximum((lo + kk) - v, 0)
    return np.where(up > 0, hi - kk * np.exp(-up / kk), np.where(dn > 0, lo + kk * np.exp(-dn / kk), v))

def calibrate_texture(target_pdls=(0.0, 6.0), alphas=(0, 0.2, 0.4, 0.6, 0.8, 1.0), verbose=True):
    """The calibration behind amp-sanity's clip_character texture rules (its block comment has the numbers). A synthetic Clip: a soft stage tanh(g x)/g, then an LED-type
    clipper (led_clip) whose threshold falls from far above the soft stage's output (alpha 0: soft only) to 0.15 of that output's
    peak (alpha 1: mostly LED clipping), the soft gain g re-solved at each alpha so the guitar-like phrase's pdl stays at the
    target (Clay's "hold the apparent distortion, change how you get it"). Texture per alpha: DIN sharpness of the phrase, and
    flat-topping and high-harmonic share of a 196 Hz sine at the phrase's peak through the same clipper. Returns the rows; the
    minimums are read at the alpha where sharpness has risen one JND (10 %)."""
    x = _guitarish(); sr = 48000; s = 0.5 * np.sin(2 * np.pi * 196 * np.arange(2 * sr) / sr); rows = []
    def chain(v, g, a, pk):
        u = np.tanh(g * v) / g
        c = (1e3 if a == 0 else pk * (0.15 + 0.85 * (1 - a) ** 2) / 2)
        return led_clip(u, c) if a > 0 else u
    for tp in target_pdls:
        for a in alphas:
            lo, hi = 0.05, 200.0
            for _ in range(16):
                g = np.sqrt(lo * hi); pk = np.tanh(g * 0.5) / g
                if pdl_db(rnonlin(x, chain(x, g, a, pk))) > tp: hi = g
                else: lo = g
            g = np.sqrt(lo * hi); pk = np.tanh(g * 0.5) / g; yx = chain(x, g, a, pk); ys = chain(s, g, a, pk)
            r = dict(pdl_target=tp, alpha=a, g=g, pdl=pdl_db(rnonlin(x, yx)), sharp=sharpness(yx), flat=flat_top(ys, 196),
                     flat10=flat_top(ys, 196, tol=0.1), hh=high_harmonic_db(ys, 196), thd=thd_db(ys, 196))
            rows.append(r)
            if verbose: print("  " + "  ".join(f"{k} {v:.3f}" if isinstance(v, float) else f"{k} {v}" for k, v in r.items()), flush=True)
    return rows

def transfer(x, y, sr=48000, nfft=8192):
    """the complex small-signal transfer y/x (Welch cross-spectrum over the auto-spectrum), as a function of frequency"""
    from scipy.signal import csd, welch
    f, pxy = csd(x, y, fs=sr, nperseg=nfft); _, pxx = welch(x, fs=sr, nperseg=nfft)
    H = pxy / np.maximum(pxx, 1e-30)
    return lambda fq: np.interp(fq, f, H.real) + 1j * np.interp(fq, f, H.imag)

def harmonic_phasors(y, f, sr=48000, fmax=10000.0):
    """complex amplitudes of the harmonics of a steady tone of integer frequency f over 0.6-1.6 s (exact DFT bins)"""
    y = _steady(y, sr); n = len(y); t = np.arange(n) / sr; K = int(min(fmax, sr / 2 - 10) / f)
    return np.array([2 * np.mean(y * np.exp(-2j * np.pi * k * f * t)) for k in range(1, K + 1)])

def equalised_cycle(y, f, H, sr=48000, fmax=10000.0, n=2048):
    """one cycle of the steady tone with the amp's linear response taken back out: each harmonic divided by H(k f) / H(f)
    (H from transfer(), the same setting at a linear level). What is left is the shape the nonlinearity made, without the tone
    stack's, the presence's or the power section's tilt and phase turning a flat top into a slope."""
    c = harmonic_phasors(y, f, sr, fmax); k = np.arange(1, len(c) + 1); h = H(k * f); h = h / h[0]
    c = c / np.where(np.abs(h) > 1e-3, h, 1e-3); ph = 2 * np.pi * np.arange(n) / n
    return np.real(sum(c[i] * np.exp(1j * (i + 1) * ph) for i in range(len(c))))

def flat_top_cycle(cyc, tol=FLAT_TOL):
    hi, lo = cyc.max(), cyc.min(); pp = hi - lo
    return float(0.5 * (np.mean(cyc > hi - tol * pp) + np.mean(cyc < lo + tol * pp))) if pp > 0 else 0.0

def texture_eq(y, f, H, sr=48000, k0=5):
    """flat-topping and the high-harmonic share of a steady tone, the amp's linear response taken out (equalised_cycle)"""
    c = harmonic_phasors(y, f, sr); k = np.arange(1, len(c) + 1); h = H(k * f); h = h / h[0]
    p = np.abs(c / np.where(np.abs(h) > 1e-3, h, 1e-3)) ** 2
    return flat_top_cycle(equalised_cycle(y, f, H, sr)), float(10 * np.log10(p[k0 - 1:].sum() / max(p[1:].sum(), 1e-30) + 1e-30))

def crest_db(y, sr=48000, win=0.05):
    """flat-topping as heard: the median crest factor (peak over rms, dB) of the 50 ms frames within 20 dB of the loudest;
    a squarer wave has the lower crest, and the crest survives a cab's filtering far better than the waveform's tops do"""
    n = int(win * sr); k = len(y) // n; f = np.asarray(y[:k * n], float).reshape(k, n)
    r = np.sqrt(np.mean(f ** 2, 1)) + 1e-30; pk = np.abs(f).max(1); lv = 20 * np.log10(r); use = lv > lv.max() - 20
    return float(np.median(20 * np.log10(pk[use] / r[use])))

def harmonic_spread_db(y, f, sr=48000, lo=1000.0, hi=4000.0):
    """harmonic spread within the band a guitar cab passes: the power of the harmonics between lo and hi (1-4 kHz) over that
    of the harmonics 2.. below lo, dB (a steady tone through the amp, cab on)"""
    H = harmonics(y, f, sr, fmax=hi); k = np.arange(1, len(H) + 1) * f
    return float(10 * np.log10(H[(k >= lo) & (k <= hi)].sum() / max(H[1:][k[1:] < lo].sum(), 1e-30) + 1e-30))

def note_attack_db(y, sr=48000):
    """per-note attack shape of a held chord: the first 30 ms over 100-400 ms, dB"""
    n = int(0.01 * sr); k = len(y) // n; e = 10 * np.log10(np.mean(np.asarray(y[:k * n], float).reshape(k, n) ** 2, 1) + 1e-30); t = np.arange(k) * 0.01
    return float(e[t < 0.03].mean() - e[(t >= 0.1) & (t < 0.4)].mean())

def clip_metrics(y, yl, s, ch, f=196, sr=48000):
    """everything amp_sanity's clip_character reads from one setting, all as heard (cab on): y the guitar DI's output, yl the
    same at the linear level scaled back (Rnonlin's reference), s a steady hard-picked tone of f Hz, ch a held chord. Module
    level, so a process pool can run it."""
    _calibrate(); _calibrate_rough(); r = rnonlin(yl, y, sr)
    return dict(R=r, pdl=pdl_db(r), rating=predicted_rating(r), lufs=lufs(y, sr), level=kweighted_level(y, sr), sharp=sharpness(y, sr), aures=sharpness(y, sr, kind="aures"),
                rough=roughness(y, sr), crest=crest_db(y, sr), spread=harmonic_spread_db(s, f, sr), attack=note_attack_db(ch, sr),
                hh=high_harmonic_db(s, f, sr), thd=thd_db(s, f, sr))

def difference_R(a, b, sr=48000):
    """how audible the difference between two outputs of the same input is: Rnonlin of b against a (1 = the same; under the
    thresholds of audibility in de Santis 2007 Table 5.2, 0.958-0.999, a listener hears the difference)"""
    return rnonlin(a, b, sr)

def pdl_of(y, yl, sr=48000):
    return pdl_db(rnonlin(yl, y, sr))

# ------------------------------------------------------------------ masked audibility of aliasing (2026-11-28, QA owner)
# The model of Valimaki, Pekonen & Nam (2012), "Perceptually informed synthesis of bandlimited classical waveforms using
# integrated polynomial interpolation", JASA 131(1) 974-986, section V.A (also used by Lehtonen, Pekonen & Valimaki 2012, JASA
# 132(4), and Nam et al. 2010): every harmonic of the steady tone is a tonal masker whose masking pattern is the asymmetric
# spreading function of their eq. 22,
#     S(L, dz) = L + (-27 + 0.37 max(L - 40, 0) h(dz)) |dz|  dB,   dz = z(maskee) - z(masker) in Bark, h = 1 above the masker,
# shifted down 10 dB (tonal maskers); the masked threshold at a frequency is the largest of these and the threshold in quiet;
# an aliased component is audible when it is above it. Bark: Zwicker & Terhardt (1980).
#
# Calibration (alias_model_selftest, run by perceptual.py --selftest): with Terhardt's threshold in quiet and a sine of amplitude
# 1 at 96 dB SPL, both as in the paper, the model reproduces its Table VIII. A 4-point B-spline PolyBLEP sawtooth at 44.1 kHz
# first has an audible aliased line at f0 = 7854 Hz (the paper: aliasing-free up to 7845 Hz). A 2-point PolyBLEP sawtooth is
# audible by 4 dB and more from f0 = 2137 Hz (the paper: aliasing-free up to 2135 Hz); below that, isolated f0 from 1948 Hz up
# have a single line 0-2.6 dB over the threshold in quiet, a low alias landing at 1.2-2 kHz where the threshold is lowest (the
# paper's search evidently did not count those, or stepped past them). Searched f0 by f0 at 1 Hz, exact bins.
# For the amps the gate departs from the paper in three ways, each stricter, documented in amp_sanity's alias_masked check:
# (1) the threshold in quiet is ISO 389-7:2005's free-field reference threshold for 18-25 year olds (Terhardt's formula is
#     25 dB higher at 16 kHz and 32 dB at 18 kHz: Clay hears 1 dB in the 16-20 kHz band, so the young-listener threshold);
# (2) besides each line on its own, the power of all aliased lines within +/- 0.5 Bark of it (lines a critical band apart
#     add up in the ear) is reported;
# (3) the playback level: the tone's harmonics normalised to a full-scale sine at ALIAS_REF_SPL = 96 dB SPL. DECISION (Clay,
#     2026-11-28, through the coordinator): the design playback level is 96 dB SPL for full scale, the audio-coding convention
#     (and the paper's). The margin falls about 1 dB per dB of playback level (the audible aliases sit below the fundamental,
#     where the threshold in quiet decides), so the checks also report the level up to which a result would be inaudible.
ALIAS_REF_SPL = 96.0
ISO389_7 = np.array([(20, 78.5), (25, 68.7), (31.5, 59.5), (40, 51.1), (50, 44.0), (63, 37.5), (80, 31.5), (100, 26.5), (125, 22.1),
    (160, 17.9), (200, 14.4), (250, 11.4), (315, 8.6), (400, 6.2), (500, 4.4), (630, 3.0), (750, 2.4), (800, 2.2), (1000, 2.4),
    (1250, 3.5), (1500, 2.4), (1600, 1.7), (2000, -1.3), (2500, -4.2), (3000, -5.8), (3150, -6.0), (4000, -5.4), (5000, -1.5),
    (6000, 4.3), (6300, 6.0), (8000, 12.6), (9000, 13.9), (10000, 13.9), (11200, 13.0), (12500, 12.3), (14000, 18.4),
    (16000, 40.2), (18000, 73.2)])
ALIAS_BANDS = (("below f0", None, None), ("f0-5 kHz", None, 5000.0), ("5-20 kHz", 5000.0, 20000.0), ("above 20 kHz", 20000.0, None))

def bark_zt(f):
    """Zwicker & Terhardt (1980) critical-band rate, Bark"""
    f = np.asarray(f, float); return 13 * np.arctan(0.76 * f / 1000) + 3.5 * np.arctan((f / 7500) ** 2)

def tq_iso389_7(f):
    """ISO 389-7:2005 free-field reference threshold of hearing (dB SPL), interpolated in log frequency; past 18 kHz the
    16-18 kHz slope continues (about 190 dB/octave), below 20 Hz the 20-25 Hz one"""
    lf = np.log2(np.maximum(np.asarray(f, float), 1.0)); X = np.log2(ISO389_7[:, 0]); Y = ISO389_7[:, 1]
    out = np.interp(lf, X, Y)
    out = np.where(lf > X[-1], Y[-1] + (Y[-1] - Y[-2]) / (X[-1] - X[-2]) * (lf - X[-1]), out)
    return np.where(lf < X[0], Y[0] + (Y[1] - Y[0]) / (X[1] - X[0]) * (lf - X[0]), out)

def tonal_mask_db(fm, Lm, f, downshift=10.0, combine="max"):
    """the masked threshold (dB SPL) at frequencies f from tonal maskers at fm (Hz) and levels Lm (dB SPL): the largest of
    their eq.-22 spreading functions less the downshift (combine "max", the paper's and the gate's), or their power sum
    (combine "sum": masking that adds, the liberal bound reported by the calibration)"""
    z = bark_zt(f); out = np.full(np.shape(f), -300.0) if combine == "max" else np.zeros(np.shape(f))
    for a, L in zip(bark_zt(np.asarray(fm, float)), Lm):
        dz = z - a; v = L - downshift + np.where(dz >= 0, -27.0 + 0.37 * max(L - 40.0, 0.0), -27.0) * np.abs(dz)
        out = np.maximum(out, v) if combine == "max" else out + 10 ** (v / 10)
    return out if combine == "max" else 10 * np.log10(out + 1e-300)

def line_spectrum(y, sr):
    """the last whole second of y, rectangular window: power per 1 Hz bin as amplitude^2 / 2 of each component (a steady tone
    of integer frequency puts every harmonic and every alias exactly on a bin: nothing leaks, nothing hides)"""
    n = int(round(sr)); seg = np.asarray(y, float)[-n:]; Y = np.fft.rfft(seg) / n; P = 2 * np.abs(Y) ** 2; P[0] /= 2
    return P

def critical_bandwidth(f):
    """Zwicker & Terhardt (1980) critical bandwidth, Hz"""
    return 25 + 75 * (1 + 1.4 * (np.asarray(f, float) / 1000) ** 2) ** 0.69

NOISE_MASK_DB = 5.5   # a noise masker's downshift (noise masking a tone: Johnston 1988, IEEE JSAC 6(2), the 5.5 dB of eq. 9)

def noise_density(Pn, f0, sr, skirt_hz=2):
    """the noise floor's power per 1 Hz bin from Pn (the noise's per-bin power, e.g. a render with the pickup's hiss less the
    same render without it): the median of the bins in each sixth of an octave, harmonics (and their skirts) left out, over ln 2
    (the median of a periodogram bin is ln 2 of its mean), interpolated in log frequency"""
    k = np.arange(len(Pn)); d = np.abs(k - np.round(k / f0) * f0); use = (d > skirt_hz) & (k >= 20)
    edges = 20 * 2.0 ** (np.arange(0, 60) / 6); cs, vs = [], []
    for a, b in zip(edges, edges[1:]):
        m = use & (k >= a) & (k < b)
        if m.sum() >= 3: cs.append(np.sqrt(a * b)); vs.append(max(np.median(np.maximum(Pn[m], 0)), 1e-300) / np.log(2))
    if not cs: return np.zeros(len(Pn))
    return 10 ** np.interp(np.log10(np.maximum(k, 1)), np.log10(cs), np.log10(vs))

def alias_audibility(y, f0, sr, spls=None, tq="iso", downshift=10.0, skirt_hz=2, fmin=20.0, P=None, absolute=False, noise=None, combine="max"):
    """masked audibility of the aliasing in a steady tone's output (f0 an integer, y at least 1 s of steady output).
    Harmonics (bins at multiples of f0) are the maskers; every other bin from fmin up (except within skirt_hz of a harmonic:
    a harmonic's own slow settling, not aliasing) is aliasing. Levels: the harmonics' total power set to each of spls (dB
    SPL; default ALIAS_REF_SPL, 96: the output as if played at full scale, Clay's design level), or with absolute=True
    a sine of amplitude 1 at each of spls (the calibration's convention, for a test signal at a known level). Returns {band: {"line": worst line margin dB, "cb": worst margin of the
    aliasing within +/-0.5 Bark, "f": frequency of the worst line, "nmr": the band's alias-to-mask ratio, dB}} over the
    ALIAS_BANDS, the worst over the levels, plus "share": the aliasing's share of the output power, dB (the raw measure)."""
    spls = (ALIAS_REF_SPL,) if spls is None else spls   # (Clay's decision: 96 dB SPL for full scale)
    P = line_spectrum(y, sr) if P is None else P; k = np.arange(len(P)); f = k.astype(float); f0 = int(f0)
    hk = np.flatnonzero((k % f0 == 0) & (k > 0)); d = np.abs(k - np.round(k / f0) * f0)
    al = (d > skirt_hz) & (f >= fmin)
    tot = P[1:].sum(); share = 10 * np.log10(P[al].sum() / tot + 1e-300) if tot > 0 else -300.0
    T = tq_iso389_7(f) if tq == "iso" else threshold_quiet_db(np.maximum(f, 20.0))
    z = bark_zt(f); lo = np.searchsorted(z, z - 0.5); hi = np.searchsorted(z, z + 0.5, side="right") - 1
    Pa = np.where(al, P, 0.0); c = np.cumsum(Pa); cb = c[hi] - np.where(lo > 0, c[np.maximum(lo - 1, 0)], 0.0)
    out = {nm: {"line": -300.0, "cb": -300.0, "f": 0.0, "nmr": -300.0} for nm, _, _ in ALIAS_BANDS}
    for spl in spls:
        ph = 0.5 if absolute else P[hk].sum()   # the harmonics' total normalised to a full-scale sine's power
        if ph <= 0: continue
        sc = 10 ** (spl / 10) / ph; Lh = 10 * np.log10(P[hk] * sc + 1e-300); keep = Lh > -30
        M = np.maximum(T, tonal_mask_db(hk[keep], Lh[keep], f, downshift, combine))
        if noise is not None: M = np.maximum(M, 10 * np.log10(noise * sc * critical_bandwidth(np.maximum(f, 1.0)) + 1e-300) - NOISE_MASK_DB)
        line = 10 * np.log10(P * sc + 1e-300) - M; cbm = 10 * np.log10(cb * sc + 1e-300) - M
        for nm, a, b in ALIAS_BANDS:
            lo_f = f0 if nm != "below f0" and a is None else (a or 0.0); hi_f = f0 if nm == "below f0" else (b or 1e9)
            m = al & (f >= lo_f) & (f < hi_f)
            if not m.any(): continue
            i = np.flatnonzero(m)[np.argmax(line[m])]; o = out[nm]
            if line[i] > o["line"]: o["line"], o["f"] = float(line[i]), float(f[i])
            o["cb"] = max(o["cb"], float(cbm[m].max()))
            o["nmr"] = max(o["nmr"], float(10 * np.log10((P[m] * sc).sum() / (10 ** (M[m] / 10)).sum() + 1e-300)))
    out["share"] = float(share)
    return out

def _polyblep_saw(f0, sr, n, kind="blep2"):
    """sawtooth test signals for the calibration: 2-point PolyBLEP, or the 4-point B-spline PolyBLEP (Valimaki et al. 2012,
    Table VII's BLEP residual), from a bipolar modulo counter"""
    dt = f0 / sr; ph = (np.arange(n) * dt) % 1.0; y = 2 * ph - 1
    if kind == "blep2":
        m1 = ph < dt; t = ph[m1] / dt; y[m1] -= 2 * t - t * t - 1
        m2 = ph > 1 - dt; t = (ph[m2] - 1) / dt; y[m2] -= t * t + 2 * t + 1
        return y
    r = (lambda d: d ** 4 / 24, lambda d: -d ** 4 / 8 + d ** 3 / 6 + d ** 2 / 4 + d / 6 + 1 / 24,
         lambda d: d ** 4 / 8 - d ** 3 / 3 + 2 * d / 3 - 0.5, lambda d: -d ** 4 / 24 + d ** 3 / 6 - d ** 2 / 4 + d / 6 - 1 / 24)
    w = np.flatnonzero(np.diff(ph) < 0) + 1; tau = ph[w] / dt
    for j, fn in zip((-2, -1, 0, 1), r):
        idx = w + j; ok = (idx >= 0) & (idx < n); y[idx[ok]] -= 2 * fn(tau[ok])
    return y

def _first_audible(kind, lo, hi, sr=44100, above=0.0):
    for f0 in range(lo, hi):
        r = alias_audibility(_polyblep_saw(f0, sr, 2 * sr, kind), f0, sr, spls=(ALIAS_REF_SPL,), tq="terhardt", skirt_hz=0, fmin=20.0, absolute=True)
        if max(r[b]["line"] for b, _, _ in ALIAS_BANDS if b != "above 20 kHz") > above: return f0
    return None

def alias_model_selftest(verbose=True):
    """the calibration points (see the block comment above): the f0 from which a PolyBLEP sawtooth's aliasing is audible, within
    0.5 % of Valimaki, Pekonen & Nam (2012), Table VIII. Returns the number of failures."""
    fails = 0
    for kind, want, above, nm in (("blep2", 2135, 3.0, "2-point PolyBLEP"), ("bspline4", 7845, 0.0, "4-point B-spline PolyBLEP")):
        got = _first_audible(kind, int(want * 0.99), int(want * 1.01) + 2, above=above)
        ok = got is not None and abs((got - 1) - want) <= 0.005 * want; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  alias model, {nm} sawtooth at 44.1 kHz: aliasing audible {'by over ' + str(above) + ' dB ' if above else ''}from f0 = {got} Hz "
                          f"(Valimaki, Pekonen & Nam 2012, Table VIII: aliasing-free up to {want} Hz; within 0.5 %)")
    return fails

# ------------------------------------------------------------------ aliasing on real playing (2026-11-29)
# The gate for aliasing, on realistic guitar stimuli (amp_sanity's alias_music). The error is the engine's output less the
# 32x reference's (the same setting and input), aligned: the gain and fractional delay that best explain the engine (least
# squares, align_error), and since 2026-12-01 the best-fit linear time-invariant map too (lti_fit, below: the gate judges
# aliasing and distortion differences only; linear differences are the tone rule's and PEAQ's). Both are cut
# into 2048-sample Hann frames (hop 1024). In each frame the reference is the masker: its power in a critical band (1 Bark,
# Zwicker & Terhardt's rate) around each of 98 centres 0.25 Bark apart, spread with the eq.-22 function of Valimaki, Pekonen &
# Nam (2012) less the 10 dB tonal downshift (the largest masker counts, as in alias_audibility), floored at the ISO 389-7
# threshold in quiet. The error's power in the same critical band over that threshold is the frame's noise-to-mask ratio
# (NMR) in that band. Level: the reference's loudest tenth of frames (mean power) is played as a full-scale sine at 96 dB SPL
# (ALIAS_REF_SPL, Clay's design level), but raised by at most MUSIC_LIFT_MAX_DB (30 dB) over the render's own level at that
# design level (full scale = 96 dB SPL). (2026-12-01, the lead's ruling) No realistic listener raises a guitar track by more
# than about 30 dB to hear it; the cap is continuous in the render's level (no knob edge) and replaces alias_music's skip of
# "muted" settings (a gain knob under 1), so reference_check and alias_music share one rule. Before it, a near-mute render
# (Hanwell's Gain 0, -63 LUFS) was raised +59.5 dB and its error judged against the threshold in quiet at that level.
# Audibility is integrated over 200 ms (Zwicker & Fastl's temporal integration of
# loudness: a moving mean of the NMR's power ratio over 9 frames, per band). The result is the worst such 200 ms NMR in any band.
# Calibration (selftest and amp_sanity's CHANGELOG):
#   (a) on steady tones, where the published line model applies, the two agree: a naive hard clipper against the same clipper
#       at 32x reads within 2 dB of alias_audibility's worst line (itself within 0.5 % of Valimaki et al.'s Table VIII), and on
#       the UH-20 (b7ed1cc) at its hot corners, 2637 Hz at 0.5 / 0.1 / 0.03, within 1.6 dB wherever either is over -15 dB;
#   (b) Clay's blind verdict (2026-11-29, headphones): the UH-20 b7ed1cc 8x engine against its 32x build, at Volume 10 +
#       Master 10, Drive 10 and Volume 10, on the puzzle lead's highest passage (55-77.5 s): "nothing clear enough that I can
#       hear that's detectable as a problem". Those read -26.2, -26.7 and -26.9 dB with gain and delay removed (their worst
#       bands the decimators' linear top-octave difference) and -41.4, -41.1 and -43.3 dB with the linear map removed too
#       (2026-12-01): inaudible, as he heard, either way. The pure-tone
#       stimulus read +12 to +38 dB at those corners: a sustained 2637 Hz at -6 dBFS is far harsher than playing (the passage's
#       loud 100 ms frames sit near -16 dBFS rms, and its notes decay).
MUSIC_N, MUSIC_HOP, MUSIC_WIN_S = 2048, 1024, 0.2
MUSIC_LIFT_MAX_DB, MUSIC_FS_SINE_POWER = 30.0, 0.5   # the level cap (block comment above); a full-scale sine's frame power here
MUSIC_ZC = np.arange(0.25, 24.6, 0.25)

def align_error(y, r, maxlag=64):
    """(error, delay in samples): y less g r(t - tau), the gain g and the fractional delay tau that best explain y (least
    squares; the integer lag by cross-correlation within +/-maxlag, then tau refined within a sample, by FFT phase). Only a
    delay and a gain are taken out: a general filter fitted from r would be ill-conditioned where r has no energy and can
    manufacture components r hardly has (a 63-tap fit made a steady tone's aliases 10 dB louder), and any linear difference
    left (the decimators' top octave) counts as error, which is the strict side"""
    from scipy.optimize import minimize_scalar
    y = np.asarray(y, float); r = np.asarray(r, float); n = min(len(y), len(r)); y, r = y[:n], r[:n]
    Y = np.fft.rfft(y); Rr = np.fft.rfft(r); w = 2 * np.pi * np.fft.rfftfreq(n)
    cc = np.fft.irfft(Y * np.conj(Rr), n); lags = np.r_[np.arange(0, maxlag + 1), np.arange(-maxlag, 0)]
    lag = int(lags[np.argmax(cc[lags])])
    def fit(tau):
        Rd = Rr * np.exp(-1j * w * tau); g = np.real(np.vdot(Rd, Y)) / max(np.real(np.vdot(Rd, Rd)), 1e-300)
        return np.sum(np.abs(Y - g * Rd) ** 2), g, Rd
    tau = minimize_scalar(lambda t: fit(t)[0], bounds=(lag - 1, lag + 1), method="bounded", options={"xatol": 1e-4}).x
    _, g, Rd = fit(tau); return np.fft.irfft(Y - g * Rd, n), float(tau)

def _cb_powers(S, fr):
    """per frame, the power in a critical band (+/-0.5 Bark) around each MUSIC_ZC centre (bins from 20 Hz)"""
    z = bark_zt(fr); S = np.where(fr[None, :] >= 20, S, 0.0); c = np.concatenate([np.zeros((len(S), 1)), np.cumsum(S, 1)], 1)
    lo = np.searchsorted(z, MUSIC_ZC - 0.5); hi = np.searchsorted(z, MUSIC_ZC + 0.5)
    return c[:, hi] - c[:, lo]

# (2026-12-01, ruled) the gate judges aliasing only. After align_error (gain and fractional delay), the best-fit linear
# time-invariant map from the aligned reference to the engine is removed too (lti_fit), and the masked NMR is judged on what
# is left: what no linear map explains, i.e. aliasing and distortion differences. Linear differences between the builds (the
# decimators' and DC blockers' responses, filter phase, sub-sample lag) are gated by the tone rule and PEAQ, not here.
# The map: Welch cross- and auto-spectra of the engine and the aligned reference over the whole excerpt (Hann segments of
# MUSIC_LTI_L samples, 2.9 Hz bins at 48 kHz, half overlap), each smoothed across frequency with a Hann kernel a third of an octave
# wide (at least +/- MUSIC_LTI_MINBINS bins), H = S_yr / S_rr, ridge-shrunk towards 1 by MUSIC_LTI_RIDGE x the largest smoothed
# S_rr (where the reference has no energy the map cannot be fitted, and the plain aligned difference is judged, as before). H is
# applied per judged frame (2048-sample Hann, the metric's own STFT, H sampled at its bins): E = Y - H R_aligned. Applied as a
# time-domain filter instead, a misfit between the reference's harmonics (the energy-weighted fit is piecewise there) rings
# acausally and lands in the quiet frames before onsets, where only the threshold in quiet masks it.
# Why it cannot absorb aliasing: |H| is clamped to +/- MUSIC_LTI_MAXDB (3 dB; the phase is free, so a sub-sample lag left at
# high frequencies by the single-delay alignment is removed). The fit can therefore remove at most a component 3 dB over the
# reference's own content in the same bin, and only one phase-locked to it over the whole excerpt. Aliasing on music is not
# (it is incoherent with the reference across segments, so it barely moves the fit). On a steady tone the reference's content
# at an alias frequency is the 32x build's own, far weaker alias (its folding lattice is a subset of the 8x one): without the
# clamp a per-bin fit divides one by the other (|H| 761 at a 1760 Hz tone's 502 Hz alias) and absorbs most of it (+30.7 dB
# instead of +39.4); with it, the tones read as before. Real build differences are far inside the clamp (Hanwell 8x vs 32x: -45 dB error at the band edges,
# -60 to -65 dB between), and a linear difference over 3 dB is a tone difference, gated by the tone rule (0.5 dB). The energy
# weighting across the third octave keeps the fit on the reference's strong components. lti=False gives the pre-2026-12-01
# measure.
MUSIC_LTI_L, MUSIC_LTI_OCT, MUSIC_LTI_MINBINS, MUSIC_LTI_RIDGE, MUSIC_LTI_MAXDB = 16384, 1 / 3, 3, 1e-12, 3.0

@lru_cache(maxsize=8)
def _lti_kernel(L, sr):
    """the frequency-smoothing matrix (sparse) for the LTI fit: row k a Hann window over bins, half-width a sixth of an octave at
    bin k's frequency (the kernel spans a third of an octave), at least MUSIC_LTI_MINBINS bins"""
    from scipy.sparse import csr_matrix
    nb = L // 2 + 1; fr = np.fft.rfftfreq(L, 1 / sr); hb = np.maximum(MUSIC_LTI_MINBINS, fr * (2 ** (MUSIC_LTI_OCT / 2) - 1) / fr[1])
    rows, cols, vals = [], [], []
    for k in range(nb):
        h = hb[k]; j = np.arange(max(0, int(np.ceil(k - h)) ), min(nb, int(np.floor(k + h)) + 1)); d = (j - k) / h
        wv = 0.5 * (1 + np.cos(np.pi * d)); m = wv > 0; rows.append(np.full(m.sum(), k)); cols.append(j[m]); vals.append(wv[m])
    return csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(nb, nb))

def lti_fit(y, ra, sr=48000):
    """the best-fit LTI map from ra (the aligned reference) to y (the comment above): (H, L), H on the rfft grid of L samples"""
    y = np.asarray(y, float); ra = np.asarray(ra, float); n = len(y); L = MUSIC_LTI_L
    while L > MUSIC_N and n < 4 * L: L //= 2
    hop = L // 2; w = np.hanning(L + 1)[:-1]
    Fy = np.fft.rfft(np.lib.stride_tricks.sliding_window_view(y, L)[::hop] * w, axis=1)
    Fr = np.fft.rfft(np.lib.stride_tricks.sliding_window_view(ra, L)[::hop] * w, axis=1)
    K = _lti_kernel(L, sr); sxy = K @ np.sum(Fy * np.conj(Fr), 0); sxx = K @ np.sum(np.abs(Fr) ** 2, 0)
    lam = MUSIC_LTI_RIDGE * max(float(sxx.max()), 1e-300); Hf = (sxy + lam) / (sxx + lam)
    g = 10 ** (MUSIC_LTI_MAXDB / 20); mag = np.abs(Hf); Hf = Hf * np.clip(mag, 1 / g, g) / np.maximum(mag, 1e-300)   # |H| within +/- MUSIC_LTI_MAXDB, any phase
    return Hf, L

def music_alias_nmr(y, r, sr=48000, spl=None, downshift=10.0, segments=None, e=None, lti=True, lift_max_db=None):
    """masked audibility of the engine's error on real playing (block comment above). y the engine's output, r the 32x
    reference's (same input and setting), mono. segments: [(name, s0, s1)] sample ranges judged separately (the level is set
    on the whole). lti: remove the best-fit linear map too (lti_fit; e must then be None). lift_max_db: the level cap
    (default MUSIC_LIFT_MAX_DB; a huge value gives the uncapped measure). Returns
    {"G": worst 200 ms NMR dB, "f": its band centre Hz, "t": its time s, "seg": segment name, "resid_db": the aligned error re
    the reference, "lti_resid_db": the error left after the linear map re the reference, "lift_db": the level raise over the
    design level (at most MUSIC_LIFT_MAX_DB), "lift_capped", "lag": samples, "per_seg": {name: G}}"""
    spl = ALIAS_REF_SPL if spl is None else spl
    if e is None: e, lag = align_error(y, r)
    else:
        if lti: raise ValueError("music_alias_nmr: lti needs y and r, not a precomputed error")
        lag = 0.0
    r = np.asarray(r, float)[:len(e)]; N, H = MUSIC_N, MUSIC_HOP; w = np.hanning(N); fr = np.fft.rfftfreq(N, 1 / sr)
    nf = (len(r) - N) // H
    if nf < 10: raise ValueError("music_alias_nmr needs at least ten frames")
    def spec(x):
        F = np.lib.stride_tricks.sliding_window_view(x, N)[::H][:nf] * w
        return 2 * np.abs(np.fft.rfft(F, axis=1)) ** 2 / (N * np.sum(w ** 2))
    resid = float(10 * np.log10(np.sum(e ** 2) / max(np.sum(r ** 2), 1e-300) + 1e-300)); R = spec(r)
    if lti:   # applied per frame (the frames judged), so a misfit cannot smear into the quiet frames before an onset
        yy = np.asarray(y, float)[:len(e)]; ra = yy - e   # the aligned reference g r(t - tau) = y - e
        Hf, L = lti_fit(yy, ra, sr); Hc = Hf[::L // N]
        def cspec(x): return np.fft.rfft(np.lib.stride_tricks.sliding_window_view(x, N)[::H][:nf] * w, axis=1)
        E = 2 * np.abs(cspec(yy) - Hc[None, :] * cspec(ra)) ** 2 / (N * np.sum(w ** 2))
        lti_resid = float(10 * np.log10(np.sum(E) / max(np.sum(R), 1e-300) + 1e-300))
    else: E = spec(e); lti_resid = None
    # loud frames = a full-scale sine's power (which reads 0.5 here, MUSIC_FS_SINE_POWER), raised at most MUSIC_LIFT_MAX_DB
    lmax = MUSIC_LIFT_MAX_DB if lift_max_db is None else lift_max_db
    loud = np.mean(np.sort(R.sum(1))[-max(1, nf // 10):]); sc_max = 10 ** (min(lmax, 300.0) / 10) / MUSIC_FS_SINE_POWER
    sc = min(1.0 / max(loud, 1e-300), sc_max); lift = float(10 * np.log10(sc * MUSIC_FS_SINE_POWER))
    Rb = 10 * np.log10(_cb_powers(R, fr) * sc + 1e-300) + spl; Eb = 10 * np.log10(_cb_powers(E, fr) * sc + 1e-300) + spl
    fc = np.interp(MUSIC_ZC, bark_zt(fr), fr); dz = MUSIC_ZC[None, :] - MUSIC_ZC[:, None]
    M = np.full(Rb.shape, -300.0)
    for j in range(len(MUSIC_ZC)):
        L = Rb[:, j:j + 1]; up = -27.0 + 0.37 * np.maximum(L - 40.0, 0.0)
        M = np.maximum(M, L - downshift + np.where(dz[j][None, :] >= 0, up, -27.0) * np.abs(dz[j][None, :]))
    M = np.maximum(M, tq_iso389_7(fc)[None, :])
    lin = 10 ** ((Eb - M) / 10); k = max(1, int(round(MUSIC_WIN_S * sr / H)))
    segs = segments or [("all", 0, len(r))]; out = {"resid_db": resid, "lti_resid_db": lti_resid, "lift_db": lift, "lift_capped": bool(sc >= sc_max), "lag": lag, "per_seg": {}, "G": -300.0}
    for nm, s0, s1 in segs:
        f0, f1 = max(0, s0 // H), min(nf, max(0, (s1 - N) // H))
        if f1 - f0 < k: continue
        c = np.cumsum(np.vstack([np.zeros((1, lin.shape[1])), lin[f0:f1]]), 0); mov = (c[k:] - c[:-k]) / k
        i, b = np.unravel_index(np.argmax(mov), mov.shape); G = float(10 * np.log10(mov[i, b] + 1e-300)); out["per_seg"][nm] = G
        if G > out["G"]: out.update(G=G, f=float(fc[b]), t=float((f0 + i) * H / sr), seg=nm)
    return out

def _naive_vs_os_clip(f0, a, sr=48000, g=8.0, os_=32, secs=2.0):
    """a hard clipper on a steady tone, sampled naively at sr and at os_ x (ideal FFT resampling there and back): (y, r)"""
    from scipy.signal import resample
    n = int(secs * sr); t = np.arange(n) / sr; x = a * np.sin(2 * np.pi * f0 * t)
    y = np.clip(g * x, -1, 1) / g; xu = resample(x, n * os_); r = resample(np.clip(g * xu, -1, 1) / g, n)
    return y, r

def music_alias_selftest(verbose=True):
    """(a) the music metric against the published-calibrated line model on steady tones (naive vs 32x hard clipper): within
    2 dB wherever either is over -15 dB; (b) a copy of the reference with a fractional delay and a gain change reads no error
    (under -30 dB): alignment is linear, not counted; (c) the same with white noise added at -20 dB re the reference rms reads
    higher than (b) by over 20 dB. Returns the number of failures."""
    fails = 0; sr = 48000
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    rows = []
    for f0, a in ((2637, 0.5), (1760, 0.3), (1318, 0.2), (880, 0.2), (2637, 0.15)):
        y, r = _naive_vs_os_clip(f0, a); m = music_alias_nmr(y[sr // 2:], r[sr // 2:], sr)
        la = alias_audibility(y, f0, sr); lw = max(la[b]["line"] for b, _, _ in ALIAS_BANDS if b != "above 20 kHz")
        rows.append((f0, a, lw, m["G"]))
    ok = all(abs(lw - G) <= 2.0 for _, _, lw, G in rows if max(lw, G) > -15)
    chk("music alias metric vs the line model (steady tones, hard clipper naive vs 32x)", ok, "; ".join(f"{f0} Hz at {a}: line {lw:+.1f}, music {G:+.1f} dB" for f0, a, lw, G in rows))
    from scipy.signal import butter, sosfiltfilt
    rng = np.random.default_rng(5); x = sosfiltfilt(butter(8, 16000, fs=sr, output="sos"), rng.normal(0, 0.1, 3 * sr))   # (guitar-like: little above 16 kHz)
    xd = 0.93 * np.real(np.fft.irfft(np.fft.rfft(x) * np.exp(-2j * np.pi * np.fft.rfftfreq(len(x)) * 3.37), len(x)))
    m0 = music_alias_nmr(xd, x, sr); m1 = music_alias_nmr(xd + rng.normal(0, 0.1 * np.std(x), len(x)), x, sr)
    chk("alignment is not counted", m0["G"] < -30 and m1["G"] > m0["G"] + 20, f"16 kHz band-limited noise, 3.37-sample delay, gain 0.93: {m0['G']:+.1f} dB (resid {m0['resid_db']:.1f}); with white noise at -20 dB re it {m1['G']:+.1f} dB")
    fails += music_lti_selftest(verbose) + music_lift_selftest(verbose)
    return fails

def music_lift_selftest(verbose=True):
    """(2026-12-01, the lead's ruling) the level raise is capped at MUSIC_LIFT_MAX_DB. (g) a full-scale sine is raised 0 dB (the
    design level's reference point); (h) aliasing on _verb_phrase (a naive hard clipper against the same at 32x, gain 256, peak
    0.5) reads the same at 0, -10 and -20 dB (under the cap), never higher as the level falls, and PASSes at -80 dB, where the
    uncapped measure reads as at 0 dB (FAIL); (i) a silent 32x render is judged, not skipped: the engine's noise at -60 dBFS
    FAILs, at -160 dBFS PASSes, both finite. Returns the number of failures."""
    from scipy.signal import resample
    fails = 0; sr = 48000
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    t = np.arange(3 * sr) / sr; xs = np.sin(2 * np.pi * 997 * t)
    m = music_alias_nmr(xs + 1e-9 * np.random.default_rng(0).normal(0, 1, len(xs)), xs, sr)
    chk("a full-scale sine is played at the design level", abs(m["lift_db"]) < 0.01 and not m["lift_capped"], f"raised {m['lift_db']:+.3f} dB")
    x = _verb_phrase(sr); g = 256; y = np.clip(g * x, -1, 1) / 2; r = resample(np.clip(g * resample(x, len(x) * 32), -1, 1), len(x)) / 2
    rows = [(d,) + tuple((lambda m: (m["G"], m["lift_db"]))(music_alias_nmr(10 ** (d / 20) * y, 10 ** (d / 20) * r, sr))) for d in (0, -10, -20, -40, -60, -80)]
    unc = music_alias_nmr(10 ** (-80 / 20) * y, 10 ** (-80 / 20) * r, sr, lift_max_db=1e9)["G"]
    G = [a for _, a, _ in rows]
    ok = max(G[:3]) - min(G[:3]) <= 0.05 and all(b <= a + 0.05 for a, b in zip(G, G[1:])) and G[0] > 0 and G[-1] < 0 and unc > 0
    chk("the level raise capped at 30 dB", ok, "; ".join(f"{d} dB: {a:+.2f} (raised {l:+.1f})" for d, a, l in rows) + f"; uncapped at -80 dB {unc:+.2f}")
    rng = np.random.default_rng(0); z = np.zeros(4 * sr)
    a = music_alias_nmr(10 ** (-60 / 20) * rng.normal(0, 1, len(z)), z, sr)["G"]; b = music_alias_nmr(10 ** (-160 / 20) * rng.normal(0, 1, len(z)), z, sr)["G"]
    chk("a silent 32x render is judged (no silent pass)", np.isfinite(a) and np.isfinite(b) and a > 0 and b < 0, f"engine noise at -60 dBFS {a:+.1f} dB, at -160 dBFS {b:+.1f} dB")
    return fails

def _verb_phrase(sr=48000):
    """the self-test phrase (_guitarish) with a plate-like tail (exponential noise, RT60 2 s, low-passed at 5 kHz, 30 % mix) and
    2.5 s of tail after the playing stops, peak 0.5"""
    from scipy.signal import butter, sosfilt, fftconvolve
    rng = np.random.default_rng(3); v = _guitarish(sr); n = int(2.4 * sr)
    ir = sosfilt(butter(1, 5000, fs=sr, output="sos"), rng.normal(0, 1, n) * np.exp(-6.9 * np.arange(n) / (2.0 * sr)))
    ir *= 0.3 / np.sqrt(np.sum(ir ** 2)); v = np.concatenate([v, np.zeros(int(2.5 * sr))]); v = v + fftconvolve(v, ir)[:len(v)]
    return 0.5 * v / np.abs(v).max()

def music_lti_selftest(verbose=True):
    """(2026-12-01) the music gate judges aliasing only (lti_fit). On _verb_phrase, against the gain-and-delay-only measure:
    (d) build-sized linear differences with a 0.68-sample lag (a first-order allpass at 3.0 against 3.3 kHz; a 2nd-order high-pass
        at 25 against 20 Hz) FAIL the old measure (over 0 dB, in the tail where the threshold drops) and read under -10 dB now;
    (e) aliasing (a naive hard clipper against the same at 32x, gain 256) reads within 0.5 dB of the old measure and still FAILs,
        alone and with the allpass difference on top;
    (f) steady tones (the line-model cases) read within 0.5 dB of the old measure: the |H| clamp. Unclamped, the fit divides the
        1760 Hz tone's 502 Hz alias by the 32x build's own (|H| 761) and it reads +30.7 dB instead of +39.4.
    Returns the number of failures."""
    from scipy.signal import butter, sosfilt, lfilter, resample
    fails = 0; sr = 48000
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    def fdelay(v, d): return np.real(np.fft.irfft(np.fft.rfft(v) * np.exp(-2j * np.pi * np.fft.rfftfreq(len(v)) * d), len(v)))
    def ap1(v, fc): c = (np.tan(np.pi * fc / sr) - 1) / (np.tan(np.pi * fc / sr) + 1); return lfilter([c, 1], [1, c], v)
    def hp(v, fc): return sosfilt(butter(2, fc, "hp", fs=sr, output="sos"), v)
    def both(y, r): return music_alias_nmr(y, r, sr, lti=False)["G"], music_alias_nmr(y, r, sr)["G"]
    x = _verb_phrase(sr)
    for nm, y, r in (("allpass 3.0 vs 3.3 kHz + 0.68 sample", fdelay(ap1(x, 3000), 0.68), ap1(x, 3300)),
                     ("high-pass 25 vs 20 Hz + 0.68 sample", fdelay(hp(x, 25), 0.68), hp(x, 20))):
        o, n = both(y, r); chk(f"linear difference not counted ({nm})", o > 0 and n < -10, f"gain and delay only {o:+.1f} dB (FAIL), LTI removed {n:+.1f} dB")
    g = 256; yc = np.clip(g * x, -1, 1) / g; rc_ = resample(np.clip(g * resample(x, len(x) * 32), -1, 1) / g, len(x))
    o, n = both(yc, rc_); chk("aliasing still counted (naive vs 32x hard clipper, gain 256)", o > 0 and n > 0 and abs(n - o) <= 0.5, f"gain and delay only {o:+.1f} dB, LTI removed {n:+.1f} dB")
    o2, n2 = both(fdelay(ap1(yc, 3000), 0.68), ap1(rc_, 3300))
    chk("aliasing under a linear difference still counted", n2 > 0 and abs(n2 - n) <= 1.0, f"with the allpass difference and lag on top: gain and delay only {o2:+.1f} dB, LTI removed {n2:+.1f} dB (aliasing alone {n:+.1f})")
    rows = []
    for f0, a in ((2637, 0.5), (1760, 0.3), (1318, 0.2), (880, 0.2), (2637, 0.15)):
        y, r = _naive_vs_os_clip(f0, a); rows.append((f0, a) + both(y[sr // 2:], r[sr // 2:]))
    chk("steady-tone aliases not absorbed (the |H| clamp)", all(abs(n - o) <= 0.5 for _, _, o, n in rows), "; ".join(f"{f0} Hz at {a}: {o:+.1f} -> {n:+.1f}" for f0, a, o, n in rows))
    return fails

# ------------------------------------------------------------------ validation
def _guitarish(sr=48000, dur=4.0, seed=1):
    """a test phrase for the self-test: plucked-string-like decaying harmonic notes and a two-note chord"""
    rng = np.random.default_rng(seed); t = np.arange(int(0.5 * sr)) / sr; out = []
    for f in (110, 165, 220, 330, 147, 196, 247):
        n = sum((0.7 ** k) * np.sin(2 * np.pi * f * (k + 1) * t + rng.uniform(0, 6.28)) for k in range(8))
        out.append(n * np.exp(-t * 3) * np.minimum(1, t / 0.003))
    t2 = np.arange(int(1.0 * sr)) / sr
    ch = sum(sum((0.7 ** k) * np.sin(2 * np.pi * f * (k + 1) * t2) for k in range(6)) for f in (110, 165))
    out.append(ch * np.exp(-t2 * 1.5) * np.minimum(1, t2 / 0.003))
    x = np.concatenate(out); return 0.5 * x / np.abs(x).max()

def selftest(verbose=True):
    """Known cases. Returns the number of failures.
    1. tanh(g x)/tanh(g) at rising drive g: Rnonlin falls and pdl_db rises monotonically (Tan et al. 2003/2004: ratings fall
       steadily with the drive of a soft clipper).
    2. hard clip vs soft clip at equal THD (on a 196 Hz sine, at 4 % and 25 % THD): the hard clipper has the lower Rnonlin
       (heard as more distorted), the higher Gm, flatter tops and is sharper (Geddes & Lee 2003: higher-order products are
       more audible; Tan, Moore & Zacharov 2003: THD does not rank clipping types the way listeners do). The high-harmonic
       share is reported, not ranked: at 4 % THD the hard clipper's is 22 dB higher, but at 25 % a soft clipper driven that
       hard is nearly square and its share is the higher (-9.2 vs -11.2 dB).
    3. Gm of x + x^3 against the closed form sqrt(36 * (1/3 - 2/pi^2)) = 2.166 (the integral of cos^2(pi x/2) (6x)^2).
    4. calibration points: 1 kHz tone at 40 dB = 1 sone, 1 kHz critical-band noise at 60 dB = 1 acum (DIN and Aures), and
       1 kHz at 60 dB, 100 % AM at 70 Hz = 1 asper; and sharpness rises for a 4 kHz band against 1 kHz (Zwicker & Fastl:
       about 3.3 acum at 4 kHz... our model is reported, the check is only the direction and > 2 acum).
    5. loudness: the same signal 6 dB up reads 6.0 LU louder."""
    _calibrate(); _calibrate_rough(); fails = 0; sr = 48000
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    x = _guitarish()
    # 1
    gs = [0.5, 1, 2, 4, 8, 16]; Rs = [rnonlin(x, np.tanh(g * x) / np.tanh(g)) for g in gs]
    pd = [pdl_db(r) for r in Rs]
    chk("tanh drive", all(b < a for a, b in zip(Rs, Rs[1:])) and all(b > a for a, b in zip(pd, pd[1:])),
        "Rnonlin " + " ".join(f"{r:.3f}" for r in Rs) + " / pdl " + " ".join(f"{p:.1f}" for p in pd) + f" dB at drive {gs}")
    # 2: equal THD, on the 196 Hz sine the THD is matched on (a steady tone: both clippers see the same level distribution; a
    # decaying phrase or a chord would let the soft clipper's high gain distort the quiet parts too, a level-distribution effect)
    s = 0.5 * np.sin(2 * np.pi * 196 * np.arange(int(2 * sr)) / sr)
    soft = lambda v, g: np.tanh(g * v) / g
    hard = lambda v, c: np.clip(v, -c, c)
    for gsoft in (1.5, 6.0):
        target = thd_db(soft(s, gsoft), 196); lo, hi = 0.01, 0.5
        for _ in range(50):
            c = 0.5 * (lo + hi)
            if thd_db(hard(s, c), 196) > target: lo = c
            else: hi = c
        ch_ = 0.5 * (lo + hi); ys, yh = soft(s, gsoft), hard(s, ch_)
        Rs_, Rh_ = rnonlin(s, ys), rnonlin(s, yh)
        hs, hh = high_harmonic_db(ys, 196), high_harmonic_db(yh, 196)
        fs_, fh = flat_top(ys, 196), flat_top(yh, 196)
        ss, sh = sharpness(ys), sharpness(yh)
        gms = gedlee_gm(lambda v: soft(v * 0.5, gsoft) / 0.5); gmh = gedlee_gm(lambda v: hard(v * 0.5, ch_) / 0.5)
        chk(f"hard vs soft at equal THD ({target:.0f} dB)", Rh_ < Rs_ and sh > ss and gmh > gms and fh > fs_,
            f"THD {target:.1f} / {thd_db(yh, 196):.1f} dB; Rnonlin soft {Rs_:.3f} hard {Rh_:.3f} (pdl {pdl_db(Rs_):.1f} / {pdl_db(Rh_):.1f} dB); "
            f"high harmonics {hs:.1f} / {hh:.1f} dB; flat top {fs_:.3f} / {fh:.3f}; sharpness {ss:.3f} / {sh:.3f} acum; Gm {gms:.1f} / {gmh:.1f}")
    # 3
    gm = gedlee_gm(lambda v: v + v ** 3); want = np.sqrt(36 * (1 / 3 - 2 / np.pi ** 2))
    chk("Gm of x + x^3", abs(gm - want) < 0.01, f"{gm:.3f} (closed form {want:.3f})")
    # 4
    n40 = total_loudness(specific_loudness(_tone(1000, 40))).mean(); n80 = total_loudness(specific_loudness(_tone(1000, 80))).mean()
    chk("loudness calibration", abs(n40 - 1) < 0.02 and 13 < n80 < 19, f"1 kHz 40 dB = {n40:.2f} sone, 80 dB = {n80:.1f} sone (Zwicker: 16)")
    s1 = sharpness(_cb_noise(920, 1080, 60), level_set=False); s4 = sharpness(_cb_noise(3700, 4400, 60), level_set=False)
    sa = sharpness(_cb_noise(920, 1080, 60), level_set=False, kind="aures")
    chk("sharpness calibration", abs(s1 - 1) < 0.02 and abs(sa - 1) < 0.02 and s4 > 2.0, f"1 kHz CB noise {s1:.2f} acum (Aures {sa:.2f}), 4 kHz {s4:.2f} acum")
    t = np.arange(sr) / sr
    am = 10 ** ((60 - FS_SINE_SPL) / 20) * (1 + np.cos(2 * np.pi * 70 * t)) * np.sin(2 * np.pi * 1000 * t) / np.sqrt(1.5)
    am4 = 10 ** ((60 - FS_SINE_SPL) / 20) * (1 + np.cos(2 * np.pi * 4 * t)) * np.sin(2 * np.pi * 1000 * t) / np.sqrt(1.5)
    r70 = roughness(am, level_set=False); r4 = roughness(am4, level_set=False); r0 = roughness(_tone(1000, 60), level_set=False)
    chk("roughness calibration", abs(r70 - 1) < 0.02 and r4 < 0.3 and r0 < 0.05, f"70 Hz AM {r70:.2f} asper, 4 Hz AM {r4:.2f}, pure tone {r0:.3f}")
    # 5
    chk("BS.1770", abs((lufs(2 * x) - lufs(x)) - 6.02) < 0.05, f"+6.02 dB reads {lufs(2 * x) - lufs(x):+.2f} LU")
    # 6 (2026-11-28) the masked-aliasing model's calibration points
    fails += alias_model_selftest(verbose)
    # 7 (2026-11-29) the real-playing aliasing metric
    fails += music_alias_selftest(verbose)
    return fails

if __name__ == "__main__":
    import sys
    if "--calibrate" in sys.argv:
        _calibrate(); calibrate_texture(); sys.exit(0)
    if "--selftest" in sys.argv:
        f = selftest(); print(f"perceptual selftest: {f} failed"); sys.exit(f)
    print(__doc__)
