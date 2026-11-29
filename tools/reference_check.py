#!/usr/bin/env python3
"""reference_check: the engine against the committed reference set (tests/reference/), rendered once by the reference
engine (the plug-in's engine built with -DRND_REFERENCE=1: 8x oversampling and every original numerical path).

Like comparing an MP3 with its WAV: a faster engine may differ from the reference in the waveform, but not audibly. A
change passes when, for every signal and setting:
  tone       each third-octave band from 50 Hz to 20 kHz is within 0.5 dB of the reference, in each channel
  loudness   integrated loudness is within 0.2 LU
  aliasing   on 880 and 1318 Hz tones through the hot corners: within amp_sanity's limit (-50 dB, the 'all gain 10' corner
             exempt there as in amp_sanity) and no more than 3 dB above the reference, by amp_sanity's measure and by an
             exact one (every product of a steady tone lands on a bin of a 1 s FFT: whatever is not a harmonic is aliasing;
             amp_sanity's +/-250 Hz masks hide aliases that happen to fall near a harmonic, which they do at some
             oversampling ratios)
  behaviour  amp_sanity's touch and sweep checks: 0 FAIL
Waveform residuals against the reference engine (--ref-cli) are reported for information; they are not a gate.

Usage:
  reference_check.py --cli build/rindu_cli [--ref-cli build/rindu_cli_ref] [--quick] [--json out.json]
  reference_check.py --cli build/rindu_cli_ref --tight     the reference engine reproduces its own set (CI)
  reference_check.py --write --cli build/rindu_cli_ref     render the set again (only when the reference is meant to change)
Needs numpy, scipy, soundfile, pyloudnorm. Exit status: the number of failed checks.
SPDX-License-Identifier: AGPL-3.0-or-later
"""
import argparse, json, os, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np, soundfile as sf, pyloudnorm as pyln

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import amp_sanity  # noqa: E402

REF = os.path.join(ROOT, "tests", "reference")
SR = 48000
TOL = {"band_db": 0.5, "lufs": 0.2, "alias_rise_db": 3.0, "alias_limit_db": amp_sanity.LIMITS["alias_db"]}
TIGHT = {"band_db": 0.01, "lufs": 0.01, "alias_rise_db": 0.1, "alias_limit_db": amp_sanity.LIMITS["alias_db"]}
BANDS = 1000 * 2.0 ** (np.arange(-13, 14) / 3)   # third-octave centres, 50 Hz .. 20 kHz (the top octave too: a +1 dB
                                                  # rise at 16-20 kHz was heard as lower fidelity in a blind A/B)

# the amp's knobs at the plug-in's defaults (source/PluginProcessor.cpp) with every effect off; every render names every knob
DEFAULTS = {"volume": 3, "treble": 5, "bass": 2, "body": 3, "cut": 2, "master": 7, "glass": 2, "clip": 0, "sag": 0,
            "drive": 0, "fuzz": 0, "level": 5,
            "chorus": 0, "rate": 3, "chfb": 0, "echo": 0, "time": 380, "repeats": 4, "age": 3, "reverb": 0, "decay": 5, "shimmer": 0,
            "swell": 0, "trim": 0, "involts": 1.6}
TORN = {"volume": 7, "treble": 5, "bass": 4, "body": 3, "cut": 4, "master": 9, "glass": 0, "sag": 4}
EMBER = {"volume": 7, "treble": 5, "bass": 5, "body": 9, "cut": 4, "master": 10, "glass": 3}
def preset(vo, tr, ba, bo, cu, ma, gl, cl, sa, dr, fz, lv, ch, ra, cf, ec, ti, re, ag, rv, de, sh, sw):   # Presets.h's order
    return dict(volume=vo, treble=tr, bass=ba, body=bo, cut=cu, master=ma, glass=gl, clip=cl, sag=sa, drive=dr, fuzz=fz, level=lv,
                chorus=ch, rate=ra, chfb=cf, echo=ec, time=ti, repeats=re, age=ag, reverb=rv, decay=de, shimmer=sh, swell=sw)
