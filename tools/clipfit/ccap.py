"""The constant cap (the lead's ruling, 2026-12-04): for c* in 2 .. 5, at every one of the 181 contexts, the strict hold at internal Clip c* and
c*/2 (the knob's 10 and 5), with (a) the engine's current hold (the tables, no offsets) and (b) the improved hold law: dG, dM as ridge-
quadratic functions of the 12 MCU inputs (fitted to each context's best dG, dM at that internal Clip), judged leave-one-out, t from each
context's own rendered slopes. Points between the rendered steps (0, 2.5 where rendered, 5, 7.5, 10) are interpolated linearly in Clip
(the rule values and their slopes; at 0 everything is 0). Fails: t > 1 - margin (0.1).
  ccap.py [--margin 0.1]"""
import json, argparse, numpy as np
from percol import rules, best
from diag import load
def at(e, c):
    """the context's (v0, vg, vm) rule arrays at internal Clip c, interpolated; W"""
    ks = sorted(e["steps"], key=float); W = e["steps"][ks[0]][3]
    pts = [(0.0, None)] + [(float(k), e["steps"][k]) for k in ks]
    lab = [lb for lb, _, _ in rules(e["steps"][ks[0]][0], W)]; L = np.array([Lr for _, _, Lr in rules(e["steps"][ks[0]][0], W)])
    def arr(s): return [np.array([x for _, x, _ in rules(s[i], W)]) for i in range(3)]
    for (c0, s0), (c1, s1) in zip(pts, pts[1:]):
        if c <= c1 + 1e-9:
            a1 = arr(s1); a0 = [np.zeros_like(a1[0])] * 3 if s0 is None else arr(s0); u = (c - c0) / (c1 - c0)
            v0 = (1 - u) * a0[0] + u * a1[0]; sg = (1 - u) * ((a0[1] - a0[0]) / 2) + u * ((a1[1] - a1[0]) / 2); sm = (1 - u) * (a0[2] - a0[0]) + u * (a1[2] - a1[0])
            if s0 is None: sg, sm = u * ((a1[1] - a1[0]) / 2), u * (a1[2] - a1[0])
            return v0, sg, sm, L, lab
    a1 = arr(pts[-1][1]); return a1[0], (a1[1] - a1[0]) / 2, a1[2] - a1[0], L, lab
def best2(v0, sg, sm, L):
    from scipy.optimize import linprog
    A = []; b = []
    for i in range(len(L)): A += [[sg[i], sm[i], -L[i]], [-sg[i], -sm[i], -L[i]]]; b += [-v0[i], v0[i]]
    s = linprog([0, 0, 1], A_ub=A, b_ub=b, bounds=[(-30, 15), (-12, 12), (0, None)], method="highs"); return s.x
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--margin", type=float, default=0.1); a = ap.parse_args()
    D = load(); names = list(D); X = np.array([D[n]["x"] for n in names]); F = np.c_[np.ones(len(X)), X, X ** 2, X[:, [0]] * X[:, 1:]]
    lim = 1 - a.margin; out = {}
    for cs in (2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0):
        res = {}
        for c in (cs / 2, cs):
            P = {n: at(D[n], c) for n in names}; S = {n: best2(*P[n][:4]) for n in names}
            G = np.array([S[n][0] for n in names]); M = np.array([S[n][1] for n in names])
            for i, n in enumerate(names):
                v0, sg, sm, L, lab = P[n]; m = np.arange(len(names)) != i; A_ = F[m]; R_ = A_.T @ A_ + 0.5 * np.eye(A_.shape[1])
                g = F[i] @ np.linalg.solve(R_, A_.T @ G[m]); mm = F[i] @ np.linalg.solve(R_, A_.T @ M[m])
                t_cur = float(np.max(np.abs(v0) / L)); t_law = float(np.max(np.abs(v0 + sg * g + sm * mm) / L)); t_best = float(S[n][2])
                r = res.setdefault(n, [0, 0, 0, None]); r[0] = max(r[0], t_cur); r[1] = max(r[1], t_law); r[2] = max(r[2], t_best)
                if t_law >= r[1] - 1e-12: r[3] = (c, lab[int(np.argmax(np.abs(v0 + sg * g + sm * mm) / L))])
        fc = [n for n in names if res[n][0] > lim]; fl = [n for n in names if res[n][1] > lim]; fb = [n for n in names if res[n][2] > lim]
        out[cs] = {"fail_current": fc, "fail_law": fl, "fail_best": fb, "t": {n: res[n][:3] for n in names}, "bind": {n: res[n][3] for n in names}}
        print(f"c* {cs:.1f}: fails (t > {lim:.1f} at c* or c*/2) with the current hold {len(fc)}/181, the improved law (leave-one-out) {len(fl)}/181, the per-context best {len(fb)}/181", flush=True)
    json.dump(out, open("ccap.json", "w"), indent=1)
if __name__ == "__main__": main()
