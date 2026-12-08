"""(builder 11, ruling 4) rates_all random 2 at 8 kHz: which band, which block. As t_rates_all: the 8 kHz render brought back to 48 kHz
against 48 kHz fed the same band-limited input; third octaves 60 Hz - 3.2 kHz, the masked bands only; ch1 and ch2"""
import sys, os, json, numpy as np
sys.path.insert(0, os.path.expanduser('~/rindu-v22/tools')); import amp_sanity as A
from scipy.signal import resample_poly
from concurrent.futures import ThreadPoolExecutor
spec = json.load(open(os.path.expanduser('~/rindu-v22/tests/sanity/rindu.json'))); amp = A.Amp(spec, sys.argv[1])
SR = A.SR; clip = A.guitar_di()[:int(6 * SR)]; u, d = 1, 6
K = {"volume": 7.0, "treble": 1.3, "bass": 10.0, "body": 10.0, "cut": 0.0, "master": 0.0, "glass": 5.9, "clip": 10.0, "sag": 5.1, "chorus": 1.7, "echo": 9.7, "reverb": 4.5, "swell": 0.7, "rate": 5.0, "chfb": 10.0, "time": 1000.0, "repeats": 0.0, "age": 0.0, "decay": 4.2, "shimmer": 9.8, "drive": 1.9, "fuzz": 4.6, "level": 1.4}
var = {"as is": {}, "chorus 0": {"chorus": 0}, "echo 0": {"echo": 0}, "reverb 0": {"reverb": 0}, "swell 0": {"swell": 0}, "shimmer 0": {"shimmer": 0}, "chfb 0": {"chfb": 0},
       "clip 0": {"clip": 0}, "drive 0": {"drive": 0}, "cabmode 0 (Line)": {"cabmode": 0}}
x = resample_poly(clip, u, d); xb = resample_poly(x, d, u)[:len(clip)]
cs = A.third_octaves(clip)[0]
def run(item):
    n, v = item; kn = dict(K, **v)
    y = resample_poly(amp.render(x, kn, sr=8000, keep_channels=True), d, u, axis=0)[:len(clip)]; r = amp.render(xb, kn, keep_channels=True)[:len(clip)]
    out = []
    for c in range(y.shape[1]):
        B48, By = A.third_octaves(r[:, c])[1], A.third_octaves(y[:, c])[1]; bl = (cs >= 60) & (cs <= 3200) & A.masked_bands(cs, B48, By)
        dd = By - B48; i = int(np.argmax(np.where(bl, np.abs(dd), -1)))
        out.append((c + 1, float(cs[i]), float(dd[i]), [(round(float(f)), round(float(q), 1)) for f, q, b in zip(cs, dd, bl) if b and abs(q) > 1.0]))
    return n, out
with ThreadPoolExecutor(4) as pool:
    for n, out in pool.map(run, var.items()):
        print(n, "; ".join(f"ch{c}: worst {f:.0f} Hz {q:+.1f} dB (bands over 1 dB: {b})" for c, f, q, b in out), flush=True)
