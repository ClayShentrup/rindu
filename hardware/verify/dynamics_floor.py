"""Picking dynamics at a setting, from the netlist: amp_sanity's dynamics check (t_dynamics: a 196 Hz tone at 0.03 and at 0.18,
a 15.6 dB pick difference, cab off; how far apart the fundamentals come out, over 0.6-1.6 s) run on the amp's netlist
(hardware/spice/rindu.cir.tmpl, verify_rindu.build_net, through drive_floor.amp) in ngspice, and on the engine for comparison.
The suite's floor for a setting where the reference circuit itself compresses (Sag's supply brown-out) comes from what the
netlist does there (the reference-derived limits rule).

  dynamics_floor.py [--cli build/rindu_cli] [name]   name: a context of tests/sanity/rindu.json's presets (default "Sag 10, pushed")
"""
import argparse, json, os, sys
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import fresh   # (the stale-binary guard)
import numpy as np
from concurrent.futures import ThreadPoolExecutor
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(H, "..", "..")
sys.path.insert(0, H); sys.path.insert(0, os.path.join(ROOT, "tools"))
import drive_floor as D
import amp_sanity as A

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--cli", default=os.path.join(ROOT, "build/rindu_cli")); ap.add_argument("name", nargs="?", default="Sag 10, pushed")
    a = ap.parse_args(); spec = json.load(open(os.path.join(ROOT, "tests/sanity/rindu.json"))); D.A_SPEC = spec
    nm, kn = next((p["name"], p["knobs"]) for p in spec["presets"] if p["name"].startswith(a.name))
    pre = np.zeros(int(D.PRE * D.SR)); n0 = len(pre)
    def net(lv):
        x = np.concatenate([pre, A.sine(196, lv)]); return D.amp(D.up(x * D.SN.INVOLTS), kn)[n0:]
    with ThreadPoolExecutor(2) as pp: ys = list(pp.map(net, (0.03, 0.18)))
    dn = A.fund_db(ys[1], 196) - A.fund_db(ys[0], 196)
    fresh.require(a.cli); amp = A.Amp(spec, a.cli); de = A.fund_db(amp.render(A.sine(196, 0.18), kn, cab=False), 196) - A.fund_db(amp.render(A.sine(196, 0.03), kn, cab=False), 196)
    print(f"{nm}: a 15.6 dB pick difference comes out {dn:.2f} dB apart in the netlist, {de:.2f} dB in the engine")

if __name__ == "__main__":
    main()
