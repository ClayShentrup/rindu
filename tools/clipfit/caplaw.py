"""Clip's cap law c*(features) (the lead's ruling, 2026-12-04): the largest knob travel each context's hold allows, as one smooth law of what
the controller already sees (Veff, the pedal's severity s, Master, the tone knobs, Glass, Sag): L = sum w_j phi_j(x) (a quadratic in Veff,
Master and s with their cross terms, linear in the rest), fitted by LP as the highest law under every context's refit cap less a margin
(maximise the summed travel; L1 on the curvature terms), then held softly under 10 (a soft minimum, 0.3 knee: C-infinity).
  caplaw.py [--margin 0.3] [--lam 0.05]"""
import json, sys, argparse, numpy as np
from scipy.optimize import linprog
NAMES = ["1", "v", "v2", "m", "m2", "vm", "s", "s2", "sv", "sm", "tre", "bas", "bod", "cut", "gla", "sag", "vtre", "vbas", "vbod", "vcut", "vgla", "vsag"]
CURV = {"v2", "m2", "vm", "s2", "sv", "sm", "vtre", "vbas", "vbod", "vcut", "vgla", "vsag"}
def phi(kv, s, tre, bas, bod, cut, gla, mas, sag):
    v = (kv - 5) / 5; m = (mas - 7) / 3; ss = s / 10
    t = [(tre - 5) / 5, (bas - 5) / 5, (bod - 5) / 5, (cut - 5) / 5, (gla - 5) / 5, (sag - 5) / 5]
    return np.array([1, v, v * v, m, m * m, v * m, ss, ss * ss, ss * v, ss * m] + t + [v * x for x in t])
def softmin(a, b, k=0.3): z = (b - a) / k; return b - k * np.log1p(np.exp(z)) if z < 50 else a
def law(w, x): return softmin(float(w @ phi(*x)), 10.0)
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--margin", type=float, default=0.3); ap.add_argument("--lam", type=float, default=0.05); a = ap.parse_args()
    rows = json.load(open("caprows.json")); P = np.array([phi(*r[2:]) for r in rows]); caps = np.array([r[1] for r in rows]); nb = P.shape[1]
    # variables: w (free), |curvature| aux; maximise sum L_i = sum P w, subject to P w <= cap - margin (capped) or <= 10.6 (uncapped, held to 10 by the soft min)
    # minimise the largest travel given up (then the total): g >= min(cap, 10) - L_i for every context; L_i <= cap_i - margin (capped) or 10.6
    ci = [j for j, nm in enumerate(NAMES) if nm in CURV]; nv = nb + len(ci) + 1; gi = nv - 1; tgt = np.minimum(caps, 10.0)
    c = np.zeros(nv); c[:nb] = -0.02 * P.sum(0); c[nb:nb + len(ci)] = a.lam; c[gi] = 1.0
    A = []; b = []
    for i in range(len(rows)):
        row = np.zeros(nv); row[:nb] = P[i]; A.append(row); b.append(caps[i] - a.margin if caps[i] < 10 else 10.6)
        row2 = np.zeros(nv); row2[:nb] = -P[i]; row2[gi] = -1; A.append(row2); b.append(-tgt[i])   # cap - L <= g
    for k, j in enumerate(ci):
        r1 = np.zeros(nv); r1[j] = 1; r1[nb + k] = -1; A.append(r1); b.append(0)
        r2 = np.zeros(nv); r2[j] = -1; r2[nb + k] = -1; A.append(r2); b.append(0)
    sol = linprog(c, A_ub=np.array(A), b_ub=np.array(b), bounds=[(None, None)] * nb + [(0, None)] * len(ci) + [(0, None)], method="highs")
    print(f"largest travel given up {sol.x[gi]:.2f}")
    w = sol.x[:nb]; json.dump({"names": NAMES, "w": list(w), "margin": a.margin}, open("caplaw.json", "w"), indent=1)
    print("weights: " + ", ".join(f"{n} {x:+.3f}" for n, x in zip(NAMES, w)))
    for r, p_ in zip(rows, P):
        L = law(w, r[2:]); print(f"  {r[0][:45]:45s} cap {r[1]:4.1f} -> law {L:4.1f} ({L - r[1]:+.1f})")
    print(f"travel given up: {np.mean([min(r[1], 10) - law(w, r[2:]) for r in rows]):.2f} knob units on average")
