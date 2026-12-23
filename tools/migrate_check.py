#!/usr/bin/env python3
"""migrate_check: a 2.1 session opened in 2.2 (source/dsp/RinduMigrate.h), heard: 2.1.1's own renderer against 2.2's with
--from211, on real guitar DIs.

    python3 tools/migrate_check.py all     --cli211 PATH --cli build/rindu_cli --di A.wav --di B.wav --di C.wav --di D.wav [--jobs 2]
    python3 tools/migrate_check.py session --cli211 PATH --cli build/rindu_cli --di ...      (one mode)
    python3 tools/migrate_check.py table   --cli211 PATH --cli build/rindu_cli --di ...      (a report, not judged)

all     every judged mode in turn, the same DIs and renderers: the release gate (no mode can be skipped; the coordinator's rule
        2026-12-16: this one command is what "the migration was checked" means). Exit status 1 if any fails; each mode's verdict is
        printed, then a summary line: the modes run of the total, and each knob's worst cell against its limit (1.00 = at it). That
        line is what is quoted.

How loudness is judged (the coordinator's rulings, 2026-12-22):
  - the level a setting opens at is 2.2's less 2.1.1's, the whole map in (Output's correction too). No setting may open more than
    1.5 dB louder or 2 dB quieter on any DI (OPEN_DB), except the cells named in SPREAD, where 2.1.1's own reverb level hangs on the notes played (its
    eight-line tail held most of its energy in one mode) and no fixed map can follow it: each has its own measured limits.
  - the maps are fitted to the mean of the DIs, so each knob's own limit (LOUD_DB) is judged on that mean: the knob's change from its
    reference setting, 2.2 less 2.1.1.
  - levels are LUFS with the gate moved with the signal (measured at -23 dB rms), so a quiet setting is judged as a loud one is;
    under FLOOR_LUFS (-100) a render counts as FLOOR_LUFS: silence is silence.
How tone is judged: per DI, the third-octave shape of the knob's change (after its weighted mean) and its perceived distortion level
(PDL), within 0.5 dB, or within the limits DECLARED for a region of a knob's travel where 2.2's circuit or effect is another one.

session 2.1.1's untouched default session and its eight factory presets, as saved (effects in): the mean of the DIs within 0.5 dB.
volume  2.1.1's defaults, effects off, Volume 0 to 10. 2.1.1's Volume 0 to 0.65 is under 2.2's Volume 0: judged there only where 2.1.1's
        own render is at HEARD_LUFS (-55) or above, else reported in brackets.
master  the same at Master 0.5 to 10.
glass   Volume 5 and 10 at Glass 0, 4, 7 and 10.
clipsag 2.1.1's Clip 0 to 10 at Volume 5 and 10, and its Sag 0 to 10 on its Torn Chime and Ember, Warm (amp only).
tone    Treble, Bass, Body and Cut, each moved from 2.1.1's default across its travel at Volume 3 and Volume 7.
fx      Chorus, Echo, Repeats, Reverb, Decay and the chorus Rate, each from off (or its default). Rate's shape is read on spectra
        averaged over four starts of the LFO (cell() says why).
random  whole 2.1.1 settings drawn at random, every knob over its whole travel (--random 200, --seed): loudness only. The real check
        of the 1.5 / 2 dB rule, since the corrections of several knobs add. Judged: the share of cells (a setting on a DI) outside
        it, and the same for the mean of the DIs, against RANDOM_LIMITS.
table   about a dozen 2.1.1 settings through both: the loudness and shape differences, and for the amp alone THD at -16 dBFS
        (220 Hz, each renderer's --probe) and the PDL.

2.1.1's renderer: a build of tools/rindu_cli.cpp at tag v2.1.1. Each DI is cut to --seconds (15) from its first note. The DIs
are mono 48 kHz files. Needs numpy, scipy, soundfile, pyloudnorm (as the other tools).
"""
import argparse, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
import numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import perceptual  # noqa: E402  (lufs, rnonlin, pdl_db)

SR = 48000
BANDS = 1000 * 2.0 ** (np.arange(-13, 13) / 3)   # third-octave centers, 50 Hz .. 16 kHz

