"""(builder 11, ruling B) the cranked-amp captures' gain trajectories after the hard picks of the suite's onset stimulus: the time to
63% of the compression from the post-attack peak gain to the gain at 200-300 ms; and the same for engine renders"""
import sys, os, json, numpy as np, soundfile as sf
sys.path.insert(0, os.path.expanduser('~/rindu-v22/tools')); import amp_sanity as A
SR = A.SR; x, ons = A.onset_stimulus(False); ons = dict(ons)
HARD = ["A2 hard", "D3 hard", "E4 hard", "E5 chord hard", "E5 chord medium", "A2 medium"]
F = int(0.0025 * SR)
def traj(y, o):
    seg = slice(o, o + int(0.3 * SR)); yy, xx = y[seg], x[seg]
    e = lambda v: np.array([np.sqrt(np.mean(v[i:i + 2 * F] ** 2)) + 1e-12 for i in range(0, len(v) - 2 * F, F)])
    return 20 * np.log10(e(yy) / e(xx))
def t63(g):
    t = np.arange(len(g)) * 2.5; g0 = float(np.mean(g[:2])); gend = float(np.median(g[int(200 / 2.5):int(290 / 2.5)])); rise = gend - g0
    line = g0 + (gend - g0) * np.clip(t / 150.0, 0, 1); dip = float(np.max(line[int(10 / 2.5):int(150 / 2.5)] - g[int(10 / 2.5):int(150 / 2.5)]))
    if rise < 0.5: return None, round(rise, 1), round(dip, 1)
    i = int(np.argmax(g >= g0 + 0.63 * rise)); return float(t[i]), round(rise, 1), round(dip, 1)
def report(name, y):
    out = {}
    for n in HARD:
        out[n] = t63(traj(y, ons[n]))
    print(f"{name:28s} " + "  ".join(f"{n}: {('%.0f ms' % v[0]) if v[0] is not None else '-'} (rise {v[1]}, dip {v[2]})" for n, v in out.items()), flush=True)
    return out
if __name__ == "__main__":
    R = os.path.expanduser("~/Documents/REAPER Media/studio-tools/rindu-refs/caps")
    if sys.argv[1] == "caps":
        for c in ("ac30", "astra5", "be100hg", "jcm800_ten", "plexi", "recto"):
            y, sr = sf.read(f"{R}/{c}.wav"); y = y if y.ndim == 1 else y.mean(1); report(c, y[:len(x)])
    else:
        spec = json.load(open(os.path.expanduser('~/rindu-v22/tests/sanity/rindu.json'))); amp = A.Amp(spec, sys.argv[1])
        for kv in sys.argv[2:]:
            kn = json.loads(kv); report(kv[:28], amp.render(x, kn))
