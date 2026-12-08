"""Constant caps by pedal state, rendered (the lead's ruling, 2026-12-04): the improved hold law (dG, dM ridge-quadratic in the 12 MCU inputs,
one model per internal Clip point, fitted on all 181 contexts to each context's best dG, dM there) rendered natively through cal_* at each
context's candidate points: pedal off c in {1.0, 1.25, 2.0, 2.5} (the candidates 2.0 and 2.5 and their halves), pedal on c in {0.25, 0.375,
0.5, 0.75, 1.0} (0.5, 0.75, 1.0 and their halves). Per point: t under the strict hold (current rules, soft-pick pdl out, no shift) and R 0 -> c
of the four DIs. Writes capfinal.json (resumable).
  capfinal.py CLI [--jobs 4]"""
import sys, os, json, argparse, numpy as np
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_refit3 as R, clip_eval as CE
import amp_sanity as A
from percol import rules
from diag import load
from ccap import at, best2
OFF = [1.0, 1.25, 2.0, 2.5]; ON = [0.25, 0.375, 0.5, 0.75, 1.0]
def laws(D):
    names = list(D); X = np.array([D[n]["x"] for n in names]); F = np.c_[np.ones(len(X)), X, X ** 2, X[:, [0]] * X[:, 1:]]; out = {}
    for c in sorted(set(OFF + ON)):
        S = np.array([best2(*at(D[n], c)[:4])[:2] for n in names]); R_ = F.T @ F + 0.5 * np.eye(F.shape[1])
        wg = np.linalg.solve(R_, F.T @ S[:, 0]); wm = np.linalg.solve(R_, F.T @ S[:, 1])
        for i, n in enumerate(names): out.setdefault(n, {})[str(c)] = (float(F[i] @ wg), float(F[i] @ wm))
    return out
def run(args):
    cli, n, ck, W, pts = args
    spec = json.load(open(R.SPEC)); spec['render_args'] = list(spec['render_args']) + ['cal_b', 'cal_g', 'cal_m']; amp = A.Amp(spec, cli); PM = A._perceptual(); cc = spec["clip_character"]
    alin = 10 ** (cc.get("linear_db", -40.0) / 20); st = CE.stimuli(cc)
    y0s = [amp.render(x, dict(ck, clip=0)) for _, x, _ in st]
    ref = [(PM.loudness(y0), PM.loudness(amp.render(x, dict(ck, clip=0), cab=False)), PM.pdl_of(y0, amp.render(x * alin, dict(ck, clip=0)) / alin)) for (_, x, _), y0 in zip(st, y0s)]
    out = {}
    for c, (dg, dm) in pts.items():
        p = R.point(ck, float(c)); kn = dict(ck, clip=float(c), cal_b=round(p["b"], 6), cal_g=round(p["g"] + dg, 6), cal_m=round(p["m"] + dm, 6)); rows = []; ys = []
        for (sn, x, f), (l0, l0n, p0) in zip(st, ref):
            y = amp.render(x, kn); yn = amp.render(x, kn, cab=False); ys.append(y)
            rows.append({"stim": sn, "lu": PM.loud_delta(PM.loudness(y), l0), "lu_cab0": PM.loud_delta(PM.loudness(yn), l0n), "pdl": PM.pdl_of(y, amp.render(x * alin, kn) / alin) - p0})
        rr = rules(rows, W); t = max(abs(v) / L for _, v, L in rr); wlb = max(rr, key=lambda q: abs(q[1]) / q[2])[0]
        out[c] = {"t": t, "bind": wlb, "R": float(np.mean([PM.difference_R(y0s[i], ys[i]) for i in range(4)])), "dG": dg, "dM": dm}
    return n, out
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cli"); ap.add_argument("--jobs", type=int, default=4); ap.add_argument("--zero-on", action="store_true", help="pedal-on contexts only, with no hold-law offsets (the tables as they are)"); a = ap.parse_args()
    D = load(); L = laws(D); json.dump(L, open("capfinal_laws.json", "w"))
    rows = {r[0]: r for r in json.load(open("caprows3.json"))}; cs = json.load(open("capsample.json")); ctx = {}
    for f in ("front_wide.json", "front_fit.json", "front_hot.json"): ctx.update(json.load(open(f)))
    OUTF = "capfinal_on0.json" if a.zero_on else "capfinal.json"
    res = json.load(open(OUTF)) if os.path.exists(OUTF) else {}
    jobs = []
    for n in D:
        if n in res: continue
        on = rows[n][11] >= 0.05
        if a.zero_on and not on: continue
        pts = {str(c): ((0.0, 0.0) if a.zero_on else L[n][str(c)]) for c in (ON if on else OFF)}
        ck = cs[n]["knobs"] if n in cs else ctx[n]["knobs"]; W = D[n]["steps"][sorted(D[n]["steps"], key=float)[0]][3]
        jobs.append((a.cli, n, ck, W, pts))
    with ProcessPoolExecutor(a.jobs) as pp:
        for n, o in pp.map(run, jobs):
            res[n] = o; json.dump(res, open(OUTF, "w")); print(f"{n}: " + "; ".join(f"c {c}: t {v['t']:.2f} R {v['R']:.3f}" for c, v in o.items()), flush=True)
