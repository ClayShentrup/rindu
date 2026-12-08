"""(builder 11) null: the engine's cabmode 1/3 against micfilt offline on its cabmode 2 render; cabmode 2 against g12; cabmode 0 against g12 cab=0 (x 6 dB)"""
import sys, os, json, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_eval as CE, amp_sanity as A, micfilt as M
spec = json.load(open(CE.SPEC)); spec["render_args"] = list(spec["render_args"]) + ["cal_b", "cal_g", "cal_m"]; cc = spec["clip_character"]; st = CE.stimuli(cc); x = st[0][1]
spec15 = dict(spec, render_args=list(spec.get("render_args", [])) + ["cabmode"], cab_on={}, cab_off={})
new = A.Amp(spec15, sys.argv[1]); old = A.Amp(spec, sys.argv[2])
def db(a, b): return 20 * np.log10(np.max(np.abs(a - b)) / np.max(np.abs(b)) + 1e-300)
for kn in ({"volume": 5, "master": 6, "clip": 1, "cal_b": -1, "cal_g": 6, "cal_m": 0.5}, {"volume": 4, "master": 8, "drive": 4, "fuzz": 6, "clip": 0.4, "cal_b": -0.5, "cal_g": 4, "cal_m": 0.3}, {"volume": 6, "master": 9}):
    y2 = new.render(x, dict(kn, cabmode=2)); g2 = old.render(x, kn)
    y0 = new.render(x, dict(kn, cabmode=0)); g0 = old.render(x, kn, cab=False)
    y1 = new.render(x, dict(kn, cabmode=1)); y3 = new.render(x, dict(kn, cabmode=3))
    print(kn, f"classic vs g12 {db(y2, g2):.1f} dB; line vs g12 cab=0 x2 {db(y0, g0 * 10 ** (6 / 20)):.1f}; cab vs offline {db(y1, M.positions(y2, y0)["cab"]):.1f}; sm57 vs offline {db(y3, M.positions(y2, y0)["sm57"]):.1f}")
