#!/usr/bin/env python3
"""Clip's controller tables (source/dsp/RinduClipTables.h), measured.

Clip is a character knob (Clay, 2026-11-28): "hold the amount of apparent distortion fixed while changing the mix of how you
get it". Volume sets how much distortion there is; Clip moves it from the JFET stages' soft squash to the red LEDs. The
controller sets three digital pots from Clip and Volume (Rindu.h, CLIP):
  gang B  the stage gain, a divider ahead of the Volume network: by B(V) x w(c) dB, the rule below (not solved)
  gang A  the LED drive (OPA2134 gain): solved so the apparent distortion (perceptual.pdl_db of Rnonlin, the amp-sanity
          clip_character measure, cab on, against the amp's own small-signal response), the mean over Clay's four DIs (each
          one's loudest 20 s, its first 12 s: what the suite's pdl_window "real" judges), sits DELTA x c / 10 dB from Clip 0's:
          DELTA = -0.17 dB is the metric's reading where Clay heard Clip 10 as distorted as Clip 0 (Hanwell, gain 6 / Master 4,
          a hold of -4 dB; the lead's calibration, 2026-11-29). (Before 2.2's silicon strings: on the puzzle phrase alone,
          9 s of the puzzle lead from 18 s; with a silicon diode on one side the quieter DIs then lost their distortion at Clip
          10, up to 11 dB at Volume 5, the lead's ruling 2026-11-30. Before that: on the synthetic guitar DI, which Clay heard
          as more distorted.)
  makeup  solved so the mean loudness change (BS.1770) over Clay's four DIs (clip_character loudness_dis: the
          web-recordings, each one's loudest 20 s) is nil; each DI's change is reported (the suite holds the mean within 0.3 LU,
          each within 1 LU). (Before: the synthetic DI's.)
at each Volume unit 0..10 and Clip unit 1..10, at the sanity spec's base setting (tests/sanity/rindu.json). Column 0 (Clip
just switched in) is unity: no attenuation, the drive at its minimum (x1: the LEDs untouched), no makeup.

B(V): the drive gang B takes off at Clip 10, enough that the Top Boost stage is driven no harder than at Volume V0 (where it
is clean even on hard picks), at most B_MAX dB: B(V) = min(B_MAX, 20 log10(law(V) / law(V0))), law = Rindu.h lawVolume (law(V0)
from the law before 2.2's eased bottom: see L_V0).
Where the amp is clean (V <= V0) B is 0 and Clip has nothing to convert: the drive stays at its minimum (Clay's spec: subtle
there). w(c): how the share moves along the travel (W_EXP: w = (c / 10)^W_EXP), so the texture moves evenly.
The rule is eased in along Volume, 0 up to RAMP0 (3), 0.67 at 4 and whole from RAMP1 (5) (ramp()): with the rule alone, Volume 3
(clean) took 9.3 dB of gang B at Clip 10 and the LEDs' onset landed within one knob step (a 1.6 dB shape jump at Sag 10, the
cliffs check), and no remap spread it; from Volume 5 up nothing changes. Up to Volume 3 the LEDs' drive is held at the edge
of their audibility (edge_row), so they come in smoothly along Volume too.

  clip_calibrate.py [--cli build/rindu_cli] [--jobs N] [--volumes 0,1,...]   (the renderer must take cal_b/cal_g/cal_m)
"""
import argparse, json, os, sys
import numpy as np
from concurrent.futures import ProcessPoolExecutor

H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(H, "..")
sys.path.insert(0, H)
# (perceptual.py is vendored next to this file, from studio-tools/amp-sanity)
import amp_sanity as A
import perceptual as PM

