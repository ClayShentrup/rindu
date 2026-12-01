#!/usr/bin/env python3
"""pristine: the "pristine singing" measures for amp_sanity's pristine check (2026-11-29). Clay's brief for the UH-20: the
distorted voices keep the clean's pristine quality. The measures are the UH-20 builder's (studio-tools/handoffs/uh20-helpers/
pristine/pristine.py, coordinator-approved), copied here so the suite owns them; keep them in step with that file.

One stimulus (make(), 48 kHz mono, 37 s) is played by the amp and by each reference capture (a TONEX capture rendered in REAPER
at jfet-pre's input calibration: jfet-pre/targets/p_<tag>.wav). In order (s):
    0.5 + 2i   220 Hz stepped sines at -36 -30 -24 -18 -12 -6 dBFS (jfet-pre's protocol), 1.5 s each
    13.0       G major triad G3 B3 D4 (196, 246.94, 293.66 Hz), -30 dBFS per tone, 2 s;  15.5  the same at -18 dBFS
    18.0       82.41 Hz at -18 dBFS, 1.5 s;  20.0  329.63 Hz at -18 dBFS, 1.5 s;  22.0  82.41 + 659.26 Hz at -24 dBFS each, 2 s
    24.5       a 196 Hz pluck from -12 dBFS decaying 10 dB/s, 2.5 s
    27.5       jfet-pre's log sweep (sweep_ref.npy, 8 s) at -36 dBFS: the linear response, which undoes a capture's cab and mics
Every harmonic or intermodulation component is corrected by the linear response at its frequency re its fundamental's, so a
capture through a cab and an amp's AMP output compare like for like.

Measures (analyse(y) -> {name: dB or factor}; names as the spec's limit keys use them):
  P1 (220 Hz, at -24 and -12 dBFS)  thd_<L> = H2-H5 re H1; fizz_<L> = H8-H15 re H2-H5 (a square wave: -6.9 dB); h2h3_<L> = H2 re H3;
                                    rolloff_<L> = least-squares slope of H2..H15 in dB against log2(n) (a square's odd series: -6)
  P2 (the triad, chord30 / chord18) imd, hd, imd_hd, even (orders 2 and 4), odd (orders 3 and 5) re the fundamentals; spread =
                                    the intermodulation above 1 kHz re below; every component fitted at once by least squares,
                                    150 Hz - 3 kHz (the cab correction clamped to +/-12 dB)
  P3                                lows = THD(82 Hz) - THD(330 Hz) at -18 dBFS; thd82, thd330; sb82, sb165 = 659 Hz's sidebands at
                                    +/-82 and +/-165 Hz re 659 (the low string modulating the high one)
  P4 (the pluck)                    sustain = the input's decay rate over the output's (0.3-2.0 s; 1 = nothing added); thd_start =
                                    H2-H15 over the first 0.5 s; tail = H2-H15 over the last 0.5 s re the first (< 0: cleans up)
  compression_<L> (2026-11-29, the suite's, for the D10 ceiling): jfet-pre/lead_targets.py's "comp", the same way: the 220 Hz
                                    fundamental at each step (0.4-1.4 s into it, Hann window, the largest bin within +/-3 of 220 Hz),
                                    out minus in, relative to the -36 dBFS step (dB; 0 = linear, -29.5 = slo_punch54 at -6 dBFS)
"""
import os, numpy as np

SR = 48000; LV = [-36, -30, -24, -18, -12, -6]; TRIAD = [196.0, 246.94, 293.66]
SWEEP = "~/Documents/REAPER Media/studio-tools/jfet-pre/sweep_ref.npy"
REFS = "~/Documents/REAPER Media/studio-tools/jfet-pre/targets"
SEG = dict(chord30=(13.0, 2.0), chord18=(15.5, 2.0), e82=(18.0, 1.5), e330=(20.0, 1.5), mod=(22.0, 2.0), pluck=(24.5, 2.5), sweep=(27.5, 8.0))
DUR = 37.0

def _sweep(path=None):
    p = os.path.expanduser(path or SWEEP)
    if not os.path.exists(p): raise FileNotFoundError(f"the reference sweep {p} is not here")
    return np.load(p)

def sines(fr, amps, dur): t = np.arange(int(dur * SR)) / SR; return sum(a * np.sin(2 * np.pi * f * t) for f, a in zip(fr, amps))
def a(db): return 10 ** (db / 20)

