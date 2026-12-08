"""Clip's tables refitted jointly over contexts (the lead's rulings, 2026-12-03), with the makeup ahead of the power section:
per Volume row r an offset dG[r] to the LED drive and, per Master node m (kClipOutM) and row, an offset dC[m][r] to the makeup's
Master correction (kClipOutCorrDb), both at Clip 10 and carried to the other columns as (column / 10)^2. Minimax over every
context's clip_wide rules (each stimulus's loudness, cab on and off, within 1 LU; each pdl within max(window, 0.4); the mean
within max(mean window, 0.2)), linearised: each context rendered at its (B, G, M) and at G + dg, M + dm (cal_*), the slopes, and
a linear program (scipy highs). The Master weights are the clipOutCorr law's derivatives at the context's Master (numerical, so
the law stays the engine's). The row weights are the tables' bilinear weights at the index the tables are read at (index: the
Volume law position, or an effective one).
  clip_refit2.py CLI --evals a.json,b.json --out offsets.json [--jobs N] [--dg 2] [--dm 1] [--lam 0.002] [--index volume|veff]"""
import sys, os, json, argparse, numpy as np
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.expanduser('~/rindu-v22/tools')); sys.path.insert(0, os.path.expanduser('~/rindu-v22/hardware/verify'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import amp_sanity as A, verify_rindu as VR, clip_eval as CE
SPEC = CE.SPEC
MASTERS = None

def outcorr_nodes():
    import re
    src = open(os.path.expanduser('~/rindu-v22/source/dsp/RinduClipTables.h')).read()
    return [float(v) for v in re.findall(r"-?[0-9.]+", src[src.index("kClipOutM"):].split(";")[0].split("=")[1])]

def hermite(xm, y, m):   # Rindu.h clipOutCorr's law on node values y (Fritsch-Butland slopes, flat ends, held outside)
    n = len(xm); m = min(max(m, xm[0]), xm[-1]); s = [(y[k + 1] - y[k]) / (xm[k + 1] - xm[k]) for k in range(n - 1)]
    d = [0.0] * n
    for k in range(1, n - 1): d[k] = 0.0 if s[k - 1] * s[k] <= 0 else 2 * s[k - 1] * s[k] / (s[k - 1] + s[k])
    k = 0
    while k < n - 2 and m > xm[k + 1]: k += 1
    h = xm[k + 1] - xm[k]; t = (m - xm[k]) / h
    return (2*t**3 - 3*t**2 + 1) * y[k] + (t**3 - 2*t**2 + t) * h * d[k] + (-2*t**3 + 3*t**2) * y[k + 1] + (t**3 - t**2) * h * d[k + 1]

def master_weights(master, kv, cu):
    """d corr / d node_m at this Master (the law's sensitivity to each node's value, at the current tables), numerically"""
    xm = outcorr_nodes(); src_nodes = [VR._outcorr(x, kv, cu) for x in xm]; w = []
    for k in range(len(xm)):
        y = list(src_nodes); y[k] += 0.01; w.append((hermite(xm, y, master) - hermite(xm, src_nodes, master)) / 0.01)
    return w

def index_of(ck):
    return VR.knob_map("volume", float(ck.get("volume", 3)))

def gains(ck, c=10.0):
    kv = index_of(ck); cu = VR.clip_column(kv, c)
    b = VR._t11(VR.ATTEN, kv, cu); g = VR._t11(VR.DRIVE, kv, cu); m = VR._t11(VR.MAKEUP, kv, cu) + VR._outcorr(float(ck.get("master", 7)), kv, cu)
    i = min(9, int(kv)); u = kv - i; wr = {i: 1 - u, i + 1: u}
    wm = master_weights(float(ck.get("master", 7)), kv, cu)
    return b, g, m, wr, wm, cu

def metrics(args):
    """one context: Clip 0's references once, then Clip 10 at (B, G + dg, M + dm) for each (dg, dm) in variants"""
    cli, ck, variants = args
    spec = json.load(open(SPEC)); spec['render_args'] = list(spec.get('render_args', [])) + ['cal_b', 'cal_g', 'cal_m']; amp = A.Amp(spec, cli)
    PM = A._perceptual(); cc = spec["clip_character"]; alin = 10 ** (cc.get("linear_db", -40.0) / 20); b, g, m, _, _, cu = gains(ck)
    ref = []
    for sn, x, f in CE.stimuli(cc):
        y0 = amp.render(x, dict(ck, clip=0)); y0n = amp.render(x, dict(ck, clip=0), cab=False)
        ref.append((PM.loudness(y0), PM.loudness(y0n), PM.pdl_of(y0, amp.render(x * alin, dict(ck, clip=0)) / alin)))
    out = []
    for dg, dm in variants:
        kn = dict(ck, clip=10, cal_b=round(b, 6), cal_g=round(g + dg, 6), cal_m=round(m + dm, 6)); rows = []
        for (sn, x, f), (l0, l0n, p0) in zip(CE.stimuli(cc), ref):
            y = amp.render(x, kn); yn = amp.render(x, kn, cab=False)
            rows.append({"stim": sn, "lu": PM.loud_delta(PM.loudness(y), l0), "lu_cab0": PM.loud_delta(PM.loudness(yn), l0n), "pdl": PM.pdl_of(y, amp.render(x * alin, kn) / alin) - p0})
        out.append(rows)
    return out

def margins(rows, W):
    r = []
    for x, w in zip(rows, W): r += [(x["lu"], 1.0), (x["lu_cab0"], 1.0), (x["pdl"], max(w, 0.4))]
    r.append((float(np.mean([x["pdl"] for x in rows])), max(float(np.mean(W)), 0.2)))
    return r

def solve(data, nm, lam, rows_used, bG=8.0, bC=6.0):
    from scipy.optimize import linprog
    nG = 11; nC = nm * 11; nv = nG + nC + 1 + nG + nC   # dG, dC, t, |dG| aux, |dC| aux
    A_ub = []; b_ub = []
    for n, v0, sg, sm, L, wr, wm in data:
        row = np.zeros(nv)
        for r, wt in wr.items():
            row[r] += sg * wt
            for k in range(nm): row[nG + k * 11 + r] += sm * wt * wm[k]
        row[nG + nC] = -L; A_ub.append(row.copy()); b_ub.append(-v0)
        row[:nG + nC] *= -1; A_ub.append(row); b_ub.append(v0)
    for j in range(nG + nC):   # |x_j| <= aux_j
        r1 = np.zeros(nv); r1[j] = 1; r1[nG + nC + 1 + j] = -1; A_ub.append(r1); b_ub.append(0)
        r2 = np.zeros(nv); r2[j] = -1; r2[nG + nC + 1 + j] = -1; A_ub.append(r2); b_ub.append(0)
    c = np.zeros(nv); c[nG + nC] = 1; c[nG + nC + 1:] = lam
    bounds = [((-bG, bG) if r in rows_used else (0, 0)) for r in range(11)] + [((-bC, bC) if r in rows_used else (0, 0)) for k in range(nm) for r in range(11)] + [(0, None)] + [(0, None)] * (nG + nC)
    sol = linprog(c, A_ub=np.array(A_ub), b_ub=np.array(b_ub), bounds=bounds, method="highs")
    if sol.status != 0: raise SystemExit(f"LP failed: {sol.message}")
    return sol.x[:nG], sol.x[nG:nG + nC].reshape(nm, 11), sol.x[nG + nC]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cli"); ap.add_argument("--evals", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--jobs", type=int, default=8); ap.add_argument("--dg", type=float, default=2.0); ap.add_argument("--dm", type=float, default=1.0)
    ap.add_argument("--lam", type=float, default=0.002); ap.add_argument("--cache")
    a = ap.parse_args(); ctx = {}
    for f in a.evals.split(","): ctx.update(json.load(open(f)))
    names = sorted(ctx); W = {n: [r["w"] for r in ctx[n]["rows"]] for n in names}
    variants = [(0.0, 0.0), (a.dg, 0.0), (0.0, a.dm)]
    if a.cache and os.path.exists(a.cache): res = json.load(open(a.cache))
    else:
        with ProcessPoolExecutor(a.jobs) as pp: res = dict(zip(names, pp.map(metrics, [(a.cli, ctx[n]["knobs"], variants) for n in names])))
        if a.cache: json.dump(res, open(a.cache, "w"))
    nm = len(outcorr_nodes()); data = []; rows_used = set()
    for n in names:
        m0, mg, mm = (margins(res[n][k], W[n]) for k in range(3)); _, _, _, wr, wm, _ = gains(ctx[n]["knobs"])
        rows_used |= {r for r, wt in wr.items() if wt > 0}
        for (v0, L), (vg, _), (vm, _) in zip(m0, mg, mm): data.append((n, v0, (vg - v0) / a.dg, (vm - v0) / a.dm, L, wr, wm))
    dG, dC, t = solve(data, nm, a.lam, rows_used)
    t0 = max(abs(v0) / L for _, v0, _, _, L, _, _ in data)
    print(f"{len(names)} contexts; worst before {t0:.2f} of its limit; predicted after {t:.2f}")
    for r in sorted(rows_used): print(f"  row {r}: dG {dG[r]:+.2f} dB, dC by Master node " + " ".join(f"{dC[k][r]:+.2f}" for k in range(nm)))
    pred = {}
    for n, v0, sg, sm, L, wr, wm in data:
        v = v0 + sum(wt * (sg * dG[r] + sm * sum(wm[k] * dC[k][r] for k in range(nm))) for r, wt in wr.items()); pred[n] = max(pred.get(n, 0), abs(v) / L)
    for n, p in sorted(pred.items(), key=lambda kv: -kv[1])[:12]: print(f"  predicted {p:.2f}: {n}  (now {max(abs(v0) / L for m_, v0, _, _, L, _, _ in data if m_ == n):.2f})")
    json.dump({"dG": list(dG), "dC": dC.tolist(), "t": t, "t0": t0, "pred": pred}, open(a.out, "w"), indent=1)

if __name__ == "__main__": main()
