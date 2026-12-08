"""(builder 11, ruling B) the Sag reservoir's time constant fitted to the cranked-amp captures: the gain trajectory after the onset
stimulus's hard and medium picks (2.5 ms frames, 0-150 ms, each relative to its first 5 ms), the captures' median shape against the
engine at all gain 10 (Sag 10) with each adjust-node capacitor; RMS distance over the onsets"""
import sys, os, json, numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import captraj as T
import amp_sanity as A
ON = ["A2 hard", "D3 hard", "E4 hard", "E5 chord hard", "A2 medium", "D3 medium", "E4 medium", "E5 chord medium"]
N = int(150 / 2.5)
def shape(y): return {n: (lambda g: g[:N] - np.mean(g[:2]))(T.traj(y, T.ons[n])) for n in ON}
R = os.path.expanduser("~/Documents/REAPER Media/studio-tools/rindu-refs/caps"); caps = {}
for c in ("astra5", "be100hg", "jcm800_ten", "plexi", "recto"):
    y, _ = sf.read(f"{R}/{c}.wav"); y = y if y.ndim == 1 else y.mean(1); caps[c] = shape(y[:len(T.x)])
med = {n: np.median([caps[c][n] for c in caps], axis=0) for n in ON}
spec = json.load(open(os.path.expanduser('~/rindu-v22/tests/sanity/rindu.json')))
kn = {"volume": 10, "master": 10, "clip": 10, "sag": 10}
for cli in sys.argv[1:]:
    s = shape(A.Amp(spec, cli).render(T.x, kn)); d = np.sqrt(np.mean([np.mean((s[n] - med[n]) ** 2) for n in ON]))
    d10 = np.sqrt(np.mean([np.mean((s[n][6:] - med[n][6:]) ** 2) for n in ON]))
    d60 = np.sqrt(np.mean([np.mean((s[n][:24] - med[n][:24]) ** 2) for n in ON]))
    print(f"{cli.split('/')[-2]:8s} shape RMS vs the captures' median {d:.2f} dB (0-60 ms: {d60:.2f}; 15-150 ms, the duck window: {d10:.2f}); at 20 ms: engine {np.mean([s[n][8] for n in ON]):+.1f}, captures {np.mean([med[n][8] for n in ON]):+.1f} dB", flush=True)
for c in caps:
    d = np.sqrt(np.mean([np.mean((caps[c][n] - med[n]) ** 2) for n in ON])); print(f"  capture {c} vs the median: {d:.2f} dB")
