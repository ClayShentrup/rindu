import sys, os, json, numpy as np, ast
sys.path.insert(0, os.path.expanduser('~/rindu-v22/tools')); import amp_sanity as A
from scipy.signal import resample_poly, butter, sosfiltfilt
spec = json.load(open(os.path.expanduser('~/rindu-v22/tests/sanity/rindu.json'))); amp = A.Amp(spec, sys.argv[1])
SR = A.SR; clip = A.guitar_di()[:int(6 * SR)]
K = {"volume": 7.0, "treble": 1.3, "bass": 10.0, "body": 10.0, "cut": 0.0, "master": 0.0, "glass": 5.9, "clip": 10.0, "sag": 5.1, "chorus": 1.7, "echo": 9.7, "reverb": 4.5, "swell": 0.7, "rate": 5.0, "chfb": 10.0, "time": 1000.0, "repeats": 0.0, "age": 0.0, "decay": 4.2, "shimmer": 9.8, "drive": 1.9, "fuzz": 4.6, "level": 1.4}
K.update(ast.literal_eval(sys.argv[2]) if len(sys.argv) > 2 else {})
x = resample_poly(clip, 1, 6); xb = resample_poly(x, 6, 1)[:len(clip)]
y8 = resample_poly(amp.render(x, K, sr=8000, keep_channels=True), 6, 1, axis=0)[:len(clip)]; r = amp.render(xb, K, keep_channels=True)[:len(clip)]
sos = butter(4, [89, 112], "bandpass", fs=SR, output="sos")
for c in range(2):
    a, b = sosfiltfilt(sos, y8[:, c]), sosfiltfilt(sos, r[:, c]); W = int(0.5 * SR)
    print(f"ch{c+1} 99 Hz band, 0.5 s windows, 8k - 48k (dB): " + " ".join(f"{10*np.log10((np.mean(a[i:i+W]**2)+1e-30)/(np.mean(b[i:i+W]**2)+1e-30)):+.1f}" for i in range(0, len(a) - W + 1, W)))
    print(f"   48k level (dB): " + " ".join(f"{10*np.log10(np.mean(b[i:i+W]**2)+1e-30):.0f}" for i in range(0, len(a) - W + 1, W)))
d = y8 - r; print("whole-band ch2 diff rms re signal:", 10*np.log10(np.mean(d[:,1]**2)/np.mean(r[:,1]**2)))
print("row ch2 rms dBFS 48k:", 10*np.log10(np.mean(r[:,1]**2)), "peak", 20*np.log10(np.abs(r[:,1]).max()))
base = amp.render(clip, {"chorus": 0, "echo": 0, "reverb": 0, "swell": 0}, keep_channels=True)[:, 0]
print("row level re the base (loud_level):", A.loud_level(r[:, 1]) - A.loud_level(base), "mute_level_db", A.LIMITS["mute_level_db"])
cs, B = A.third_octaves(r[:, 1]); print("third octaves 48k ch2 (dBFS):", " ".join(f"{f:.0f}:{v:.0f}" for f, v in zip(cs, B) if 50 < f < 4000))
