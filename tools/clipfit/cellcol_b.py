"""The makeup gain cell as a third lever (the lead, 2026-12-04): for the capped contexts where soft-pick loudness binds, at the Clip steps from
the refit cap up (2.5 / 5 / 7.5 / 10), the prototype engine (r25/agc: the J201 shunt cell after node K, 5 ms / 150 ms detector) rendered at
the tables' (B, G, M) with the cell at D0 / T0 and the variants G + 2, M + 1, D + 2, T x 0.7; each context's best t at each step with dG,
dM, D, T free (D 0 .. 10 dB, T 0.2 .. 5 V), its new cap (t <= 1), and Clip 10's binding rules.
  cellcol.py CLI_AGC percol_out.json "ctx1|ctx2|..." [--solve-only]"""
import sys, os, json, numpy as np
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_refit3 as R, clip_eval as CE
import amp_sanity as A
from percol import rules
D0, T0 = 3.0, 1.0
VAR = [(0, 0, D0, T0), (2, 0, D0, T0), (0, 1, D0, T0), (0, 0, D0 + 2, T0), (0, 0, D0, T0 * 0.7)]
STEPS = [2.5, 5.0, 7.5, 10.0]
def steps_for(cap): return [10.0]
def run(args):
    cli, n, ck, cols = args
    spec = json.load(open(R.SPEC)); spec['render_args'] = list(spec['render_args']) + ['cal_b', 'cal_g', 'cal_m']; amp = A.Amp(spec, cli); PM = A._perceptual(); cc = spec["clip_character"]
    alin = 10 ** (cc.get("linear_db", -40.0) / 20); os.environ["AGC_D"] = "0"
    ref = [(PM.loudness(amp.render(x, dict(ck, clip=0))), PM.loudness(amp.render(x, dict(ck, clip=0), cab=False)), PM.pdl_of(amp.render(x, dict(ck, clip=0)), amp.render(x * alin, dict(ck, clip=0)) / alin)) for _, x, _ in CE.stimuli(cc)]
    out = {}
    for c in cols:
        p = R.point(ck, c); vs = []
        for dg, dm, d, t in VAR:
            os.environ["AGC_D"] = str(d); os.environ["AGC_T"] = str(t)
            kn = dict(ck, clip=c, cal_b=round(p["b"], 6), cal_g=round(p["g"] + dg, 6), cal_m=round(p["m"] + dm, 6)); rows = []
            for (sn, x, f), (l0, l0n, p0) in zip(CE.stimuli(cc), ref):
                y = amp.render(x, kn); yn = amp.render(x, kn, cab=False)
                rows.append({"stim": sn, "lu": PM.loud_delta(PM.loudness(y), l0), "lu_cab0": PM.loud_delta(PM.loudness(yn), l0n), "pdl": PM.pdl_of(y, amp.render(x * alin, kn) / alin) - p0})
            vs.append(rows)
        out[str(c)] = vs
    return n, out
def rsol(args):
    cli, n, ck, sol = args; t, dg, dm, d, tt = sol
    spec = json.load(open(R.SPEC)); spec['render_args'] = list(spec['render_args']) + ['cal_b', 'cal_g', 'cal_m']; amp = A.Amp(spec, cli); PM = A._perceptual(); cc = spec["clip_character"]
    p = R.point(ck, 10.0); Rs = []
    for sn, x, _ in CE.stimuli(cc)[:4]:
        os.environ["AGC_D"] = "0"; y0 = amp.render(x, dict(ck, clip=0))
        os.environ["AGC_D"] = str(d); os.environ["AGC_T"] = str(tt)
        y1 = amp.render(x, dict(ck, clip=10.0, cal_b=round(p["b"], 6), cal_g=round(p["g"] + dg, 6), cal_m=round(p["m"] + dm, 6))); Rs.append(float(PM.difference_R(y0, y1)))
    return n, float(np.mean(Rs))