def make(sweep=None):
    x = np.zeros(int(DUR * SR))
    def put(t0, s): i = int(t0 * SR); x[i:i + len(s)] += s
    for i, L in enumerate(LV): put(0.5 + 2 * i, sines([220], [a(L)], 1.5))
    put(13.0, sines(TRIAD, [a(-30)] * 3, 2.0)); put(15.5, sines(TRIAD, [a(-18)] * 3, 2.0))
    put(18.0, sines([82.41], [a(-18)], 1.5)); put(20.0, sines([329.63], [a(-18)], 1.5))
    put(22.0, sines([82.41, 659.26], [a(-24)] * 2, 2.0))
    t = np.arange(int(2.5 * SR)) / SR; put(24.5, a(-12) * 10 ** (-10 * t / 20) * np.sin(2 * np.pi * 196 * t))
    put(27.5, a(-36) * _sweep(sweep))
    return x.astype(np.float32)

def response(y, sweep=None):
    """linear response (dB) from the sweep segment, as a function of frequency (jfet-pre/lead_targets.py's frfun)"""
    x = _sweep(sweep); L = 8 / np.log(1000); t = np.arange(len(x)) / SR; inv = x[::-1] * np.exp(-t / L)
    seg = y[int(27.5 * SR) - 2400:int(37.0 * SR)]; N = 1 << int(np.ceil(np.log2(len(seg) + len(inv))))
    h = np.fft.irfft(np.fft.rfft(seg, N) * np.fft.rfft(inv, N), N); pk = np.argmax(np.abs(h)); lin = h[max(pk - 240, 0):pk + int(0.3 * SR)]
    H = np.fft.rfft(lin, 1 << 16); f = np.fft.rfftfreq(1 << 16, 1 / SR); m = 20 * np.log10(np.abs(H) + 1e-12)
    return lambda q: 10 * np.log10(np.mean(10 ** (m[(f > q * 2 ** (-1 / 12)) & (f < q * 2 ** (1 / 12))] / 10)))

def spectrum(y, t0, t1):
    s = y[int(t0 * SR):int(t1 * SR)]; S = np.abs(np.fft.rfft(s * np.blackman(len(s)))) ** 2; return np.fft.rfftfreq(len(s), 1 / SR), S
def comp(f, S, q, bw=3.0): m = np.abs(f - q) < bw; return S[m].sum() if m.any() else 1e-30
def db10(v): return 10 * np.log10(v + 1e-30)
def corc(fr, q): return 10 ** (-np.clip(fr(q) - fr(246.94), -12, 12) / 10)

def lstsq_chord(y, t0, t1, fmin=150.0, fmax=3000.0):
    """least-squares amplitudes of the triad's tones, harmonics (to fmax) and intermodulation products (orders 2-5, fmin..fmax)"""
    s = y[int(t0 * SR):int(t1 * SR)]; t = np.arange(len(s)) / SR; comps = {}
    for k in range(1, 40):
        for z in TRIAD:
            q = k * z
            if q < fmax: comps.setdefault(round(q, 3), ("fund" if k == 1 else "harm", k))
    for i in range(-5, 6):
        for j in range(-5, 6):
            for l in range(-5, 6):
                o = abs(i) + abs(j) + abs(l); q = abs(i * TRIAD[0] + j * TRIAD[1] + l * TRIAD[2])
                if 2 <= o <= 5 and fmin <= q < fmax and (i != 0) + (j != 0) + (l != 0) >= 2: comps.setdefault(round(q, 3), ("imd", o))
    fq = sorted(comps); keep = []
    for q in fq:
        if not keep or q - keep[-1] > 0.3: keep.append(q)
    M = np.concatenate([np.cos(2 * np.pi * np.outer(t, keep)), np.sin(2 * np.pi * np.outer(t, keep))], 1)
    c, *_ = np.linalg.lstsq(M, s - s.mean(), rcond=None); n = len(keep); pw = (c[:n] ** 2 + c[n:] ** 2) / 2
    out = dict(fund=[], harm=[], imd=[])
    for q, v in zip(keep, pw):
        kind, o = comps[q]
        if kind == "fund": out["fund"].append(v)
        elif kind == "harm": out["harm"].append((q, v))
        else: out["imd"].append((q, o, v))
    return out

def compression(y):
    """{L: dB} for the six 220 Hz steps, exactly as jfet-pre/lead_targets.py's steps() computes "comp" """
    out = []
    for i, L in enumerate(LV):
        t0 = 0.5 + i * 2.0; s = y[int((t0 + 0.4) * SR):int((t0 + 1.4) * SR)]
        S = np.abs(np.fft.rfft(s * np.hanning(len(s)))); f = np.fft.rfftfreq(len(s), 1 / SR); k = int(np.argmin(abs(f - 220)))
        out.append(20 * np.log10(S[k - 3:k + 4].max() + 1e-300))
    g0 = out[0] - LV[0]
    return {L: float(o - L - g0) for o, L in zip(out, LV)}

