"""R at the refit cap, rendered (the lead, 2026-12-03): for each context whose refit moves dG by more than 1 dB at its cap, or whose table R
there is within 0.01 of 0.985, Clip 0 against Clip c* with cal_* at the tables' (B, G, M) at c* plus the refit's dG, dM (interpolated between
the bounding steps' solutions), on the four DIs: their mean difference R, and the puzzle lead's and Red Rocks' halves (0 -> c*/2, c*/2 -> c*)
with the same offsets scaled by (column / column at c*)^2.
  rcap.py CLI percol_out.json"""
import sys, os, json, numpy as np
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_refit3 as R, clip_eval as CE, verify_rindu as VR
import amp_sanity as A
def offs(o, c):
    S = [0.0] + [float(k) for k in sorted(o["sols"], key=float)]; G = [0.0] + [o["sols"][k][1] for k in sorted(o["sols"], key=float)]; M = [0.0] + [o["sols"][k][2] for k in sorted(o["sols"], key=float)]
    return float(np.interp(c, S, G)), float(np.interp(c, S, M))
def one(args):
    cli, n, ck, o = args
    spec = json.load(open(R.SPEC)); spec['render_args'] = list(spec['render_args']) + ['cal_b', 'cal_g', 'cal_m']; amp = A.Amp(spec, cli); PM = A._perceptual(); cc = spec["clip_character"]
    c = max(o["cap"], 0.05); dg, dm = offs(o, c)
    def kn(cv):
        p = R.point(ck, cv); g_, m_ = offs(o, cv); return dict(ck, clip=cv, cal_b=round(p["b"], 6), cal_g=round(p["g"] + g_, 6), cal_m=round(p["m"] + m_, 6))
    dis = [(sn, x) for sn, x, _ in CE.stimuli(cc)[:4]]; Rs = []; halves = {}
    for i, (sn, x) in enumerate(dis):
        y0 = amp.render(x, dict(ck, clip=0)); yc = amp.render(x, kn(c)); Rs.append(float(PM.difference_R(y0, yc)))
        if i < 2:
            yh = amp.render(x, kn(c / 2)); halves[sn] = (float(PM.difference_R(y0, yh)), float(PM.difference_R(yh, yc)))
    return n, {"cap": c, "dG": dg, "dM": dm, "R": float(np.mean(Rs)), "R_each": Rs, "halves": halves}
if __name__ == "__main__":
    cli = sys.argv[1]; po = json.load(open(sys.argv[2])); ctx = {}
    for f in ("front_wide.json", "front_fit.json", "front_hot.json"): ctx.update(json.load(open(f)))
    todo = [n for n, o in po.items() if abs(offs(o, max(o["cap"], 0.05))[0]) > 1.0 or abs(o["R_cap_base"] - 0.985) <= 0.01]
    print(f"{len(todo)} contexts to render: {', '.join(todo)}", flush=True)
    with ProcessPoolExecutor(4) as pp: res = dict(pp.map(one, [(cli, n, ctx[n]["knobs"], po[n]) for n in todo]))
    json.dump(res, open("rcap.json", "w"), indent=1)
    for n, r in sorted(res.items(), key=lambda kv: kv[1]["R"]):
        print(f"{n}: refit cap Clip {r['cap']:.1f} (dG {r['dG']:+.1f}, dM {r['dM']:+.1f}): R 0->cap {r['R']:.4f} ({'audible' if r['R'] < 0.985 else 'INAUDIBLE'}); halves "
              + "; ".join(f"{sn[:20]} {a:.4f} / {b:.4f}" for sn, (a, b) in r["halves"].items()), flush=True)
