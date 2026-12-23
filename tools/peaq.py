#!/usr/bin/env python3
"""peaq: ITU-R BS.1387 PEAQ, the basic version (FFT ear model, 11 model output variables, the neural network to an
objective difference grade), in numpy. Written for the amp-sanity suite (2026-11-28) to judge whether two near-identical
renders (an optimized engine against the reference engine) differ audibly: reference_check.py gates on its ODG and Total NMR
alongside the third-octave tolerance. Rnonlin and GedLee measure distortion, not the audibility of a difference; PEAQ was
made for exactly that question (a codec's output against its input).

    odg, movs = peaq.basic(ref, test)            # 48 kHz, mono, time-aligned, the same length; full scale = 1.0
    peaq.py --selftest                           # the known cases below

The implementation follows BS.1387-1 (2001) section 2 (FFT ear model, pre-processing of excitation patterns, the basic
MOVs) and P. Kabal, "An examination and interpretation of ITU-R BS.1387: Perceptual evaluation of audio quality" (McGill,
2002/2003), with GstPEAQ (M. Holters, HSU Hamburg, LGPL) consulted for its constants and conformance choices. Its numbers
(the neural network's weights and scalings, the ear model's constants) are the standard's.

Three departures, each because the A/B of two renders of one guitar part is not what PEAQ was trained on:
  - the test is first scaled by its least-squares gain onto the reference (match_gain): a level difference is the loudness
    gate's to judge, and BS.1387's error-harmonic-structure MOV reads any constant level offset as maximal structure;
  - EHS takes the correlation's mean out before its window (Kabal 2003, section 4.7, calls this the reasonable order;
    BS.1387 and GstPEAQ window first, so a smooth spectral tilt, i.e. any EQ difference, reads as harmonic structure);
  - the bandwidth MOVs need a reference wider than 8.1 kHz (bin 346); a cab's output never is, and an undefined MOV would
    put the network far outside its training range, so they are set to the training maximum (no bandwidth lost).
What is simplified, and why it does not matter for an A/B of two renders of the same input:
  - one channel (the amps are mono until their effects, and reference_check compares each channel on its own);
  - the data boundary is found on the reference and the test together (5 consecutive samples summing to 200/32768);
  - frames under the energy threshold are kept while later frames follow and dropped at the end (GstPEAQ's "tentative"
    accumulation).

Calibration (selftest(), documented there): identical signals give ODG +0.219; ODG falls monotonically as white noise is added
at falling SNR; a 1 dB boost of 16-20 kHz, which Clay heard in a blind A/B of Hanwell's optimized engine (2026-11-28), registers
only weakly (ODG -0.09, Total NMR -36 dB: the ear model barely weights the top octave); a 0.1 dB gain change does not.
FOR NEAR-IDENTICAL SIGNALS USE Total NMR AND RelDistFrames, NOT THE ODG: the modulation-difference MOVs are relative to the
reference's own modulation (AvgModDiff2's offset is 0.01), so a -90 dB difference on a held note reads AvgModDiff2 5.6 and moves
the network; engine A/Bs at Total NMR -56 dB read ODG drops of 0.1-2.3 (reference_check, Hanwell, 2026-11-28).
"""
import numpy as np

FS = 48000
N = 2048
HOP = 1024
NB = 109                   # bands (basic version: dz = 0.25)
GAMMA = 0.84971762641205
PLAYBACK_DB = 92.0         # a full-scale sine at 92 dB SPL (BS.1387's default)
LOUDNESS_SCALE = 1.07664   # FFT ear model

def _bands():
    dz = 27.0 / (NB - 1); zL = 7 * np.arcsinh(80 / 650); zU = 7 * np.arcsinh(18000 / 650)
    zl = zL + np.arange(NB) * dz; zu = np.minimum(zU, zL + (np.arange(NB) + 1) * dz); zc = (zl + zu) / 2
    return dz, 650 * np.sinh(zl / 7), 650 * np.sinh(zu / 7), 650 * np.sinh(zc / 7)

