"""The circuit-true cell's own distortion against the pdl window (the lead, 2026-12-04): Clip 10 at the tables, the cell held static at
V_ctl (its envelope's knee set to 0.1 mV, so V_ctl sits at CELL_VMAX), pre-pad P, on the four DIs: the cell's added apparent distortion
(pdl with the cell less pdl without), per DI, against the bound 0.1 dB (a quarter of the 0.4 dB window). The cell's small-signal depth at
each V_ctl is reported from the same engine (a -40 dB render's level change).
  dbound.py CLI_AGC2 "ctx1|..." """
import sys, os, json, numpy as np
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_refit3 as R, clip_eval as CE
import amp_sanity as A
VCTL = [-0.65, -0.60, -0.55, -0.50]; PADS = [0.03, 0.01]
def run(args):
    cli, n, ck = args
    spec = json.load(open(R.SPEC)); spec['render_args'] = list(spec['render_args']) + ['cal_b', 'cal_g', 'cal_m']; amp = A.Amp(spec, cli); PM = A._perceptual(); cc = spec["clip_character"]
    alin = 10 ** (cc.get("linear_db", -40.0) / 20); p = R.point(ck, 10.0); kn = dict(ck, clip=10, cal_b=round(p["b"], 6), cal_g=round(p["g"], 6), cal_m=round(p["m"], 6))
    dis = [(sn, x) for sn, x, _ in CE.stimuli(cc)[:4]]
    def pdls():
        return [PM.pdl_of(amp.render(x, kn), amp.render(x * alin, kn) / alin) for _, x in dis]
    def lvl(x): return 20 * np.log10(np.sqrt(np.mean(amp.render(x * alin, kn) ** 2)))
    os.environ["CELL_ON"] = "0"; p0 = pdls(); l0 = lvl(dis[0][1]); out = {}
    for pad in PADS:
        for v in VCTL:
            os.environ.update(CELL_ON="1", CELL_P=str(pad), CELL_VMAX=str(v), CELL_T="1e-4")
            kn["cal_m"] = round(p["m"], 6); dep = l0 - lvl(dis[0][1])
            kn["cal_m"] = round(p["m"] + dep, 6)   # (the makeup gives the cell's static depth back: the power section sees the same level)
            pp = pdls(); out[f"{pad}/{v}"] = {"dpdl": [a - b for a, b in zip(pp, p0)], "depth": dep, "check": l0 - lvl(dis[0][1])}
            kn["cal_m"] = round(p["m"], 6)
    return n, out
if __name__ == "__main__":
    cli = sys.argv[1]; names = sys.argv[2].split("|"); ctx = {}
    for f in ("front_wide.json", "front_fit.json", "front_hot.json"): ctx.update(json.load(open(f)))
    with ProcessPoolExecutor(4) as pp: res = dict(pp.map(run, [(cli, n, ctx[n]["knobs"]) for n in names]))
    json.dump(res, open("dbound.json", "w"), indent=1)
    for n, o in res.items():
        print(n)
        for k, v in o.items(): print(f"   pad {k.split('/')[0]}, V_ctl {k.split('/')[1]}: depth {v['depth']:+.1f} dB (given back; residual {v['check']:+.2f}), the cell's own pdl per DI " + " ".join(f"{d:+.2f}" for d in v["dpdl"]) + f"  (worst {max(abs(d) for d in v['dpdl']):.2f}; bound 0.10)", flush=True)
