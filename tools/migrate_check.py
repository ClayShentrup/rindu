#!/usr/bin/env python3
"""migrate_check: a 2.1 session opened in 2.2 (source/dsp/RinduMigrate.h), heard: 2.1.1's own renderer against 2.2's with
--from211, on real guitar DIs.

    python3 tools/migrate_check.py volume --cli211 PATH --cli build/rindu_cli --di A.wav [--di B.wav]
    python3 tools/migrate_check.py table  --cli211 PATH --cli build/rindu_cli --di A.wav --di B.wav
    python3 tools/migrate_check.py all    --cli211 PATH --cli build/rindu_cli --di A.wav --di B.wav    (the release gate)

all     every mode in turn (volume, master, glass, clipsag, tone, fx), the same DIs and renderers: the release gate (no mode can be
        skipped; the coordinator's rule 2026-12-16: this one command is what "the migration was checked" means). Exit status 1 if any
        fails; each mode's verdict is printed, then a summary line: the modes run of the total, and each knob's worst cell against its
        limit (1.00 = at it). That line is what is quoted.

volume  (the required test) 2.1.1's defaults with the effects off, Volume 0, 1, ... 10, through each renderer: 2.2 at the migrated
        setting (its new knobs at their defaults: Drive 0, the pedal out). Reported per Volume and DI: the loudness difference
        (2.2 - 2.1.1, LU) and that difference less its value at 2.1.1's default Volume 3 (the two engines' fixed offset, from 2.2's
        other changes). Passes when the latter is within 0.1 dB at every Volume 2.2 reaches (2.1.1's Volume 0 to 0.65 is under
        2.2's Volume 0: reported, not judged). Exit status 1 on a failure.
master  (2.2) 2.1.1's defaults with the effects off, Master 0.5, 1, 2, 3, 5, 7, 8.5, 10: 2.2's Master law below 7 is 4 dB a number
        where 2.1.1's was 5, so a 2.1.1 Master under 7 opens at a lower 2.2 number (0.5 at 0.26, 1 at 0.60, 2 at 0.92), the same
        divide. Judged as glass: absolute, by the ungated level (dB rms: at Master 0.5-2 the renders sit at the LUFS absolute gate,
        -70), within 0.1 dB or at a pinned value.
glass   (2.2) 2.1.1's defaults and, effects off, Volume 5 and 10 at Glass 0, 4, 7 and 10: 2.1.1 (no pedal, so never the hot-pedal
        settings where 2.2's first stage differs) against 2.2 --from211, absolute (2.2's Output offset for a 2.1 session in): each
        within 0.1 dB, or where 2.2 differs by design within 0.1 dB of its pinned value (PINS, each with its reason). A pin must
        cite the coordinator's ruling by date ("ruling YYYY-MM-DD" in its reason): a pin without one is a failing check.
clipsag (2.2, the coordinator's ruling 2026-12-15: a 2.1 session keeps its Clip and Sag tones) 2.1.1's Clip 0, 1, 2.5, 5, 7.5, 10
        at Volume 5 and 10 (its defaults otherwise), and its Sag 0, 2.5, 5, 7.5, 10, with 0.5, 1.75, 3.75, 6.25 and 8.75 between
        the Sag map's knots (ruling 2026-12-16), on its Torn Chime and Ember, Warm (amp only), through each renderer. Judged on
        the knob's own change in each engine, against the same setting with the knob off (Clip 0, Sag 0), so the engines' other
        differences (ruled elsewhere) cancel: loudness within 0.1 dB (Sag's within 0.30 dB, SAG_LOUDNESS_DB), the third-octave
        shape of the change within 0.5 dB (reference_check's band tolerance), the perceived distortion level (PDL) of the change
        within 0.5 dB.
tone    (2026-12-16) Treble, Bass, Body and Cut, whose maps are circuit-value matches: each moved from 2.1.1's default across its
        travel at Volume 3 and Volume 7, judged as clipsag on the knob's own change: loudness 0.1 dB, shape 0.5 dB, PDL 0.5 dB.
fx      (2026-12-16) Echo, Repeats, Reverb, Decay and the chorus Rate, the same way, each from off (or its default) at 2.1.1's defaults.
table   about a dozen 2.1.1 settings (its defaults, its eight presets, and extremes), each through both: the loudness difference
        (LU), the third-octave shape difference (the largest band difference, 50 Hz - 16 kHz, after the mean, dB), and for the amp
        alone (effects off) THD at -16 dBFS (220 Hz, each renderer's --probe) and the perceived distortion level (PDL, the
        R_nonlin model against the DI). Presets are rendered as saved (with their chorus, echoes, reverb) and amp-only.

2.1.1's renderer: a build of tools/rindu_cli.cpp at tag v2.1.1. Each DI is cut to --seconds (15) from its first note. The DIs
are mono 48 kHz files. Needs numpy, scipy, soundfile, pyloudnorm (as the other tools).
"""
import argparse, os, re, subprocess, sys, tempfile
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


