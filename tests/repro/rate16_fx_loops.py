"""the 16 kHz row (2026-12-13): the effects' feedback loops at their tops (chorus feedback 9.9, echo 20 ms with repeats 10, Age 10,
the pedal at 10; the suite's rates_all "random 1" under a Clip-only spec) rendered at 16 kHz against 48 kHz on the same
band-limited input, as the suite's rates_all judges a low rate: the worst third octave (60 Hz - 6.4 kHz) against the row's
natural spread (44.1 vs 48, 88.2 vs 96 kHz) plus the spec's rate_low_band_allowance_db. 2.2.0 ran the effects at 32 kHz for a
16 kHz host (1.9 dB, over 1.7); 2.2 runs them at 44.1 kHz or more. Also 8 and 11.025 kHz. Until the suite's rates_cases hook is
vendored, this is where the strict table cites it from.
python3 tests/repro/rate16_fx_loops.py [build/rindu_cli]"""
import sys, os, json, numpy as np
from scipy.signal import resample_poly
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.dirname(os.path.dirname(here)); sys.path.insert(0, os.path.join(root, "tools"))
import amp_sanity as A
cli = sys.argv[1] if len(sys.argv) > 1 else os.path.join(root, "build/rindu_cli")
amp = A.Amp(json.load(open(os.path.join(root, "tests/sanity/rindu.json"))), cli)
kn = {"clip": 1.7, "chorus": 3.5, "echo": 9.0, "reverb": 0, "swell": 0, "rate": 1.5, "chfb": 9.9, "time": 20.0, "repeats": 10.0, "age": 10.0,
      "decay": 8.8, "shimmer": 10.0, "drive": 10.0, "fuzz": 0, "level": 7.6}
alw = float(amp.s["rate_low_band_allowance_db"]); clip = A.guitar_di()[:int(6 * A.SR)]; cs = A.third_octaves(clip)[0]; n_bad = 0
for sr, (u, d) in ((8000, (1, 6)), (11025, (147, 640)), (16000, (1, 3))):
    x = resample_poly(clip, u, d); xb = resample_poly(x, d, u)[:len(clip)]
    y = amp.render(x, kn, sr=sr, keep_channels=True); fin = bool(np.all(np.isfinite(y)))
    y = resample_poly(y, d, u, axis=0)[:len(clip)]
    r = {48000: amp.render(xb, kn, keep_channels=True)[:len(clip)]}
    for r2, (u2, d2) in ((44100, (147, 160)), (88200, (147, 80)), (96000, (2, 1))):
        r[r2] = resample_poly(amp.render(resample_poly(xb, u2, d2), kn, sr=r2, keep_channels=True), d2, u2, axis=0)[:len(clip)]
    bl = (cs >= 60) & (cs <= 0.4 * sr); out = []
    for c in range(y.shape[1]):
        T = lambda v: A.third_octaves(v)[1][bl]
        bd = float(np.max(np.abs(T(y[:, c]) - T(r[48000][:, c]))))
        sb = max(float(np.max(np.abs(T(r[44100][:, c]) - T(r[48000][:, c])))), float(np.max(np.abs(T(r[88200][:, c]) - T(r[96000][:, c])))))
        ok = fin and bd <= sb + alw; n_bad += not ok
        out.append(f"ch{c + 1} {'PASS' if ok else 'FAIL'} worst band {bd:.2f} dB (limit {sb:.2f} + {alw:g})")
    print(f"{sr / 1000:g} kHz (finite {fin}): " + "; ".join(out))
print(f"fx loops at their tops: {n_bad} FAIL of 6 (all-band worst, not the suite's audible-band mask: stricter)")
sys.exit(1 if n_bad else 0)