V0, B_MAX, W_EXP = 1.0, 24.0, 2.0   # (2.2, silicon strings) W_EXP 1 -> 2: with gang B's share linear in the column the
# silicon side's onset fell between columns 0 and 1 (drive x1 -> 18-25 dB), and Clip 2.5-5 (u5 about 1) interpolated across it: the
# mean loudness +0.3-0.4 LU off at Volume 8-10 and Torn chime. Squared, column 1 converts a little and the onset spans the columns
EDGE_G = 24.0   # dB of drive at Clip 10 on the edge rows (below)
RAMP0, RAMP1, RAMP_EXP = 3.0, 5.0, 1.6
G_MAX = 20 * np.log10(400)            # Rindu.h kClipGmax
DELTA = -0.17                          # dB of pdl at Clip 10 against Clip 0 (above)
PDL_TOL = 0.12                         # dB of pdl: tight, so the LEDs come in where the tables say (a loose tolerance left them out
                                       # until a quarter of the travel, then all at once)
SR = 48000

sys.path.insert(0, os.path.join(ROOT, "hardware", "verify"))
from verify_rindu import lawVolume as law   # Rindu.h lawVolume (its map above 3 read from Rindu.h)
def ramp(v):   # (2.2, the coordinator's rulings (d), 2026-11-29) gang B eases in from 0 at Volume RAMP0 to the full rule at RAMP1,
    # an ease-out (level at RAMP1): 0.67 of the rule at Volume 4, where a smoothstep's half left Clip under clip_character's
    # audibility (R 0.9929 for each half against 0.9921 at Volume 4's weight). Only the rows' Volumes matter: the engine
    # interpolates between them
    t = min(max((v - RAMP0) / (RAMP1 - RAMP0), 0.0), 1.0); return 1 - (1 - t) ** RAMP_EXP
# the level the rule is measured from: law(V0 / 10) on the law the tables were calibrated with (before 2.2's eased bottom moved
# Volume 1 up 0.69 dB), held so the rows from Volume 5 up, calibrated then, stay exactly as they were
L_V0 = 0.06 * 10 ** (4.6392 * (V0 - 3) / 20)
def b_db(v, c): return -ramp(v) * min(B_MAX, max(0.0, 20 * np.log10(law(v / 10) / L_V0))) * (c / 10) ** W_EXP

CLIPS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
def _header_tables():   # the drive and makeup tables in the header, the solve's starting point
    import re
    try: src = open(os.path.join(ROOT, "source/dsp/RinduClipTables.h")).read()
    except OSError: return None
    def t(n): return np.array([float(x) for x in re.findall(r"-?[0-9]+\.[0-9]+", src[src.index(n):].split(";")[0])]).reshape(11, 11)
    return t("kClipDriveDb"), t("kClipMakeupDb"), t("kClipAttenDb")
START = _header_tables()   # every column solved (interpolating across the LEDs' onset made a bump)

LOUD_S = 8.0   # each DI's loudest LOUD_S seconds in the solve (the suite judges the loudest 20 s; 8 s keeps the solve to hours)
_LDIS = None
def loud(amp, kn):
    """BS.1770 loudness of each of Clay's four DIs (clip_character loudness_dis: each one's loudest LOUD_S seconds) at this setting"""
    global _LDIS
    if _LDIS is None: _LDIS = [x for _, x in A.clip_loudness_dis({"loudness_dis": {"seconds": LOUD_S}})[0]]
    return np.array([PM.lufs(amp.render(x, kn)) for x in _LDIS])
def puzzle():
    return A.clip_real_di({})   # the puzzle phrase: Clay's puzzle lead, 9 s from 18 s
PDL_S = 12.0   # (2.2, the lead's ruling 2026-11-30) the hold is solved on the mean pdl of Clay's four DIs, as the suite's pdl window
# (clip_character.pdl_window "real") judges it: each one's loudest 20 s (loudness_dis), its first PDL_S seconds
def pdl_dis():
    spec = json.load(open(os.path.join(ROOT, "tests/sanity/rindu.json")))
    return [x[:int(PDL_S * SR)] for _, x in A.clip_loudness_dis(spec["clip_character"])[0]]
class Hold:
    """the mean pdl over the four DIs at a setting, against each one's linear-level render at the row's Clip 0 (Rnonlin
    correlates band by band, so the makeup's level does not enter)"""
    def __init__(s, amp, base):
        s.amp = amp; s.xs = pdl_dis(); s.yl = [amp.render(x * 0.01, base) / 0.01 for x in s.xs]
    def __call__(s, kn):
        return float(np.mean([PM.pdl_db(PM.rnonlin(yl, s.amp.render(x, kn))) for x, yl in zip(s.xs, s.yl)]))

