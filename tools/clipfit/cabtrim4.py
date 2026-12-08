"""(builder 11) "Speaker out"'s trims: per position one fixed trim that loudness-matches it to Mic (classic) over the four loudness
DIs at the plug-in's default (BS.1770); the spread at other settings reported, not fitted. Cab and SM57 by micfilt on the classic
render (nulled against the engine); Line from the cab=0 render with the engine's own Line trim taken back out.
  cabtrim4.py CLI"""
import sys, os, json, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_eval as CE, amp_sanity as A, micfilt as M
cli = sys.argv[1]; spec = json.load(open(CE.SPEC)); amp = A.Amp(spec, cli); PM = A._perceptual(); cc = spec["clip_character"]
dis = [(n, x) for n, x in A.clip_loudness_dis(cc)[0]]
fx = {"chorus": 0, "echo": 0, "reverb": 0, "swell": 0}
ctx = {"default": {"volume": 3, "treble": 5, "bass": 2, "body": 3, "cut": 2, "master": 7, "glass": 2},
       "bare chime": {"volume": 1.75, "body": 2, "cut": 1.1, "glass": 0}, "glass 9": {"volume": 3.8, "treble": 7.2, "bass": 1.3, "body": 6.6, "cut": 0, "master": 5, "glass": 9},
       "crunch": {"volume": 6.4, "treble": 3.6, "body": 3, "cut": 2.7, "master": 8}, "ember pushed": {"volume": 6.4, "body": 8.8, "master": 10},
       "pedal": {"drive": 4.9, "fuzz": 5}, "fuzz 10": {"drive": 4.9, "fuzz": 10}}
LT = float(sys.argv[2]) if len(sys.argv) > 2 else 6.0   # the Line trim inside the CLI
out = {}
for cn, k in ctx.items():
    kn = dict(fx, **k); d = {p: [] for p in ("line", "cab", "sm57")}
    for n, x in dis:
        y = amp.render(x, kn); yn = amp.render(x, kn, cab=False) / 10 ** (LT / 20); P = M.positions(y, yn); l0 = PM.loudness(P["classic"])[0]
        for p in d: d[p].append(l0 - PM.loudness(P[p])[0])
    out[cn] = d; print(f"{cn:14s} " + "  ".join(f"{p}: " + " ".join(f"{v:+.2f}" for v in d[p]) + f" (mean {np.mean(d[p]):+.2f})" for p in d), flush=True)
json.dump(out, open("cabtrim4.json", "w"), indent=1)
print("trims (default, mean of the four DIs): " + ", ".join(f"{p} {np.mean(out['default'][p]):+.2f} dB" for p in ("line", "cab", "sm57")))
for p in ("line", "cab", "sm57"):
    allv = [np.mean(out[c][p]) for c in out]; print(f"  {p}: context means {min(allv):+.2f} .. {max(allv):+.2f}")