# 2.1.1's defaults as its renderer has them (its Params), its presets (v2.1.1 PluginProcessor.cpp), in its renderer's names
D211 = dict(volume=3, treble=6, bass=4, body=3, cut=3, master=7, glass=2, clip=0, chorus=0, rate=4, delaymix=0, delayms=250,
            feedback=4, hallmix=0, decay=5, swell=0, sag=0)
FX = ("chorus", "delaymix", "hallmix", "swell")


def preset(v, t, b, bo, c, m, g, cl, ch, ra, ec, ti, re, ha, de, sw, sa):
    return dict(volume=v, treble=t, bass=b, body=bo, cut=c, master=m, glass=g, clip=cl, chorus=ch, rate=ra, delaymix=ec, delayms=ti,
                feedback=re, hallmix=ha, decay=de, swell=sw, sag=sa)


SETTINGS = [
    ("2.1.1 defaults", dict(D211)),
    ("Kintsugi Station", preset(3, 6, 4, 3, 3, 7, 2, 0, 3, 3, 3, 250, 4, 3, 6, 0, 0)),
    ("Bare Chime", preset(2, 6, 4, 2, 2, 7, 0, 0, 0, 3, 0, 250, 4, 0, 6, 0, 0)),
    ("Glass and Water", preset(4, 6, 4, 7, 2, 5, 9, 0, 5, 3, 2, 330, 3, 3, 5, 0, 0)),
    ("Ember, Warm", preset(4, 5, 5, 9, 4, 9, 3, 0, 0, 3, 2, 380, 3, 2, 4, 0, 0)),
    ("Torn Chime", preset(7, 5, 4, 3, 4, 9, 0, 0, 2, 3, 3, 250, 4, 3, 5, 0, 4)),
    ("Long Sustain, Wide Water", preset(4, 6, 4, 5, 3, 7, 2, 7, 5, 2, 6, 380, 7, 7, 9, 0, 0)),
    ("Cascade", preset(2, 6, 4, 3, 3, 7, 2, 0, 6, 2, 6, 260, 6, 5, 8, 0, 0)),
    ("Swell and Cathedral", preset(4, 5, 4, 6, 3, 6, 7, 3, 3, 2, 5, 480, 6, 7, 10, 6, 0)),
    ("Volume 10, Master 10", dict(D211, volume=10, master=10)),
    ("Treble, Bass, Body 10", dict(D211, treble=10, bass=10, body=10)),
    ("Glass 10, Clip 10, Sag 10", dict(D211, glass=10, clip=10, sag=10)),
    ("Volume 1, Bass 0, Body 0, Cut 10", dict(D211, volume=1, bass=0, body=0, cut=10)),
]


OPEN_DB = (-2.0, 1.5)     # what any setting may open at, 2.2 less 2.1.1, on any DI (the coordinator's ruling 2026-12-22)
SESSION_DB = 0.5          # the untouched session and the factory presets, the mean of the DIs (the same ruling)
FLOOR_LUFS = -100.0
# 2.1.1's Volume 0 to 0.65 lies under 2.2's Volume 0. There a cell is judged only where 2.1.1 is loud enough to hear: its own render at
# HEARD_LUFS or above (its default setting plays the four DIs at -36 to -42 LUFS)
VOLUME_END, HEARD_LUFS = 0.65, -55.0
# each knob's loudness change, the mean of the DIs (dB)
LOUD_DB = dict(volume=0.4, master=0.15, glass=0.6, clip=0.3, sag=0.30, treble=0.4, bass=0.6, body=0.4, cut=0.4,
               chorus=0.4, delaymix=0.3, feedback=0.3, hallmix=0.6, decay=0.7, rate=0.3)
