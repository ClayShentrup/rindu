"""(builder 10) the full rule rows of seed 5151's two strict-hold failures at 1.5 / 0.5, exactly as heldcap.py renders them
  faildetail.py CLI"""
import sys, os, json, numpy as np
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_refit3 as R, clip_eval as CE, holdlaw as H, amp_sanity as A
from percol import rules
def run(args):
    cli, n, ck, cs = args
    spec = json.load(open(R.SPEC)); spec['render_args'] = list(spec['render_args']) + ['cal_b', 'cal_g', 'cal_m']; amp = A.Amp(spec, cli); PM = A._perceptual(); cc = spec["clip_character"]
    alin = 10 ** (cc.get("linear_db", -40.0) / 20); st = CE.stimuli(cc); W_ = json.load(open("holdlaw.json"))
    g0 = float(ck["volume"]); a_, b_ = g0 - 0.5, g0 + 0.5; gp = (0.0, 1.0) if a_ < 0 else (9.0, 10.0) if b_ > 10 else (a_, b_)
    W = [abs(PM.pdl_of(amp.render(x, dict(ck, clip=0, volume=gp[1])), amp.render(x * alin, dict(ck, clip=0, volume=gp[1])) / alin) - PM.pdl_of(amp.render(x, dict(ck, clip=0, volume=gp[0])), amp.render(x * alin, dict(ck, clip=0, volume=gp[0])) / alin)) for _, x, _ in st]
    y0s = [amp.render(x, dict(ck, clip=0)) for _, x, _ in st]
    ref = [(PM.loudness(y0), PM.loudness(amp.render(x, dict(ck, clip=0), cab=False)), PM.pdl_of(y0, amp.render(x * alin, dict(ck, clip=0)) / alin)) for (_, x, _), y0 in zip(st, y0s)]
    on = ck.get("drive", 0) >= 0.05; out = {}
    for c in (cs / 2, cs):
        p = R.point(ck, c); dg, dm = (0.0, 0.0) if on else H.offsets(W_, ck, c)
        kn = dict(ck, clip=c, cal_b=round(p["b"], 6), cal_g=round(p["g"] + dg, 6), cal_m=round(p["m"] + dm, 6)); rows = []
        for (sn, x, f), (l0, l0n, p0) in zip(st, ref):
            y = amp.render(x, kn); yn = amp.render(x, kn, cab=False)
            rows.append({"stim": sn, "lu": PM.loud_delta(PM.loudness(y), l0), "lu_cab0": PM.loud_delta(PM.loudness(yn), l0n), "pdl": PM.pdl_of(y, amp.render(x * alin, kn) / alin) - p0})
        out[str(c)] = {"rules": [(lb, v, L, abs(v) / L) for lb, v, L in rules(rows, W)], "dG": dg, "dM": dm, "b": p["b"], "g": p["g"], "m": p["m"]}
    return n, ck, out
if __name__ == "__main__":
    cli = sys.argv[1]; pool = CE.random_contexts(5151, 640); want = {"s5151 17": 1.5, "s5151 8": 0.5}; jobs = []
    for n, ck, v in pool:
        nm = f"s5151 {n.split()[-1]}"
        if nm in want: jobs.append((cli, nm, ck, want[nm]))
    with ProcessPoolExecutor(2) as pp: res = list(pp.map(run, jobs))
    json.dump(res, open("faildetail_5151.json", "w"), indent=1)
    for n, ck, out in res:
        print(f"== {n}: {ck}")
        for c, o in out.items():
            print(f"  c {c}: dG {o['dG']:+.2f} dM {o['dM']:+.2f} (tables b {o['b']:.2f} g {o['g']:.2f} m {o['m']:.2f})")
            for lb, v, L, t in sorted(o["rules"], key=lambda q: -q[3])[:8]: print(f"    {lb:45s} {v:+.3f} (limit {L:.2f}) t {t:.2f}")
