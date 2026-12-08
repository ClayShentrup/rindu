import sys, os, json, time, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_refit3 as R, clip_eval as CE, amp_sanity as A
spec = json.load(open(R.SPEC)); spec['render_args'] = list(spec['render_args']) + ['cal_b', 'cal_g', 'cal_m']; amp = A.Amp(spec, sys.argv[1]); cc = spec["clip_character"]
st = CE.stimuli(cc)
for sn, x, f in st: print(sn, len(x) / A.SR)
ck = {"volume": 5, "master": 6}
for sn, x, f in st[:1] + st[4:5]:
    t = time.time(); amp.render(x, dict(ck, clip=1.0)); t1 = time.time() - t
    t = time.time(); amp.render(x, dict(ck, clip=0)); t2 = time.time() - t
    t = time.time(); amp.render(x, dict(ck, clip=1.0, drive=3)); t3 = time.time() - t
    print(sn, f"clip {t1:.2f}s  clip0 {t2:.2f}s  pedal {t3:.2f}s")
print(spec.get("render_args"), spec.get("cab_on"), spec.get("cab_off"))
