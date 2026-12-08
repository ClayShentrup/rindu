"""Render the cell-lever solutions (cellcol_out.json) at each solved step: the prototype engine with the cell at the solved D / T and the tables'
(B, G + dG, M + dM): t under the current rules (soft-pick pdl out) as rendered, the same with the best uniform makeup re-shift, and R 0 -> c on
the four DIs. Measured, not predicted.
  cellval.py CLI_AGC cellcol_out.json [steps: 10.0 or all]"""
import sys, os, json, numpy as np
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_refit3 as R, clip_eval as CE
import amp_sanity as A
from percol import rules
def run(args):
    cli, n, ck, W, steps = args
    spec = json.load(open(R.SPEC)); spec['render_args'] = list(spec['render_args']) + ['cal_b', 'cal_g', 'cal_m']; amp = A.Amp(spec, cli); PM = A._perceptual(); cc = spec["clip_character"]
    alin = 10 ** (cc.get("linear_db", -40.0) / 20); st = CE.stimuli(cc); os.environ["AGC_D"] = "0"
    y0s = [amp.render(x, dict(ck, clip=0)) for _, x, _ in st]
    ref = [(PM.loudness(y0), PM.loudness(amp.render(x, dict(ck, clip=0), cab=False)), PM.pdl_of(y0, amp.render(x * alin, dict(ck, clip=0)) / alin)) for (_, x, _), y0 in zip(st, y0s)]
    def dyn(kn, d, tt):
        os.environ["AGC_D"] = str(d); os.environ["AGC_T"] = str(tt); o = {}
        dis = [x for _, x, _ in st[:4]]; soft = [x for sn, x, _ in st if "soft" in sn][0]
        cr = []; psr = []
        for x in dis:
            y = amp.render(x, kn); r = np.sqrt(np.mean(y ** 2)); cr.append(20 * np.log10(np.percentile(np.abs(y), 99.9) / r))
            psr.append(20 * np.log10(np.abs(y).max()) - PM.loudness(y)[0])
        ys = amp.render(soft, kn); o["crest"] = float(np.mean(cr)); o["psr"] = float(np.mean(psr))
        o["soft_peak_db"] = float(20 * np.log10(np.percentile(np.abs(ys), 99.9))); o["soft_rms_db"] = float(20 * np.log10(np.sqrt(np.mean(ys ** 2))))
        o["rise_note"] = float(A.rise_db(amp.render(A.held_note(), kn, cab=False))); o["rise_chord"] = float(A.rise_db(amp.render(A.held_chord(), kn, cab=False)))
        o["pluck_late"] = float(A.pluck_late_rise(amp.render(A.pump_pluck(), kn, cab=False)))
        return o
    dyn0 = dyn(dict(ck, clip=0), 0.0, 1.0)
    out = {}
    for c, (tp, dg, dm, d, tt) in steps.items():
        cv = float(c); p = R.point(ck, cv); os.environ["AGC_D"] = str(d); os.environ["AGC_T"] = str(tt)
        kn = dict(ck, clip=cv, cal_b=round(p["b"], 6), cal_g=round(p["g"] + dg, 6), cal_m=round(p["m"] + dm, 6)); rows = []; ys = []
        for (sn, x, f), (l0, l0n, p0) in zip(st, ref):
            y = amp.render(x, kn); yn = amp.render(x, kn, cab=False); ys.append(y)
            rows.append({"stim": sn, "lu": PM.loud_delta(PM.loudness(y), l0), "lu_cab0": PM.loud_delta(PM.loudness(yn), l0n), "pdl": PM.pdl_of(y, amp.render(x * alin, kn) / alin) - p0})
        rr = rules(rows, W); t_as = max(abs(v) / L for _, v, L in rr)
        best = min((max(abs(v - (s if ("|lu" in lb) else 0)) / L for lb, v, L in rr), s) for s in np.linspace(-3, 3, 121))
        worst = sorted(((abs(v) / L, lb) for lb, v, L in rr), reverse=True)[:4]
        dy = dyn(kn, d, tt)
        out[c] = {"dyn0": dyn0, "dyn": dy, "D": d, "T": tt, "pred": tp, "t": t_as, "t_shift": best[0], "shift": best[1], "R": float(np.mean([PM.difference_R(y0s[i], ys[i]) for i in range(4)])), "worst": worst}
    return n, out
if __name__ == "__main__":
    cli = sys.argv[1]; co = json.load(open(sys.argv[2])); which = sys.argv[3] if len(sys.argv) > 3 else "10.0"; ctx = {}
    for f in ("front_wide.json", "front_fit.json", "front_hot.json"): ctx.update(json.load(open(f)))
    jobs = []
    for n, o in co.items():
        st = {c: s for c, s in o["steps"].items() if which == "all" or c == which}
        if st: jobs.append((cli, n, ctx[n]["knobs"], [r["w"] for r in ctx[n]["rows"]], st))
    with ProcessPoolExecutor(4) as pp: res = dict(pp.map(run, jobs))
    json.dump(res, open("cellval.json", "w"), indent=1)
    for n, o in res.items():
        for c, v in o.items():
            print(f"{n} @{c}: predicted t {v['pred']:.2f}, rendered t {v['t']:.2f} ({v['t_shift']:.2f} with a {v['shift']:+.2f} LU makeup re-shift), R 0->c {v['R']:.4f}; worst: "
                  + "; ".join(f"{lb.replace('the-puzzle-remains-lead 34-54 s', 'puzzle')} {x:.2f}" for x, lb in v["worst"]), flush=True)
            a, b = v["dyn0"], v["dyn"]
            print(f"      cell D {v['D']:.1f} dB T {v['T']:.2f} V | DIs crest {a['crest']:.1f} -> {b['crest']:.1f} dB, PSR {a['psr']:.1f} -> {b['psr']:.1f}; soft picks peak {b['soft_peak_db'] - a['soft_peak_db']:+.1f} dB, "
                  f"rms {b['soft_rms_db'] - a['soft_rms_db']:+.1f} dB (crest {(b['soft_peak_db'] - b['soft_rms_db']) - (a['soft_peak_db'] - a['soft_rms_db']):+.1f}); pumping rise note {a['rise_note']:.2f} -> {b['rise_note']:.2f}, "
                  f"chord {a['rise_chord']:.2f} -> {b['rise_chord']:.2f}, pluck late rise {a['pluck_late']:+.2f} -> {b['pluck_late']:+.2f} dB (limit {A.LIMITS['pump_db']:g})", flush=True)