def analyse(y, sweep=None):
    """{measure name: value} (module docstring); y the render of make() (mono)"""
    y = np.asarray(y, float); fr = response(y, sweep); cor = lambda q, ref: 10 ** (-(fr(q) - fr(ref)) / 10)
    out = {}
    for i, L in enumerate(LV):
        t0 = 0.5 + 2 * i; f, S = spectrum(y, t0 + 0.4, t0 + 1.4); h1 = comp(f, S, 220)
        H = np.array([comp(f, S, 220 * k) * cor(220 * k, 220) / h1 for k in range(2, 16)]); hd = db10(H)
        sl = np.polyfit(np.log2(np.arange(2, 16)), hd, 1)[0]
        out.update({f"thd_{L}": db10(H[:4].sum()), f"fizz_{L}": db10(H[6:].sum() / H[:4].sum()), f"h2h3_{L}": hd[0] - hd[1], f"rolloff_{L}": sl})
    for nm in ("chord30", "chord18"):
        t0, d = SEG[nm]; r = lstsq_chord(y, t0 + 0.5, t0 + d)
        fund = sum(r["fund"]); hd = sum(v * corc(fr, q) for q, v in r["harm"]); by = {}
        for o in (2, 3, 4, 5): by[o] = sum(v * corc(fr, q) for q, oo, v in r["imd"] if oo == o)
        imd = sum(by.values()); hiq = sum(v * corc(fr, q) for q, oo, v in r["imd"] if q >= 1000); loq = sum(v * corc(fr, q) for q, oo, v in r["imd"] if q < 1000)
        out.update({f"imd_{nm}": db10(imd / fund), f"hd_{nm}": db10(hd / fund), f"imd_hd_{nm}": db10(imd / hd), f"even_{nm}": db10((by[2] + by[4]) / fund),
                    f"odd_{nm}": db10((by[3] + by[5]) / fund), f"spread_{nm}": db10(hiq / loq)})
    th = {}
    for nm, f0 in (("e82", 82.41), ("e330", 329.63)):
        t0, d = SEG[nm]; f, S = spectrum(y, t0 + 0.4, t0 + d); h1 = comp(f, S, f0)
        th[nm] = db10(sum(comp(f, S, f0 * k) * cor(f0 * k, f0) for k in range(2, 6)) / h1)
    t0, d = SEG["mod"]; f, S = spectrum(y, t0 + 0.5, t0 + d); c = comp(f, S, 659.26)
    sb = [db10(sum(comp(f, S, 659.26 + s * k * 82.41) * cor(659.26 + s * k * 82.41, 659.26) for s in (-1, 1)) / c) for k in (1, 2)]
    out.update(lows=th["e82"] - th["e330"], thd82=th["e82"], thd330=th["e330"], sb82=sb[0], sb165=sb[1])
    t0, d = SEG["pluck"]; s = y[int(t0 * SR):int((t0 + d) * SR)]; FL = 480
    e = 20 * np.log10(np.sqrt(np.convolve(s ** 2, np.ones(FL) / FL, "same"))[::FL] + 1e-12); te = np.arange(len(e)) * FL / SR
    m = (te > 0.3) & (te < 2.0); rate = np.polyfit(te[m], e[m], 1)[0]
    def thd_at(a0, a1):
        f, S = spectrum(y, t0 + a0, t0 + a1); h1 = comp(f, S, 196); return db10(sum(comp(f, S, 196 * k) * cor(196 * k, 196) for k in range(2, 16)) / h1)
    st = thd_at(0.0, 0.5)
    out.update(sustain=10 / -rate if rate < -1e-3 else 99.0, thd_start=st, tail=thd_at(1.5, 2.0) - st)
    out.update({f"compression_{L}": v for L, v in compression(y).items()})
    return {k: float(v) for k, v in out.items()}

MEASURES = None   # filled on first use: the names analyse() returns

def parse_key(k):
    """a spec limit key -> (measure, op): "P1_fizz_-12_max" -> ("fizz_-12", "max"); "P4_tail_max" -> ("tail", "max");
    "thd_-24_between" -> ("thd_-24", "between"); "sustain_max"; ops max | min | between. The P<n>_ prefix is optional. None if
    the key is not of this form or names no measure. compression keys with a "_db" suffix are refused (see check_limits)."""
    global MEASURES
    if MEASURES is None:
        MEASURES = set([f"{m}_{L}" for m in ("thd", "fizz", "h2h3", "rolloff", "compression") for L in LV]
                       + [f"{m}_{c}" for m in ("imd", "hd", "imd_hd", "even", "odd", "spread") for c in ("chord30", "chord18")]
                       + ["lows", "thd82", "thd330", "sb82", "sb165", "sustain", "thd_start", "tail"])
    s = k
    if len(s) > 3 and s[0] == "P" and s[1].isdigit() and s[2] == "_": s = s[3:]
    for op in ("between", "max", "min"):
        if s.endswith("_" + op):
            m = s[: -len(op) - 1]
            return (m, op) if m in MEASURES else None
    return None
