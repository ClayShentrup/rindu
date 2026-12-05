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
just switched in) is transparent (2.2, review: the lead's ruling): no attenuation, the drive at x1 (the strings untouched at any
level), no makeup. Between it and column 1 the onset is spread over columns of their own (SUB, below).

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
from verify_rindu import knob_inv
def knob(v):   # (2.2, knob maps) the tables' rows sit on the law's positions (0-10); the Volume knob that reaches position v
    return v if v in (0, 10) else round(knob_inv("volume", v), 6)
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
# (2.2, review: the lead's ruling) the columns: whole units, and between 0 and 1 the onset's own. Column 0 is transparent, and
# the hold puts column 1's drive at the strings' onset on the DIs (11-15 dB): across one column that rose 11.6 dB at Volume 10,
# where the rest of the travel rises about 3.4 dB a column, and Clip 1.5 -> 2.5 moved the medium-picking THD 2.5 on the cliffs'
# scale. With the earlier fix (column 0's drive just below the DIs' onset) a hotter signal was already clipped at the switch.
# The SUB columns carry the drive from x1 to column 1's on a power law, G(c) = G1 c^p, its slope at column 1 that of column 1 ->
# 2 (p = (G2 - G1) / G1): the drive climbs quickly where no signal reaches the strings (under 6 dB at Volume 10: node K under
# 0.4 V for the follower's whole 15 V swing) and through the onset at the rate of the rest of the travel. Gang B by its rule,
# the makeup solved for the loudness at each
SUB = [0.05, 0.15, 0.3, 0.5, 0.75]
COLS = [0.0] + SUB + [float(c) for c in CLIPS]
P_MIN, P_MAX = 0.1, 1.0
def sub_g(g1, g2, c):   # the drive at a SUB column, from columns 1 and 2
    if g1 <= 0: return 0.0
    p = min(max((g2 - g1) / g1, P_MIN), P_MAX); return g1 * c ** p
def low_ramp(gs):
    """gs: a row's drives over COLS. Where gang B is still tiny the hold is loose (the strings' contribution under the pdl
    tolerance is as good as none), so the solve can land anywhere from x1 to the onset there (Volume 4, column 1: x1, then 16.8
    dB at column 2). From the first whole column c* whose drive is at least 0.6 of the next one's, the drives below it follow the
    power law G(c*) (c / c*)^p, p = c* (G(c* + 1) - G(c*)) / G(c*) (clamped P_MIN..P_MAX): continuous in value and slope at c*.
    Returns the new drives and the columns changed"""
    gs = list(gs); w = {c: gs[COLS.index(float(c))] for c in range(11)}
    cs = next((c for c in range(1, 10) if w[c] > 0 and w[c] >= 0.6 * w[c + 1]), None)
    if cs is None: return gs, []
    p = min(max(cs * (w[cs + 1] - w[cs]) / w[cs], P_MIN), P_MAX); ch = []
    for i, c in enumerate(COLS):
        if 0 < c < cs:
            g = w[cs] * (c / cs) ** p
            if abs(g - gs[i]) > 0.01: gs[i] = g; ch.append(c)
    return gs, ch

def read_header(path=None):   # the header's tables: (columns, attenuation, drive, makeup), each [11][len(columns)]
    import re
    src = open(path or os.path.join(ROOT, "source/dsp/RinduClipTables.h")).read()
    def nums(n):   # the declaration's numbers (n[...] = {...};), not a mention of the name in a comment
        m = re.search(n + r"\[[^\]]*\](?:\[[^\]]*\])*\s*=\s*\{(.*?)\};", src, re.S)
        return np.array([float(x) for x in re.findall(r"-?[0-9]+\.?[0-9]*(?:e-?[0-9]+)?", m.group(1))])
    cols = nums("kClipCols") if "kClipCols[" in src else np.arange(11.0)
    return cols, nums("kClipAttenDb").reshape(11, -1), nums("kClipDriveDb").reshape(11, -1), nums("kClipMakeupDb").reshape(11, -1)
def _header_tables():   # the drive and makeup tables in the header at the whole columns, the solve's starting point
    try: cols, B, G, M = read_header()
    except (OSError, ValueError): return None
    ix = [int(np.argmin(np.abs(cols - c))) for c in range(11)]
    return G[:, ix], M[:, ix], B[:, ix]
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
    base = {"volume": knob(RAMP0)}; H = Hold(amp, base)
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
    # the SUB columns on the same straight line (the drive even in dB along the travel), the makeup between columns 0 and 1
    full = [out[0]] + [(0.0, g * c / 10, out[1][2] * c, P0 + (p - P0) * c / 10, out[1][4] * c) for c in SUB] + out[1:]
    return full