# (2.2) the cells where 2.2 differs from 2.1.1 by design, pinned to their measured value (dB, 2.2 - 2.1.1, absolute) within 0.1 dB,
# so nothing moves unnoticed: (DI stem, cell) -> (value, reason). Measured on the 15 s excerpts (--seconds 15)
RULED = re.compile(r"ruling \d{4}-\d{2}-\d{2}")   # a pin stands only on a dated ruling
PINS = {
    ("shape-of-the-almost-rhythm", "Volume 5 Glass 7"): (+0.14, "Glass's JC-120 voicing (V1's source degeneration from Glass 3, its gain made back after the stack)"),
    ("shape-of-the-almost-rhythm", "Volume 5 Glass 10"): (+0.25, "Glass's JC-120 voicing (V1's source degeneration from Glass 3, its gain made back after the stack)"),
}


# (2.2) a 2.1 session's Sag, the loudness limit on its change (the coordinator's ruling 2026-12-16): 2.1.1's behavioral sag is
# mapped onto 2.2's real supply by what it does (RinduMigrate.h sagEffect211), and the residual is the playing dependence the
# old model lacked, so the Sag rows' loudness is judged within 0.30 dB, uniform over Sag's travel; shape and PDL stay at 0.5 dB.
# The map's minimax fit (four DIs x 2.1.1's eight factory settings and six Volume / Master pairs, effects off; a quarter of the
# cells held out), the largest loudness-change error:
#   2.1.1 Sag   1     2.5   5     7.5   10
#   u           0.32  0.76  1.61  2.58  3.90
#   fitted      0.03  0.06  0.09  0.12  0.23 dB
#   held out    0.05  0.09  0.13  0.19  0.27 dB
SAG_LOUDNESS_DB = 0.30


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


def lufs(y): return perceptual.lufs(y, SR)


WORST = {}   # knob -> (cell / limit, text): each knob's worst cell against its limit, for all's summary line


def note(knob, ratio, text):
    if knob not in WORST or ratio > WORST[knob][0]: WORST[knob] = (ratio, text)


def change_series(a, dis, work, series, lim_of):
    """each knob's own change from its reference setting (vals[0]) in each engine, 2.2 less 2.1.1: loudness, the change's third-octave
    shape (after its weighted mean) and its PDL; series [(label, base, knob, vals)], lim_of(knob) -> (loudness, shape, PDL) limits"""
    fails = 0
    for di, x in dis:
        name = os.path.basename(di); print(f"  {name}")
        for label, base, knob, vals in series:
            r = {}
            for v in vals:
                d = dict(base, **{knob: v}); tag = f"cs_{label}_{v:g}_{name}".replace(" ", "").replace(",", "")
                y1 = render(a.cli211, di, os.path.join(work, "a" + tag), d, False)[:len(x)]
                y2 = render(a.cli, di, os.path.join(work, "b" + tag), d, True)[:len(x)]
                r[v] = (y1, y2, lufs(y1), lufs(y2), bands(y1), bands(y2),
                        perceptual.pdl_db(perceptual.rnonlin(x, y1[:, 0])), perceptual.pdl_db(perceptual.rnonlin(x, y2[:, 0])))
            o = r[vals[0]]; ll, ls, lp = lim_of(knob)
            for v in vals[1:]:
                c = r[v]; dl = (c[3] - o[3]) - (c[2] - o[2])
                ch1, ch2 = c[4] - o[4], c[5] - o[5]; keep = c[4] > c[4].max() - 60; w = 10 ** (c[4][keep] / 10)
                dd = (ch2 - ch1)[keep]; sh = float(np.max(np.abs(dd - np.sum(w * dd) / np.sum(w))))
                dp = (c[7] - o[7]) - (c[6] - o[6])
                ok = abs(dl) <= ll and sh <= ls and abs(dp) <= lp; fails += not ok
                note(knob, max(abs(dl) / ll, sh / ls, abs(dp) / lp), f"{label} {v:g} on {name.rsplit('_', 1)[0]}: loudness {dl:+.2f}/{ll:g}, shape {sh:.2f}/{ls:g}, PDL {dp:+.2f}/{lp:g}")
                print(f"    {label} {v:<4g} the change in 2.1.1: {c[2] - o[2]:+6.2f} LU, PDL {c[6] - o[6]:+5.1f}; in 2.2 less in 2.1.1: "
                      f"loudness {dl:+5.2f} dB, shape {sh:4.2f} dB, PDL {dp:+5.2f} dB  " + ("pass" if ok else "FAIL"))
    return fails