DZ, FL, FU, FC = _bands()

def _band_matrix():
    """the bin -> band grouping as a matrix (BS.1387 2.1.5: the edge bins weighted by the part of their width in the band)"""
    M = np.zeros((NB, N // 2 + 1)); df = FS / N
    for b in range(NB):
        lo, hi = int(round(FL[b] / df)), int(round(FU[b] / df))
        if lo == hi: M[b, lo] = (FU[b] - FL[b]) / df; continue
        M[b, lo] = (min(FU[b], (2 * lo + 1) / 2 * df) - FL[b]) / df
        M[b, hi] = (FU[b] - (2 * hi - 1) / 2 * df) / df
        M[b, lo + 1:hi] = 1.0
    return M

BANDM = _band_matrix()
_f = np.arange(N // 2 + 1) * FS / N
_fk = np.maximum(_f, 1.0) / 1000
EAR_W2 = (10 ** ((-0.6 * 3.64 * _fk ** -0.8 + 6.5 * np.exp(-0.6 * (_fk - 3.3) ** 2) - 1e-3 * _fk ** 3.6) / 20)) ** 2
EAR_W2[0] = 0.0
INTERNAL_NOISE = 10 ** (0.4 * 0.364 * (FC / 1000) ** -0.8)
E_THRES = 10 ** (0.364 * (FC / 1000) ** -0.8)
THR_INDEX = 10 ** (0.1 * (-2 - 2.05 * np.arctan(FC / 4000) - 0.75 * np.arctan((FC / 1600) ** 2)))
LOUD_FACTOR = LOUDNESS_SCALE * (E_THRES / (1e4 * THR_INDEX)) ** 0.23
MASK_DIFF = 10 ** (np.where(np.arange(NB) * DZ <= 12, 3.0, 0.25 * np.arange(NB) * DZ) / 10)
WINDOW = np.sqrt(8 / 3) * 0.5 * (1 - np.cos(2 * np.pi * np.arange(N) / (N - 1)))
LEVEL_FACTOR = 10 ** (PLAYBACK_DB / 10) / (8 / 3 * (GAMMA / 4 * (N - 1)) ** 2)

def _tc(tmin, t100):
    return np.exp(HOP / (-48000.0 * (tmin + 100.0 / FC * (t100 - tmin))))

A_EAR, A_LEV = _tc(0.008, 0.030), _tc(0.008, 0.05)
A_L = 10 ** (-2.7 * DZ)
A_UC = 10 ** ((-2.4 - 23 / FC) * DZ)
_idx = np.arange(NB)
G_IL = (1 - A_L ** (_idx + 1)) / (1 - A_L)
def _lower_matrix():
    # E2_low[i] = sum_{j >= i} aLe^(j - i) Ene[j]
    d = _idx[None, :] - _idx[:, None]; return np.where(d >= 0, (A_L ** 0.4) ** np.maximum(d, 0), 0.0)

_LOWM = _lower_matrix()

def _spread_raw(Pp):
    """BS.1387 2.1.7 spreading in the 0.4 power domain, frames x bands"""
    aUCE = A_UC[None, :] * Pp ** (0.2 * DZ)
    gIU = (1 - aUCE ** (NB - _idx[None, :])) / (1 - aUCE)
    En = Pp / (G_IL[None, :] + gIU - 1); Ene = En ** 0.4; aUe = aUCE ** 0.4
    # (2026-12-03, the UH-20 builder's finding) einsum, not a BLAS matmul: Accelerate's matmul raises spurious divide/overflow/
    # invalid FP flags on finite inputs (every run printed them, so a real FP fault would have been invisible); einsum gives the
    # same result (6e-16 relative) and warns only on a real fault
    low = np.einsum("fi,ji->fj", Ene, _LOWM)                           # includes each band's own Ene
    d = _idx[None, :] - _idx[:, None]                                  # [source i, target j]
    up = np.einsum("fi,fij->fj", Ene, np.where(d[None] > 0, aUe[:, :, None] ** np.maximum(d, 0)[None], 0.0))
    return (low + up) ** (1 / 0.4)

_SPREAD_NORM = _spread_raw(np.ones((1, NB)))[0]

def ear_model(x):
    """the FFT ear model on one signal: per frame the (unweighted) power spectrum, the weighted one, the unsmeared excitation
    E2, the excitation E (time-smeared), and whether the frame passes the energy threshold"""
    n = (len(x) - N) // HOP + 1
    fr = np.stack([x[i * HOP:i * HOP + N] for i in range(n)])
    X = np.fft.rfft(fr * WINDOW, axis=1); F = (np.abs(X) ** 2) * LEVEL_FACTOR
    Fw = F * EAR_W2
    Pp = np.maximum(Fw @ BANDM.T, 1e-12) + INTERNAL_NOISE
    E2 = _spread_raw(Pp) / _SPREAD_NORM
    E = np.empty_like(E2); filt = np.zeros(NB)
    for i in range(n):
        filt = A_EAR * filt + (1 - A_EAR) * E2[i]; E[i] = np.maximum(filt, E2[i])
    energy = np.sum(fr[:, N // 2:] ** 2, 1) >= 8000.0 / 32768 ** 2
    return dict(F=F, Fw=Fw, E2=E2, E=E, energy=energy)

def _loudness(E):
    return 24.0 / NB * np.sum(np.maximum(LOUD_FACTOR * ((1 - THR_INDEX + THR_INDEX * E / E_THRES) ** 0.23 - 1), 0), axis=-1)

def _boundary(x, y):
    """first and last frame holding 5 consecutive samples whose absolute sum reaches 200/32768 (in either signal)"""
    a = np.maximum(np.convolve(np.abs(x), np.ones(5), "valid"), np.convolve(np.abs(y), np.ones(5), "valid")) >= 200.0 / 32768
    idx = np.flatnonzero(a)
    if not len(idx): return 0, -1
    n = (len(x) - N) // HOP + 1
    first = max(0, min(n - 1, int(idx[0] // HOP) - 1)); last = min(n - 1, int((idx[-1] + 4) // HOP))
    return first, last

def basic(ref, test, detail=False, match_gain=True):
    """PEAQ basic version of test against ref (both 48 kHz, mono, aligned). Returns (ODG, MOVs dict)."""
    ref = np.asarray(ref, float); test = np.asarray(test, float); m = min(len(ref), len(test)); ref, test = ref[:m], test[:m]
    if match_gain: test = test * (np.dot(ref, test) / max(np.dot(test, test), 1e-300))   # least-squares gain onto the reference
    if m < N + HOP: raise ValueError("signal too short for PEAQ")
    R, T = ear_model(ref), ear_model(test); n = len(R["E"]); f0, f1 = _boundary(ref, test)
    # --- level and pattern adaptation (2.2.3), modulation (2.2.4), per frame
    Pr = np.zeros(NB); Pt = np.zeros(NB); num = np.zeros(NB); den = np.zeros(NB); Rr = np.zeros(NB); Rt = np.zeros(NB)
    m1 = np.minimum(_idx, NB // 36); m2 = np.minimum(NB - _idx - 1, NB // 25)
    prevR = np.zeros(NB); prevT = np.zeros(NB); dR = np.zeros(NB); dT = np.zeros(NB); lR = np.zeros(NB); lT = np.zeros(NB)
    deriv = FS / HOP
    rows = []
    loud_frame = None
    for i in range(n):
        Er, Et = R["E"][i], T["E"][i]
        Pr = A_LEV * Pr + (1 - A_LEV) * Er; Pt = A_LEV * Pt + (1 - A_LEV) * Et
        lc = (np.sum(np.sqrt(Pr * Pt)) / max(np.sum(Pt), 1e-300)) ** 2
        Er_c, Et_c = (Er / lc, Et) if lc > 1 else (Er, Et * lc)
        num = A_LEV * num + Et_c * Er_c; den = A_LEV * den + Er_c * Er_c
        ge = num >= den
        pa_r = np.where(ge, 1.0, num / np.maximum(den, 1e-300)); pa_t = np.where(ge, den / np.maximum(num, 1e-300), 1.0)
        cs_r = np.concatenate([[0], np.cumsum(pa_r)]); cs_t = np.concatenate([[0], np.cumsum(pa_t)])
        ra_r = (cs_r[_idx + m2 + 1] - cs_r[_idx - m1]) / (m1 + m2 + 1); ra_t = (cs_t[_idx + m2 + 1] - cs_t[_idx - m1]) / (m1 + m2 + 1)
        Rr = A_LEV * Rr + (1 - A_LEV) * ra_r; Rt = A_LEV * Rt + (1 - A_LEV) * ra_t
        EPr, EPt = Er_c * Rr, Et_c * Rt
        # modulation, on the unsmeared excitation
        LR, LT = R["E2"][i] ** 0.3, T["E2"][i] ** 0.3
        dR = A_LEV * dR + (1 - A_LEV) * deriv * np.abs(LR - prevR); dT = A_LEV * dT + (1 - A_LEV) * deriv * np.abs(LT - prevT)
        lR = A_LEV * lR + (1 - A_LEV) * LR; lT = A_LEV * lT + (1 - A_LEV) * LT; prevR, prevT = LR, LT
        modR, modT = dR / (1 + lR / 0.3), dT / (1 + lT / 0.3)
        if loud_frame is None and i >= f0 and _loudness(Er) > 0.1 and _loudness(Et) > 0.1: loud_frame = i
        rows.append((EPr, EPt, modR, modT, lR.copy()))
    # --- per-frame MOV values
    acc = {k: [] for k in ("bwr", "bwt", "nmr", "wmd", "adb", "ehs", "amd1", "amd2", "rnl", "mfpd", "rdf")}
    tent = []
    for i in range(f0, f1 + 1):
        EPr, EPt, modR, modT, lR = rows[i]; ok = bool(R["energy"][i] or T["energy"][i]); tent.append(not ok)
        Fr, Ft = R["F"][i], T["F"][i]
        # bandwidth (2.3.2)
        zt = Ft[921:1024].max(); a = np.flatnonzero(Fr[:921] > 10 * zt); bwr = int(a[-1]) + 1 if len(a) else 0
        a = np.flatnonzero(Ft[:bwr] >= 3.16227766016838 * zt); bwt = int(a[-1]) + 1 if len(a) else 0
        acc["bwr"].append((i, bwr if bwr > 346 else None)); acc["bwt"].append((i, bwt if bwr > 346 else None))
        # NMR (2.3.3)
        Fwr, Fwt = R["Fw"][i], T["Fw"][i]
        noise = np.maximum(Fwr - 2 * np.sqrt(Fwr * Fwt) + Fwt, 0) @ BANDM.T
        mask = R["E"][i] / MASK_DIFF; cur = noise / mask
        acc["nmr"].append((i, cur.mean())); acc["rdf"].append((i, 1.0 if cur.max() > 1.41253754462275 else 0.0))
        # modulation differences (2.3.4), after 0.5 s (24 frames)
        if i >= 24:
            diff = np.abs(modR - modT)
            md1 = 100.0 / NB * np.sum(diff / (1 + modR)); md2 = 100.0 / NB * np.sum(np.where(modT >= modR, 1.0, 0.1) * diff / (0.01 + modR))
            tw = np.sum(lR / (lR + 100 * INTERNAL_NOISE ** 0.3))
            acc["amd1"].append((i, md1, tw)); acc["amd2"].append((i, md2, tw)); acc["wmd"].append((i, md1))
        # noise loudness (2.3.5), from 3 frames after both signals reach 0.1 sone
        if loud_frame is not None and i - 3 >= loud_frame:
            sref = 0.15 * modR + 0.5; stest = 0.15 * modT + 0.5
            beta = np.exp(-1.5 * (EPt - EPr) / np.maximum(EPr, 1e-300))
            nl = 24.0 / NB * np.sum((INTERNAL_NOISE / stest) ** 0.23 * ((1 + np.maximum(stest * EPt - sref * EPr, 0) / (INTERNAL_NOISE + sref * EPr * beta)) ** 0.23 - 1))
            acc["rnl"].append((i, max(nl, 0.0)))
        # detection probability (2.3.6), on the excitations
        er, et = 10 * np.log10(R["E"][i]), 10 * np.log10(T["E"][i])
        L = 0.3 * np.maximum(er, et) + 0.7 * et
        s = np.where(L > 0, 5.95072 * (6.39468 / np.maximum(L, 1e-9)) ** 1.71332 + 9.01033e-11 * L ** 4 + 5.05622e-6 * L ** 3 - 0.00102438 * L * L + 0.0550197 * L - 0.198719, 1e30)
        e = er - et; b = np.where(er > et, 4.0, 6.0)
        pc = 1 - 0.5 ** ((np.abs(e) / s) ** b); qc = np.abs(np.trunc(e)) / s
        acc["mfpd"].append((i, pc.max())); acc["adb"].append((i, qc.sum() if pc.max() > 0.5 else None))
        # error harmonic structure (2.3.7)
        if ok:
            d = np.where((Fwr[:512] == 0) & (Fwt[:512] == 0), 0.0, np.log(np.maximum(Fwt[:512], 1e-300) / np.maximum(Fwr[:512], 1e-300)))
            c = np.correlate(d, d[:256], "valid")[:256]                       # c[l] = sum_k d[k] d[k + l], k < 256
            d0 = c[0]; dk = d0 + np.concatenate([[0.0], np.cumsum(d[256:511] ** 2 - d[:255] ** 2)])
            w = 0.81649658092773 * (1 - np.cos(2 * np.pi * np.arange(256) / 255)) / 256
            cc = c / np.sqrt(np.maximum(d0 * dk, 1e-300)); cc = (cc - cc.mean()) * w   # Kabal's order (see the docstring)
            C = np.fft.rfft(cc); P = np.abs(C) ** 2; ehs = 0.0; sp = P[0]
            for l in range(1, 129):
                if P[l] > sp and P[l] > ehs: ehs = P[l]
                sp = P[l]
            acc["ehs"].append((i, 1000 * ehs))
    # drop trailing frames under the energy threshold (tentative)
    last_ok = max([k for k, t in zip(range(f0, f1 + 1), tent) if not t], default=f0 - 1)
    keep = lambda lst: [r for r in lst if r[0] <= last_ok]
    for k in acc: acc[k] = keep(acc[k])
    avg = lambda v: float(np.mean(v)) if len(v) else 0.0
    bwr = [v for _, v in acc["bwr"] if v is not None]; bwt = [v for _, v in acc["bwt"] if v is not None]
    if not bwr: bwr, bwt = [AMAX[0]], [AMAX[1]]   # no frame over 8.1 kHz of bandwidth (a cab's output): undefined, set neutral
    nmr = [v for _, v in acc["nmr"]]
    w = [np.sqrt(v) for _, v in acc["wmd"]]
    wmd = float(np.sqrt(np.mean([(np.mean(w[k - 3:k + 1])) ** 4 for k in range(3, len(w))]))) if len(w) >= 4 else 0.0
    adb_frames = [v for _, v in acc["adb"] if v is not None]
    adb = (-0.5 if sum(adb_frames) == 0 else float(np.log10(sum(adb_frames) / len(adb_frames)))) if adb_frames else 0.0
    def wavg(lst): return float(sum(v * t for _, v, t in lst) / max(sum(t for _, _, t in lst), 1e-300)) if lst else 0.0
    fm = 0.0; mx = 0.0
    for _, v in acc["mfpd"]: fm = 0.9 * fm + 0.1 * v; mx = max(mx, fm)
    movs = {"BandwidthRefB": avg(bwr), "BandwidthTestB": avg(bwt), "TotalNMRB": float(10 * np.log10(max(np.mean(nmr), 1e-300))) if nmr else -100.0,
            "WinModDiff1B": wmd, "ADBB": adb, "EHSB": avg([v for _, v in acc["ehs"]]), "AvgModDiff1B": wavg(acc["amd1"]),
            "AvgModDiff2B": wavg(acc["amd2"]), "RmsNoiseLoudB": float(np.sqrt(np.mean([v * v for _, v in acc["rnl"]]))) if acc["rnl"] else 0.0,
            "MFPDB": mx, "RelDistFramesB": avg([v for _, v in acc["rdf"]])}
    return odg(movs), movs

AMIN = np.array([393.916656, 361.965332, -24.045116, 1.110661, -0.206623, 0.074318, 1.113683, 0.950345, 0.029985, 0.000101, 0.0])
AMAX = np.array([921, 881.131226, 16.212030, 107.137772, 2.886017, 13.933351, 63.257874, 1145.018555, 14.819740, 1.0, 1.0])
WX = np.array([[-0.502657, 0.436333, 1.219602], [4.307481, 3.246017, 1.123743], [4.984241, -2.211189, -0.192096],
               [0.051056, -1.762424, 4.331315], [2.321580, 1.789971, -0.754560], [-5.303901, -3.452257, -10.814982],
               [2.730991, -6.111805, 1.519223], [0.624950, -1.331523, -5.955151], [3.102889, 0.871260, -5.922878],
               [-1.051468, -0.939882, -0.142913], [-1.804679, -0.503610, -0.620456]])
WXB = np.array([-2.518254, 0.654841, -2.207228])
WY = np.array([-3.817048, 4.107138, 4.629582]); WYB = -0.307594
ORDER = ("BandwidthRefB", "BandwidthTestB", "TotalNMRB", "WinModDiff1B", "ADBB", "EHSB", "AvgModDiff1B", "AvgModDiff2B",
         "RmsNoiseLoudB", "MFPDB", "RelDistFramesB")

def odg(movs):
    """the basic version's neural network (BS.1387 Table 2/3 weights): distortion index, then ODG in [-3.98, 0.22]"""
    x = np.array([movs[k] for k in ORDER]); m = (x - AMIN) / (AMAX - AMIN)
    sig = lambda v: 1 / (1 + np.exp(-v)); di = WYB + np.dot(WY, sig(WXB + m @ WX))
    return float(-3.98 + 4.2 * sig(di))

def _spread_matmul(Pp):
    """the spreading as it was computed before 2026-12-03 (a BLAS matmul for the lower slope), for the self-test's comparison"""
    with np.errstate(all="ignore"):
        aUCE = A_UC[None, :] * Pp ** (0.2 * DZ); gIU = (1 - aUCE ** (NB - _idx[None, :])) / (1 - aUCE)
        Ene = (Pp / (G_IL[None, :] + gIU - 1)) ** 0.4; aUe = aUCE ** 0.4; low = Ene @ _LOWM.T; d = _idx[None, :] - _idx[:, None]
        up = np.einsum("fi,fij->fj", Ene, np.where(d[None] > 0, aUe[:, :, None] ** np.maximum(d, 0)[None], 0.0)); return (low + up) ** (1 / 0.4)

def selftest(verbose=True):
    """Known cases, on a guitar-like phrase through a cab-like band-pass (the signal reference_check compares):
    1. identical signals: ODG near the top of the scale (BS.1387's network gives about +0.17 to +0.2 for transparent items);
    2. white noise added at SNR 60, 40, 30, 20 dB: ODG falls monotonically and is under -2 at 20 dB;
    3. a 0.1 dB gain change: removed by the level adaptation, ODG within 0.1 of identical;
    4. a 1 dB boost of 16-20 kHz (the base-rate cab Clay heard in a blind A/B, 2026-11-28) on a signal with a full top
       octave (the cab off: the speaker signal): Total NMR rises above that of identical signals and ODG falls below identical."""
    from scipy.signal import butter, sosfilt
    rng = np.random.default_rng(3); sr = FS; t = np.arange(int(6 * sr)) / sr; x = np.zeros_like(t)
    for k, (f, t0) in enumerate([(196, 0), (247, 0.8), (294, 1.6), (392, 2.4), (330, 3.2), (220, 4.0)]):
        env = np.where(t >= t0, 0.4 + 0.6 * np.exp(-(t - t0) * 3.0), 0) * np.minimum(1, np.maximum(t - t0, 0) / 0.003)
        x += env * sum((0.6 ** h) * np.sin(2 * np.pi * f * (h + 1) * t + rng.uniform(0, 6)) for h in range(25) if f * (h + 1) < 22000)
    x = np.tanh(3 * x); x = 0.5 * x / np.abs(x).max()
    full = x + 1e-3 * rng.normal(size=len(x))
    cab = sosfilt(butter(2, [90, 5000], "bandpass", fs=sr, output="sos"), full); cab = 0.5 * cab / np.abs(cab).max()
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  PEAQ {name}: {detail}")
    with np.errstate(all="raise"):   # (2026-12-03) the spreading raises no FP flag on finite input (BLAS matmul did, spuriously)
        try: sp_ = _spread_raw(np.ones((1, NB))); spok = bool(np.all(np.isfinite(sp_))); sperr = ""
        except FloatingPointError as e: spok = False; sperr = str(e)
    chk("spreading without FP flags", spok, sperr or f"finite under np.errstate(all='raise'); matches the matrix product within {float(np.max(np.abs(sp_ - _spread_matmul(np.ones((1, NB)))) / np.abs(sp_))):.1e} relative")
    o0, m0 = basic(cab, cab)
    chk("identical", 0.0 < o0 <= 0.22, f"ODG {o0:+.3f}, Total NMR {m0['TotalNMRB']:.1f} dB")
    res = []
    for snr in (60, 40, 30, 20):
        n = rng.normal(size=len(cab)); n *= np.sqrt(np.mean(cab ** 2) / np.mean(n ** 2)) * 10 ** (-snr / 20)
        res.append((snr, *basic(cab, cab + n)))
    o = [r[1] for r in res]
    chk("added noise", all(b < a for a, b in zip(o, o[1:])) and o[-1] < -2.0, ", ".join(f"SNR {s} dB: ODG {v:+.2f} (NMR {m['TotalNMRB']:.1f})" for s, v, m in res))
    og, mg = basic(cab, cab * 10 ** (0.1 / 20))
    chk("0.1 dB gain", abs(og - o0) < 0.1, f"ODG {og:+.3f} (identical {o0:+.3f})")
    Y = np.fft.rfft(full); fr = np.fft.rfftfreq(len(full), 1 / sr); Y = Y * np.where((fr >= 16000) & (fr <= 20000), 10 ** (1 / 20), 1.0)
    hi = np.fft.irfft(Y, len(full)); oi, mi = basic(full, full); oh, mh = basic(full, hi)
    chk("1 dB at 16-20 kHz", mh["TotalNMRB"] > mi["TotalNMRB"] + 3 and oh < oi, f"ODG {oh:+.3f} (identical {oi:+.3f}), Total NMR {mh['TotalNMRB']:.1f} dB (identical {mi['TotalNMRB']:.1f})")
    return fails

if __name__ == "__main__":
    import sys
    if "--selftest" in sys.argv:
        f = selftest(); print(f"peaq selftest: {f} failed"); sys.exit(f)
    print(__doc__)
