"""The lead's three diagnostics (2026-12-04), from the renders already made (181 contexts):
 1. at Clip 10 (and 5): (i) t as the engine's hold sets it (the tables' B, G, M, no offset); (ii) t with dG, dM solved per context (the best any
    hold of these two levers can do); their distributions and how many have (ii) > 1;
 2. at each capped context, the first step past its cap: the binding rules of (ii), the stimulus, and the sign (pdl + = dirtier than Clip 0,
    loudness + = louder);
 3. a hold law: dG, dM at Clip 10 and 5 as smooth (quadratic, ridge) functions of the 12 MCU inputs, leave-one-out; t at the predicted offsets
    (linearised from each context's own slopes); how many stay under 0.8."""
import json, numpy as np
from percol import rules, best
def load():
    cs = json.load(open("capsample.json")); po = json.load(open("percol_out.json")); pc = json.load(open("percol.json")); pu = json.load(open("percol_unc.json"))
    m3 = json.load(open("metrics3_g12.json")); ctx = {}
    for f in ("front_wide.json", "front_fit.json", "front_hot.json"): ctx.update(json.load(open(f)))
    rows = json.load(open("caprows3.json")); D = {}
    for r in rows:
        n = r[0]; e = {"cap": r[1], "x": [r[2] / 10, r[3] / 25, r[4] / 10, r[5] / 10, r[6] / 10, r[7] / 10, r[8] / 10, r[9] / 10, r[10] / 10, float(r[11] >= 0.05), r[12] / 10, r[13] / 10], "steps": {}}
        if n in cs:
            W = cs[n]["W"]
            for c, s in cs[n]["steps"].items(): e["steps"][c] = (s["v"][0], s["v"][1], s["v"][2], W)
        else:
            W = [q["w"] for q in ctx[n]["rows"]]; src = pc if n in pc else pu
            for c in ("2.5", "5.0", "7.5"):
                base = [dict(stim=q["stim"], **{k: q[c][k] for k in ("lu", "lu_cab0", "pdl")}) for q in ctx[n]["rows"]]; e["steps"][c] = (base, src[n][c][0], src[n][c][1], W)
            mk = n if n in m3 else "hot, master 10"; e["steps"]["10.0"] = (m3[mk][0], m3[mk][1], m3[mk][2], W)
        D[n] = e
    return D
def t_of(v, W): return max(abs(x) / L for _, x, L in rules(v, W))
def main():
    D = load(); print(f"{len(D)} contexts")
    for c in ("5.0", "10.0"):
        ti = []; tii = []
        for n, e in D.items():
            v0, vg, vm, W = e["steps"][c]; ti.append(t_of(v0, W)); tii.append(best(v0, vg, vm, W)[0])
        ti, tii = np.array(ti), np.array(tii)
        q = lambda a: " / ".join(f"{np.percentile(a, p):.2f}" for p in (10, 25, 50, 75, 90))
        print(f"Clip {c}: (i) the engine's hold: t 10/25/50/75/90th {q(ti)}, over 1 at {int((ti > 1).sum())}; (ii) per-context best dG, dM: {q(tii)}, over 1 at {int((tii > 1).sum())}, over 0.8 at {int((tii > 0.8).sum())}")
    # 2. binding rules just past the cap
    from collections import Counter
    kinds = Counter(); stims = Counter(); signs = Counter(); lines = []
    for n, e in D.items():
        if e["cap"] >= 10: continue
        c = min((s for s in e["steps"] if float(s) > e["cap"] - 1e-9), key=float, default="10.0")
        v0, vg, vm, W = e["steps"][c]; t, dg, dm, per = best(v0, vg, vm, W)
        r0 = {lb: (x, L) for lb, x, L in rules(v0, W)}; rg = {lb: x for lb, x, L in rules(vg, W)}; rm = {lb: x for lb, x, L in rules(vm, W)}
        top = [(v, lb) for v, lb in per if v >= t - 1e-3]
        for v, lb in top:
            x0, L = r0[lb]; val = x0 + (rg[lb] - x0) / 2 * dg + (rm[lb] - x0) * dm
            k = "mean pdl" if lb == "mean pdl" else ("pdl" if lb.endswith("|pdl") else "loudness"); kinds[k] += 1
            st = lb.split("|")[0] if lb != "mean pdl" else "mean"; stims[(st, k)] += 1; signs[(k, "+" if val > 0 else "-")] += 1
        lines.append(f"  {n[:40]:40s} cap {e['cap']:.1f}, step {c}: t {t:.2f}; " + "; ".join(f"{lb.replace('the-puzzle-remains-lead 34-54 s', 'puzzle')[:38]} {('+' if (r0[lb][0] + (rg[lb] - r0[lb][0]) / 2 * dg + (rm[lb] - r0[lb][0]) * dm) > 0 else '-')}" for v, lb in top))
    print("2. binding rules just past each cap (ties counted): " + ", ".join(f"{k} {v}" for k, v in kinds.most_common()))
    print("   by sign: " + ", ".join(f"{k[0]} {k[1]} {v}" for k, v in signs.most_common()))
    print("   by stimulus: " + ", ".join(f"{s[0].replace('the-puzzle-remains-lead 34-54 s', 'puzzle')[:30]} ({s[1]}) {v}" for s, v in stims.most_common(14)))
    open("diag_binding.txt", "w").write("\n".join(lines))
    # 3. a smooth hold law, leave-one-out
    names = list(D); X = np.array([D[n]["x"] for n in names]); F = np.c_[np.ones(len(X)), X, X ** 2, X[:, [0]] * X[:, 1:]]
    for c in ("5.0", "10.0"):
        sol = {n: best(*D[n]["steps"][c])[1:3] for n in names}; G = np.array([sol[n][0] for n in names]); M = np.array([sol[n][1] for n in names])
        tl = []
        for i, n in enumerate(names):
            m = np.arange(len(names)) != i; A = F[m]; R_ = A.T @ A + 0.5 * np.eye(A.shape[1])
            g = F[i] @ np.linalg.solve(R_, A.T @ G[m]); mm = F[i] @ np.linalg.solve(R_, A.T @ M[m])
            v0, vg, vm, W = D[n]["steps"][c]; r0, rg, rm = rules(v0, W), rules(vg, W), rules(vm, W)
            tl.append(max(abs(x0 + (xg - x0) / 2 * g + (xm - x0) * mm) / L for (_, x0, L), (_, xg, _), (_, xm, _) in zip(r0, rg, rm)))
        tl = np.array(tl)
        print(f"3. hold law at Clip {c}: leave-one-out t 10/25/50/75/90th " + " / ".join(f"{np.percentile(tl, p):.2f}" for p in (10, 25, 50, 75, 90)) + f"; under 0.8 at {int((tl < 0.8).sum())}/{len(tl)}, under 1 at {int((tl < 1).sum())}")
if __name__ == "__main__": main()
