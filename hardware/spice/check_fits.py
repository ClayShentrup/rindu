"""Re-check Rindu's valve-to-JFET fits with the J201 the plug-in runs (2.2: the smooth-cutoff card, j201_ps.lib / j201_ps.py)
against the vendor level-1 card they were made with: the stage values are held (V1, the Top Boost stage, the phase inverter,
the power pair with its limiter) and only the fits' level scales are refitted. Each fit must stay close: its shape error at
most 1.5 times what it was with level 1, and under 1.5% (the slope of the power pair's straight middle: under 4%).
Measured 2026-11-28: V1 0.91 -> 0.92%, Top Boost 1.15 -> 1.25%, phase inverter 0.66 -> 0.91%, power pair 0.79 -> 0.78% (slope
3.09 -> 3.12%): the stage values stand. SPDX-License-Identifier: AGPL-3.0-or-later"""
import json, numpy as np
import tube_stage as ts, match_ltp2 as ml, match_pp3 as m3
from match_pp4 import limited

def stage_err(rp, rk, bp, byp, rd, rs, vdd=24):
    xt, yt, _, _ = ts.tube_curve(rp, rk, bp, byp); xj, yj, vd, vs = ts.jfet_curve(rd, rs, vdd, byp); best = 1e9
    for a in np.geomspace(0.01, 0.6, 300):
        yji = np.interp(xt * a, xj, yj); b = np.dot(yji, yt) / np.dot(yji, yji); best = min(best, np.sqrt(np.mean((b * yji - yt) ** 2)) / np.ptp(yt))
    return best

def ltp_err():
    lt = np.loadtxt("ltp_valve.txt"); x = lt[:, 0]; y = lt[:, 1] - lt[:, 2]; y = y - np.interp(0, x, y)
    c = ml.pair_curve((47e3, 47, 47e3, 4, 24)); best = 1e9; _, xj, yj = c
    for a in np.geomspace(0.005, 0.5, 400):
        yji = np.interp(x * a, xj, yj, left=np.nan, right=np.nan)
        if np.isnan(yji).any(): continue
        b = np.dot(yji, y) / np.dot(yji, yji); best = min(best, np.sqrt(np.mean((b * yji - y) ** 2)) / np.ptp(y))
    return best

def pp_err():
    pp = np.loadtxt("pp_valve.txt"); xt = 2 * pp[:, 0]; yt = pp[:, 1]; sel = slice(None, None, 4); xt, yt = xt[sel], yt[sel]
    st = np.gradient(yt, xt); mid = np.abs(xt) < 0.3 * np.abs(xt).max(); f = json.load(open("pair_matches_pp4.json"))
    xs = np.linspace(-8, 8, 161); y0 = np.array([m3.pair(v, f["Rd"], f["Rs"], f["Rt"], f["vb"]) for v in xs]) - m3.pair(0, f["Rd"], f["Rs"], f["Rt"], f["vb"])
    ys = np.array([limited(v, 2 * f["Rd"], f["n"], f["Rl"]) for v in y0]); best = (1e9, 0, 0)
    for a in np.geomspace(0.01, 0.4, 300):
        yj = np.interp(xt * a, xs, ys, left=np.nan, right=np.nan)
        if np.isnan(yj).any(): continue
        b = np.dot(yj, yt) / np.dot(yj, yj); ev = np.sqrt(np.mean((b * yj - yt) ** 2)) / np.ptp(yt)
        sj = np.gradient(b * yj, xt); es = np.sqrt(np.mean((sj[mid] - st[mid]) ** 2)) / np.abs(st[mid]).max()
        if ev + es < sum(best[1:]) or best[0] == 1e9: best = (0, ev, es)
    return best[1], best[2]

def level1_jid(vgs, vds):
    vov = vgs + 0.5961
    if vov <= 0 or vds <= 0: return 0.0
    cl = 1 + 2.8e-3 * vds
    return 1.304e-3 * vov * vov * cl if vds >= vov else 1.304e-3 * vds * (2 * vov - vds) * cl

rows = []
for model in ("level1", "measured"):
    ts.set_model(model); ml.set_model(model); m3.jid = level1_jid if model == "level1" else (lambda a, b: float(m3._ids(a, b)))
    v1 = stage_err(220e3, 3000, 290, True, 22e3, 100); tb = stage_err(100e3, 1500, 290, True, 82e3, 3300); pi = ltp_err(); pe, ps = pp_err()
    rows.append((model, v1, tb, pi, pe, ps))
    print(f"{model:7s}: V1 (22k / 100R bypassed) {100 * v1:.2f}%, Top Boost (82k / 3.3k bypassed) {100 * tb:.2f}%, "
          f"phase inverter (47k, 47R, 47k tail) {100 * pi:.2f}%, power pair + limiter shape {100 * pe:.2f}% / middle slope {100 * ps:.2f}%", flush=True)
(_, *a), (_, *b) = rows
lim = [0.015, 0.015, 0.015, 0.015, 0.04]
ok = all(y <= 1.5 * x and y <= l for x, y, l in zip(a, b, lim))
print(("PASS" if ok else "FAIL") + ": every fit within 1.5x its level-1 shape error and under 1.5% (slope 4%)")