TONE_DB = (0.5, 0.5)      # the change's third-octave shape, its PDL
# where 2.2's circuit or effect can't reach 2.1.1's tone: limits over a region, from the measured best fit (the coordinator's ruling
# 2026-12-22). (knob, from, to, shape, PDL, reason); the first that holds the value applies
DECLARED = [
    ("treble", 0, 5.99, 0.85, 0.5, "driven only: the amp's own drive differs a little by band (clean, 0.44 dB)"),
    ("bass", 5, 7.5, 1.1, 0.5, "2.1.1's Bass thins the lows from about 6 up; 2.2's one resistance can't"),
    ("bass", 7.5, 9, 3.6, 0.5, "the same"),
    ("bass", 9, 10, 8.5, 0.85, "the same: at 10 2.1.1 collapsed the lows by 15 dB"),
    ("body", 6, 10, 0.65, 0.5, "driven only, as Treble"),
    ("cut", 8, 9.8, 0.6, 0.5, "driven only, as Treble"),
    ("cut", 9.8, 10, 2.3, 0.5, "2.2's Cut ends at 2.1.1's 9.8"),
    ("clip", 0.05, 10, 2.0, 0.5, "the bands 15 dB and more under the loudest: the strings' return and the amp after them are 2.2's"),
    ("chorus", 0.05, 10, 15, 6, "another effect: 2.1.1 played its voice alone on the right, 2.2 adds one to each side (PDL reads the moving comb)"),
    ("rate", 0, 10, 5.8, 0.8, "the same, at another speed"),
    ("delaymix", 0.05, 5, 3.0, 0.5, "another echo: tape heads for 2.1.1's two delay lines"),
    ("delaymix", 5, 10, 5.5, 0.5, "the same"),
    ("feedback", 5, 10, 1.6, 0.5, "the same"),
    ("hallmix", 0.05, 1, 2.0, 2.8, "another reverb: sixteen lines for 2.1.1's eight, which rang on single notes"),
    ("hallmix", 1, 3, 10, 3.3, "the same"),
    ("hallmix", 3, 10, 20, 3.3, "the same"),
    ("decay", 0, 10, 13.5, 3.1, "the same"),
]
# (series or preset, value, DI) -> (least, most, counted in the mean): cells no fixed map can bring inside OPEN_DB, because 2.1.1's own reverb
# level depends on the notes played (its eight-line tail held most of its energy in one mode). A DI that made it ring is left out of the
# setting's mean (the coordinator's ruling 2026-12-22: the ring was a fault, the map is centered on the DIs that don't excite it)
_P, _R, _C, _K = "the-puzzle-remains-lead", "shape-of-the-almost-rhythm", "shape-of-the-almost-chorus-lead", "red-rocks-riff"
SPREAD = {
    ("Long Sustain, Wide Water", None, _R): (-6.0, 1.5, False),    # 71 % of 2.1.1's tail in 4 Hz at 244 Hz
    ("Torn Chime", None, _C): (-2.7, 1.5, False),                  # 78 % at 292 Hz
    ("Reverb", 1, _C): (-2.0, 1.5, False), ("Reverb", 3, _C): (-2.0, 1.5, False),   # the ring of the next line, inside the normal limits here
    ("Reverb", 5, _C): (-2.5, 1.5, False), ("Reverb", 7.5, _C): (-2.8, 1.5, False), ("Reverb", 10, _C): (-3.0, 1.5, False),   # 72 % at 292 Hz (Decay 5)
    ("Decay at Reverb 5", 5, _C): (-2.5, 1.5, False),              # the same cell as Reverb 5
    ("Decay at Reverb 5", 2.5, _P): (-4.8, 1.5, False),            # 79 % at 328 Hz
    ("Decay at Reverb 5", 7.5, _C): (-2.0, 3.9, False),            # 2.1.1's tail falls between its modes there: the DIs span 5.2 dB
    ("Reverb", 7.5, _K): (-2.0, 1.8, True), ("Reverb", 10, _K): (-2.0, 1.8, True),   # the DIs span 4.0 and 4.2 dB
    ("Decay at Reverb 5", 7.5, _K): (-2.0, 2.0, True), ("Decay at Reverb 5", 10, _K): (-2.0, 2.1, True),
}
RANDOM_LIMITS = (0.15, 0.04)   # random: the share of cells, and of settings by the DIs' mean, outside OPEN_DB


