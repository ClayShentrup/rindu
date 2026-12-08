"""The Cab switch's off trim (the lead, 2026-12-04): one fixed trim that loudness-matches cab off (the speaker terminals) to cab on
over the four loudness DIs at the plug-in's default; the spread at other roles reported, not fitted.
  cabtrim.py CLI"""
import sys, os, json, argparse, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_eval as CE, amp_sanity as A
ap = argparse.ArgumentParser(); ap.add_argument("cli"); a = ap.parse_args()
spec = json.load(open(CE.SPEC)); amp = A.Amp(spec, a.cli); PM = A._perceptual(); cc = spec["clip_character"]
dis = [(n, x) for n, x in A.clip_loudness_dis(cc)[0]]
fx = {"chorus": 0, "echo": 0, "reverb": 0, "swell": 0}
ctx = {"default": {"volume": 3, "treble": 5, "bass": 2, "body": 3, "cut": 2, "master": 7, "glass": 2},
       "bare chime": {"volume": 1.75, "body": 2, "cut": 1.1, "glass": 0}, "glass 9": {"volume": 3.8, "treble": 7.2, "bass": 1.3, "body": 6.6, "cut": 0, "master": 5, "glass": 9},
       "crunch": {"volume": 6.4, "treble": 3.6, "body": 3, "cut": 2.7, "master": 8}, "ember pushed": {"volume": 6.4, "body": 8.8, "master": 10},
       "pedal": {"drive": 4.9, "fuzz": 5}, "fuzz 10": {"drive": 4.9, "fuzz": 10}}
out = {}
for cn, k in ctx.items():
    kn = dict(fx, **k); d = []
    for n, x in dis:
        lon = PM.loudness(amp.render(x, kn))[0]; loff = PM.loudness(amp.render(x, kn, cab=False))[0]; d.append(lon - loff)
    out[cn] = d; print(f"{cn:14s} on - off (LU) per DI: " + " ".join(f"{v:+.2f}" for v in d) + f"   mean {np.mean(d):+.2f}", flush=True)
json.dump(out, open("cabtrim.json", "w"), indent=1)
print(f"trim (default, mean of the four DIs): {np.mean(out['default']):+.2f} dB")