def edge_row(amp, di):
    """the rows with no conversion (ramp 0, Volume <= RAMP0): gang B at unity and the strings' drive rising evenly in dB along
    the travel to EDGE_G at Clip 10 (the makeup holding the loudness), so the strings are already in when gang B comes in: with
    the drive at its minimum in these rows the LEDs arrived within one step of Volume at Clip 10 (3 -> 4: 4.1 dB of shape).
    (2.2, silicon strings) EDGE_G is past the silicon side's onset: partly conducting, its rectification cancels the low swell
    the Top Boost stage rectifies (62-79 Hz), and at the old edge (the drive adding PDL_TOL of pdl, 19.3 dB) Volume 3 -> 4 at
    Clip 10 crossed that null, 5.9 dB of shape (21 dB: 4.3; 22.5: 3.1; 24: 2.2). At Volume 3 Clip 10 then adds a little
    distortion (the four DIs' mean pdl +2.2 dB, inside one Volume unit there); at lower Volumes the same drive is further
    from the strings"""
    base = {"volume": RAMP0}; H = Hold(amp, base)
    P0 = H(base); L0 = loud(amp, base); tgt = P0 + PDL_TOL
    def at(g, m):
        for k in range(4):
            l = loud(amp, dict(base, clip=10, cal_b=0.0, cal_g=g, cal_m=m))
            if abs(np.mean(l - L0)) < 0.1: break
            m += float(np.mean(L0 - l))
        return None, m, H(dict(base, clip=10, cal_b=0.0, cal_g=g, cal_m=m))
    g = EDGE_G; y, m, p = at(g, 0.0)
    dl = loud(amp, dict(base, clip=10, cal_b=0.0, cal_g=g, cal_m=m)) - L0
    print(f"edge rows (Volume <= {RAMP0:g}): the LEDs' drive {g:.1f} dB at Clip 10, makeup {m:+.1f} dB: pdl {p:.2f} (Clip 0 {P0:.2f}), loudness on the four DIs {' '.join(f'{x:+.2f}' for x in dl)} (mean {np.mean(dl):+.2f})", flush=True)
    # the makeup solved at every column (the loudness only: scaling Clip 10's linearly left the four DIs' mean +0.32 LU at
    # Volume 3 mid-travel, the strings' compression not being linear in the drive's dB)
    out = [(0.0, 0.0, 0.0, P0, 0.0)]
    for c in range(1, 11):
        gc = g * c / 10; mc = m * c / 10
        for k in range(5):
            l = float(np.mean(loud(amp, dict(base, clip=c, cal_b=0.0, cal_g=gc, cal_m=mc)) - L0))
            if abs(l) < 0.05: break
            mc -= l
        print(f"edge rows column {c}: drive {gc:.1f} dB, makeup {mc:+.2f} dB, mean loudness {l:+.2f}", flush=True)
        out.append((0.0, gc, mc, P0 + (p - P0) * c / 10, l))
    return out

