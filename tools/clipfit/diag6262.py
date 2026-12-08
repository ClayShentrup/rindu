"""(builder 11) s6262 29: the Line held chord's third-octave spectra at Clip 0, c/2 and the cap; loudness raw and through the lead's
bright speaker band (2nd-order Butterworth high-pass 60 Hz, 4th-order low-pass 8 kHz)"""
import json, numpy as np, poscap as P, clip_refit3 as R, holdlaw as H, amp_sanity as A, clip_eval as CE
from scipy.signal import butter, sosfilt
SR = 48000
SOS = np.vstack([butter(2, 60, "highpass", fs=SR, output="sos"), butter(4, 8000, "lowpass", fs=SR, output="sos")])
def band(y): return sosfilt(SOS, y)
o = json.load(open("cert6262.json"))["s6262 29"]; ck = o["knobs"]; cap = o["cap"]
spec = json.load(open(R.SPEC)); spec['render_args'] = list(spec['render_args']) + ['cal_b', 'cal_g', 'cal_m']; amp = A.Amp(spec, "../bin/g17/rindu_cli"); PM = A._perceptual()
W_ = json.load(open("holdlaw.json")); x = [s for s in CE.stimuli(spec["clip_character"]) if s[0] == "held chord"][0][1]
def laws(c):
    if c == 0: return dict(ck, clip=0)
    p = R.point(ck, c); dg, dm = H.offsets(W_, ck, c); return dict(ck, clip=c, cal_b=round(p["b"], 6), cal_g=round(p["g"] + dg, 6), cal_m=round(p["m"] + dm, 6))
fc = 1000 * 2 ** (np.arange(-17, 14) / 3)
def thirds(y):
    Y = np.abs(np.fft.rfft(y * np.hanning(len(y)))) ** 2; f = np.fft.rfftfreq(len(y), 1 / SR)
    return np.array([10 * np.log10(Y[(f >= c * 2 ** (-1 / 6)) & (f < c * 2 ** (1 / 6))].sum() + 1e-30) for c in fc])
ys = {c: amp.render(x, laws(c), cab=False) for c in (0, cap / 2, cap)}
yc = {c: amp.render(x, laws(c)) for c in (0, cap / 2, cap)}
S0 = thirds(ys[0]); out = {"cap": cap}
for c in (cap / 2, cap):
    d = thirds(ys[c]) - S0; L = PM.loud_delta(PM.loudness(ys[c]), PM.loudness(ys[0])); Lb = PM.loud_delta(PM.loudness(band(ys[c])), PM.loudness(band(ys[0])))
    Lc = PM.loud_delta(PM.loudness(yc[c]), PM.loudness(yc[0]))
    print(f"c {c:.3f}: Line loudness {L:+.2f} LU, through the band {Lb:+.2f} LU, classic {Lc:+.2f} LU")
    print("   third-octave change (dB) at Line: " + " ".join(f"{int(f) if f < 1000 else str(round(f/1000,1))+'k'}:{v:+.1f}" for f, v in zip(fc, d)))
    out[str(c)] = {"lu": L, "lu_band": Lb, "lu_classic": Lc, "thirds": list(map(float, d))}
lev = S0 - S0.max(); print("   Clip 0 Line spectrum re its peak band (dB): " + " ".join(f"{int(f) if f < 1000 else str(round(f/1000,1))+'k'}:{v:.0f}" for f, v in zip(fc, lev)))
out["fc"] = list(map(float, fc)); out["S0"] = list(map(float, S0)); json.dump(out, open("diag6262.json", "w"), indent=1)
print("LUFS_GATE", getattr(PM, "LUFS_GATE", None))
for c in (0, cap / 2, cap):
    print(f"c {c:.3f}: Line (gated, ungated K) {PM.loudness(ys[c])}, band {PM.loudness(band(ys[c]))}, classic {PM.loudness(yc[c])}; Line peak {20*np.log10(np.abs(ys[c]).max()):.1f} dBFS")
    # 400 ms block loudness, as BS.1770's gate sees it
    from scipy.signal import lfilter
import inspect; print(inspect.getsource(PM.lufs)[:1500])
def thirds_rect(y): 
    Y = np.abs(np.fft.rfft(y)) ** 2; f = np.fft.rfftfreq(len(y), 1 / SR)
    return np.array([10 * np.log10(Y[(f >= c * 2 ** (-1 / 6)) & (f < c * 2 ** (1 / 6))].sum() + 1e-30) for c in fc])
segs = [(0, 0.3), (0.3, 1.0), (1.0, 3.0)]
for c in (cap,):
    print(f"time-resolved at the cap {c:.3f} (Line, rectangular windows):")
    for a, b in segs:
        i, j = int(a * SR), int(b * SR); d = thirds_rect(ys[c][i:j]) - thirds_rect(ys[0][i:j])
        e0 = 10 * np.log10(np.mean(ys[0][i:j] ** 2)); e1 = 10 * np.log10(np.mean(ys[c][i:j] ** 2))
        print(f"  {a:.1f}-{b:.1f} s: level {e0:.1f} -> {e1:.1f} dB ({e1 - e0:+.2f}); thirds: " + " ".join(f"{int(f) if f < 1000 else str(round(f/1000,1))+'k'}:{v:+.1f}" for f, v in zip(fc, d) if f >= 39 and f <= 12700))
    blk = int(0.4 * SR); hop = int(0.1 * SR)
    for nm, y in (("line", ys), ("classic", yc)):
        l0 = [10 * np.log10(np.mean(y[0][k:k + blk] ** 2) + 1e-30) for k in range(0, len(y[0]) - blk, hop)]; l1 = [10 * np.log10(np.mean(y[c][k:k + blk] ** 2) + 1e-30) for k in range(0, len(y[c]) - blk, hop)]
        print(f"  {nm} 400 ms blocks (dB, clip 0 / cap): " + " ".join(f"{a:.0f}/{b - a:+.1f}" for a, b in zip(l0, l1)))
