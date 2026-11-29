#!/usr/bin/env python3
"""Clip's controller tables (source/dsp/RinduClipTables.h), measured.

Clip is a character knob (Clay, 2026-11-28): "hold the amount of apparent distortion fixed while changing the mix of how you
get it". Volume sets how much distortion there is; Clip moves it from the JFET stages' soft squash to the red LEDs. The
controller sets three digital pots from Clip and Volume (Rindu.h, CLIP):
  gang B  the stage gain, a divider ahead of the Volume network: by B(V) x w(c) dB, the rule below (not solved)
  gang A  the LED drive (OPA2134 gain): solved so the apparent distortion (perceptual.pdl_db of Rnonlin, the amp-sanity
          clip_character measure, cab on, against the amp's own small-signal response) on the puzzle phrase (clip_character's
          real_di: Clay's puzzle lead, 9 s from 18 s) sits DELTA x c / 10 dB from Clip 0's: DELTA = -0.17 dB is the metric's
          reading where Clay heard Clip 10 as distorted as Clip 0 (Hanwell, gain 6 / Master 4, a hold of -4 dB; the lead's
          calibration, 2026-11-29). (Before: equal to Clip 0's on the synthetic guitar DI, which Clay heard as more distorted.)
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

V0, B_MAX, W_EXP = 1.0, 24.0, 1.0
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
    return t("kClipDriveDb"), t("kClipMakeupDb")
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

def edge_row(amp, di):
    """the rows with no conversion (ramp 0, Volume <= RAMP0): gang B at unity and the LEDs' drive rising along the travel to
    the edge of their audibility at Volume RAMP0, the drive at which they add PDL_TOL of apparent distortion at Clip 10 (and
    the makeup holding the loudness), so it is already there when gang B comes in: with the drive at its minimum in these rows
    the LEDs arrived within one step of Volume at Clip 10 (3 -> 4: 4.1 dB of shape), the drive jumping from x1 to Volume 4's.
    At lower Volumes the same drive is further from them"""
    base = {"volume": RAMP0}; yl = amp.render(di * 0.01, base) / 0.01
    y0 = amp.render(di, base); P0 = PM.pdl_db(PM.rnonlin(yl, y0)); L0 = loud(amp, base); tgt = P0 + PDL_TOL
    def at(g, m):
        for k in range(4):
            l = loud(amp, dict(base, clip=10, cal_b=0.0, cal_g=g, cal_m=m))
            if abs(np.mean(l - L0)) < 0.1: break
            m += float(np.mean(L0 - l))
        y = amp.render(di, dict(base, clip=10, cal_b=0.0, cal_g=g, cal_m=m))
        return y, m, PM.pdl_db(PM.rnonlin(yl, y))
    lo, hi, m = 0.0, G_MAX, 0.0
    for it in range(14):
        g = 0.5 * (lo + hi); y, m, p = at(g, m)
        if p > tgt: hi = g
        else: lo = g
        if hi - lo < 0.1: break
    g = lo; y, m, p = at(g, m)
    dl = loud(amp, dict(base, clip=10, cal_b=0.0, cal_g=g, cal_m=m)) - L0
    print(f"edge rows (Volume <= {RAMP0:g}): the LEDs' drive {g:.1f} dB at Clip 10, makeup {m:+.1f} dB: pdl {p:.2f} (Clip 0 {P0:.2f}), loudness on the four DIs {' '.join(f'{x:+.2f}' for x in dl)} (mean {np.mean(dl):+.2f})", flush=True)
    return [(0.0, g * c / 10, m * c / 10, P0 + (p - P0) * c / 10, float(np.mean(dl)) * c / 10) for c in range(11)]

def row(args):
    v, cli = args; PM._calibrate()
    spec = json.load(open(os.path.join(ROOT, "tests/sanity/rindu.json"))); amp = A.Amp(spec, cli)
    di = puzzle(); base = {"volume": v}
    if ramp(v) == 0: return v, edge_row(amp, di)
    yl = amp.render(di * 0.01, base) / 0.01
    y0 = amp.render(di, base); P0 = PM.pdl_db(PM.rnonlin(yl, y0)); L0 = loud(amp, base)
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
            y = amp.render(di, dict(base, clip=c, cal_b=b, cal_g=g, cal_m=m))
            return y, m, PM.pdl_db(PM.rnonlin(yl, y))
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
    ap.add_argument("--merge", help="comma-separated JSON files from earlier runs (per-Volume rows): write the header from them")
    a = ap.parse_args(); vs = [float(x) for x in a.volumes.split(",")]
    if a.merge:
        res = {}
        for f in a.merge.split(","): res.update({float(k): v for k, v in json.load(open(f)).items()})
        vs = sorted(res)
    else:
        with ProcessPoolExecutor(a.jobs) as pp: res = dict(pp.map(row, [(v, a.cli) for v in vs]))
        json.dump({str(k): v for k, v in res.items()}, open(a.out + ".json", "w"), indent=1)
    if len(vs) != 11: print("(not all eleven Volumes: no header written)"); return
    def tab(k): return "{" + ",\n        ".join("{" + ", ".join(f"{res[float(v)][c][k]:.2f}" for c in range(11)) + "}" for v in range(11)) + "}"
    open(a.out, "w").write(f"""// Clip's controller tables, written by tools/clip_calibrate.py (do not edit by hand; V0 {V0}, B_MAX {B_MAX}, W_EXP {W_EXP}, ramp {RAMP0:g}-{RAMP1:g}; pdl {DELTA:+g} dB at Clip 10 on the puzzle phrase, loudness on the four DIs).
// Included inside rnd::Engine. [Volume unit 0..10][Clip unit 0..10], column 0 at the switch (Clip 0.05), in dB: gang B (the
// stage gain, <= 0), the LED drive (the OPA2134's gain, >= 0), the makeup (over the inverse of the divider and the drive).
// SPDX-License-Identifier: AGPL-3.0-or-later
    static constexpr double kClipAttenDb[11][11] = {tab(0)};
    static constexpr double kClipDriveDb[11][11] = {tab(1)};
    static constexpr double kClipMakeupDb[11][11] = {tab(2)};
""")
    print("wrote", a.out)

if __name__ == "__main__":
    main()
