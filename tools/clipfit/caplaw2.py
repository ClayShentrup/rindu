"""Clip's cap law, richer (the lead, 2026-12-04): candidate feature sets, each fitted by LP as the highest law under every context's refit cap
less the margin (minimise the largest travel given up, then the total; L1 on everything but the constant), and judged on the 51 contexts and by
leave-one-out (each context's cap predicted by the law fitted without it: travel given up, and any overshoot past its cap, which in the field
would break the hold). Feature sets:
  A  quadratic in Veff, Master, s with cross terms; tone, Glass, Sag linear and x Veff (the first law)
  B  A with the pedal's knobs (Drive, Fuzz, Level, pedal on) in place of s
  C  B with a C1 spline in Veff (softplus hinges at 3, 5, 7, 9) in place of the quadratic
  D  C with tensor terms Veff-hinge x (Master, tone, Glass, pedal)
  caplaw2.py [--sets A,B,C,D] [--margin 0.3] [--lam 0.01] [--write SET]"""
import json, argparse, numpy as np
from scipy.optimize import linprog
def sp(x, k=0.7): return k * np.log1p(np.exp(x / k))
def feats(r, which):
    n, cap, kv, s, tre, bas, bod, cut, gla, mas, sag = r[:11]; d, fz, lv = r[11:14]
    v = (kv - 5) / 5; m = (mas - 7) / 3; ss = s / 10; t = [(tre - 5) / 5, (bas - 5) / 5, (bod - 5) / 5, (cut - 5) / 5, (gla - 5) / 5, (sag - 5) / 5]
    on = 1.0 if d >= 0.05 else 0.0; ped = [on, on * d / 10, on * fz / 10, on * lv / 10, on * (d / 10) * (fz / 10), on * (lv / 10) ** 2]
    vb = [v, v * v] if which in "AB" else [sp(kv - k) / 5 for k in (3, 5, 7, 9)] + [v]
    pd = [ss, ss * ss, ss * v, ss * m] if which == "A" else ped + [p * v for p in ped[1:4]] + [p * m for p in ped[1:4]]
    f = [1.0] + vb + [m, m * m, v * m] + pd + t + [v * x for x in t]
    if which == "D":
        h = [sp(kv - 7) / 5, sp(kv - 9) / 5]
        f += [hh * x for hh in h for x in [m] + t + ped[1:4]]
    return np.array(f)
def softmin(a, b, k=0.3): z = (b - a) / k; return b - k * np.log1p(np.exp(z)) if z < 50 else a
def fit(F, caps, margin, lam):
    nb = F.shape[1]; nv = 2 * nb + 1; gi = nv - 1; tgt = np.minimum(caps, 10.0)
    c = np.zeros(nv); c[:nb] = -0.02 * F.sum(0); c[nb + 1:2 * nb] = lam; c[gi] = 1.0
    A = []; b = []
    for i in range(len(caps)):
        r = np.zeros(nv); r[:nb] = F[i]; A.append(r); b.append(caps[i] - margin if caps[i] < 10 else 10.6)
        r2 = np.zeros(nv); r2[:nb] = -F[i]; r2[gi] = -1; A.append(r2); b.append(-tgt[i])
    for j in range(1, nb):
        r1 = np.zeros(nv); r1[j] = 1; r1[nb + j] = -1; A.append(r1); b.append(0)
        r2 = np.zeros(nv); r2[j] = -1; r2[nb + j] = -1; A.append(r2); b.append(0)
    s = linprog(c, A_ub=np.array(A), b_ub=np.array(b), bounds=[(None, None)] * nb + [(0, None)] * nb + [(0, None)], method="highs")
    return s.x[:nb]
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--sets", default="A,B,C,D"); ap.add_argument("--margin", type=float, default=0.3); ap.add_argument("--lam", type=float, default=0.01)
    ap.add_argument("--write"); ap.add_argument("--rows", default="caprows2.json"); a = ap.parse_args()
    rows = json.load(open(a.rows)); caps = np.array([r[1] for r in rows])
    for S in a.sets.split(","):
        F = np.array([feats(r, S) for r in rows]); w = fit(F, caps, a.margin, a.lam); L = np.array([softmin(F[i] @ w, 10) for i in range(len(rows))])
        loss = np.minimum(caps, 10) - L
        loo = []
        for i in range(len(rows)):
            m_ = np.arange(len(rows)) != i; wi = fit(F[m_], caps[m_], a.margin, a.lam); li = softmin(F[i] @ wi, 10); loo.append((min(caps[i], 10) - li, rows[i][0]))
        lo = np.array([x for x, _ in loo]); over = [(x, n) for x, n in loo if x < 0]
        print(f"== set {S} ({F.shape[1]} terms): fitted loss mean {loss.mean():.2f}, worst {loss.max():.2f} ({rows[int(np.argmax(loss))][0]}); "
              f"leave-one-out loss mean {lo.mean():.2f}, worst {lo.max():.2f}; overshoots past the cap {len(over)}: " + ", ".join(f"{n} {-x:+.1f}" for x, n in sorted(over)[:6]), flush=True)
        if a.write == S:
            json.dump({"set": S, "w": list(w), "margin": a.margin}, open("caplaw2.json", "w"), indent=1)
            for r, l_, lo_ in zip(rows, L, loo): print(f"  {r[0][:45]:45s} cap {r[1]:4.1f} law {l_:4.1f} ({l_ - min(r[1], 10):+.1f}); left out {min(r[1], 10) - lo_[0]:4.1f}")
if __name__ == "__main__": main()