def excerpt(path, seconds, work):
    x, sr = sf.read(path, dtype="float64", always_2d=True)
    assert sr == SR, f"{path}: {sr} Hz (48 kHz expected)"
    x = x[:, 0]; on = int(np.argmax(np.abs(x) > 10 ** (-40 / 20))); s = max(0, on - SR // 10)
    y = x[s:s + int(seconds * SR)]
    out = os.path.join(work, os.path.splitext(os.path.basename(path))[0] + f"_{seconds:g}s.wav")
    sf.write(out, y.astype(np.float32), SR, subtype="FLOAT")
    return out, y


def knobs(d): return [f"{k}={v:g}" for k, v in d.items()]


def render(cli, di, out, d, from211):
    env = dict(os.environ, RINDU_CLI_TAIL="0")
    args = [cli, di, out] + knobs(d) + (["--from211"] if from211 else [])
    r = subprocess.run(["nice", "-n", "5"] + args, env=env, capture_output=True, text=True)
    if r.returncode: sys.exit(f"render failed: {' '.join(args)}\n{r.stderr}")
    y, _ = sf.read(out, dtype="float64", always_2d=True)
    return y


def probe_thd(cli, d, from211, level=-16.0):
    args = [cli, "--probe"] + knobs(d) + (["--from211"] if from211 else [])
    r = subprocess.run(["nice", "-n", "5"] + args, capture_output=True, text=True)
    for line in r.stdout.splitlines():
        p = line.split()
        if len(p) > 1 and p[0] == "in" and abs(float(p[1]) - level) < 0.05: return float(line.split("THD")[1].split("%")[0])
    return float("nan")


def bands(y):
    m = y.mean(axis=1) if y.ndim == 2 else y
    w = np.hanning(len(m)); Y = np.abs(np.fft.rfft(m * w)) ** 2; fr = np.fft.rfftfreq(len(m), 1 / SR)
    return np.array([10 * np.log10(Y[(fr >= c / 2 ** (1 / 6)) & (fr < c * 2 ** (1 / 6))].sum() + 1e-30) for c in BANDS])


def shape_db(a, b):
    """the largest third-octave difference after the mean (power-weighted by a's bands; bands 60 dB under a's loudest skipped)"""
    ba, bb = bands(a), bands(b); keep = ba > ba.max() - 60; d = (bb - ba)[keep]; w = 10 ** (ba[keep] / 10)
    return float(np.max(np.abs(d - np.sum(w * d) / np.sum(w))))


def lufs(y): return perceptual.lufs(y, SR)   # (BS.1770's own gates: tools/preset_effects.py reads this one)


def level(y):
    """LUFS with the gate moved with the signal: measured at -23 dB rms, given back at its own level, floored at FLOOR_LUFS"""
    r = 10 * np.log10(np.mean(y ** 2) + 1e-30)
    if r < -150: return FLOOR_LUFS
    return max(FLOOR_LUFS, perceptual.lufs(y * 10 ** ((-23 - r) / 20), SR) - (-23 - r))


WORST = {}   # knob -> (cell / limit, text): each knob's worst cell against its limit, for all's summary line


def note(knob, ratio, text):
    if knob not in WORST or ratio > WORST[knob][0]: WORST[knob] = (ratio, text)


def stem(di): return os.path.basename(di).rsplit("_", 1)[0]


def cell(a, work, di, x, d, tone):
    """one setting on one DI: 2.1.1's and 2.2's loudness, and (tone) their third octaves and PDL. tone "lfo": the third octaves are the mean
    over four starts of the chorus's LFO, 2.5 s apart (quarter turns of 2.1.1's slowest): one 15 s take of a slow chorus catches the comb
    at whatever phase the notes fall, and the same engine at another start reads 5 to 9 dB apart at Rate 0"""
    with tempfile.TemporaryDirectory(dir=work) as t:
        y = [render(c, di, os.path.join(t, n), d, f)[:len(x)] for c, n, f in ((a.cli211, "a.wav", False), (a.cli, "b.wav", True))]
    r = dict(l=[level(q) for q in y])
    if tone: r["b"] = [bands(q) for q in y]
    if tone == "lfo":
        with tempfile.TemporaryDirectory(dir=work) as t:
            p = [[10 ** (b / 10)] for b in r["b"]]
            for s in (120000, 240000, 360000):
                sf.write(os.path.join(t, "in.wav"), np.r_[np.zeros(s), x].astype(np.float32), SR, subtype="FLOAT")
                for i, (c, f) in enumerate(((a.cli211, False), (a.cli, True))):
                    p[i].append(10 ** (bands(render(c, os.path.join(t, "in.wav"), os.path.join(t, "o.wav"), d, f)[s:s + len(x)]) / 10))
            r["b"] = [10 * np.log10(np.mean(q, axis=0)) for q in p]
    if tone: r["p"] = [perceptual.pdl_db(perceptual.rnonlin(x, q[:, 0])) for q in y]
    return r


def cells(a, dis, work, settings, tone=False):
    """[setting][DI] -> cell, --jobs at a time (each render is its own process)"""
    with ThreadPoolExecutor(a.jobs) as ex:
        f = [[ex.submit(cell, a, work, di, x, d, tone) for di, x in dis] for d in settings]
        return [[q.result() for q in row] for row in f]


def heard(d, row):
    """which DIs a setting is judged on: all, but under 2.2's Volume 0 only those where 2.1.1 itself is loud enough to hear"""
    return np.array([d["volume"] >= VOLUME_END or c["l"][0] >= HEARD_LUFS for c in row])


def opens(label, row, dis, key=(None, None), on=None):
    """the level a setting opens at on each DI against OPEN_DB (or the cell's own limits in SPREAD): (text, passed)"""
    d = [c["l"][1] - c["l"][0] for c in row]; on = np.ones(len(d), bool) if on is None else on; ok = True; txt = []
    for (di, _), v, h in zip(dis, d, on):
        own = SPREAD.get((*key, stem(di))); lo, hi = own[:2] if own else OPEN_DB
        if not h: txt.append(f"({v:+.2f})"); continue
        note("opening level (2.1.1's reverb by note)" if own else "opening level", v / hi if v > 0 else v / lo, f"{label} on {stem(di)}: {v:+.2f} dB in {lo:+g}/{hi:+g}")
        good = lo <= v <= hi; ok &= good; txt.append(f"{v:+5.2f}" + ("s" if own else "") + ("" if good else "!"))
    return " ".join(txt), ok


def quiet_dis(key, dis): return np.array([SPREAD.get((*key, stem(di)), (0, 0, True))[2] for di, _ in dis])   # the DIs a setting's mean is taken over


def tone_limits(knob, v):
    for k, lo, hi, sh, pd, _ in DECLARED:
        if k == knob and lo <= v <= hi: return sh, pd
    return TONE_DB


def change_series(a, dis, work, series, tone=True):
    """each knob's own change from its reference setting (vals[0]) in each engine, 2.2 less 2.1.1: loudness (the mean of the DIs), the
    change's third-octave shape (after its weighted mean) and its PDL (each DI), and the level every setting opens at (each DI)"""
    fails = 0
    print("    " + "DIs: " + ", ".join(stem(di) for di, _ in dis))
    for label, base, knob, vals in series:
        R = dict(zip(vals, cells(a, dis, work, [dict(base, **{knob: v}) for v in vals], "lfo" if knob == "rate" and tone else tone)))
        o = R[vals[0]]
        for v in vals:
            c = R[v]; on = heard(dict(base, **{knob: v}), c); judged = bool(on.all()); txt, ok = opens(f"{label} {v:g}", c, dis, (label, v), on)
            if v == vals[0]: print(f"    {label} {v:<4g} opens at {txt}  (the reference)  " + ("pass" if ok else "FAIL")); fails += not ok; continue
            dl = float(np.mean(np.array([(q["l"][1] - q["l"][0]) - (r["l"][1] - r["l"][0]) for q, r in zip(c, o)])[quiet_dis((label, v), dis) & quiet_dis((label, vals[0]), dis)])); ll = LOUD_DB[knob]
            if judged: ok &= abs(dl) <= ll; note(knob, abs(dl) / ll, f"{label} {v:g}: loudness {dl:+.2f}/{ll:g}")
            line = f"    {label} {v:<4g} opens at {txt}; the change, mean {dl:+5.2f} dB"
            if tone:
                ls, lp = tone_limits(knob, v); sh, dp = [], []
                for q, r in zip(c, o):
                    ch1, ch2 = q["b"][0] - r["b"][0], q["b"][1] - r["b"][1]; keep = q["b"][0] > q["b"][0].max() - 60; w = 10 ** (q["b"][0][keep] / 10)
                    dd = (ch2 - ch1)[keep]; sh.append(float(np.max(np.abs(dd - np.sum(w * dd) / np.sum(w)))))
                    dp.append((q["p"][1] - r["p"][1]) - (q["p"][0] - r["p"][0]))
                if judged:
                    ok &= max(sh) <= ls and max(map(abs, dp)) <= lp
                    note(knob, max(max(sh) / ls, max(map(abs, dp)) / lp), f"{label} {v:g}: shape {max(sh):.2f}/{ls:g}, PDL {max(dp, key=abs):+.2f}/{lp:g}")
                line += f", shape {' '.join(f'{q:4.2f}' for q in sh)} (limit {ls:g}), PDL {' '.join(f'{q:+5.2f}' for q in dp)} (limit {lp:g})"
            fails += not ok; print(line + ("  pass" if ok else "  FAIL"), flush=True)
    return fails


def random_settings(n, seed):
    """whole 2.1.1 settings: every knob uniform over its travel; Clip and Sag off a third of the time, Chorus and Echo 3 in 10, Reverb 1 in
    4, Swell 3 in 4 (as sessions leave them)"""
    r = np.random.default_rng(seed); out = []
    off = dict(clip=0.35, sag=0.35, chorus=0.3, delaymix=0.3, hallmix=0.25, swell=0.75)
    for _ in range(n):
        d = {k: round(float(r.uniform(60, 900) if k == "delayms" else r.uniform(0, 10)), 2) for k in D211}
        d.update({k: 0.0 for k, p in off.items() if r.uniform() < p}); out.append(d)
    return out


def run_mode(mode, a, dis, work):
    fails = 0
    if mode == "session":
        print("session: 2.1.1's untouched session and its factory presets as saved; the level each opens at, 2.2 less 2.1.1, per DI, and the mean "
              f"(within {SESSION_DB:g} dB)")
        S = [("untouched session", dict(D211, chorus=3, rate=3, delaymix=3, hallmix=3, decay=6))] + SETTINGS[1:9]
        for (label, d), row in zip(S, cells(a, dis, work, [d for _, d in S])):
            txt, ok = opens(label, row, dis, (label, None)); mn = float(np.mean(np.array([c["l"][1] - c["l"][0] for c in row])[quiet_dis((label, None), dis)])); ok &= abs(mn) <= SESSION_DB; fails += not ok
            note("sessions", abs(mn) / SESSION_DB, f"{label}: mean {mn:+.2f}/{SESSION_DB:g}"); print(f"    {label:26s} {txt}  mean {mn:+5.2f}  " + ("pass" if ok else "FAIL"), flush=True)
    elif mode in ("volume", "master", "glass"):
        print(f"{mode}: 2.1.1's defaults, effects off; loudness")
        series = dict(volume=[("Volume", dict(D211), "volume", (3, 0, 0.4, 0.7, 1, 2, 4, 5, 6, 7, 8, 9, 10))],
                      master=[("Master", dict(D211), "master", (7, 0.5, 1, 2, 3, 5, 8.5, 10))],
                      glass=[(f"Volume {v} Glass", dict(D211, volume=v), "glass", (0, 4, 7, 10)) for v in (5, 10)])[mode]
        fails += change_series(a, dis, work, series, tone=False)
    elif mode == "clipsag":
        torn = {k: (0 if k in FX else v) for k, v in dict(SETTINGS)["Torn Chime"].items()}
        ember = {k: (0 if k in FX else v) for k, v in dict(SETTINGS)["Ember, Warm"].items()}
        print("clipsag: Clip and Sag, each from off")
        fails += change_series(a, dis, work, [(f"Volume {v} Clip", dict(D211, volume=v), "clip", (0, 1, 2.5, 5, 7.5, 10)) for v in (5, 10)] +
                               [(f"{n} Sag", d, "sag", (0, 0.5, 1.75, 2.5, 3.75, 5, 6.25, 7.5, 8.75, 10)) for n, d in (("Torn Chime", torn), ("Ember, Warm", ember))])
    elif mode == "tone":
        print("tone: Treble, Bass, Body and Cut, each from 2.1.1's default, clean (Volume 3) and driven (Volume 7)")
        for ctx, vol in (("clean", 3), ("driven", 7)):
            base = dict(D211, volume=vol)
            fails += change_series(a, dis, work, [(f"{ctx} Treble", base, "treble", (D211["treble"], 0, 2.5, 5, 7.5, 10)),
                                                  (f"{ctx} Bass", base, "bass", (D211["bass"], 0, 2.5, 7.5, 9, 9.5, 10)),
                                                  (f"{ctx} Body", base, "body", (D211["body"], 0, 1.5, 5, 6.57, 10)),
                                                  (f"{ctx} Cut", base, "cut", (D211["cut"], 0, 1.5, 5, 7.5, 9, 10))])
    elif mode == "fx":
        print("fx: Chorus, Echo, Repeats, Reverb, Decay and Rate, each from off (or its default)")
        fails += change_series(a, dis, work, [("Chorus", dict(D211), "chorus", (0, 1, 3, 5, 7.5, 10)), ("Echo", dict(D211), "delaymix", (0, 2.5, 5, 7.5, 10)),
                  ("Repeats at Echo 5", dict(D211, delaymix=5), "feedback", (D211["feedback"], 0, 2.5, 7.5, 10)),
                  ("Reverb", dict(D211), "hallmix", (0, 1, 3, 5, 7.5, 10)), ("Decay at Reverb 5", dict(D211, hallmix=5), "decay", (D211["decay"], 0, 2.5, 7.5, 10)),
                  ("Rate at Chorus 5", dict(D211, chorus=5), "rate", (D211["rate"], 0, 2.5, 7.5, 10))])
    elif mode == "random":
        S = [d for d in random_settings(a.random, a.seed)]; R = cells(a, dis, work, S); d = np.array([[c["l"][1] - c["l"][0] for c in row] for row in R]); m = d.mean(1)
        on = np.array([heard(s_, row) for s_, row in zip(S, R)]); full = on.all(1); nq = int((~on).sum())
        out = ((d < OPEN_DB[0]) | (d > OPEN_DB[1]))[on]; om = ((m < OPEN_DB[0]) | (m > OPEN_DB[1]))[full]; q = lambda v: " ".join(f"{t:+.2f}" for t in np.percentile(v, (0, 5, 25, 50, 75, 95, 100)))
        print(f"random: {len(S)} whole 2.1.1 settings (seed {a.seed}) on {len(dis)} DIs, the level each opens at, 2.2 less 2.1.1 (dB); least, 5, 25, 50, 75, 95 %, most")
        print(f"    each DI     {q(d[on])}   mean {d[on].mean():+.2f} sd {d[on].std():.2f}\n    DIs' mean   {q(m[full])}   sd {m[full].std():.2f}\n    DIs' spread {q(np.ptp(d[full], axis=1))}")
        print(f"    not judged: {nq} of {d.size} cells, under Volume {VOLUME_END:g} with 2.1.1 itself under {HEARD_LUFS:g} LUFS")
        best = d - (d.max(1, keepdims=True) + d.min(1, keepdims=True)) / 2 + sum(OPEN_DB) / 2   # each setting at its own best single level
        best = float(((best < OPEN_DB[0]) | (best > OPEN_DB[1]))[full].mean()); dry = on & np.array([[s_["hallmix"] < 1] * len(dis) for s_ in S])
        print(f"    the DIs' own spread leaves {100 * best:.1f} % outside at any single level for each setting; with Reverb under 1: {100 * ((d < OPEN_DB[0]) | (d > OPEN_DB[1]))[dry].mean():.1f} % outside")
        print("    the ten worst (by the DI furthest outside):")
        far = np.where(on, np.maximum(d - OPEN_DB[1], OPEN_DB[0] - d), -99).max(1)
        for i in np.argsort(-far)[:10]: print("     " + " ".join(f"{t:+5.2f}" for t in d[i]) + f"  2.1.1 at {np.mean([c['l'][0] for c in R[i]]):.0f} LUFS  " + " ".join(f"{k}={v:g}" for k, v in S[i].items()))
        fc, fm = float(out.mean()), float(om.mean()); fails = int(fc > RANDOM_LIMITS[0]) + int(fm > RANDOM_LIMITS[1])
        note("random settings", max(fc / RANDOM_LIMITS[0], fm / RANDOM_LIMITS[1]), f"{100 * fc:.1f} % of cells outside {OPEN_DB[0]:+g}/{OPEN_DB[1]:+g} (limit {100 * RANDOM_LIMITS[0]:g}), {100 * fm:.1f} % of settings by the mean (limit {100 * RANDOM_LIMITS[1]:g})")
        print(f"    outside {OPEN_DB[0]:+g}/{OPEN_DB[1]:+g} dB: {100 * fc:.1f} % of cells (limit {100 * RANDOM_LIMITS[0]:g} %), {100 * fm:.1f} % of settings by the DIs' mean (limit {100 * RANDOM_LIMITS[1]:g} %)")
    else:
        print("2.1.1 setting, through 2.1.1 and through 2.2 (--from211). dLU = 2.2 - 2.1.1; shape = the largest third-octave difference after the mean")
        print(f"  {'setting':34s} {'DI':28s} {'amp dLU':>8s} {'shape':>6s} {'full dLU':>9s} {'shape':>6s}   {'THD -16 dBFS':>16s}   {'PDL (dB)':>13s}")
        for label, d in SETTINGS:
            amp = {k: (0 if k in FX else v) for k, v in d.items()}
            has_fx = any(d[k] for k in FX)
            t1, t2 = probe_thd(a.cli211, amp, False), probe_thd(a.cli, amp, True)
            for di, x in dis:
                name = os.path.basename(di); tag = label.replace(" ", "_").replace(",", "")
                a1 = render(a.cli211, di, os.path.join(work, f"a211_{tag}_{name}"), amp, False)[:len(x)]
                a2 = render(a.cli, di, os.path.join(work, f"a22_{tag}_{name}"), amp, True)[:len(x)]
                full = ("", "")
                if has_fx:
                    f1 = render(a.cli211, di, os.path.join(work, f"f211_{tag}_{name}"), d, False)[:len(x)]
                    f2 = render(a.cli, di, os.path.join(work, f"f22_{tag}_{name}"), d, True)[:len(x)]
                    full = (f"{lufs(f2) - lufs(f1):+9.2f}", f"{shape_db(f1, f2):6.2f}")
                p1 = perceptual.pdl_db(perceptual.rnonlin(x, a1[:, 0])); p2 = perceptual.pdl_db(perceptual.rnonlin(x, a2[:, 0]))
                print(f"  {label:34s} {name:28s} {lufs(a2) - lufs(a1):+8.2f} {shape_db(a1, a2):6.2f} {full[0]:>9s} {full[1]:>6s}   "
                      f"{t1:6.2f}% -> {t2:5.2f}%   {p1:5.1f} -> {p2:5.1f}")
    if mode in MODES: print(f"{mode}: " + ("all passed" if not fails else f"{fails} FAILED"), flush=True)
    return fails


MODES = ("session", "volume", "master", "glass", "clipsag", "tone", "fx", "random")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=[*MODES, "table", "all"])
    ap.add_argument("--cli211", required=True, help="2.1.1's renderer (tools/rindu_cli.cpp built at v2.1.1)")
    ap.add_argument("--cli", required=True, help="2.2's renderer (build/rindu_cli)")
    ap.add_argument("--di", action="append", required=True)
    ap.add_argument("--seconds", type=float, default=15.0)
    ap.add_argument("--jobs", type=int, default=1, help="renders at a time")
    ap.add_argument("--random", type=int, default=200, help="random: how many settings")
    ap.add_argument("--seed", type=int, default=2026, help="random: the draw")
    ap.add_argument("--work", default=None, help="keep the renders here (default: a temporary directory)")
    a = ap.parse_args()
    work = a.work or tempfile.mkdtemp(prefix="rindu_migrate_")
    os.makedirs(work, exist_ok=True)
    dis = [excerpt(p, a.seconds, work) for p in a.di]
    if a.mode == "all":
        res = [(m, run_mode(m, a, dis, work)) for m in MODES]
        print(f"\nrenders in {work}")
        print("all: " + ", ".join(f"{m} {'passed' if not f else f'{f} FAILED'}" for m, f in res))
        # (2026-12-16, the coordinator's rule: this line is what "the migration was checked" means) modes run of total, and each knob's
        # worst cell against its limit (1.00 = at the limit)
        print(f"migrate_check all: {len(res)} of {len(MODES)} modes run, {sum(1 for _, f in res if not f)} passed; worst cell per knob (of its limit): "
              + "; ".join(f"{k} {r:.2f} ({t})" for k, (r, t) in sorted(WORST.items(), key=lambda kv: -kv[1][0])))
        return 1 if any(f for _, f in res) else 0
    fails = run_mode(a.mode, a, dis, work)
    print(f"\nrenders in {work}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