PDL_ONSET = 0.05   # dB of the four DIs' mean pdl: column 0's drive (below)
THD_ONSET = 0.3    # dB of the medium-picking THD (the switch-in check's 196 Hz at 0.1, cab off): column 0's drive too
def col0(amp, base, H, P0, L0, gmax):
    """(2.2, silicon strings) column 0, Clip just switched in: gang B at unity and the drive just below the silicon side's
    onset (the largest drive at which the four DIs' mean pdl rises no more than PDL_ONSET and the medium-picking THD moves no
    more than THD_ONSET: with the DIs alone, Volume 10's hotter steady tone was already clipped there, -3.1 dB of THD at the
    switch), the makeup holding the loudness.
    At x1 the onset fell inside columns 0 -> 1 (drive 0 -> 11.6 dB at Volume 10): Clip 1.5 -> 2.5 there moved the medium
    THD 2.5 on the cliffs' scale. Below the onset the stage is still transparent: small-signal unity, nothing clipped"""
    lo, hi, m = 0.0, gmax, 0.0; T0 = A.medium_thd(amp, base)
    def at(g, m):
        for k in range(3):
            l = float(np.mean(loud(amp, dict(base, clip=0.05, cal_b=0.0, cal_g=g, cal_m=m)) - L0))
            if abs(l) < 0.05: break
            m -= l
        return m, H(dict(base, clip=0.05, cal_b=0.0, cal_g=g, cal_m=m))
    best = (0.0, 0.0)
    for it in range(8):
        g = 0.5 * (lo + hi); m, p = at(g, m)
        dt = abs(A.medium_thd(amp, dict(base, clip=0.05, cal_b=0.0, cal_g=g, cal_m=m)) - T0)
        if p - P0 > PDL_ONSET or dt > THD_ONSET: hi = g
        else: lo = g; best = (g, m)
    print(f"volume {base['volume']:g} column 0: drive {best[0]:.1f} dB (column 1's {gmax:.1f}), makeup {best[1]:+.2f} dB", flush=True)
    return best

def row0(args):   # column 0 only, the other columns from the header (clip_calibrate.py --col0)
    v, cli = args; PM._calibrate()
    spec = json.load(open(os.path.join(ROOT, "tests/sanity/rindu.json"))); amp = A.Amp(spec, cli); base = {"volume": v}
    full = [[START[2][int(v)][c] if len(START) > 2 else 0.0, START[0][int(v)][c], START[1][int(v)][c], 0.0, 0.0] for c in range(11)]
    if ramp(v) == 0: return v, full
    H = Hold(amp, base); P0 = H(base); L0 = loud(amp, base)
    g0, m0 = col0(amp, base, H, P0, L0, START[0][int(v)][1]); full[0] = [0.0, g0, m0, P0, 0.0]
    return v, full

