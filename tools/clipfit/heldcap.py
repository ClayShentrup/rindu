"""The held-out check of the caps (the lead, 2026-12-04): seed 4242's 32 contexts (clip_eval's heldout set), never fitted on; each at its state's
cap c* and c*/2 (pedal on: Drive >= 0.05), the hold law's offsets (holdlaw.json) through cal_*: t under the strict hold (current rules, soft-
pick pdl out, no shift), the binding rule, and R 0 -> c of the four DIs.
  heldcap.py CLI --off 2.0 --on 0.5 [--out heldcap.json] [--seed 4242] [--per-state 16]"""
import sys, os, json, argparse, numpy as np
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_refit3 as R, clip_eval as CE, holdlaw as H
import amp_sanity as A
from percol import rules
def run(args):
    cli, n, ck, caps = args
    spec = json.load(open(R.SPEC)); spec['render_args'] = list(spec['render_args']) + ['cal_b', 'cal_g', 'cal_m']; amp = A.Amp(spec, cli); PM = A._perceptual(); cc = spec["clip_character"]
    alin = 10 ** (cc.get("linear_db", -40.0) / 20); st = CE.stimuli(cc); W_ = json.load(open("holdlaw.json"))
    g0 = float(ck["volume"]); a_, b_ = g0 - 0.5, g0 + 0.5; gp = (0.0, 1.0) if a_ < 0 else (9.0, 10.0) if b_ > 10 else (a_, b_)
    W = [abs(PM.pdl_of(amp.render(x, dict(ck, clip=0, volume=gp[1])), amp.render(x * alin, dict(ck, clip=0, volume=gp[1])) / alin) - PM.pdl_of(amp.render(x, dict(ck, clip=0, volume=gp[0])), amp.render(x * alin, dict(ck, clip=0, volume=gp[0])) / alin)) for _, x, _ in st]
    y0s = [amp.render(x, dict(ck, clip=0)) for _, x, _ in st]
    ref = [(PM.loudness(y0), PM.loudness(amp.render(x, dict(ck, clip=0), cab=False)), PM.pdl_of(y0, amp.render(x * alin, dict(ck, clip=0)) / alin)) for (_, x, _), y0 in zip(st, y0s)]
    cs = caps["on"] if ck.get("drive", 0) >= 0.05 else caps["off"]; out = {"state": "on" if ck.get("drive", 0) >= 0.05 else "off", "cap": cs}
    for c in (cs / 2, cs):
        p = R.point(ck, c); dg, dm = (0.0, 0.0) if out["state"] == "on" else H.offsets(W_, ck, c)   # (pedal on: the tables as they are, the lead's ruling)
        kn = dict(ck, clip=c, cal_b=round(p["b"], 6), cal_g=round(p["g"] + dg, 6), cal_m=round(p["m"] + dm, 6)); rows = []; ys = []
        for (sn, x, f), (l0, l0n, p0) in zip(st, ref):
            y = amp.render(x, kn); yn = amp.render(x, kn, cab=False); ys.append(y)
            rows.append({"stim": sn, "lu": PM.loud_delta(PM.loudness(y), l0), "lu_cab0": PM.loud_delta(PM.loudness(yn), l0n), "pdl": PM.pdl_of(y, amp.render(x * alin, kn) / alin) - p0})
        rr = rules(rows, W); t = max(abs(v) / L for _, v, L in rr); wlb = max(rr, key=lambda q: abs(q[1]) / q[2])[0]
        out[str(c)] = {"t": t, "bind": wlb, "R": float(np.mean([PM.difference_R(y0s[i], ys[i]) for i in range(4)]))}
    return n, out
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cli"); ap.add_argument("--off", type=float, required=True); ap.add_argument("--on", type=float, required=True); ap.add_argument("--out", default="heldcap.json"); ap.add_argument("--jobs", type=int, default=4); ap.add_argument("--seed", type=int, default=4242); ap.add_argument("--per-state", type=int, default=16)
    a = ap.parse_args(); spec = json.load(open(CE.SPEC)); amp = A.Amp(spec, a.cli); ctx = CE.contexts(amp, "heldout") if a.seed == 4242 else None
    if ctx is None:   # a fresh seed (the lead, 2026-12-04: 5151): draw in order until each pedal state has --per-state contexts
        pool = CE.random_contexts(a.seed, 40 * a.per_state); ctx = []; cnt = {False: 0, True: 0}
        for n, ck, v in pool:
            on = ck.get("drive", 0) >= 0.05
            if cnt[on] < a.per_state: cnt[on] += 1; ctx.append((f"s{a.seed} {n.split()[-1]}", ck, v))
        assert cnt[False] == cnt[True] == a.per_state
    with ProcessPoolExecutor(a.jobs) as pp: res = dict(pp.map(run, [(a.cli, n, ck, {"off": a.off, "on": a.on}) for n, ck, _ in ctx]))
    json.dump(res, open(a.out, "w"), indent=1)
    for st in ("off", "on"):
        rs = {n: o for n, o in res.items() if o["state"] == st}
        fails = [n for n, o in rs.items() if max(o[k]["t"] for k in o if k not in ("state", "cap")) > 0.9]
        print(f"pedal {st} (c* {a.off if st == 'off' else a.on}): {len(rs)} held-out contexts, strict-hold failures (t > 0.9 at c* or c*/2) {len(fails)}: " + ", ".join(fails))
    for n, o in res.items(): print(f"  {n}: " + "; ".join(f"c {k}: t {v['t']:.2f} R {v['R']:.3f} ({v['bind'][:30]})" for k, v in o.items() if k not in ("state", "cap")))