def row(args):
    v, cli = args; PM._calibrate()
    spec = json.load(open(os.path.join(ROOT, "tests/sanity/rindu.json"))); amp = A.Amp(spec, cli)
    base = {"volume": knob(v)}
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
    # every whole column: gang B by the rule, the drive and makeup interpolated between the solved columns
    for c in range(11):
        if c in out: continue
        a_, b_ = max(k for k in out if k < c), min(k for k in out if k > c); t = (c - a_) / (b_ - a_)
        out[c] = (b_db(v, c),) + tuple((1 - t) * out[a_][k] + t * out[b_][k] for k in (1, 2, 3, 4))
    # the low columns where the hold is loose: the drive on the power law into the first column that binds (low_ramp); the SUB
    # columns on it too, gang B by its rule, the makeup solved for the loudness (and the whole columns it moved, again)
    gs, _ = low_ramp([out[c][1] if c in out else 0.0 for c in [int(x) if x == int(x) else x for x in COLS]])
    for c in range(1, 11):
        gn = gs[COLS.index(float(c))]
        if abs(gn - out[c][1]) > 0.01:
            b = b_db(v, c); m = out[c][2]
            for k in range(5):
                dl = loud(amp, dict(base, clip=c, cal_b=b, cal_g=gn, cal_m=m)) - L0; l = float(np.mean(dl))
                if abs(l) < 0.05: break
                m -= l
            p = H(dict(base, clip=c, cal_b=b, cal_g=gn, cal_m=m))
            print(f"volume {v:g} clip {c} (ramped): B {b:+.2f} dB, drive {gn:.1f} dB (solved {out[c][1]:.1f}), makeup {m:+.2f} dB: pdl {p:.2f} (target {P0 + DELTA * c / 10:.2f}), loudness mean {l:+.2f}", flush=True)
            out[c] = (b, gn, m, p, l)
    m = 0.0
    for c in SUB:
        b = b_db(v, c); g = gs[COLS.index(c)]; m = out[1][2] * c if m == 0.0 else m
        for k in range(5):
            dl = loud(amp, dict(base, clip=c, cal_b=b, cal_g=g, cal_m=m)) - L0; l = float(np.mean(dl))
            if abs(l) < 0.05: break
            m -= l
        p = H(dict(base, clip=c, cal_b=b, cal_g=g, cal_m=m))
        print(f"volume {v:g} column {c:g}: B {b:+.2f} dB, drive {g:.1f} dB, makeup {m:+.2f} dB: pdl {p:.2f} (Clip 0 {P0:.2f}, column 1 {out[1][3]:.2f}), loudness on the four DIs {' '.join(f'{x:+.2f}' for x in dl)} (mean {l:+.2f})", flush=True)
        out[c] = (b, g, m, p, l)
    return v, [out[c if c not in range(11) else int(c)] for c in COLS]