SETTINGS = {
    "default": {},
    "bare chime": {"volume": 2, "treble": 6, "bass": 4, "body": 2, "cut": 2, "glass": 0},
    "torn chime": TORN,
    "glass 9": {"volume": 4, "treble": 8, "bass": 3, "body": 7, "cut": 0, "master": 5, "glass": 9},
    "ember pushed": EMBER,
    "clip 5": {"volume": 4, "body": 5, "clip": 5},
    "clip 7": {"volume": 4, "body": 5, "clip": 7},
    "sag 5": dict(TORN, master=8, sag=5),
    "sag 10": dict(EMBER, sag=10),
    "all on 10": {k: 10 for k in ("volume", "treble", "bass", "body", "cut", "master", "glass", "clip", "sag")},
    # the pedal in front (its tables and gate solves run inside the oversampled amp)
    "drive 3": {"drive": 3}, "drive 6": {"drive": 6}, "drive 10": {"drive": 10},
    "drive 6, fuzz 5": {"drive": 6, "fuzz": 5}, "drive 10, fuzz 10, level 10": {"drive": 10, "fuzz": 10, "level": 10},
    # the effects, typical and at their maxima (their modulation starts at phase 0 in every render, so renders repeat exactly)
    "chorus 3": {"chorus": 3, "rate": 3},
    "chorus 10, rate 10, feedback 10": {"chorus": 10, "rate": 10, "chfb": 10},
    "echo 3": {"echo": 3, "time": 380, "repeats": 4},
    "echo 10, 1000 ms, repeats 10, digital": {"echo": 10, "time": 1000, "repeats": 10, "age": 0},
    "echo 6, tape": {"echo": 6, "time": 300, "repeats": 6, "age": 10},
    "reverb 4": {"reverb": 4, "decay": 5},
    "reverb 10, decay 10, shimmer 10": {"reverb": 10, "decay": 10, "shimmer": 10},
    "swell 3": {"swell": 3},
    "swell 10": {"swell": 10},
    "clip 6, volume 7 (Clip as character)": {"volume": 7, "clip": 6},
    # the presets (source/Presets.h; their Output trims are left out: a level only)
    "preset Kintsugi Station": preset(3, 5, 2, 3, 2, 7, 2, 0, 0, 0, 0, 5, 3, 3, 0, 3, 380, 4, 3, 4, 5, 0, 0),
    "preset Dimension Wash": preset(3, 5, 2, 3, 2, 7, 3, 0, 0, 0, 0, 5, 4, 2, 0, 2, 420, 3, 2, 6, 7, 0, 0),
    "preset Underwater Glass": preset(4, 5, 2, 6, 1.1, 6, 7, 0, 0, 0, 0, 5, 8, 2.5, 6, 3, 300, 4, 4, 4, 6, 0, 0),
    "preset Tape and Embers": preset(4, 3.6, 2.9, 7, 2.7, 8, 2, 0, 2, 3, 0, 5, 2, 2, 0, 4, 360, 5, 9, 3, 5, 0, 0),
    "preset Honey and Fuzz": preset(3, 5, 2, 5, 2.7, 7, 2, 0, 0, 6, 5, 5, 3, 3, 0, 4, 480, 5, 6, 5, 6, 0, 0),
    "preset Swell and Cathedral": preset(4, 3.6, 2, 6, 2, 6, 6, 3, 0, 0, 0, 5, 3, 2, 0, 5, 520, 6, 3, 8, 9, 4, 6),
}
DIS = ["the-puzzle-remains-lead", "shape-of-the-almost-rhythm", "shape-of-the-almost-chorus-lead", "red-rocks-riff"]
SPEC = os.path.join(ROOT, "tests", "sanity", "rindu.json")


def plucks(seconds=2.0, peak=0.5):
    """tests/rindu_tests.cpp's plucks(): Karplus-Strong on E2 A3 E4 B4 E5, the same generator, sample for sample."""
    n = int(seconds * SR); y = np.zeros(n); r = 12345
    for k, f in enumerate([82.41, 220.0, 329.63, 493.88, 659.26]):
        start, ln = int(k * 0.06 * SR), int(round(SR / f)); buf = np.empty(ln)
        for i in range(ln):
            r = (r * 1664525 + 1013904223) & 0xFFFFFFFF; buf[i] = (r >> 8) / 16777216.0 - 0.5
        p = 0
        for i in range(start, n):
            q = (p + 1) % ln; v = buf[p]; buf[p] = 0.4985 * (buf[p] + buf[q]); p = q; y[i] += v
    return (y / np.abs(y).max() * peak).astype(np.float32)


def signals():
    s = {f"DI {d}": sf.read(os.path.join(REF, "signals", d + ".flac"), dtype="float32")[0] for d in DIS}
    s["synthetic plucks"] = plucks()
    s["synthetic guitar (amp_sanity)"] = amp_sanity.guitar_di().astype(np.float32)
    return s


