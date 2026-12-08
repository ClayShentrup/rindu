"""The 181 fit/wide/hot contexts at the final pedal-out cap (the lead, 2026-12-04: 2.0 failed held-out 4242, stepped to 1.5): each
pedal-out context at c 0.75 and 1.5 with the shipped hold law's offsets (holdlaw.json, as the engine's header: H.offsets, the same
as heldcap.py), t under the strict hold and R 0 -> c of the four DIs (R >= 0.985: inaudible). Pedal-on contexts are as capfinal_on0.
  capfinal15.py CLI [--cap 1.5] [--jobs 4]"""
import sys, os, json, argparse, numpy as np
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_refit3 as R, clip_eval as CE, holdlaw as H
import amp_sanity as A
from percol import rules
from diag import load
def run(args):
    cli, n, ck, W, cs = args
    spec = json.load(open(R.SPEC)); spec['render_args'] = list(spec['render_args']) + ['cal_b', 'cal_g', 'cal_m']; amp = A.Amp(spec, cli); PM = A._perceptual(); cc = spec["clip_character"]
    alin = 10 ** (cc.get("linear_db", -40.0) / 20); st = CE.stimuli(cc); W_ = json.load(open("holdlaw.json"))
    y0s = [amp.render(x, dict(ck, clip=0)) for _, x, _ in st]
    ref = [(PM.loudness(y0), PM.loudness(amp.render(x, dict(ck, clip=0), cab=False)), PM.pdl_of(y0, amp.render(x * alin, dict(ck, clip=0)) / alin)) for (_, x, _), y0 in zip(st, y0s)]
    out = {}
    for c in (cs / 2, cs):
        p = R.point(ck, c); dg, dm = H.offsets(W_, ck, c)
        kn = dict(ck, clip=c, cal_b=round(p["b"], 6), cal_g=round(p["g"] + dg, 6), cal_m=round(p["m"] + dm, 6)); rows = []; ys = []
        for (sn, x, f), (l0, l0n, p0) in zip(st, ref):
            y = amp.render(x, kn); yn = amp.render(x, kn, cab=False); ys.append(y)
            rows.append({"stim": sn, "lu": PM.loud_delta(PM.loudness(y), l0), "lu_cab0": PM.loud_delta(PM.loudness(yn), l0n), "pdl": PM.pdl_of(y, amp.render(x * alin, kn) / alin) - p0})
        rr = rules(rows, W); t = max(abs(v) / L for _, v, L in rr); wlb = max(rr, key=lambda q: abs(q[1]) / q[2])[0]
        out[str(c)] = {"t": t, "bind": wlb, "R": float(np.mean([PM.difference_R(y0s[i], ys[i]) for i in range(4)])), "dG": dg, "dM": dm}
    return n, out
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cli"); ap.add_argument("--cap", type=float, default=1.5); ap.add_argument("--jobs", type=int, default=4); a = ap.parse_args()
    D = load(); rows = {r[0]: r for r in json.load(open("caprows3.json"))}; cs = json.load(open("capsample.json")); ctx = {}
    for f in ("front_wide.json", "front_fit.json", "front_hot.json"): ctx.update(json.load(open(f)))
    OUTF = f"capfinal_off{a.cap:g}.json"; res = json.load(open(OUTF)) if os.path.exists(OUTF) else {}
    jobs = []
    for n in D:
        if n in res or rows[n][11] >= 0.05: continue
        ck = cs[n]["knobs"] if n in cs else ctx[n]["knobs"]; W = D[n]["steps"][sorted(D[n]["steps"], key=float)[0]][3]
        jobs.append((a.cli, n, ck, W, a.cap))
    with ProcessPoolExecutor(a.jobs) as pp:
        for n, o in pp.map(run, jobs):
            res[n] = o; json.dump(res, open(OUTF, "w")); print(f"{n}: " + "; ".join(f"c {c}: t {v['t']:.2f} R {v['R']:.3f} ({v['bind'][:30]})" for c, v in o.items()), flush=True)
    fails = sorted(n for n, o in res.items() if max(v["t"] for v in o.values()) > 0.9); near = sorted(n for n, o in res.items() if 0.85 <= max(v["t"] for v in o.values()) <= 0.9)
    inaud = sorted(n for n, o in res.items() if o[str(a.cap)]["R"] >= 0.985)
    print(f"pedal out, c* {a.cap:g}: {len(res)} contexts, strict-hold failures {len(fails)}: {', '.join(fails)}; near misses (t 0.85-0.9) {len(near)}: {', '.join(near)}; inaudible (R >= 0.985 at c*) {len(inaud)}")
