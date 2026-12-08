"""Clip's tables refitted jointly (the lead's rulings, 2026-12-03), the makeup ahead of the power section, on the MCU's pedal law
(veff_law.py: the tables read at an effective Volume from the pedal's peak, and a second dimension, the pedal's severity s):
  dG[r], dM[r]          the LED drive and the makeup at Volume row r (s = 0: the pedal out)
  dC[m][r]              the makeup's Master correction at Master node m (kClipOutM) and row r
  dGp[r][j], dMp[r][j]  the pedal's own terms at severity node S[j] (S[0] = 0 dB fixed at 0), Catmull-Rom in s (C1)
all at Clip 10, carried to the other columns as (column / 10)^2. Minimax over every context's clip_wide rules, linearised (each
context rendered at its tables' (B, G, M) and at G + dg, M + dm, cal_*), with L1 smoothness (second differences along the rows, and
along s) and size penalties, scipy highs.
  clip_refit3.py CLI --evals a.json,... --out offsets.json --cache metrics.json [--jobs N] [--lam-size 0.002] [--lam-smooth 0.02]"""
import sys, os, json, argparse, numpy as np
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.expanduser('~/rindu-v22/tools')); sys.path.insert(0, os.path.expanduser('~/rindu-v22/hardware/verify'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import amp_sanity as A, verify_rindu as VR, clip_eval as CE, veff_law as VL
from clip_refit2 import outcorr_nodes, hermite, margins
SPEC = CE.SPEC
S_NODES = [0.0, 8.0, 16.0, 24.0]

def s_weights(s):   # d value / d node_j of the Catmull-Rom through the nodes at s (nodes evenly spaced)
    x = min(max(s, S_NODES[0]), S_NODES[-1]) / (S_NODES[1] - S_NODES[0]); w = []
    for j in range(len(S_NODES)):
        p = [0.0] * len(S_NODES); p[j] = 1.0; w.append(VL.cr(p, x))
    return w

def point(ck, c=10.0):
    kv, s = VL.veff(ck.get("volume", 3), ck.get("drive", 0), ck.get("fuzz", 0), ck.get("level", 5))
    cu = VR.clip_column(kv, c); master = float(ck.get("master", 7))
    b = VR._t11(VR.ATTEN, kv, cu); g = VR._t11(VR.DRIVE, kv, cu); m = VR._t11(VR.MAKEUP, kv, cu) + VR._outcorr(master, kv, cu)
    i = min(9, int(kv)); u = kv - i; wr = {i: 1 - u, i + 1: u}
    xm = outcorr_nodes(); y0 = [VR._outcorr(x, kv, cu) for x in xm]; wm = []
    for k in range(len(xm)):
        y = list(y0); y[k] += 0.01; wm.append((hermite(xm, y, master) - hermite(xm, y0, master)) / 0.01)
    return dict(kv=kv, s=s, b=b, g=g, m=m, wr=wr, wm=wm, ws=s_weights(s) if s != 0.0 else [1.0] + [0.0] * (len(S_NODES) - 1))

def metrics(args):
    cli, ck, variants = args
    spec = json.load(open(SPEC)); spec['render_args'] = list(spec.get('render_args', [])) + ['cal_b', 'cal_g', 'cal_m']; amp = A.Amp(spec, cli)
    PM = A._perceptual(); cc = spec["clip_character"]; alin = 10 ** (cc.get("linear_db", -40.0) / 20); p = point(ck)
    ref = []
    for sn, x, f in CE.stimuli(cc):
        y0 = amp.render(x, dict(ck, clip=0)); y0n = amp.render(x, dict(ck, clip=0), cab=False)
        ref.append((PM.loudness(y0), PM.loudness(y0n), PM.pdl_of(y0, amp.render(x * alin, dict(ck, clip=0)) / alin)))
    out = []
    for dg, dm in variants:
        kn = dict(ck, clip=10, cal_b=round(p["b"], 6), cal_g=round(p["g"] + dg, 6), cal_m=round(p["m"] + dm, 6)); rows = []
        for (sn, x, f), (l0, l0n, p0) in zip(CE.stimuli(cc), ref):
            y = amp.render(x, kn); yn = amp.render(x, kn, cab=False)
            rows.append({"stim": sn, "lu": PM.loud_delta(PM.loudness(y), l0), "lu_cab0": PM.loud_delta(PM.loudness(yn), l0n), "pdl": PM.pdl_of(y, amp.render(x * alin, kn) / alin) - p0})
        out.append(rows)
    return out

class Vars:
    def __init__(s_, nm):
        s_.idx = {}; s_.n = 0
        for r in range(11): s_.add(("G", r)); s_.add(("M", r))
        for m in range(nm):
            for r in range(11): s_.add(("C", m, r))
        for j in range(1, len(S_NODES)):
            for r in range(11): s_.add(("Gp", r, j)); s_.add(("Mp", r, j))
    def add(s_, k): s_.idx[k] = s_.n; s_.n += 1

def solve(data, V, nm, lam_size, lam_smooth, rows_used, rows_ped, bounds_db=(10.0, 8.0)):
    from scipy.optimize import linprog
    from scipy.sparse import lil_matrix
    pens = []   # (coef dict, weight)
    fam = [("G",), ("M",)] + [("C", m) for m in range(nm)] + [("Gp", j) for j in range(1, len(S_NODES))] + [("Mp", j) for j in range(1, len(S_NODES))]
    def key(f, r): return (f[0], r) if len(f) == 1 else ((f[0], f[1], r) if f[0] == "C" else (f[0], r, f[1]))
    for f in fam:
        for r in range(11): pens.append(({V.idx[key(f, r)]: 1.0}, lam_size))
        for r in range(1, 10): pens.append(({V.idx[key(f, r - 1)]: 1.0, V.idx[key(f, r)]: -2.0, V.idx[key(f, r + 1)]: 1.0}, lam_smooth))
    for fp in ("Gp", "Mp"):   # along s too (node 0 is 0)
        for r in range(11):
            for j in range(1, len(S_NODES) - 1):
                c = {V.idx[(fp, r, j + 1)]: 1.0, V.idx[(fp, r, j)]: -2.0}
                if j - 1 >= 1: c[V.idx[(fp, r, j - 1)]] = 1.0
                pens.append((c, lam_smooth))
    nx = V.n; nt = nx; naux = len(pens); nv = nx + 1 + naux
    rows = []; b_ub = []
    def addrow(coefs, rhs):
        rows.append(coefs); b_ub.append(rhs)
    for n, v0, sg, sm, L, p in data:
        c = {}
        for r, wr in p["wr"].items():
            c[V.idx[("G", r)]] = c.get(V.idx[("G", r)], 0) + sg * wr; c[V.idx[("M", r)]] = c.get(V.idx[("M", r)], 0) + sm * wr
            for m in range(nm): c[V.idx[("C", m, r)]] = c.get(V.idx[("C", m, r)], 0) + sm * wr * p["wm"][m]
            for j in range(1, len(S_NODES)):
                if p["ws"][j] != 0:
                    c[V.idx[("Gp", r, j)]] = c.get(V.idx[("Gp", r, j)], 0) + sg * wr * p["ws"][j]; c[V.idx[("Mp", r, j)]] = c.get(V.idx[("Mp", r, j)], 0) + sm * wr * p["ws"][j]
        c1 = dict(c); c1[nt] = -L; addrow(c1, -v0)
        c2 = {k: -v for k, v in c.items()}; c2[nt] = -L; addrow(c2, v0)
    for k, (c, w) in enumerate(pens):
        a = nx + 1 + k; c1 = dict(c); c1[a] = -1.0; addrow(c1, 0.0); c2 = {i: -v for i, v in c.items()}; c2[a] = -1.0; addrow(c2, 0.0)
    Au = lil_matrix((len(rows), nv))
    for i, c in enumerate(rows):
        for j, v in c.items(): Au[i, j] = v
    cost = np.zeros(nv); cost[nt] = 1.0
    for k, (c, w) in enumerate(pens): cost[nx + 1 + k] = w
    bnd = [(0, 0)] * nv
    for k, i in V.idx.items():
        r = k[1] if k[0] in ("G", "M", "Gp", "Mp") else k[2]
        used = r in (rows_ped if k[0] in ("Gp", "Mp") else rows_used)
        lim = bounds_db[0] if k[0] in ("G", "Gp") else bounds_db[1]
        bnd[i] = (-lim, lim) if used else (0, 0)
    bnd[nt] = (0, None)
    for k in range(naux): bnd[nx + 1 + k] = (0, None)
    sol = linprog(cost, A_ub=Au.tocsr(), b_ub=np.array(b_ub), bounds=bnd, method="highs")
    if sol.status != 0: raise SystemExit(f"LP failed: {sol.message}")
    return sol.x[:nx], sol.x[nt]

def predict(x, V, nm, p, sg, sm):
    dg = 0.0; dm = 0.0
    for r, wr in p["wr"].items():
        dg += wr * x[V.idx[("G", r)]]; dm += wr * (x[V.idx[("M", r)]] + sum(p["wm"][m] * x[V.idx[("C", m, r)]] for m in range(nm)))
        for j in range(1, len(S_NODES)): dg += wr * p["ws"][j] * x[V.idx[("Gp", r, j)]]; dm += wr * p["ws"][j] * x[V.idx[("Mp", r, j)]]
    return dg, dm

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cli"); ap.add_argument("--evals", required=True); ap.add_argument("--out", required=True); ap.add_argument("--cache", required=True)
    ap.add_argument("--jobs", type=int, default=4); ap.add_argument("--dg", type=float, default=2.0); ap.add_argument("--dm", type=float, default=1.0)
    ap.add_argument("--lam-size", type=float, default=0.002); ap.add_argument("--lam-smooth", type=float, default=0.02); ap.add_argument("--render-only", action="store_true")
    ap.add_argument("--skip", help="rule labels to leave out (substrings, comma-separated), e.g. 'soft picks (the-puzzle-remains-lead 34-54 s, -12 dB)|pdl'")
    a = ap.parse_args(); ctx = {}
    for f in a.evals.split(","): ctx.update(json.load(open(f)))
    names = sorted(ctx); W = {n: [r["w"] for r in ctx[n]["rows"]] for n in names}
    variants = [(0.0, 0.0), (a.dg, 0.0), (0.0, a.dm)]
    res = json.load(open(a.cache)) if os.path.exists(a.cache) else {}
    todo = [n for n in names if n not in res]
    if todo:
        with ProcessPoolExecutor(a.jobs) as pp:
            for n, r in zip(todo, pp.map(metrics, [(a.cli, ctx[n]["knobs"], variants) for n in todo])):
                res[n] = r; json.dump(res, open(a.cache, "w"))
    if a.render_only: return
    nm = len(outcorr_nodes()); V = Vars(nm); data = []; LAB = []; rows_used = set(); rows_ped = set(); P = {}
    for n in names:
        p = point(ctx[n]["knobs"]); P[n] = p; m0, mg, mm = (margins(res[n][k], W[n]) for k in range(3))
        rows_used |= {r for r, w in p["wr"].items() if w > 0}
        if p["s"] != 0.0: rows_ped |= {r for r, w in p["wr"].items() if w > 0}
        lab = [f"{r['stim']}|{k}" for r in res[n][0] for k in ("lu", "lu_cab0", "pdl")] + ["mean pdl"]
        for (v0, L), (vg, _), (vm, _), lb in zip(m0, mg, mm, lab):
            if a.skip and any(sk in lb for sk in a.skip.split(",")): continue
            data.append((n, v0, (vg - v0) / a.dg, (vm - v0) / a.dm, L, p)); LAB.append(lb)
    x, t = solve(data, V, nm, a.lam_size, a.lam_smooth, rows_used, rows_ped)
    t0 = max(abs(v0) / L for _, v0, _, _, L, _ in data)
    print(f"{len(names)} contexts ({sum(1 for n in names if P[n]['s'] != 0)} pedalled); worst before {t0:.2f} of its limit; predicted after {t:.2f}")
    for r in range(11):
        print(f"  row {r:2d}: dG {x[V.idx[('G', r)]]:+6.2f} dM {x[V.idx[('M', r)]]:+6.2f} | dC " + " ".join(f"{x[V.idx[('C', m, r)]]:+5.2f}" for m in range(nm))
              + " | Gp " + " ".join(f"{x[V.idx[('Gp', r, j)]]:+6.2f}" for j in range(1, len(S_NODES))) + " | Mp " + " ".join(f"{x[V.idx[('Mp', r, j)]]:+6.2f}" for j in range(1, len(S_NODES))))
    pred = {}
    for n, v0, sg, sm, L, p in data:
        dg, dm = predict(x, V, nm, p, sg, sm); pred[n] = max(pred.get(n, 0), abs(v0 + sg * dg + sm * dm) / L)
    binds = sorted(((abs(v0 + sg * predict(x, V, nm, p, sg, sm)[0] + sm * predict(x, V, nm, p, sg, sm)[1]) / L, n, lb) for (n, v0, sg, sm, L, p), lb in zip(data, LAB)), reverse=True)[:25]
    for b_, n_, lb_ in binds: print(f"  bind {b_:.2f}: {n_} | {lb_}")
    for n, pv in sorted(pred.items(), key=lambda kv: -kv[1])[:12]: print(f"  predicted {pv:.2f}: {n} (Veff {P[n]['kv']:.2f}, s {P[n]['s']:+.1f} dB)")
    json.dump({"vars": {"|".join(map(str, k)): float(x[i]) for k, i in V.idx.items()}, "s_nodes": S_NODES, "t": float(t), "t0": float(t0), "pred": pred}, open(a.out, "w"), indent=1)

if __name__ == "__main__": main()
