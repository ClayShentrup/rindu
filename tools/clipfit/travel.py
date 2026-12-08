"""Metrics along the cap law's scaled travel (the lead's ruling, 2026-12-04): for every context, at the knob's 5 and 10 (internal Clip c* x 0.5
and c*, the current tables' path), Clip 10's-style renders at the tables' (B, G, M), G + 2 and M + 1 (cal_*), against Clip 0: per stimulus the
loudness (cab on and off) and pdl, and R 0 -> c of the four DIs at the base. For the joint LP over (row, column) offsets.
  travel.py CLI caplaw.json"""
import sys, os, json, numpy as np
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_refit3 as R, clip_eval as CE, veff_law as VL, caplaw as CL
import amp_sanity as A
KNOBS = [5.0, 10.0]
BASE = {"treble": 5, "bass": 2, "body": 3, "cut": 2, "master": 7, "glass": 2, "sag": 0}
def cstar(ck, w):
    k = dict(BASE, **ck); kv, s = VL.veff(k.get("volume", 3), k.get("drive", 0), k.get("fuzz", 0), k.get("level", 5))
    return CL.law(np.array(w), (kv, s, k["treble"], k["bass"], k["body"], k["cut"], k["glass"], k["master"], k["sag"]))
def run(args):
    cli, n, ck, w = args
    spec = json.load(open(R.SPEC)); spec['render_args'] = list(spec['render_args']) + ['cal_b', 'cal_g', 'cal_m']; amp = A.Amp(spec, cli); PM = A._perceptual(); cc = spec["clip_character"]
    alin = 10 ** (cc.get("linear_db", -40.0) / 20); st = CE.stimuli(cc); cs = cstar(ck, w)
    y0s = [amp.render(x, dict(ck, clip=0)) for _, x, _ in st]
    ref = [(PM.loudness(y0), PM.loudness(amp.render(x, dict(ck, clip=0), cab=False)), PM.pdl_of(y0, amp.render(x * alin, dict(ck, clip=0)) / alin)) for (_, x, _), y0 in zip(st, y0s)]
    out = {"cstar": cs}
    for kb in KNOBS:
        c = max(cs * kb / 10, 0.05); p = R.point(ck, c); vs = []; Rm = None
        for dg, dm in ((0, 0), (2, 0), (0, 1)):
            kn = dict(ck, clip=c, cal_b=round(p["b"], 6), cal_g=round(p["g"] + dg, 6), cal_m=round(p["m"] + dm, 6)); rows = []; ys = []
            for (sn, x, f), (l0, l0n, p0) in zip(st, ref):
                y = amp.render(x, kn); yn = amp.render(x, kn, cab=False); ys.append(y)
                rows.append({"stim": sn, "lu": PM.loud_delta(PM.loudness(y), l0), "lu_cab0": PM.loud_delta(PM.loudness(yn), l0n), "pdl": PM.pdl_of(y, amp.render(x * alin, kn) / alin) - p0})
            vs.append(rows)
            if dg == 0 and dm == 0: Rm = float(np.mean([PM.difference_R(y0s[i], ys[i]) for i in range(4)]))
        out[str(kb)] = {"c": c, "v": vs, "R": Rm}
    return n, out
if __name__ == "__main__":
    cli = sys.argv[1]; w = json.load(open(sys.argv[2]))["w"]; ctx = {}
    for f in ("front_wide.json", "front_fit.json", "front_hot.json"): ctx.update(json.load(open(f)))
    ctx.pop("volume 10, master 10", None)
    res = json.load(open("travel.json")) if os.path.exists("travel.json") else {}
    todo = [n for n in ctx if n not in res]
    with ProcessPoolExecutor(4) as pp:
        for n, o in pp.map(run, [(cli, n, ctx[n]["knobs"], w) for n in todo]):
            res[n] = o; json.dump(res, open("travel.json", "w")); print(f"{n}: c* {o['cstar']:.2f}; R at the knob's 5 / 10 {o['5.0']['R']:.4f} / {o['10.0']['R']:.4f}", flush=True)
