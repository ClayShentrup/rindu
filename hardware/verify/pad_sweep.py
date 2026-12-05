"""pad_sweep.py: the input pad's series resistance at V1's gate (the buffered low-impedance pad's 1.14k Thevenin plus a series gate
resistor) against 2.2's 82k, by clip_character's difference measure (perceptual.difference_R; audible under clip_character.audible_r,
0.985), at the hot-pedal points where V1's gate conducts: Drive 10 / Fuzz 10 / Level 10 and Drive 10 / Level 10, at every Volume 0-10,
on Clay's four loudness DIs (8 s each) and the held chord, cab on. The pick (the lead's ruling, 2026-12-03): the smallest resistance
whose difference from 82k is inaudible at every point. The gate's noise is that resistance's (the pad's Thevenin and the gate resistor
in series), so smaller is quieter.
    python3 hardware/verify/pad_sweep.py --clis R1=cli1,R2=cli2,... --ref 82000=cli [--jobs N]   (each CLI built with that kPadR)
SPDX-License-Identifier: AGPL-3.0-or-later"""
import os, sys, json, argparse, numpy as np
from concurrent.futures import ProcessPoolExecutor
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(H, "..", ".."); sys.path.insert(0, os.path.join(ROOT, "tools"))
import amp_sanity as A
SPEC = os.path.join(ROOT, "tests", "sanity", "rindu.json")
PEDALS = [("drive 10, fuzz 10, level 10", {"drive": 10, "fuzz": 10, "level": 10}), ("drive 10, level 10", {"drive": 10, "fuzz": 0, "level": 10})]

def stimuli(cc):
    ld = A.clip_loudness_dis(cc); return [(n, x[:int(8 * A.SR)]) for n, x in ld[0]] + [("held chord", A.held_chord())]

def one(args):
    ref_cli, clis, kn = args
    spec = json.load(open(SPEC)); cc = spec["clip_character"]; PM = A._perceptual(); out = {}
    for sn, x in stimuli(cc):
        y0 = A.Amp(spec, ref_cli).render(x, kn)
        for r, cli in clis: out[(sn, r)] = float(PM.difference_R(y0, A.Amp(spec, cli).render(x, kn)))
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--clis", required=True); ap.add_argument("--ref", required=True); ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--json"); a = ap.parse_args()
    clis = [(float(k), v) for k, v in (e.split("=") for e in a.clis.split(","))]; ref = a.ref.split("=")[1]
    spec = json.load(open(SPEC)); aud = spec["clip_character"].get("audible_r", A.LIMITS["cc_audible_r"])
    pts = [(pn, v, dict(pk, volume=v)) for pn, pk in PEDALS for v in range(11)]
    with ProcessPoolExecutor(a.jobs) as pp: res = list(pp.map(one, [(ref, clis, kn) for _, _, kn in pts]))
    print(f"difference R against 82k (inaudible at or over {aud}): the worst over the four DIs and the chord, per point")
    worst = {r: 1.0 for r, _ in clis}
    for (pn, v, _), rr in zip(pts, res):
        w = {r: min(val for (sn, r_), val in rr.items() if r_ == r) for r, _ in clis}
        for r in w: worst[r] = min(worst[r], w[r])
        print(f"  {pn}, volume {v:2d}: " + "  ".join(f"{r / 1e3:g}k {w[r]:.4f}" for r, _ in clis), flush=True)
    print("worst over every point: " + "  ".join(f"{r / 1e3:g}k {worst[r]:.4f}{'' if worst[r] >= aud else ' AUDIBLE'}" for r, _ in clis))
    ok = [r for r, _ in clis if worst[r] >= aud]
    print(f"pick: {min(ok) / 1e3:g}k" if ok else "pick: none inaudible")
    if a.json: json.dump({"audible_r": aud, "worst": {str(r): worst[r] for r in worst}, "points": [{"pedal": pn, "volume": v, "R": {f"{sn}|{r}": val for (sn, r), val in rr.items()}} for (pn, v, _), rr in zip(pts, res)]}, open(a.json, "w"), indent=1)

if __name__ == "__main__": main()
