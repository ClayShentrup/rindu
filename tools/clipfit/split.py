"""The UH-20's hold split in Rindu's terms (the lead, 2026-12-04): at Clip 10, the LED drive raised by (1 - TR) x |gang B| dB (the LEDs kept
nearer their unheld drive), the makeup re-solved (rendered at M and M + 1, then each context's best dM under the current rules, soft-pick
pdl out), for TR in 0.5 and 0.75; t at the re-solved makeup, and R 0 -> 10 rendered there (the four DIs' mean).
  split.py CLI "ctx1|..." """
import sys, os, json, numpy as np
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_refit3 as R, clip_eval as CE
import amp_sanity as A
from percol import rules
TRS = [1.0, 0.75, 0.5]
def run(args):
    cli, n, ck, W = args
    spec = json.load(open(R.SPEC)); spec['render_args'] = list(spec['render_args']) + ['cal_b', 'cal_g', 'cal_m']; amp = A.Amp(spec, cli); PM = A._perceptual(); cc = spec["clip_character"]
    alin = 10 ** (cc.get("linear_db", -40.0) / 20); p = R.point(ck, 10.0); st = CE.stimuli(cc)
    y0s = [amp.render(x, dict(ck, clip=0)) for _, x, _ in st]
    ref = [(PM.loudness(y0), PM.loudness(amp.render(x, dict(ck, clip=0), cab=False)), PM.pdl_of(y0, amp.render(x * alin, dict(ck, clip=0)) / alin)) for (_, x, _), y0 in zip(st, y0s)]
    out = {}
    for tr in TRS:
        dg = (1 - tr) * abs(min(0.0, p["b"])); vs = []; ys = None
        for dm in (0.0, 1.0):
            kn = dict(ck, clip=10, cal_b=round(p["b"], 6), cal_g=round(p["g"] + dg, 6), cal_m=round(p["m"] + dm, 6)); rows = []; yy = []
            for (sn, x, f), (l0, l0n, p0) in zip(st, ref):
                y = amp.render(x, kn); yn = amp.render(x, kn, cab=False); yy.append(y)
                rows.append({"stim": sn, "lu": PM.loud_delta(PM.loudness(y), l0), "lu_cab0": PM.loud_delta(PM.loudness(yn), l0n), "pdl": PM.pdl_of(y, amp.render(x * alin, kn) / alin) - p0})
            vs.append(rows)
            if dm == 0.0: ys = yy
        r0, r1 = rules(vs[0], W), rules(vs[1], W); best = None
        for d in np.linspace(-8, 8, 321):
            t = max(abs(v0 + (v1 - v0) * d) / L for (lb, v0, L), (_, v1, _) in zip(r0, r1))
            if best is None or t < best[0]: best = (t, d)
        Rm = float(np.mean([PM.difference_R(y0s[i], ys[i]) for i in range(4)]))   # (R at dm = 0: the makeup moves level, not texture)
        out[str(tr)] = {"dG": dg, "t": best[0], "dM": best[1], "R": Rm, "gangB": p["b"]}
    return n, out
if __name__ == "__main__":
    cli = sys.argv[1]; names = sys.argv[2].split("|"); ctx = {}
    for f in ("front_wide.json", "front_fit.json", "front_hot.json"): ctx.update(json.load(open(f)))
    with ProcessPoolExecutor(4) as pp: res = dict(pp.map(run, [(cli, n, ctx[n]["knobs"], [r["w"] for r in ctx[n]["rows"]]) for n in names]))
    json.dump(res, open("split.json", "w"), indent=1)
    for n, o in res.items():
        print(f"{n} (gang B {o['1.0']['gangB']:+.1f} dB): " + "; ".join(f"TR {tr}: LED drive +{v['dG']:.1f} dB, t {v['t']:.2f} (dM {v['dM']:+.1f}), R {v['R']:.4f}" for tr, v in o.items()), flush=True)
