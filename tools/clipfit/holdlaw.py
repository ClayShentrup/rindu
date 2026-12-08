"""The hold law's weights (the same fits as capfinal.laws: at each internal Clip node, ridge (0.5) over the 36 terms of the 12 MCU inputs, to
each of the 181 contexts' best dG, dM there) and helpers: features from a knob setting (the engine's clipHoldFeatures, via veff_law), the
law's offsets at an internal Clip (PCHIP over the nodes, nil at 0, as Rindu.h clipHoldTerm), and the header block for RinduClipTables.h.
  holdlaw.py --write-header   (writes holdlaw.json and appends/replaces the block in RinduClipTables.h)"""
import json, os, re, sys, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import veff_law as VL
NODES = [0.25, 0.375, 0.5, 0.75, 1.0, 1.25, 2.0, 2.5]
BASE = {"treble": 5, "bass": 2, "body": 3, "cut": 2, "master": 7, "glass": 2, "sag": 0, "volume": 3, "drive": 0, "fuzz": 0, "level": 5}
def x_of(knobs):
    k = dict(BASE, **knobs); kv, s = VL.veff(k["volume"], k["drive"], k["fuzz"], k["level"])
    return [kv / 10, s / 25, k["treble"] / 10, k["bass"] / 10, k["body"] / 10, k["cut"] / 10, k["glass"] / 10, k["master"] / 10, k["sag"] / 10,
            1.0 if k["drive"] >= 0.05 else 0.0, k["fuzz"] / 10, k["level"] / 10]
def feats(x): x = np.asarray(x, float); return np.r_[1.0, x, x ** 2, x[0] * x[1:]]
def fit():
    from diag import load
    from ccap import at, best2
    D = load(); names = list(D); F = np.array([feats(D[n]["x"]) for n in names]); W = {}
    for c in NODES:
        S = np.array([best2(*at(D[n], c)[:4])[:2] for n in names]); R_ = F.T @ F + 0.5 * np.eye(F.shape[1])
        W[str(c)] = (list(np.linalg.solve(R_, F.T @ S[:, 0])), list(np.linalg.solve(R_, F.T @ S[:, 1])))
    return W
def pchip(xs, v, c):
    n = len(xs); c = min(max(c, xs[0]), xs[-1]); i = 0
    while i < n - 2 and c > xs[i + 1]: i += 1
    def m(k):
        if k == 0: return (v[1] - v[0]) / (xs[1] - xs[0])
        if k == n - 1: return (v[-1] - v[-2]) / (xs[-1] - xs[-2])
        dl = (v[k] - v[k - 1]) / (xs[k] - xs[k - 1]); dr = (v[k + 1] - v[k]) / (xs[k + 1] - xs[k]); return 0.0 if dl * dr <= 0 else 2 * dl * dr / (dl + dr)
    h = xs[i + 1] - xs[i]; t = (c - xs[i]) / h; t2 = t * t; t3 = t2 * t
    return (2 * t3 - 3 * t2 + 1) * v[i] + (t3 - 2 * t2 + t) * h * m(i) + (-2 * t3 + 3 * t2) * v[i + 1] + (t3 - t2) * h * m(i + 1)
def offsets(W, knobs, c):
    f = feats(x_of(knobs)); xs = [0.0] + NODES
    g = [0.0] + [float(np.dot(W[str(n)][0], f)) for n in NODES]; m = [0.0] + [float(np.dot(W[str(n)][1], f)) for n in NODES]
    return pchip(xs, g, c), pchip(xs, m, c)
def header(W):
    def tab(k): return "{" + ",\n        ".join("{" + ", ".join(f"{w:.6g}" for w in W[str(n)][k]) + "}" for n in NODES) + "}"
    return ("    // (2.2.0) the hold law (Rindu.h clipHoldTerm): nodes of the internal Clip, and per node the weights of the drive's and the makeup's\n"
            "    // offsets (dB) over clipHoldFeatures' 36 terms (r25 holdlaw.py: ridge 0.5 to 181 contexts' best drive and makeup at each node)\n"
            f"    static constexpr int kClipHoldN = {len(NODES)}, kClipHoldNF = 36;\n"
            f"    static constexpr double kClipHoldC[kClipHoldN] = {{{', '.join(f'{c:g}' for c in NODES)}}};\n"
            f"    static constexpr double kClipHoldG[kClipHoldN][kClipHoldNF] = {tab(0)};\n"
            f"    static constexpr double kClipHoldM[kClipHoldN][kClipHoldNF] = {tab(1)};\n")
if __name__ == "__main__":
    W = fit(); json.dump(W, open("holdlaw.json", "w"))
    if "--write-header" in sys.argv:
        p = os.path.expanduser("~/rindu-v22/source/dsp/RinduClipTables.h"); s = open(p).read(); i = s.index("    // (2.2.0) the hold law (Rindu.h clipHoldTerm)")
        open(p, "w").write(s[:i] + header(W)); print("wrote", p)