class Renderer:
    def __init__(self, cli):
        self.cli = os.path.abspath(os.path.expanduser(cli)); self.tmp = tempfile.mkdtemp(prefix="refcheck_"); self.n = 0
    def __call__(self, x, knobs):
        k = dict(DEFAULTS); k.update(knobs); self.n += 1
        i = os.path.join(self.tmp, f"{self.n}_{np.random.randint(1 << 30)}"); sf.write(i + ".in.wav", x, SR, subtype="FLOAT")
        subprocess.run([self.cli, i + ".in.wav", i + ".out.wav"] + [f"{a}={b}" for a, b in k.items()], check=True, capture_output=True)
        y, _ = sf.read(i + ".out.wav"); os.remove(i + ".in.wav"); os.remove(i + ".out.wav")
        return y   # stereo, the input plus the renderer's 6 s tail


def bands(y):
    """third-octave band levels (dB, absolute), per channel"""
    w = np.hanning(len(y))[:, None]; Y = np.abs(np.fft.rfft(y * w, axis=0)) ** 2; fr = np.fft.rfftfreq(len(y), 1 / SR)
    out = []
    for c in BANDS:
        m = (fr >= c / 2 ** (1 / 6)) & (fr < c * 2 ** (1 / 6)); out.append(10 * np.log10(Y[m].sum(0) / len(y) ** 2 + 1e-30))
    return np.array(out).T   # [channel][band]


def alias_exact(y, f):
    """share of a steady tone's output that is not at a harmonic of f: a 1 s rectangular window on an integer-Hz tone puts
    every harmonic and every alias exactly on a bin, so nothing leaks and nothing hides"""
    seg = y[SR:2 * SR].sum(1) if y.ndim > 1 else y[SR:2 * SR]
    Y = np.abs(np.fft.rfft(seg)) ** 2; k = np.arange(len(Y)); use = k >= 15
    return float(10 * np.log10(Y[use & (k % f != 0)].sum() / Y[use].sum() + 1e-30))


def alias_cases(spec):
    base = dict(spec["fixed"]); base.update(spec["base"])
    c = {n: dict(base, **k) for n, k in amp_sanity.hot_corners(amp_sanity.Amp(spec))}
    for n, k in (("pedal: drive 10", {"drive": 10}), ("pedal: drive 10, fuzz 10", {"drive": 10, "fuzz": 10})): c[n] = dict(base, **k)   # v2.2
    return c