def row(args):
    v, cli = args; PM._calibrate()
    spec = json.load(open(os.path.join(ROOT, "tests/sanity/rindu.json"))); amp = A.Amp(spec, cli)
    base = {"volume": v}
    if ramp(v) == 0: return v, edge_row(amp, None)
    H = Hold(amp, base); P0 = H(base); L0 = loud(amp, base)
    out = {0: (0.0, 0.0, 0.0, P0, 0.0)}; g, m = 0.0, 0.0; cprev = 0
    for c in CLIPS:
        b = b_db(v, c); tgt = P0 + DELTA * c / 10
        if b == 0: out[c] = (0.0, 0.0, 0.0, P0, 0.0); continue
        def at(g, m):   # the render at (b, g, m), the makeup moved by secant until the four DIs' mean loudness is within 0.08 LU
            pts = []
            for k in range(5):
                l = float(np.mean(loud(amp, dict(base, clip=c, cal_b=b, cal_g=g, cal_m=m)) - L0)); pts.append((m, l))
                if abs(l) < 0.08: break
                sl = 0.8 if len(pts) < 2 or abs(pts[-1][0] - pts[-2][0]) < 1e-6 else (pts[-1][1] - pts[-2][1]) / (pts[-1][0] - pts[-2][0])
                m -= l / min(max(sl, 0.2), 1.2)
            return None, m, H(dict(base, clip=c, cal_b=b, cal_g=g, cal_m=m))
        lo, hi = 0.0, G_MAX; pts = []
        g = min(max(g + b_db(v, cprev) - b, lo), hi); m = m - b + b_db(v, cprev)   # start: the last drive and makeup, plus what gang B took off since
        if START is not None and int(v) == v: g, m = START[0][int(v)][c], START[1][int(v)][c]   # or the tables in the header (the last calibration)
        cprev = c
        for it in range(12):
            y, m, p = at(g, m); pts.append((g, p))
            if abs(p - tgt) < 0.08: break
            if p > tgt: hi = g
            else: lo = g
            # secant on the two latest points, kept inside the bracket; else bisection
            ng = 0.5 * (lo + hi)
            if len(pts) >= 2 and abs(pts[-1][1] - pts[-2][1]) > 1e-3:
                s = pts[-1][0] - (pts[-1][1] - tgt) * (pts[-1][0] - pts[-2][0]) / (pts[-1][1] - pts[-2][1])
                if lo < s < hi: ng = s
            if hi - lo < 0.05: break
            g = ng
        dl = loud(amp, dict(base, clip=c, cal_b=b, cal_g=g, cal_m=m)) - L0
        out[c] = (b, g, m, p, float(np.mean(dl)))
        print(f"volume {v:g} clip {c}: B {b:+.1f} dB, drive {g:.1f} dB, makeup {m:+.1f} dB: pdl {p:.2f} (target {tgt:.2f}), loudness on the four DIs {' '.join(f'{x:+.2f}' for x in dl)} (mean {np.mean(dl):+.2f})", flush=True)
    g0, m0 = col0(amp, base, H, P0, L0, out[1][1]); out[0] = (0.0, g0, m0, P0, 0.0)
    # every column: gang B by the rule, the drive and makeup interpolated between the solved columns
    full = []
    for c in range(11):
        if c in out: full.append(out[c]); continue
        a_, b_ = max(k for k in out if k < c), min(k for k in out if k > c); t = (c - a_) / (b_ - a_)
        full.append((b_db(v, c),) + tuple((1 - t) * out[a_][k] + t * out[b_][k] for k in (1, 2, 3, 4)))
    return v, full

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--cli", default=os.path.join(ROOT, "build/rindu_cli")); ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--volumes", default=",".join(str(v) for v in range(11))); ap.add_argument("--out", default=os.path.join(ROOT, "source/dsp/RinduClipTables.h"))
    ap.add_argument("--col0", action="store_true", help="solve column 0 only (the drive just below the onset), the rest from the header")
    ap.add_argument("--merge", help="comma-separated JSON files from earlier runs (per-Volume rows): write the header from them")
    a = ap.parse_args(); vs = [float(x) for x in a.volumes.split(",")]
    if a.merge:
        res = {}
        for f in a.merge.split(","): res.update({float(k): v for k, v in json.load(open(f)).items()})
        vs = sorted(res)
    else:
        with ProcessPoolExecutor(a.jobs) as pp: res = dict(pp.map(row0 if a.col0 else row, [(v, a.cli) for v in vs]))
        json.dump({str(k): v for k, v in res.items()}, open(a.out + ".json", "w"), indent=1)
    if len(vs) != 11: print("(not all eleven Volumes: no header written)"); return
    def tab(k): return "{" + ",\n        ".join("{" + ", ".join(f"{res[float(v)][c][k]:.2f}" for c in range(11)) + "}" for v in range(11)) + "}"
    keep = ""   # the output makeup's correction by Master (tools/clip_outcorr.py), kept: re-measure it after new tables
    if os.path.exists(a.out):
        old = open(a.out).read()
        if "    // the output makeup's correction by Master" in old: keep = old[old.index("    // the output makeup's correction by Master"):]
    open(a.out, "w").write(f"""// Clip's controller tables, written by tools/clip_calibrate.py (do not edit by hand; V0 {V0}, B_MAX {B_MAX}, W_EXP {W_EXP}, ramp {RAMP0:g}-{RAMP1:g}; pdl {DELTA:+g} dB at Clip 10, the mean over the four DIs, loudness on the four DIs).
// Included inside rnd::Engine. [Volume unit 0..10][Clip unit 0..10], column 0 at the switch (Clip 0.05), in dB: gang B (the
// stage gain, <= 0), the LED drive (the OPA2134's gain, >= 0), the makeup (over the inverse of the divider and the drive).
// SPDX-License-Identifier: AGPL-3.0-or-later
    static constexpr double kClipAttenDb[11][11] = {tab(0)};
    static constexpr double kClipDriveDb[11][11] = {tab(1)};
    static constexpr double kClipMakeupDb[11][11] = {tab(2)};
""" + keep)
    print("wrote", a.out)

if __name__ == "__main__":
    main()
