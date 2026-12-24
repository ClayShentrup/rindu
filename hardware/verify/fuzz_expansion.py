"""Drive at Fuzz 10, from the netlists: the pedal (drive.cir.tmpl, verify_drive.build_net) into the amp (rindu.cir.tmpl,
verify_rindu.build_net) in ngspice at the sanity spec's base (Volume 3), Fuzz 10, Level 5, measured as amp_sanity's range
check measures a gain knob (196 Hz, cab off): distortion at 0.1 (harmonics over the fundamental) and compression,
20 - (the fundamental at 0.1 - the fundamental at 0.01) dB, at each Drive step; and the engine's, for comparison.
The figures to read beside the spec's rule for Drive at Fuzz 10 (the standard one: distortion and compression both rise). Until
2.2.1 the fuzz stage was nearly off at rest and gated, so its compression was negative (an expansion) and deepened with Drive.

  fuzz_expansion.py [--cli build/rindu_cli] [--jobs N]
"""
import argparse, json, os, sys
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import fresh   # (the stale-binary guard)
import numpy as np
from concurrent.futures import ThreadPoolExecutor
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(H, "..", "..")
sys.path.insert(0, H); sys.path.insert(0, os.path.join(ROOT, "tools"))
import drive_floor as D
import amp_sanity as A

STEPS = [0.1, 2.5, 5, 7.5, 10]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--cli", default=os.path.join(ROOT, "build/rindu_cli")); ap.add_argument("--jobs", type=int, default=10)
    a = ap.parse_args(); spec = json.load(open(os.path.join(ROOT, "tests/sanity/rindu.json"))); D.A_SPEC = spec
    pre = np.zeros(int(D.PRE * D.SR)); n0 = len(pre); lv = (0.01, 0.1)
    P = {l: D.pedal(np.concatenate([pre, A.sine(196, l)]), fuzz=10) for l in lv}
    def net(j):
        dr, l = j; return j, D.amp(P[l](dr), {})[n0:]
    with ThreadPoolExecutor(a.jobs) as pp: ys = dict(pp.map(net, [(d, l) for d in STEPS for l in lv]))
    fresh.require(a.cli); amp = A.Amp(spec, a.cli); kn = lambda d: {"drive": d, "fuzz": 10, "level": 5}
    for d in STEPS:
        en = {l: amp.render(A.sine(196, l), kn(d), cab=False) for l in lv}
        cn = 20 - (A.fund_db(ys[(d, 0.1)], 196) - A.fund_db(ys[(d, 0.01)], 196)); ce = 20 - (A.fund_db(en[0.1], 196) - A.fund_db(en[0.01], 196))
        dn = A.harmonic_shares(ys[(d, 0.1)], 196)[0]; de = A.harmonic_shares(en[0.1], 196)[0]
        print(f"drive {d:4g}: compression {cn:6.1f} dB netlist, {ce:6.1f} dB engine; distortion {dn:6.1f} / {de:6.1f} dB re fundamental", flush=True)

if __name__ == "__main__":
    main()