def measure(render, pool, ref_render=None):
    sig = signals(); spec = json.load(open(SPEC))
    jobs = [(s, n) for s in sig for n in SETTINGS]
    meter = pyln.Meter(SR)
    def one(j):
        y = render(sig[j[0]], SETTINGS[j[1]])
        m = {"bands": np.round(bands(y), 4).tolist(), "lufs": round(float(meter.integrated_loudness(y)), 4)}
        if ref_render:   # the waveform against the reference engine's, for information
            r = ref_render(sig[j[0]], SETTINGS[j[1]]); m["residual"] = float(10 * np.log10(((y - r) ** 2).sum() / ((r ** 2).sum() + 1e-30) + 1e-30))
        return j, m
    tone = {}
    for j, m in pool.map(one, jobs):
        tone.setdefault(j[0], {})[j[1]] = m
    al = {}
    ac = alias_cases(spec)
    def two(j):
        n, f = j; y = render(amp_sanity.sine(f, 0.2).astype(np.float32), ac[n])
        return j, amp_sanity.harmonic_shares(y.mean(1), f)[1], alias_exact(y, f)
    for (n, f), s, e in pool.map(two, [(n, f) for n in ac for f in (880, 1318)]):
        al.setdefault(n, {})[str(f)] = {"sanity": round(float(s), 3), "exact": round(float(e), 3)}
    return tone, al


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--cli", required=True); ap.add_argument("--ref-cli")
    ap.add_argument("--write", action="store_true"); ap.add_argument("--tight", action="store_true")
    ap.add_argument("--quick", action="store_true", help="amp_sanity's quick sweep"); ap.add_argument("--no-sanity", action="store_true")
    ap.add_argument("--json"); ap.add_argument("--jobs", type=int, default=os.cpu_count())
    a = ap.parse_args(); t0 = time.time()
    with ThreadPoolExecutor(a.jobs) as pool:
        tone, al = measure(Renderer(a.cli), pool, Renderer(a.ref_cli) if a.ref_cli else None)
        if a.write:
            json.dump({"about": "Measured from the reference engine (-DRND_REFERENCE=1, 8x) by tools/reference_check.py --write. "
                       "bands: third-octave levels in dB, 50 Hz - 20 kHz (centres listed), per channel; lufs: integrated loudness; "
                       "alias: off-harmonic share in dB of 880/1318 Hz tones at amp_sanity's hot corners, its measure and the exact one.",
                       "band_centres": np.round(BANDS, 2).tolist(), "settings": SETTINGS, "defaults": DEFAULTS,
                       "tone": tone, "alias": al}, open(os.path.join(REF, "reference.json"), "w"), indent=0)
            print(f"wrote tests/reference/reference.json ({sum(len(v) for v in tone.values())} renders, {time.time() - t0:.0f} s)"); return 0
        ref = json.load(open(os.path.join(REF, "reference.json"))); tol = TIGHT if a.tight else TOL
        if ref["settings"] != SETTINGS or ref["defaults"] != DEFAULTS: print("FAIL the settings differ from the ones the reference was rendered at"); return 1
        res = {(s, n): tone[s][n]["residual"] for s in tone for n in tone[s] if "residual" in tone[s][n]}
        sanity = None
        if not a.no_sanity:
            spec = json.load(open(SPEC)); amp = amp_sanity.Amp(spec, a.cli); R = amp_sanity.Report()
            di = amp_sanity.guitar_di()
            amp_sanity.t_touch(amp, R, pool, a.quick); amp_sanity.t_sweep(amp, R, pool, a.quick, di); sanity = R
    fails = 0; rows = []
    print(f"\ntone and loudness (limits: bands {tol['band_db']} dB, loudness {tol['lufs']} LU)" + ("; waveform residual vs the reference engine, for information" if res else ""))
    worst_b = worst_l = 0
    for s in ref["tone"]:
        for n in ref["tone"][s]:
            r = ref["tone"][s][n]; m = tone[s][n]
            db = np.abs(np.array(m["bands"]) - np.array(r["bands"])); i = np.unravel_index(np.argmax(db), db.shape)
            dl = abs(m["lufs"] - r["lufs"]); ok = db.max() <= tol["band_db"] and dl <= tol["lufs"]; fails += not ok
            worst_b = max(worst_b, db.max()); worst_l = max(worst_l, dl)
            extra = f", residual {res[(s, n)]:.1f} dB" if (s, n) in res else ""
            line = f"  {'PASS' if ok else 'FAIL'}  {s} / {n}: bands within {db.max():.3f} dB (worst {BANDS[i[1]]:.0f} Hz ch{i[0] + 1}), loudness {m['lufs'] - r['lufs']:+.3f} LU{extra}"
            print(line); rows.append({"signal": s, "setting": n, "ok": bool(ok), "band_db": float(db.max()), "lufs": m["lufs"] - r["lufs"], "residual_db": res.get((s, n))})
    print(f"\naliasing (limit {tol['alias_limit_db']} dB, at most {tol['alias_rise_db']} dB above the reference; exact measure and amp_sanity's)")
    for n in ref["alias"]:
        for f in ref["alias"][n]:
            r = ref["alias"][n][f]; m = al[n][f]
            rise = max(m["sanity"] - r["sanity"], m["exact"] - r["exact"])
            lim_ok = n == "all gain 10" or m["sanity"] < tol["alias_limit_db"]
            ok = rise <= tol["alias_rise_db"] and lim_ok; fails += not ok
            print(f"  {'PASS' if ok else 'FAIL'}  {n}, {f} Hz: exact {m['exact']:.1f} dB (ref {r['exact']:.1f}), amp_sanity {m['sanity']:.1f} dB (ref {r['sanity']:.1f})")
            rows.append({"alias": n, "f": f, "ok": bool(ok), "exact": m["exact"], "sanity": m["sanity"], "ref_exact": r["exact"], "ref_sanity": r["sanity"]})
    if sanity is not None: fails += sanity.fails; print(f"\namp_sanity touch and sweep: {sanity.fails} FAIL")
    if res: v = list(res.values()); print(f"waveform residual vs the reference engine: median {np.median(v):.1f} dB, worst {max(v):.1f} dB (information)")
    print(f"\nworst band {worst_b:.3f} dB, worst loudness {worst_l:.3f} LU; {fails} failed; {time.time() - t0:.0f} s")
    if a.json: json.dump({"tolerances": tol, "fails": fails, "rows": rows}, open(a.json, "w"), indent=1)
    return min(fails, 100)


if __name__ == "__main__":
    sys.exit(main())
