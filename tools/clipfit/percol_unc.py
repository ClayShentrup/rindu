"""Per-context refit along Clip (the lead, 2026-12-03): for each capped context, at Clip 2.5 / 5 / 7.5 the drive and makeup slopes (cal_* at
the tables' (B, G + 2, M) and (B, G, M + 1)), against the native base renders in front_*.json; with metrics3_g12.json's at Clip 10. Then
each context's best t at each step with its own dG, dM (one context alone: its pedal and Master terms reduce to these two) under the current
rules (soft-pick pdl out), its refit cap (t <= 1, linear between steps) and, at Clip 10, the binding rows by stimulus.
  percol.py CLI frontier_caps.json [--solve-only]"""
import sys, os, json, numpy as np
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_refit3 as R, clip_eval as CE
import amp_sanity as A
COLS = [2.5, 5.0, 7.5]
def run(args):
    cli, n, ck = args
    spec = json.load(open(R.SPEC)); spec['render_args'] = list(spec['render_args']) + ['cal_b', 'cal_g', 'cal_m']; amp = A.Amp(spec, cli); PM = A._perceptual(); cc = spec["clip_character"]
    alin = 10 ** (cc.get("linear_db", -40.0) / 20)
    ref = [(PM.loudness(amp.render(x, dict(ck, clip=0))), PM.loudness(amp.render(x, dict(ck, clip=0), cab=False)), PM.pdl_of(amp.render(x, dict(ck, clip=0)), amp.render(x * alin, dict(ck, clip=0)) / alin)) for _, x, _ in CE.stimuli(cc)]
    out = {}
    for c in COLS:
        p = R.point(ck, c); vs = []
        for dg, dm in ((2.0, 0.0), (0.0, 1.0)):
            kn = dict(ck, clip=c, cal_b=round(p["b"], 6), cal_g=round(p["g"] + dg, 6), cal_m=round(p["m"] + dm, 6)); rows = []
            for (sn, x, f), (l0, l0n, p0) in zip(CE.stimuli(cc), ref):
                y = amp.render(x, kn); yn = amp.render(x, kn, cab=False)
                rows.append({"stim": sn, "lu": PM.loud_delta(PM.loudness(y), l0), "lu_cab0": PM.loud_delta(PM.loudness(yn), l0n), "pdl": PM.pdl_of(y, amp.render(x * alin, kn) / alin) - p0})
            vs.append(rows)
        out[str(c)] = vs
    return n, out
def rules(rows, W):
    r = []
    for x, w in zip(rows, W):
        r += [(x["stim"] + "|lu", x["lu"], 1.0), (x["stim"] + "|lu_cab0", x["lu_cab0"], 1.0)]
        if "soft" not in x["stim"]: r.append((x["stim"] + "|pdl", x["pdl"], max(w, 0.4)))
    pj = [(x["pdl"], w) for x, w in zip(rows, W) if "soft" not in x["stim"]]
    r.append(("mean pdl", float(np.mean([p for p, _ in pj])), max(float(np.mean([w for _, w in pj])), 0.2)))
    return r
def best(base, vg, vm, W):
    from scipy.optimize import linprog
    r0, rg, rm = rules(base, W), rules(vg, W), rules(vm, W); A_ = []; b_ = []
    for (lb, v0, L), (_, g_, _), (_, m_, _) in zip(r0, rg, rm):
        sg, sm = (g_ - v0) / 2, m_ - v0; A_ += [[sg, sm, -L], [-sg, -sm, -L]]; b_ += [-v0, v0]
    sol = linprog([0, 0, 1], A_ub=A_, b_ub=b_, bounds=[(-30, 15), (-12, 12), (0, None)], method="highs"); dg, dm, t = sol.x
    per = [(abs(v0 + (g_ - v0) / 2 * dg + (m_ - v0) * dm) / L, lb) for (lb, v0, L), (_, g_, _), (_, m_, _) in zip(r0, rg, rm)]
    return t, dg, dm, sorted(per, reverse=True)
if __name__ == "__main__":
    cli = sys.argv[1]; caps = json.load(open(sys.argv[2])); ctx = {}
    for f in ("front_wide.json", "front_fit.json", "front_hot.json"): ctx.update(json.load(open(f)))
    m3 = json.load(open("metrics3_g12.json"))
    if "--solve-only" not in sys.argv:
        with ProcessPoolExecutor(4) as pp: res = dict(pp.map(run, [(cli, n, ctx[n]["knobs"]) for n in caps]))
        json.dump(res, open("percol_unc.json", "w"))
    res = json.load(open("percol_unc.json")); out = {}
    for n in caps:
        W = [r["w"] for r in ctx[n]["rows"]]; ts = [0.0]; sols = {}
        for c in COLS + [10.0]:
            if c < 10: base = [dict(stim=r["stim"], **{k: r[str(c)][k] for k in ("lu", "lu_cab0", "pdl")}) for r in ctx[n]["rows"]]; vg, vm = res[n][str(c)]
            else: base, vg, vm = m3[n][0], m3[n][1], m3[n][2]
            t, dg, dm, per = best(base, vg, vm, W); ts.append(t); sols[c] = (t, dg, dm, per)
        C = [0.0] + COLS + [10.0]; cap = 0.0
        for i in range(1, len(C)):
            if ts[i] <= 1.0: cap = C[i]; continue
            u = (1.0 - ts[i - 1]) / (ts[i] - ts[i - 1]) if ts[i] > ts[i - 1] else 0.0; cap = C[i - 1] + u * (C[i] - C[i - 1]); break
        Rb = [1.0] + [float(np.mean([r[str(c)]["R"] for r in ctx[n]["rows"][:4]])) for c in COLS + [10.0]]
        Rcap = float(np.interp(cap, C, Rb)); out[n] = dict(old_cap=caps[n], cap=cap, t=ts[1:], R_cap_base=Rcap, sol10=sols[10.0][:3], sols={str(c): list(sols[c][:3]) for c in sols})
        print(f"{n}: cap {caps[n]:.1f} -> refit cap {cap:.1f}; refit t at 2.5/5/7.5/10 " + " ".join(f"{t:.2f}" for t in ts[1:]) + f" (dG/dM at 10 {sols[10.0][1]:+.1f}/{sols[10.0][2]:+.1f}); R at the cap (tables' R, before the refit's dG) {Rcap:.3f}", flush=True)
        if n in ("fit 4", "fit 6", "fit 13", "fit 15", "fit 10", "fit 23", "fit 5"):
            print("      Clip 10 refit, by rule (ratio to its limit): " + "; ".join(f"{lb.replace('the-puzzle-remains-lead 34-54 s', 'puzzle')} {v:.2f}" for v, lb in sols[10.0][3][:10]), flush=True)
    json.dump(out, open("percol_unc_out.json", "w"), indent=1)
