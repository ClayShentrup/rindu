"""the Clip switch's click (2026-12-13): the two 192 kHz knob walks that found it (tests/repro/clip_switch_walks.json: rng 77 under a
Clip-only spec, knob_walk exactly as the suite's automation check draws them), run as the suite's automation check runs a walk
(walk_chord, the same click metric with the steady-HF bound, the settle and tail rules) at 48 and 192 kHz, each in blocks of 31
and of 1. 2.2's Clip has no switch, so every one must pass. Until the suite's walk_cases hook is vendored, this is where the
strict table cites them from.
python3 tests/repro/clip_switch_click.py [build/rindu_cli]"""
import sys, os, json, numpy as np
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.dirname(os.path.dirname(here)); sys.path.insert(0, os.path.join(root, "tools"))
import amp_sanity as A
cli = sys.argv[1] if len(sys.argv) > 1 else os.path.join(root, "build/rindu_cli")
amp = A.Amp(json.load(open(os.path.join(root, "tests/sanity/rindu.json"))), cli)
fx_off = {f: 0 for f in amp.s.get("fx_knobs", [])}
n_bad = 0
for case in json.load(open(os.path.join(here, "clip_switch_walks.json"))):
    mv = dict(case["knobs"], **case["moves"]); fin = dict(case["knobs"])
    for k, v in sorted(case["moves"].items(), key=lambda kv: float(kv[0].split("@")[1])): fin[k.split("@")[0]] = v
    for sr in (48000, 192000):
        for b in (31, 1):
            x = A.walk_chord(sr, case["a"]); extra = dict(fx_off, block=b)
            y = amp.render(x, dict(extra, **mv), sr=sr, keep_channels=True); ys = amp.render(x, dict(extra, **fin), sr=sr, keep_channels=True)
            yr = amp.render(x, dict(fx_off, **mv), sr=sr, keep_channels=True)
            bad = []
            for c in range(y.shape[1]):
                bad += [f"ch{c + 1} " + m for m in A.walk_click_problems(y[:, c], yr[:, c], sr, b, mv, steady=A.walk_steady_bound(amp, x, sr, fx_off, mv, c, b), notes=[])]
                s0, s1 = int(3.6 * sr), int(4.4 * sr); e = ys[s0:s1, c]; d = y[s0:s1, c] - e
                res = 10 * np.log10(np.sum(d ** 2) / (np.sum(e ** 2) + 1e-30) + 1e-30) if np.sum(e ** 2) > 1e-12 else -300.0
                if res > A.LIMITS["walk_settle_db"]: bad.append(f"ch{c + 1} not settled ({res:.0f} dB)")
            hf = max((t[1] for c in range(y.shape[1]) for t in A.walk_hf_clicks(y[:, c], sr, floor=-200)), default=float("-inf"))
            n_bad += bool(bad)
            print(f"{'FAIL' if bad else 'PASS'}  {case['name']} at {sr / 1000:g} kHz, blocks of {b}: " + ("; ".join(bad) if bad else f"no click (largest HF-share rise over its sides, any level: {hf:.1f} dB)"))
print(f"clip switch walks: {n_bad} FAIL of 8")
sys.exit(1 if n_bad else 0)
