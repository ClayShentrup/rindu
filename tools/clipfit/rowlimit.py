"""(builder 11) for each clip_ceiling FAIL row (all pedal out, feature Master): the shipped cap, the context that limits the taper at
that Master (through the fitted form and by monotonicity alone), and the hold it breaks"""
import json, numpy as np, taperfit as TF
import keyguard; r = keyguard.load("poscap_pool_c4.json"); par = json.load(open("taper_c4.json"))["off"]["par"]
off = {n: o for n, o in r.items() if o["state"] == "off"}
def feat(o): return TF.feats(o["knobs"])["master"]
def cap(m): return float(TF.taper(par, np.array([m]))[0])
def hold(o):
    b = o.get("binding")
    return f"{b['row']} at c {b['c']:.2f} (v {b['v']:+.2f} vs limit {b['L']:.2f}, t {b['t']:.2f})" if b else "none up to 4.0 (censored)"
rows = [("crunch (vol 6.41), 5->10", 7), ("full (vol 10), 5->10", 7), ("low master (vol 7.4, master 4), 0->5 and 5->10", 4),
        ("clip_wide crunch m9 treble 0 / body 10 / cut 0 / glass 10", 9), ("clip_wide crunch, master 3", 3),
        ("clip_wide lead m8 treble 0 / bass 10 / body 10 / volume 5", 8), ("clip_wide lead, master 3", 3), ("clip_wide volume 10, master 10", 10)]
for lab, m in rows:
    print(f"== {lab}: Master {m}, shipped cap {cap(m):.3f}")
    up = sorted(((0.85 * o["maxc"], n) for n, o in off.items() if feat(o) >= m - 1e-9))[:2]
    for b, n in up: o = off[n]; print(f"   monotone bound (contexts at Master >= {m}): {n} (Master {feat(o):.2f}, vol {o['knobs']['volume']}) max c {o['maxc']:.2f} -> {b:.3f}; hold: {hold(o)}")
    near = sorted(((0.85 * o["maxc"], n) for n, o in off.items() if abs(feat(o) - m) <= 0.5))[:2]
    for b, n in near: o = off[n]; print(f"   nearest (Master {m}+-0.5): {n} (Master {feat(o):.2f}) max c {o['maxc']:.2f} -> {b:.3f}; hold: {hold(o)}")
for n in ("s4242 0", "lhs 29"): o = off[n]; print(n, o["knobs"], "max c", o["maxc"], "hold:", hold(o))