def fix_row(args):   # (--fix) a row from an earlier run's JSON with low_ramp applied: the moved columns' makeup and pdl again
    v, cli, r = args
    if ramp(v) == 0: return v, r
    PM._calibrate(); spec = json.load(open(os.path.join(ROOT, "tests/sanity/rindu.json"))); amp = A.Amp(spec, cli); base = {"volume": knob(v)}
    gs, ch = low_ramp([x[1] for x in r])
    if not ch: return v, r
    H = Hold(amp, base); P0 = H(base); L0 = loud(amp, base); r = [list(x) for x in r]
    for c in ch:
        i = COLS.index(c); b = r[i][0]; m = r[i][2]
        for k in range(5):
            dl = loud(amp, dict(base, clip=max(c, 0.05), cal_b=b, cal_g=gs[i], cal_m=m)) - L0; l = float(np.mean(dl))
            if abs(l) < 0.05: break
            m -= l
        p = H(dict(base, clip=max(c, 0.05), cal_b=b, cal_g=gs[i], cal_m=m))
        print(f"volume {v:g} column {c:g} (ramped): drive {gs[i]:.1f} dB (was {r[i][1]:.1f}), makeup {m:+.2f} dB: pdl {p:.2f} (Clip 0 {P0:.2f}, target {P0 + DELTA * c / 10:.2f}), loudness {' '.join(f'{x:+.2f}' for x in dl)} (mean {l:+.2f})", flush=True)
        r[i] = [b, gs[i], m, p, l]
    return v, r

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--cli", default=os.path.join(ROOT, "build/rindu_cli")); ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--volumes", default=",".join(str(v) for v in range(11))); ap.add_argument("--out", default=os.path.join(ROOT, "source/dsp/RinduClipTables.h"))
    ap.add_argument("--regrid", action="store_true", help="write the header on the columns COLS from the header's whole columns (column 0 transparent, SUB by the rules, their makeup interpolated): a start for the solve")
    ap.add_argument("--fix", help="a JSON from an earlier run: low_ramp each row, the moved columns' makeup solved again (written to --out .json)")
    ap.add_argument("--merge", help="comma-separated JSON files from earlier runs (per-Volume rows): write the header from them")
    a = ap.parse_args(); vs = [float(x) for x in a.volumes.split(",")]
    if a.merge:
        res = {}
        for f in a.merge.split(","): res.update({float(k): v for k, v in json.load(open(f)).items()})
        vs = sorted(res)
    elif a.fix:
        src = {float(k): v for k, v in json.load(open(a.fix)).items()}
        with ProcessPoolExecutor(a.jobs) as pp: res = dict(pp.map(fix_row, [(v, a.cli, src[v]) for v in sorted(src)]))
        json.dump({str(k): v for k, v in res.items()}, open(a.out + ".json", "w"), indent=1); vs = sorted(res)
    elif a.regrid:
        G, M, B = START; res = {}
        for v in range(11):
            r = {0.0: (0.0, 0.0, 0.0, 0.0, 0.0)}
            for c in range(1, 11): r[float(c)] = (B[v][c], G[v][c], M[v][c], 0.0, 0.0)
            for c in SUB:
                g = G[v][1] * c if ramp(v) == 0 else sub_g(G[v][1], G[v][2], c)
                r[c] = (b_db(v, c), g, M[v][1] * c, 0.0, 0.0)
            res[float(v)] = [r[c] for c in COLS]
        vs = sorted(res)
    else:
        with ProcessPoolExecutor(a.jobs) as pp: res = dict(pp.map(row, [(v, a.cli) for v in vs]))
        json.dump({str(k): v for k, v in res.items()}, open(a.out + ".json", "w"), indent=1)
    if len(vs) != 11: print("(not all eleven Volumes: no header written)"); return
    nc = len(COLS)
    def tab(k): return "{" + ",\n        ".join("{" + ", ".join(f"{res[float(v)][c][k]:.2f}" for c in range(nc)) + "}" for v in range(11)) + "}"
    keep = ""   # the output makeup's correction by Master (tools/clip_outcorr.py), kept: re-measure it after new tables
    if os.path.exists(a.out):
        old = open(a.out).read()
        if "    // the output makeup's correction by Master" in old: keep = old[old.index("    // the output makeup's correction by Master"):]
        if a.regrid and keep:   # onto the new columns: 0 at column 0 (transparent), the SUB columns between it and column 1
            import re
            xm = [float(x) for x in re.findall(r"-?[0-9.]+", keep[keep.index("kClipOutM"):].split(";")[0].split("=")[1])]
            oc = np.array([float(x) for x in re.findall(r"-?[0-9]+\.[0-9]+", keep[keep.index("kClipOutCorrDb"):].split(";")[0].split("=", 1)[1])]).reshape(len(xm), 11, -1)
            ocols = list(read_header()[0])
            def ocv(mi, v, c):
                if c == 0: return 0.0
                if c < 1: return oc[mi][v][ocols.index(1.0)] * c
                return oc[mi][v][ocols.index(float(c))]
            ot = lambda mi: "{" + ",\n        ".join("{" + ", ".join(f"{ocv(mi, v, c):.2f}" for c in COLS) + "}" for v in range(11)) + "}"
            keep = ("    // the output makeup's correction by Master (tools/clip_outcorr.py): [Master kClipOutM][Volume unit][Clip column], dB\n"
                    f"    static constexpr double kClipOutM[{len(xm)}] = {{{', '.join(f'{m:g}' for m in xm)}}};\n"
                    f"    static constexpr double kClipOutCorrDb[{len(xm)}][11][kClipNC] = {{" + ",\n        ".join(ot(mi) for mi in range(len(xm))) + "};\n")
    open(a.out, "w").write(f"""// Clip's controller tables, written by tools/clip_calibrate.py (do not edit by hand; V0 {V0}, B_MAX {B_MAX}, W_EXP {W_EXP}, ramp {RAMP0:g}-{RAMP1:g}; pdl {DELTA:+g} dB at Clip 10, the mean over the four DIs, loudness on the four DIs).
// Included inside rnd::Engine. [Volume unit 0..10][Clip column kClipCols: 0..10, the onset's own between 0 and 1], column 0 at
// the switch (Clip 0.05, transparent), in dB: gang B (the stage gain, <= 0), the LED drive (the OPA2134's gain, >= 0), the
// makeup (over the inverse of the divider and the drive).
// SPDX-License-Identifier: AGPL-3.0-or-later
    static constexpr int kClipNC = {nc};
    static constexpr double kClipCols[kClipNC] = {{{', '.join(f'{c:g}' for c in COLS)}}};
    static constexpr double kClipAttenDb[11][kClipNC] = {tab(0)};
    static constexpr double kClipDriveDb[11][kClipNC] = {tab(1)};
    static constexpr double kClipMakeupDb[11][kClipNC] = {tab(2)};
""" + keep)
    print("wrote", a.out)

if __name__ == "__main__":
    main()
