import sys, os, json, numpy as np
sys.path.insert(0, os.path.expanduser('~/rindu-v22/tools')); import amp_sanity as A
spec = json.load(open(os.path.expanduser('~/rindu-v22/tests/sanity/rindu.json'))); amp = A.Amp(spec, sys.argv[1])
x, ons = A.onset_stimulus(False); SR = A.SR
names = [o for o in ons]; print(type(ons), str(ons)[:300])
o = dict(ons)["E5 chord hard"]; seg = x[o - int(0.3 * SR): o + int(0.4 * SR)]
def env(y):
    y = y[int(0.3 * SR):]; F = int(0.005 * SR); return [10 * np.log10(np.mean(y[i:i + F] ** 2) + 1e-30) for i in range(0, int(0.2 * SR), F)]
ein = env(seg)
for nm, kn in (("all10", {"volume": 10, "master": 10, "clip": 10, "sag": 10}), ("sag0", {"volume": 10, "master": 10, "clip": 10, "sag": 0}), ("clip0", {"volume": 10, "master": 10, "clip": 0, "sag": 10}), ("both0", {"volume": 10, "master": 10, "clip": 0, "sag": 0})):
    e = env(amp.render(seg, kn)); g = [a - b for a, b in zip(e, ein)]
    print(f"{nm:6s} gain dB per 5 ms (0-200 ms): " + " ".join(f"{v:.1f}" for v in g[:40]))
