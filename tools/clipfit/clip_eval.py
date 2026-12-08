"""Clip's hold at arbitrary contexts, by clip_wide's exact rules (amp_sanity.t_clip_wide / clip_wide_pdl_verdict): per context and
Clip value against Clip 0, each stimulus's loudness change (cab on and cab off) and apparent-distortion change (pdl), with the
one-gain-unit window (Volume +/- 0.5) for the pdl limits. Stimuli: Clay's four loudness DIs (8 s), the two held notes, the held
chord. Contexts: clip_wide's own, and random full-knob ones (pedal on in a share, effects off) from a seed.

  clip_eval.py CLI --set wide|fit|heldout [--clips 2.5,5,7.5,10] [--jobs N] [--out results.json] [--only i,j]"""
import sys, os, json, argparse, numpy as np
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.expanduser('~/rindu-v22/tools')); import amp_sanity as A
SPEC = os.path.expanduser('~/rindu-v22/tests/sanity/rindu.json')

def random_contexts(seed, n):
    """amp knobs uniform, Volume 1-10 (low Volumes with a hot pedal distort too), Master 3-10; the pedal on in half (Drive 0.5-10, Fuzz 0-10,
    Level 2-10), Sag and Glass on in a share; effects off"""
    rng = np.random.default_rng(seed); out = []
    for i in range(n):
        k = {"volume": round(float(rng.uniform(1.0, 10)), 2), "treble": round(float(rng.uniform(0, 10)), 1), "bass": round(float(rng.uniform(0, 10)), 1),
             "body": round(float(rng.uniform(0, 10)), 1), "cut": round(float(rng.uniform(0, 10)), 1), "master": round(float(rng.uniform(3, 10)), 1),
             "glass": round(float(rng.uniform(0, 10)), 1) if rng.uniform() < 0.5 else 0.0, "sag": round(float(rng.uniform(0, 10)), 1) if rng.uniform() < 0.5 else 0.0}
        if rng.uniform() < 0.5: k.update(drive=round(float(rng.uniform(0.5, 10)), 2), fuzz=round(float(rng.uniform(0, 10)), 1), level=round(float(rng.uniform(2, 10)), 1))
        out.append((f"{'fit' if seed == 1203 else 'heldout'} {i}", k, "volume"))
    return out

def contexts(amp, which):
    if which == "wide": return A.clip_wide_contexts(amp, amp.s["clip_character"])[0]
    if which == "hot":   # (the lead) the power section in the loop: Volume 10 at Master 10 and 8, and Torn chime's Master 9
        return [("hot, master 10", {"volume": 10, "master": 10}, "volume"), ("hot, master 8", {"volume": 10, "master": 8}, "volume"),
                ("lead, master 10", {"volume": 9.15, "master": 10}, "volume"), ("volume 10 (the spec's hot)", {"volume": 10}, "volume")]
    return random_contexts(1203 if which == "fit" else 4242, 24 if which == "fit" else 32)

_ST = None
def stimuli(cc):
    global _ST
    if _ST is None:
        ld = A.clip_loudness_dis(cc); dis = [(n, x[:int(8 * A.SR)], None) for n, x in ld[0]]
        held = [(n, x, f) for n, x, f in A.clip_held_notes(cc)]
        # (the lead, 2026-12-03) soft picks: the first DI 12 dB down, so a makeup ahead of the power section that lifts Clip's
        # compressed soft notes into a breaking-up power stage shows in the hold
        soft = [(f"soft picks ({dis[0][0]}, -12 dB)", dis[0][1] * 10 ** (-12 / 20), None)] if dis else []
        _ST = dis + held + [("held chord", A.held_chord(), None)] + soft
    return _ST

