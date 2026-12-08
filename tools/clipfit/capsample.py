"""More cap data for the cap law (proposed, option 1): N contexts from a Latin hypercube (seed 7070, neither the fit's 1203 nor the held-out 4242)
over Volume 1-10, Master 3-10, Treble, Bass, Body, Cut 0-10, Glass and Sag (0 in a third each), the pedal on in half (Drive 0.5-10, Fuzz,
Level 2-10); per context: the pdl windows (Clip 0 at Volume -/+0.5), Clip 0's references, and at the knob 5 / 7.5 / 10 the tables' (B, G, M)
and G + 2, M + 1 (cal_*); then each step's best t with its own dG, dM (percol.best) and the refit cap (t <= 1, linear between 0 and the steps).
  capsample.py CLI [--n 120] [--jobs 4]"""
import sys, os, json, argparse, numpy as np
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_refit3 as R, clip_eval as CE
import amp_sanity as A
from percol import best
STEPS = [5.0, 7.5, 10.0]
def lhs(n, seed=7070):
    rng = np.random.default_rng(seed); cols = 12; u = np.zeros((n, cols))
    for j in range(cols): u[:, j] = (rng.permutation(n) + rng.uniform(size=n)) / n
    out = []
    for i in range(n):
        k = {"volume": round(1 + 9 * u[i, 0], 2), "master": round(3 + 7 * u[i, 1], 1), "treble": round(10 * u[i, 2], 1), "bass": round(10 * u[i, 3], 1),
             "body": round(10 * u[i, 4], 1), "cut": round(10 * u[i, 5], 1), "glass": round(10 * u[i, 6], 1) if u[i, 7] > 1 / 3 else 0.0, "sag": round(10 * u[i, 8], 1) if u[i, 9] > 1 / 3 else 0.0}
        if u[i, 10] > 0.5: rr = np.random.default_rng(seed + i); k.update(drive=round(float(rr.uniform(0.5, 10)), 2), fuzz=round(float(rr.uniform(0, 10)), 1), level=round(float(rr.uniform(2, 10)), 1))
        out.append((f"cap {i}", k))
    return out
def run(args):
    cli, n, ck = args
    spec = json.load(open(R.SPEC)); spec['render_args'] = list(spec['render_args']) + ['cal_b', 'cal_g', 'cal_m']; amp = A.Amp(spec, cli); PM = A._perceptual(); cc = spec["clip_character"]
    alin = 10 ** (cc.get("linear_db", -40.0) / 20); st = CE.stimuli(cc)
    g0 = float(ck["volume"]); a_, b_ = g0 - 0.5, g0 + 0.5; gp = (0.0, 1.0) if a_ < 0 else (9.0, 10.0) if b_ > 10 else (a_, b_)
    W = [abs(PM.pdl_of(amp.render(x, dict(ck, clip=0, volume=gp[1])), amp.render(x * alin, dict(ck, clip=0, volume=gp[1])) / alin) - PM.pdl_of(amp.render(x, dict(ck, clip=0, volume=gp[0])), amp.render(x * alin, dict(ck, clip=0, volume=gp[0])) / alin)) for _, x, _ in st]
    y0s = [amp.render(x, dict(ck, clip=0)) for _, x, _ in st]
    ref = [(PM.loudness(y0), PM.loudness(amp.render(x, dict(ck, clip=0), cab=False)), PM.pdl_of(y0, amp.render(x * alin, dict(ck, clip=0)) / alin)) for (_, x, _), y0 in zip(st, y0s)]
    out = {"knobs": ck, "W": W, "steps": {}}
    force = n.startswith("master ") or n.startswith("near ")   # (the lead: knob 2.5 too where caps under 5 are expected)
    def step(c):
        p = R.point(ck, c); vs = []; Rm = None
        for dg, dm in ((0, 0), (2, 0), (0, 1)):
            kn = dict(ck, clip=c, cal_b=round(p["b"], 6), cal_g=round(p["g"] + dg, 6), cal_m=round(p["m"] + dm, 6)); rows = []; ys = []
            for (sn, x, f), (l0, l0n, p0) in zip(st, ref):
                y = amp.render(x, kn); yn = amp.render(x, kn, cab=False); ys.append(y)
                rows.append({"stim": sn, "lu": PM.loud_delta(PM.loudness(y), l0), "lu_cab0": PM.loud_delta(PM.loudness(yn), l0n), "pdl": PM.pdl_of(y, amp.render(x * alin, kn) / alin) - p0})
            vs.append(rows)
            if dg == 0 and dm == 0: Rm = float(np.mean([PM.difference_R(y0s[i], ys[i]) for i in range(4)]))
        t, dg_, dm_, _ = best(vs[0], vs[1], vs[2], W); out["steps"][str(c)] = {"v": vs, "t": t, "dG": dg_, "dM": dm_, "R": Rm}
    for c in STEPS: step(c)
    if force or out["steps"]["5.0"]["t"] > 1.0: step(2.5)
    C = [0.0] + sorted(float(c) for c in out["steps"]); ts = [0.0] + [out["steps"][str(c)]["t"] for c in C[1:]]; cap = 0.0
    for i in range(1, len(C)):
        if ts[i] <= 1.0: cap = C[i]; continue
        u = (1.0 - ts[i - 1]) / (ts[i] - ts[i - 1]) if ts[i] > ts[i - 1] else 0.0; cap = C[i - 1] + u * (C[i] - C[i - 1]); break
    out["cap"] = cap; return n, out
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cli"); ap.add_argument("--n", type=int, default=120); ap.add_argument("--jobs", type=int, default=4); ap.add_argument("--list", help="a JSON [[name, knobs], ...] in place of the hypercube"); a = ap.parse_args()
    ctx = json.load(open(a.list)) if a.list else lhs(a.n); res = json.load(open("capsample.json")) if os.path.exists("capsample.json") else {}
    todo = [(n, k) for n, k in ctx if n not in res]
    with ProcessPoolExecutor(a.jobs) as pp:
        for n, o in pp.map(run, [(a.cli, n, k) for n, k in todo]):
            res[n] = o; json.dump(res, open("capsample.json", "w"))
            print(f"{n}: cap {o['cap']:.1f}; t at " + " ".join(f"{c}: {o['steps'][c]['t']:.2f}" for c in sorted(o['steps'], key=float)) + f"; R at 10 {o['steps']['10.0']['R']:.3f}; {o['knobs']}", flush=True)
