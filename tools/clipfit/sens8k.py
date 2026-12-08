import sys, os, json, numpy as np
sys.path.insert(0, os.path.expanduser('~/rindu-v22/tools')); import amp_sanity as A
from scipy.signal import resample_poly
spec = json.load(open(os.path.expanduser('~/rindu-v22/tests/sanity/rindu.json'))); amp = A.Amp(spec, sys.argv[1])
SR = A.SR; clip = A.guitar_di()[:int(6 * SR)]
K = {"volume": 7.0, "treble": 1.3, "bass": 10.0, "body": 10.0, "cut": 0.0, "master": 0.0, "glass": 5.9, "clip": 10.0, "sag": 5.1, "chorus": 1.7, "echo": 9.7, "reverb": 4.5, "swell": 0.7, "rate": 5.0, "chfb": 10.0, "time": 1000.0, "repeats": 0.0, "age": 0.0, "decay": 4.2, "shimmer": 9.8, "drive": 1.9, "fuzz": 4.6, "level": 1.4}
xb = resample_poly(resample_poly(clip, 1, 6), 6, 1)[:len(clip)]; cs = A.third_octaves(clip)[0]
r = amp.render(xb, K, keep_channels=True)
for g, lab in ((10 ** (0.05 / 20), "input +0.05 dB"), (10 ** (-0.05 / 20), "input -0.05 dB")):
    r2 = amp.render(xb * g, K, keep_channels=True)
    for c in range(2):
        B, B2 = A.third_octaves(r[:, c])[1], A.third_octaves(r2[:, c])[1]; bl = (cs >= 60) & (cs <= 3200) & A.masked_bands(cs, B, B2)
        dd = B2 - B; i = int(np.argmax(np.where(bl, np.abs(dd), -1))); print(lab, f"ch{c+1}: worst {cs[i]:.0f} Hz {dd[i]:+.1f} dB")
r44 = resample_poly(amp.render(resample_poly(xb, 147, 160), K, sr=44100, keep_channels=True), 160, 147, axis=0)[:len(clip)]
for c in range(2):
    B, B2 = A.third_octaves(r[:, c])[1], A.third_octaves(r44[:, c])[1]; bl = (cs >= 60) & (cs <= 3200) & A.masked_bands(cs, B, B2); dd = B2 - B; i = int(np.argmax(np.where(bl, np.abs(dd), -1))); print("44.1 vs 48", f"ch{c+1}: worst {cs[i]:.0f} Hz {dd[i]:+.1f} dB")