def one(args):
    cli, ck, gk, clips, extra = args
    spec = json.load(open(SPEC)); amp = A.Amp(spec, cli); PM = A._perceptual(); cc = spec["clip_character"]
    alin = 10 ** (cc.get("linear_db", -40.0) / 20); ck = dict(ck, **extra)
    g0 = float(ck.get(gk, spec["base"].get(gk, 5))); a, b = g0 - 0.5, g0 + 0.5
    gp = (0.0, 1.0) if a < 0 else (9.0, 10.0) if b > 10 else (a, b)
    out = []
    for sn, x, f in stimuli(cc):
        def r(c, cab=True, g=None):
            kn = dict(ck, clip=c); 
            if g is not None: kn[gk] = g
            return amp.render(x, kn, cab=cab)
        y0 = r(0); y0n = r(0, False); l0 = PM.loudness(y0); l0n = PM.loudness(y0n); p0 = PM.pdl_of(y0, amp.render(x * alin, dict(ck, clip=0)) / alin)
        pabs = p0
        # the window at Clip 0 (clip_wide measures it at Clip 0's knobs: g- and g+ with the knob as the context has it)
        pw = [PM.pdl_of(amp.render(x, dict(ck, clip=0, **{gk: g})), amp.render(x * alin, dict(ck, clip=0, **{gk: g})) / alin) for g in gp]
        w = abs(pw[1] - pw[0]); row = {"stim": sn, "w": w, "pdl0": pabs}
        for c in clips:
            y = r(c); yn = r(c, False)
            row[str(c)] = {"lu": PM.loud_delta(PM.loudness(y), l0), "lu_cab0": PM.loud_delta(PM.loudness(yn), l0n),
                           "pdl": PM.pdl_of(y, amp.render(x * alin, dict(ck, clip=c)) / alin) - p0, "R": float(PM.difference_R(y0, y))}
        out.append(row)
    return out

def verdict(rows, c, maxlu=1.0):
    # (2026-12-03, the lead's ruling (i)) soft picks are judged on loudness only: their dirt is the change of kind (reported, not judged)
    bad = []; pd = [(r["stim"], r[str(c)]["pdl"], r["w"]) for r in rows if "soft" not in r["stim"]]
    for r in rows:
        for k in ("lu", "lu_cab0"):
            if not abs(r[str(c)][k]) <= maxlu: bad.append(f"{r['stim']} {k} {r[str(c)][k]:+.2f}")
    bad += A.clip_wide_pdl_verdict(pd)
    md = float(np.mean([d for _, d, _ in pd])); mw = max(float(np.mean([w for _, _, w in pd])), A.LIMITS["clip_wide_pdl_jnd_db"])
    worst = max([abs(r[str(c)][k]) / maxlu for r in rows for k in ("lu", "lu_cab0")] + [abs(md) / mw] + [abs(d) / max(w, A.LIMITS["clip_wide_pdl_clear_db"]) for _, d, w in pd])
    return bad, worst, md

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cli"); ap.add_argument("--set", default="wide"); ap.add_argument("--clips", default="10")
    ap.add_argument("--jobs", type=int, default=3); ap.add_argument("--out"); ap.add_argument("--only")
    a = ap.parse_args(); spec = json.load(open(SPEC)); amp = A.Amp(spec, a.cli); clips = [float(c) for c in a.clips.split(",")]
    ctx = contexts(amp, a.set)
    if a.only: ctx = [ctx[int(i)] for i in a.only.split(",")]
    with ProcessPoolExecutor(a.jobs) as pp: res = list(pp.map(one, [(a.cli, ck, gk, clips, {}) for _, ck, gk in ctx]))
    allr = {}; worst_all = 0
    for (cn, ck, gk), rows in zip(ctx, res):
        allr[cn] = {"knobs": ck, "rows": rows}
        for c in clips:
            bad, worst, md = verdict(rows, c); worst_all = max(worst_all, worst)
            dis = [r for r in rows if "loudest" in r["stim"] or "-" in r["stim"] and " s" in r["stim"]] or rows[:4]
            Rm = float(np.mean([r[str(c)]["R"] for r in rows[:4]])); p0m = float(np.mean([r["pdl0"] for r in rows[:4]]))
            print(f"      {cn} clip {c:g}: DIs' difference R {Rm:.4f} (audible under 0.985), pdl at Clip 0 {p0m:.2f}", flush=True)
            print(f"{'FAIL' if bad else 'pass'}  {cn} clip {c:g}: worst {worst:.2f} of its limit, mean pdl {md:+.2f}; " + ("; ".join(bad[:3]) if bad else "") + f"  [{' '.join(f'{k}={v}' for k, v in ck.items())}]", flush=True)
    print(f"worst over all: {worst_all:.2f} of the limit")
    if a.out: json.dump(allr, open(a.out, "w"), indent=1)

if __name__ == "__main__": main()