def run_mode(mode, a, dis, work):
    fails = 0
    if mode == "volume":
        print("Volume: 2.1.1's defaults, effects off; 2.2 at the migrated setting. dLU = 2.2 - 2.1.1; rel = dLU less its value at Volume 3")
        for di, x in dis:
            name = os.path.basename(di); rows = []
            for v in range(11):
                d = dict(D211, volume=v)
                y1 = render(a.cli211, di, os.path.join(work, f"v211_{v}_{name}"), d, False)[:len(x)]
                y2 = render(a.cli, di, os.path.join(work, f"v22_{v}_{name}"), d, True)[:len(x)]
                rows.append((v, lufs(y1), lufs(y2)))
            ref = next(r[2] - r[1] for r in rows if r[0] == 3)
            print(f"  {name}: 2.1.1 Volume 3 is {next(r[1] for r in rows if r[0] == 3):.2f} LUFS, 2.2 {ref:+.2f} LU from it")
            for v, l1, l2 in rows:
                dl = l2 - l1; rel = dl - ref; judged = v >= 1
                ok = abs(rel) <= 0.1 or not judged; fails += not ok
                if judged: note("volume", abs(rel) / 0.1, f"Volume {v} on {name.rsplit('_', 1)[0]}: loudness {rel:+.2f}/0.1 (rel to Volume 3)")
                print(f"    Volume {v:2d}: 2.1.1 {l1:7.2f} LUFS  2.2 {l2:7.2f}  dLU {dl:+6.2f}  rel {rel:+6.2f}  "
                      + ("pass" if ok and judged else "FAIL" if not ok else "(2.1.1's Volume 0 is under 2.2's travel: reported)"))
    elif mode in ("glass", "master"):
        rmsdb = lambda y: 10 * np.log10(np.mean(np.asarray(y, float) ** 2) + 1e-30)
        cells = [(f"Master {m:g}", dict(D211, master=m)) for m in (0.5, 1, 2, 3, 5, 7, 8.5, 10)] if mode == "master" else \
                [("defaults", dict(D211))] + [(f"Volume {v} Glass {g}", dict(D211, volume=v, glass=g)) for v in (5, 10) for g in (0, 4, 7, 10)]
        print(f"{mode}: 2.1.1's defaults, effects off; 2.2 at the migrated setting (its Output offset in). d = 2.2 - 2.1.1, absolute (dB rms, ungated: "
              "LUFS gating fails at Master 0.5-2, where the renders sit at its -70 gate). Within 0.1 dB, or at its pinned value within 0.1 dB")
        for di, x in dis:
            name = os.path.basename(di); stem = name.rsplit("_", 1)[0]
            print(f"  {name}")
            for label, d in cells:
                l1 = rmsdb(render(a.cli211, di, os.path.join(work, f"{mode}211_{label}_{name}".replace(" ", "")), d, False)[:len(x)])
                l2 = rmsdb(render(a.cli, di, os.path.join(work, f"{mode}22_{label}_{name}".replace(" ", "")), d, True)[:len(x)])
                dl = l2 - l1; pin = PINS.get((stem, label)); want = pin[0] if pin else 0.0
                unruled = bool(pin) and not RULED.search(pin[1]); ok = abs(dl - want) <= 0.1 and not unruled; fails += not ok
                note(mode if label != "defaults" else "output", abs(dl - want) / 0.1, f"{label} on {stem}: {dl:+.2f} dB{f' (pinned {want:+.2f})' if pin else ''}/0.1")
                print(f"    {label:22s} 2.1.1 {l1:7.2f} dB  2.2 {l2:7.2f}  d {dl:+6.2f}" + (f"  (pinned {want:+.2f}: {pin[1]})" if pin else "") + ("  pass" if ok else "  FAIL" + ("  (the pin cites no dated ruling)" if unruled else "")))
    elif mode == "clipsag":
        torn = {k: (0 if k in FX else v) for k, v in dict(SETTINGS)["Torn Chime"].items()}
        ember = {k: (0 if k in FX else v) for k, v in dict(SETTINGS)["Ember, Warm"].items()}
        series = [(f"Volume {v} Clip", dict(D211, volume=v), "clip", (0, 1, 2.5, 5, 7.5, 10)) for v in (5, 10)] + \
                 [(f"{n} Sag", d, "sag", (0, 0.5, 1.75, 2.5, 3.75, 5, 6.25, 7.5, 8.75, 10)) for n, d in (("Torn Chime", torn), ("Ember, Warm", ember))]
        print("clipsag: 2.1.1 against 2.2 --from211, the knob's own change from its off setting in each engine (2.2 - 2.1.1): loudness "
              f"within 0.1 dB (Sag {SAG_LOUDNESS_DB:.2f} dB: its map is by effect, ruling 2026-12-16), the change's third-octave shape within 0.5 dB, its PDL within 0.5 dB")
        fails += change_series(a, dis, work, series, lambda knob: (SAG_LOUDNESS_DB if knob == "sag" else 0.1, 0.5, 0.5))
    elif mode == "tone":
        print("tone: Treble, Bass, Body and Cut (circuit-value matches), each moved from 2.1.1's default at a clean (Volume 3) and a driven "
              "(Volume 7) setting: the knob's own change in each engine (2.2 - 2.1.1): loudness within 0.1 dB, shape within 0.5 dB, PDL within 0.5 dB")
        series = []
        for ctx, vol in (("clean", 3), ("driven", 7)):
            base = dict(D211, volume=vol)
            series += [(f"{ctx} Treble", base, "treble", (D211["treble"], 0, 2.5, 5, 7.5, 10)), (f"{ctx} Bass", base, "bass", (D211["bass"], 0, 2.5, 5, 7.5, 10)),
                       (f"{ctx} Body", base, "body", (D211["body"], 0, 1.5, 5, 6.57, 10)), (f"{ctx} Cut", base, "cut", (D211["cut"], 0, 1.5, 5, 7.5, 10))]
        fails += change_series(a, dis, work, series, lambda knob: (0.1, 0.5, 0.5))
    elif mode == "fx":
        print("fx: the effects' circuit-value matches (Echo, Repeats, Reverb, Decay; Rate on the chorus, which is another effect in 2.2 by design), "
              "each from off (or 2.1.1's default) at its defaults: the change in each engine (2.2 - 2.1.1): loudness within 0.1 dB, shape within 0.5 dB, PDL within 0.5 dB")
        series = [("Echo", dict(D211), "delaymix", (0, 2.5, 5, 7.5, 10)), ("Repeats at Echo 5", dict(D211, delaymix=5), "feedback", (D211["feedback"], 0, 2.5, 7.5, 10)),
                  ("Reverb", dict(D211), "hallmix", (0, 2.5, 5, 7.5, 10)), ("Decay at Reverb 5", dict(D211, hallmix=5), "decay", (D211["decay"], 0, 2.5, 7.5, 10)),
                  ("Rate at Chorus 5", dict(D211, chorus=5), "rate", (D211["rate"], 0, 2.5, 7.5, 10))]
        fails += change_series(a, dis, work, series, lambda knob: (0.1, 0.5, 0.5))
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
    if mode in ("volume", "master", "glass", "clipsag", "tone", "fx"): print(f"{mode}: " + ("all passed" if not fails else f"{fails} FAILED"), flush=True)
    return fails


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["volume", "master", "glass", "clipsag", "tone", "fx", "table", "all"])
    ap.add_argument("--cli211", required=True, help="2.1.1's renderer (tools/rindu_cli.cpp built at v2.1.1)")
    ap.add_argument("--cli", required=True, help="2.2's renderer (build/rindu_cli)")
    ap.add_argument("--di", action="append", required=True)
    ap.add_argument("--seconds", type=float, default=15.0)
    ap.add_argument("--work", default=None, help="keep the renders here (default: a temporary directory)")
    a = ap.parse_args()
    work = a.work or tempfile.mkdtemp(prefix="rindu_migrate_")
    os.makedirs(work, exist_ok=True)
    dis = [excerpt(p, a.seconds, work) for p in a.di]
    if a.mode == "all":
        MODES = ("volume", "master", "glass", "clipsag", "tone", "fx")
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
