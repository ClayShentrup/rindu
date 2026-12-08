"""The joint fit along the cap law's travel (the lead's ruling, 2026-12-04): offsets to the LED drive and the makeup per (Volume row, Clip column
node 1..10, bilinear as the tables), the Master correction dC[m][r] and the pedal terms dGp / dMp[r][s] (as clip_refit3, carried as
(column / 10)^2), from travel.json's renders at each context's knob 5 and 10. Phase 1: the smallest t (current rules, soft-pick pdl out). Phase 2,
if t <= 1: the hold as a hard constraint (t <= 1 - slack) and the drive maximised (audibility: the summed dG over the points), with L1 smoothness
along rows and columns.
  clip_refit5.py --out off5.json [--slack 0.05] [--lam 0.02]"""
import sys, os, json, argparse, numpy as np
from scipy.optimize import linprog
from scipy.sparse import lil_matrix
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_refit3 as R3, verify_rindu as VR
from percol import rules
from clip_refit2 import outcorr_nodes
NS = len(R3.S_NODES)
def colw(cu):
    x = min(max(cu, 0.0), 10.0)
    if x < 1: return {1: x}      # (column 0 transparent: no offset; ramp to node 1)
    j = min(9, int(x)); u = x - j; return {j: 1 - u, j + 1: u} if j >= 1 else {1: 1.0}
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--slack", type=float, default=0.05); ap.add_argument("--lam", type=float, default=0.02)
    ap.add_argument("--bound", type=float, default=12.0); a = ap.parse_args()
    tr = json.load(open("travel.json")); ctx = {}
    for f in ("front_wide.json", "front_fit.json", "front_hot.json"): ctx.update(json.load(open(f)))
    nm = len(outcorr_nodes()); idx = {}
    def add(k): idx[k] = len(idx)
    for r in range(11):
        for j in range(1, 11): add(("G", r, j)); add(("M", r, j))
    for m in range(nm):
        for r in range(11): add(("C", m, r))
    for r in range(11):
        for s in range(1, NS): add(("Gp", r, s)); add(("Mp", r, s))
    nx = len(idx); data = []
    for n, o in tr.items():
        W = [r["w"] for r in ctx[n]["rows"]]; ck = ctx[n]["knobs"]
        for kb in ("5.0", "10.0"):
            c = o[kb]["c"]; p = R3.point(ck, c); cu = VR.clip_column(p["kv"], c); cw = (cu / 10) ** 2
            r0, rg, rm = (rules(v, W) for v in o[kb]["v"]); coef_g = {}; coef_m = {}
            for r, wr in p["wr"].items():
                for j, wc in colw(cu).items(): coef_g[idx[("G", r, j)]] = coef_g.get(idx[("G", r, j)], 0) + wr * wc; coef_m[idx[("M", r, j)]] = coef_m.get(idx[("M", r, j)], 0) + wr * wc
                for m in range(nm): coef_m[idx[("C", m, r)]] = coef_m.get(idx[("C", m, r)], 0) + wr * p["wm"][m] * cw
                for s in range(1, NS):
                    if p["ws"][s]: coef_g[idx[("Gp", r, s)]] = coef_g.get(idx[("Gp", r, s)], 0) + wr * p["ws"][s] * cw; coef_m[idx[("Mp", r, s)]] = coef_m.get(idx[("Mp", r, s)], 0) + wr * p["ws"][s] * cw
            for (lb, v0, L), (_, vg, _), (_, vm, _) in zip(r0, rg, rm):
                data.append((n, kb, lb, v0, (vg - v0) / 2, vm - v0, L, coef_g, coef_m))
    pens = []
    for f_ in ("G", "M"):
        for r in range(11):
            for j in range(2, 10): pens.append({idx[(f_, r, j - 1)]: 1, idx[(f_, r, j)]: -2, idx[(f_, r, j + 1)]: 1})
        for j in range(1, 11):
            for r in range(1, 10): pens.append({idx[(f_, r - 1, j)]: 1, idx[(f_, r, j)]: -2, idx[(f_, r + 1, j)]: 1})
    def build(phase, t_cap=None):
        nv = nx + 1 + len(pens); ti = nx; Au = lil_matrix((2 * len(data) + 2 * len(pens), nv)); b = []; k = 0
        for n, kb, lb, v0, sg, sm, L, cg, cm in data:
            row = {}
            for i, x in cg.items(): row[i] = row.get(i, 0) + sg * x
            for i, x in cm.items(): row[i] = row.get(i, 0) + sm * x
            for sgn in (1, -1):
                for i, x in row.items(): Au[k, i] = sgn * x
                if phase == 1: Au[k, ti] = -L; b.append(-sgn * v0)
                else: b.append(t_cap * L - sgn * v0)
                k += 1
        for q, pz in enumerate(pens):
            for sgn in (1, -1):
                for i, x in pz.items(): Au[k, i] = sgn * x
                Au[k, nx + 1 + q] = -1; b.append(0.0); k += 1
        cost = np.zeros(nv); cost[nx + 1:] = a.lam
        if phase == 1: cost[ti] = 1.0
        else:
            for n, kb, lb, v0, sg, sm, L, cg, cm in data:
                if lb.endswith("mean pdl"):   # (one per point: the drive there, maximised)
                    for i, x in cg.items(): cost[i] -= x
        bnd = [(-a.bound, a.bound)] * nx + [((0, None) if phase == 1 else (0, 0))] + [(0, None)] * len(pens)
        return cost, Au.tocsr(), np.array(b), bnd
    c1, A1, b1, bd1 = build(1); s1 = linprog(c1, A_ub=A1, b_ub=b1, bounds=bd1, method="highs")
    t = s1.x[nx]; print(f"phase 1: the smallest joint t {t:.2f} over {len(tr)} contexts x 2 points", flush=True); x = s1.x[:nx]
    if t <= 1 - a.slack:
        c2, A2, b2, bd2 = build(2, 1 - a.slack); s2 = linprog(c2, A_ub=A2, b_ub=b2, bounds=bd2, method="highs")
        if s2.status == 0: x = s2.x[:nx]; print("phase 2: the hold held at t <= %.2f, the drive maximised" % (1 - a.slack))
    worst = {}
    for n, kb, lb, v0, sg, sm, L, cg, cm in data:
        v = v0 + sg * sum(x[i] * w for i, w in cg.items()) + sm * sum(x[i] * w for i, w in cm.items()); key = (n, kb); worst[key] = max(worst.get(key, 0), abs(v) / L)
    for (n, kb), v in sorted(worst.items(), key=lambda kv: -kv[1])[:15]: print(f"  predicted t {v:.2f}: {n} at the knob's {kb}")
    json.dump({"vars": {"|".join(map(str, k)): float(x[i]) for k, i in idx.items()}, "t": float(t), "pred": {f"{n}|{kb}": v for (n, kb), v in worst.items()}}, open(a.out, "w"), indent=1)
if __name__ == "__main__": main()
