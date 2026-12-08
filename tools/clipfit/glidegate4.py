"""(the lead, 2026-12-04) the glide gate: the suite's switches rule (amp_sanity t_switches: silence pop, step ratio, HF burst) on
  (1) (builder 11) "Speaker out" moved between every ordered pair of its four positions (cabmode 0 Line, 1 Cab, 2 Mic (classic),
      3 Mic (SM57)) at every spec context and at Clip 10 loud / quiet (the spec copy here declares cabmode a knob: cab_on/cab_off
      emptied, cabmode=2 in base);
  (2) Clip 10 with a ringing chord: the pedal toggled both ways (Drive 0 <-> 3) at a loud and a quiet setting;
  (3) Clip 10: Drive 0 -> 0.2 -> 0 and Fuzz 0 -> 0.2 -> 0 (Drive 0.2: the pedal in) swept alone, 0.02 per 10 ms, judged after
      each crossing of the pedal's 0.05 threshold (the cap's and the hold law's glide), against the steady playing before and
      after the sweep.
  glidegate.py CLI [--jobs 4]"""
import sys, os, json, argparse, copy, numpy as np
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_eval as CE, amp_sanity as A
ap = argparse.ArgumentParser(); ap.add_argument("cli"); ap.add_argument("--jobs", type=int, default=4); a = ap.parse_args()
SR = A.SR; L = A.LIMITS
spec = json.load(open(CE.SPEC)); sp = copy.deepcopy(spec); sp["cab_on"] = {}; sp["cab_off"] = {}; sp.pop("cab_switch", None); sp["base"] = dict(sp["base"], cabmode=2)
sp["render_args"] = list(sp.get("render_args", [])) + ["cabmode", "drive", "fuzz", "level"]
LOUD = {"volume": 7, "master": 9, "clip": 10}; QUIET = {"volume": 2, "master": 5, "clip": 10}
R = A.Report()
with ThreadPoolExecutor(a.jobs) as pool:
    s1 = copy.deepcopy(sp); s1["switches"] = [{"knob": "cabmode", "from": f, "to": t} for f in range(4) for t in range(4) if f != t]
    s1["contexts"] = list(sp.get("contexts", [])) + [{"name": "clip 10 loud", "knobs": LOUD}, {"name": "clip 10 quiet", "knobs": QUIET}]
    print("(1) Speaker out, every ordered pair"); A.t_switches(A.Amp(s1, a.cli), R, pool, False)
    s2 = copy.deepcopy(sp); s2["switches"] = [{"knob": "drive", "from": 0, "to": 3}, {"knob": "drive", "from": 3, "to": 0}]
    s2["contexts"] = [{"name": "clip 10 loud", "knobs": LOUD}, {"name": "clip 10 quiet", "knobs": QUIET}]
    print("(2) the pedal toggled at Clip 10"); A.t_switches(A.Amp(s2, a.cli), R, pool, False)
    print("(3) Drive and Fuzz swept 0 -> 0.2 -> 0 alone at Clip 10")
    amp = A.Amp(sp, a.cli); t = np.arange(int(3.0 * SR)) / SR
    chord = 0.08 * (np.sin(2 * np.pi * 110 * t) + np.sin(2 * np.pi * 164.81 * t)) * np.minimum(1, t / 0.05)
    steps = [round(0.02 * i, 2) for i in range(1, 11)]
    def run(j):
        cn, ck, knob = j; kn = dict(ck, drive=0, fuzz=0)
        if knob == "fuzz": kn["drive"] = 0.0
        mv = {}; up = {}; dn = {}
        for i, v in enumerate(steps): mv[f"{knob}@{1.0 + 0.01 * i:.2f}"] = v
        for i, v in enumerate(reversed(steps[:-1])): mv[f"{knob}@{1.8 + 0.01 * i:.2f}"] = v
        mv[f"{knob}@{1.8 + 0.01 * (len(steps) - 1):.2f}"] = 0.0
        # the crossings: the first move at or over 0.05 going up, the first under it coming down (at 64-sample blocks)
        tu = 1.0 + 0.01 * next(i for i, v in enumerate(steps) if v >= 0.05)
        td = 1.8 + 0.01 * next(i for i, v in enumerate(list(reversed(steps[:-1])) + [0.0]) if v < 0.05)
        y = amp.render(chord, dict(kn, **mv), keep_channels=True); out = []
        for tc, pre, post in ((tu, (0.5, 1.0), (1.2, 1.7)), (td, (1.3, 1.8), (2.0, 2.9))):
            m = int(tc * SR) // 64 * 64; ratio = 0.0; hf = -200.0
            for c in range(y.shape[1]):
                yy = y[:, c]
                ratio = max(ratio, A.max_step(yy[m:m + int(0.02 * SR)]) / max(A.max_step(yy[int(pre[0] * SR):int(pre[1] * SR)]), A.max_step(yy[int(post[0] * SR):int(post[1] * SR)]), 1e-9))
                fr = A.hf_frames(yy); n2 = int(0.002 * SR); i0 = m // n2
                steady = fr[int(pre[0] * SR) // n2:int(pre[1] * SR) // n2].max(); after = fr[int(post[0] * SR) // n2:int(post[1] * SR) // n2].max()
                note = 10 * np.log10(np.mean(yy[int(pre[0] * SR):int(pre[1] * SR)] ** 2) + 1e-30); jump = fr[i0:i0 + 10].max()
                if jump - steady > L["hf_click_db"] and jump - after > L["hf_click_db"]: hf = max(hf, jump - note)
            out.append((tc, ratio, hf))
        return j, out
    jobs = [(cn, ck, k) for cn, ck in (("clip 10 loud", LOUD), ("clip 10 quiet", QUIET)) for k in ("drive", "fuzz")]
    for (cn, ck, k), out in pool.map(run, jobs):
        for (tc, ratio, hf), d in zip(out, ("up", "down")):
            bad = ([f"a step {ratio:.1f}x the steady ones"] if ratio > L["click_ratio"] else []) + ([f"an HF burst {hf:.0f} dB re the note"] if hf > L["hf_click_floor_db"] else [])
            R.check("glide", f"{k} 0 -> 0.2 -> 0 ({cn}), crossing {d} at {tc:.2f} s", not bad, "; ".join(bad) if bad else f"step {ratio:.1f}x, no HF burst")
print(f"glide gate: {R.fails} FAIL of {len(R.rows)}")
json.dump(R.rows, open("glidegate4.json", "w"), indent=1)
sys.exit(1 if R.fails else 0)