def best4(vs, W):
    from scipy.optimize import linprog
    rr = [rules(v, W) for v in vs]; A_ = []; b_ = []
    for k in range(len(rr[0])):
        lb, v0, L = rr[0][k]; sg = (rr[1][k][1] - v0) / 2; sm = rr[2][k][1] - v0; sd = (rr[3][k][1] - v0) / 2; st = (rr[4][k][1] - v0) / np.log(0.7)
        A_ += [[sg, sm, sd, st, -L], [-sg, -sm, -sd, -st, -L]]; b_ += [-v0, v0]
    sol = linprog([0, 0, 0, 0, 1], A_ub=A_, b_ub=b_, bounds=[(-3, 15), (-12, 12), (-D0, 10 - D0), (np.log(0.2 / T0), np.log(5 / T0)), (0, None)], method="highs")
    x = sol.x; per = []
    for k in range(len(rr[0])):
        lb, v0, L = rr[0][k]; v = v0 + (rr[1][k][1] - v0) / 2 * x[0] + (rr[2][k][1] - v0) * x[1] + (rr[3][k][1] - v0) / 2 * x[2] + (rr[4][k][1] - v0) / np.log(0.7) * x[3]
        per.append((abs(v) / L, lb))
    return x[4], x[0], x[1], D0 + x[2], T0 * np.exp(x[3]), sorted(per, reverse=True)
if __name__ == "__main__":
    cli = sys.argv[1]; po = json.load(open(sys.argv[2])); names = sys.argv[3].split("|"); ctx = {}
    for f in ("front_wide.json", "front_fit.json", "front_hot.json"): ctx.update(json.load(open(f)))
    if "--solve-only" not in sys.argv:
        with ProcessPoolExecutor(4) as pp: res = dict(pp.map(run, [(cli, n, ctx[n]["knobs"], steps_for(po[n]["cap"])) for n in names]))
        json.dump(res, open("cellcol_b.json", "w"))
    res = json.load(open("cellcol_b.json")); out = {}
    for n in names:
        W = [r["w"] for r in ctx[n]["rows"]]; cap0 = po[n]["cap"]; pts = [(cap0, 1.0)]; sols = {}
        for c in sorted(res[n], key=float):
            t, dg, dm, d, tt, per = best4(res[n][c], W); sols[c] = (t, dg, dm, d, tt, per); pts.append((float(c), t))
        cap = cap0
        for (c0, t0), (c1, t1) in zip(pts, pts[1:]):
            if t1 <= 1.0: cap = c1; continue
            cap = c0 + (1.0 - t0) / (t1 - t0) * (c1 - c0) if t1 > t0 and t0 <= 1.0 else c0; break
        out[n] = {"cap0": cap0, "cap": cap, "steps": {c: list(s[:5]) for c, s in sols.items()}}
        print(f"{n}: refit cap {cap0:.1f} -> with the cell {cap:.1f}; t " + " ".join(f"@{c}: {s[0]:.2f} (dG {s[1]:+.1f}, dM {s[2]:+.1f}, D {s[3]:.1f} dB, T {s[4]:.2f} V)" for c, s in sols.items()), flush=True)
        if "10.0" in sols: print("      Clip 10, by rule: " + "; ".join(f"{lb.replace('the-puzzle-remains-lead 34-54 s', 'puzzle')} {v:.2f}" for v, lb in sols["10.0"][5][:6]), flush=True)
    json.dump(out, open("cellcol_b_out.json", "w"), indent=1)
    with ProcessPoolExecutor(4) as pp: rr = dict(pp.map(rsol, [(cli, n, ctx[n]["knobs"], out[n]["steps"]["10.0"]) for n in names]))
    for n in names: print(f"{n}: Clip 10 at the solution (dG >= -3): R 0->10 {rr[n]:.4f} ({'audible' if rr[n] < 0.985 else 'INAUDIBLE'})", flush=True)
