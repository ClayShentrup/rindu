import sys, os, json, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_refit3 as R, clip_eval as CE, amp_sanity as A
spec = json.load(open(R.SPEC)); spec['render_args'] = list(spec['render_args']) + ['cal_b', 'cal_g', 'cal_m']; cc = spec["clip_character"]
st = CE.stimuli(cc); x = st[6][1]
amps = [A.Amp(spec, b) for b in sys.argv[1:]]
for kn in ({"volume": 5, "master": 6, "clip": 1.0, "cal_b": -1, "cal_g": 6, "cal_m": 0.5}, {"volume": 5, "master": 4, "drive": 3, "fuzz": 5, "clip": 0}):
    for cab in (True, False):
        ys = [a.render(x, kn, cab=cab) for a in amps]
        print(kn, cab, [f"{20*np.log10(np.max(np.abs(y - ys[0])) / np.max(np.abs(ys[0])) + 1e-30):.1f}" for y in ys[1:]])
