#!/usr/bin/env python3
"""reference_check: the engine against the committed reference set (tests/reference/), rendered once by the reference
engine. (2026-11-28, round 3) The reference engine is the same source built at 32x oversampling (-DRND_OS=32, CMake target
rindu_cli_ref32): the converged ground truth. An 8x reference only proved an optimization matched the 8x engine, whose own
error (Glass 10: +2.9 dB at 18 kHz against 32x) it could never see. Re-render the set with --write --cli build/rindu_cli_ref32.

Like comparing an MP3 with its WAV: a faster engine may differ from the reference in the waveform, but not audibly. A
change passes when, for every signal and setting:
  tone       each third-octave band from 50 Hz to 20 kHz is within 0.5 dB of the reference, in each channel (to 20 kHz:
             a cab moved to the base rate passed to 8 kHz but was up to 1 dB bright at 16-20 kHz, and was heard)
  loudness   integrated loudness is within 0.2 LU
  aliasing   (2026-11-29, the master's) each DI's render against the reference engine's (--ref-cli): music NMR (perceptual
             .music_alias_nmr, amp_sanity's alias_music measure) at most music_nmr_db (0 dB); the tone rows below are WARN diagnostics
             (round 3) on 880, 1318, 1760 and 2637 Hz tones at 0.3 through the hot corners, cab on: no aliased line above
             its masked threshold (perceptual.alias_audibility, the masking model amp_sanity's alias_masked gates on; no
             corner exempt: no point exceptions); the exact off-harmonic share and amp_sanity's old measure are reported
  difference (round 3) PEAQ (ITU-R BS.1387 basic version, peaq.py) of each DI's render against the reference engine's
             (--ref-cli, each channel): Total NMR at most nmr_db (-10 dB: the noise-to-mask margin audio coding treats as
             transparent; Valimaki, Pekonen & Nam 2012 use the same -10 dB) and the share of frames with a band over its
             mask by 1.5 dB (RelDistFrames) at most rdf (1 %). The ODG is reported, not gated: for near-identical signals the
             basic network is unstable. PEAQ's ear model barely weights the top octave: the third-octave rule to 20 kHz
             stays the gate for that
  behaviour  amp_sanity's touch and sweep checks: 0 FAIL
Waveform residuals against the reference engine (--ref-cli) are reported for information; they are not a gate. PEAQ needs --ref-cli.

Usage:
  reference_check.py --cli build/rindu_cli [--ref-cli build/rindu_cli_ref32] [--quick] [--json out.json]
  reference_check.py --cli build/rindu_cli_ref32 --tight   the reference engine reproduces its own set (CI)
  reference_check.py --write --cli build/rindu_cli_ref32   render the set again (only when the reference is meant to change)
Needs numpy, scipy, soundfile, pyloudnorm. Exit status: the number of failed checks.
SPDX-License-Identifier: AGPL-3.0-or-later
"""
import argparse, json, os, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np, soundfile as sf, pyloudnorm as pyln

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import amp_sanity  # noqa: E402
import perceptual  # noqa: E402  (vendored next to amp_sanity)
import peaq  # noqa: E402

REF = os.path.join(ROOT, "tests", "reference")
SR = 48000
TOL = {"band_db": 0.5, "lufs": 0.2, "alias_audible_db": amp_sanity.LIMITS.get("alias_audible_db", 0.0), "nmr_db": -10.0, "rdf": 0.01, "music_nmr_db": amp_sanity.LIMITS.get("alias_music_db", 0.0)}
TIGHT = {"band_db": 0.01, "lufs": 0.01, "alias_audible_db": amp_sanity.LIMITS.get("alias_audible_db", 0.0), "nmr_db": -30.0, "rdf": 0.0, "music_nmr_db": amp_sanity.LIMITS.get("alias_music_db", 0.0)}
ALIAS_NOTES = (880, 1318, 1760, 2637)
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
HAND_SETTINGS = {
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
    "preset Underwater Glass": preset(3.9, 5, 2, 6, 1.1, 6, 7, 0, 0, 0, 0, 5, 8, 2.5, 6, 3, 300, 4, 4, 4, 6, 0, 0),
    "preset Tape and Embers": preset(3.9, 3.6, 2.9, 7, 2.7, 8, 2, 0, 2, 3, 0, 5, 2, 2, 0, 4, 360, 5, 9, 3, 5, 0, 0),
    "preset Honey and Fuzz": preset(3, 5, 2, 5, 2.7, 7, 2, 0, 0, 5.6, 1.5, 5, 3, 3, 0, 4, 480, 5, 6, 5, 6, 0, 0),
    "preset Swell and Cathedral": preset(3.9, 3.6, 2, 6, 2, 6, 6, 3, 0, 0, 0, 5, 3, 2, 0, 5, 520, 6, 3, 8, 9, 4, 6),
}
# (round 3, 2026-11-28) coverage from the knob list, not hand-picked presets: amp_sanity.coverage_settings on the sanity spec
# (every knob at both ends; the spec's loop_knobs at their extremes, combined and at the hot corners; the hot and alias
# corners), on top of the hand-picked settings and presets above. Each is rendered on top of DEFAULTS, as these are.
SPEC_PATH = os.path.join(ROOT, "tests", "sanity", "rindu.json")
SPEC = SPEC_PATH
def _coverage():
    spec = json.load(open(SPEC_PATH)); amp = amp_sanity.Amp(spec)
    return {f"cover: {n}": dict(k) for n, k in amp_sanity.coverage_settings(amp) if n != "base"}
SETTINGS = dict(HAND_SETTINGS, **_coverage())
DIS = ["the-puzzle-remains-lead", "shape-of-the-almost-rhythm", "shape-of-the-almost-chorus-lead", "red-rocks-riff"]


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


def residuals(y, r):
    """the waveform residual (dB re the reference), raw and after the best constant delay (to a hundredth of a sample:
    a filter whose phase leads or lags uniformly shows up here as a residual it does not really have)"""
    raw = float(10 * np.log10(((y - r) ** 2).sum() / ((r ** 2).sum() + 1e-30) + 1e-30))
    n = 1 << int(np.ceil(np.log2(len(y)))); Y = np.fft.rfft(y, n, axis=0); R = np.fft.rfft(r, n, axis=0); w = np.fft.rfftfreq(n) * 2 * np.pi
    xc = np.fft.irfft((Y * np.conj(R)).sum(1), n); lags = np.r_[0:17, -16:0]; k = lags[np.argmax(xc[lags])]
    # |Y e^{iwd} - R|^2 summed over bins (Parseval, rfft weights): only the cross spectrum depends on d
    wt = np.full(len(w), 2.0); wt[0] = 1; wt[-1] = 1
    C = (Y * np.conj(R)).sum(1) * wt; P = ((np.abs(Y) ** 2 + np.abs(R) ** 2).sum(1) * wt).sum(); Er = (r ** 2).sum()
    E = lambda d: (P - 2 * np.real((C * np.exp(1j * w * d)).sum())) / n
    best = raw
    for d in k + np.arange(-1, 1.0001, 0.01): best = min(best, float(10 * np.log10(max(E(d), 0) / (Er + 1e-30) + 1e-30)))
    return raw, best


def measure(render, pool, ref_render=None):
    sig = signals(); spec = json.load(open(SPEC))
    jobs = [(s, n) for s in sig for n in SETTINGS]
    meter = pyln.Meter(SR)
    def one(j):
        y = render(sig[j[0]], SETTINGS[j[1]])
        m = {"bands": np.round(bands(y), 4).tolist(), "lufs": round(float(meter.integrated_loudness(y)), 4)}
        if ref_render:   # the waveform against the reference engine's, for information; PEAQ on the DIs (the gate)
            r = ref_render(sig[j[0]], SETTINGS[j[1]]); m["residual"], m["aligned"] = residuals(y, r)
            if j[0].startswith("DI"):
                o = []
                for c in range(y.shape[1]):
                    oy, mv = peaq.basic(r[:, c], y[:, c]); orr, _ = peaq.basic(r[:, c], r[:, c]); o.append((oy - orr, mv["TotalNMRB"], mv["RelDistFramesB"]))
                m["odg_drop"] = float(-min(v[0] for v in o)); m["nmr"] = float(max(v[1] for v in o)); m["rdf"] = float(max(v[2] for v in o))
                m["music_nmr"] = float(max(perceptual.music_alias_nmr(y[:, c], r[:, c], SR)["G"] for c in range(y.shape[1])))
        return j, m
    tone = {}
    for j, m in pool.map(one, jobs):
        tone.setdefault(j[0], {})[j[1]] = m
    al = {}
    ac = alias_cases(spec)
    def two(j):
        n, f = j; y = render(amp_sanity.sine(f, 0.3).astype(np.float32), ac[n]); seg = y[SR:2 * SR]
        mk = max(max(perceptual.alias_audibility(seg[:, c], f, SR)[b]["line"] for b in ("below f0", "f0-5 kHz", "5-20 kHz")) for c in range(y.shape[1]))
        return j, amp_sanity.harmonic_shares(y.mean(1), f)[1], alias_exact(y, f), mk
    for (n, f), s_, e, mk in pool.map(two, [(n, f) for n in ac for f in ALIAS_NOTES]):
        al.setdefault(n, {})[str(f)] = {"sanity": round(float(s_), 3), "exact": round(float(e), 3), "masked": round(float(mk), 2)}
    return tone, al



_KW = {}
def ungated_db(b):
    """(2026-11-30) the ungated K-weighted level (dB) from absolute third-octave bands [channel][band]: each band weighted by the
    BS.1770 K filter at its centre, powers summed over bands and channels"""
    if "w" not in _KW:
        from scipy.signal import freqz, sosfreqz, butter
        A = 10 ** (3.99984 / 40); w0 = 2 * np.pi * 1681.97 / SR; al = np.sin(w0) / (2 * 0.7071752); c = np.cos(w0)
        bb = [A * ((A + 1) + (A - 1) * c + 2 * np.sqrt(A) * al), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - 2 * np.sqrt(A) * al)]
        aa = [(A + 1) - (A - 1) * c + 2 * np.sqrt(A) * al, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - 2 * np.sqrt(A) * al]
        _, h1 = freqz(bb, aa, worN=np.array(BANDS, float), fs=SR); _, h2 = sosfreqz(butter(2, 38.13547, "hp", fs=SR, output="sos"), worN=np.array(BANDS, float), fs=SR)
        _KW["w"] = np.abs(h1 * h2) ** 2
    b = np.atleast_2d(np.asarray(b, float)); return -0.691 + 10 * np.log10(np.sum(10 ** (b / 10) * _KW["w"][None, :]) + 1e-30)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--cli", required=True); ap.add_argument("--ref-cli")
    ap.add_argument("--write", action="store_true"); ap.add_argument("--tight", action="store_true")
    ap.add_argument("--quick", action="store_true", help="amp_sanity's quick sweep"); ap.add_argument("--no-sanity", action="store_true")
    ap.add_argument("--json"); ap.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1))
    a = ap.parse_args(); t0 = time.time()
    with ThreadPoolExecutor(a.jobs) as pool:
        tone, al = measure(Renderer(a.cli), pool, Renderer(a.ref_cli) if a.ref_cli else None)
        if a.write:
            json.dump({"reference_engine": "32x", "about": "Measured from the reference engine (the same source at 32x oversampling, -DRND_OS=32) by tools/reference_check.py --write. "
                       "bands: third-octave levels in dB, 50 Hz - 20 kHz (centres listed), per channel; lufs: integrated loudness; "
                       "alias: 880/1318/1760/2637 Hz tones at 0.3 at amp_sanity's hot corners: the masked margin (dB over the masked threshold), the exact off-harmonic share and amp_sanity's old measure.",
                       "band_centres": np.round(BANDS, 2).tolist(), "settings": SETTINGS, "defaults": DEFAULTS,
                       "tone": tone, "alias": al}, open(os.path.join(REF, "reference.json"), "w"), indent=0)
            print(f"wrote tests/reference/reference.json ({sum(len(v) for v in tone.values())} renders, {time.time() - t0:.0f} s)"); return 0
        ref = json.load(open(os.path.join(REF, "reference.json"))); tol = TIGHT if a.tight else TOL
        if ref["settings"] != SETTINGS or ref["defaults"] != DEFAULTS: print("FAIL the settings differ from the ones the reference was rendered at"); return 1
        if ref.get("reference_engine") != "32x": print("FAIL the reference set was rendered by an 8x engine: re-render it from the 32x build (--write --cli build/rindu_cli_ref32)"); return 1
        res = {(s, n): (tone[s][n]["residual"], tone[s][n]["aligned"]) for s in tone for n in tone[s] if "residual" in tone[s][n]}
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
            # (2026-11-30, the suite's) under the -70 LUFS absolute gate gated loudness is -inf for both and their difference NaN:
            # compare the ungated K-weighted levels instead (from the stored third-octave bands), same tolerance; any other NaN FAILs
            gated = np.isfinite(m["lufs"]) and np.isfinite(r["lufs"]) and m["lufs"] > -70 and r["lufs"] > -70
            dl_s = (m["lufs"] - r["lufs"]) if gated else (ungated_db(m["bands"]) - ungated_db(r["bands"]))
            dl = abs(dl_s); ok = db.max() <= tol["band_db"] and dl <= tol["lufs"]; fails += not ok
            worst_b = max(worst_b, db.max()); worst_l = max(worst_l, dl)
            extra = f", residual {res[(s, n)][0]:.1f} dB ({res[(s, n)][1]:.1f} dB time-aligned)" if (s, n) in res else ""
            line = f"  {'PASS' if ok else 'FAIL'}  {s} / {n}: bands within {db.max():.3f} dB (worst {BANDS[i[1]]:.0f} Hz ch{i[0] + 1}), loudness {dl_s:+.3f} {'LU' if gated else 'dB (ungated K-weighted level)'}{extra}"
            print(line); rows.append({"signal": s, "setting": n, "ok": bool(ok), "band_db": float(db.max()), "lufs": dl_s, "lufs_gated": bool(gated), "residual_db": res.get((s, n), (None, None))[0], "aligned_residual_db": res.get((s, n), (None, None))[1]})
    print(f"\naliasing on tones (diagnostic, WARN over {tol['alias_audible_db']:+.0f} dB; the gate is the DIs' music NMR below); exact share and amp_sanity's measure reported")
    for n in al:
        for f in al[n]:
            m = al[n][f]; r = ref["alias"].get(n, {}).get(f, {})
            ok = m["masked"] <= tol["alias_audible_db"]
            print(f"  {'PASS' if ok else 'WARN'}  {n}, {f} Hz: masked margin {m['masked']:+.1f} dB (32x {r.get('masked', float('nan')):+.1f}), exact {m['exact']:.1f} dB (32x {r.get('exact', float('nan')):.1f}), amp_sanity {m['sanity']:.1f} dB")
            rows.append({"alias": n, "f": f, "ok": bool(ok), "masked": m["masked"], "exact": m["exact"], "sanity": m["sanity"], "ref": r})
    pq = {(s_, n): (tone[s_][n]["odg_drop"], tone[s_][n]["nmr"], tone[s_][n]["rdf"]) for s_ in tone for n in tone[s_] if "odg_drop" in tone[s_][n]}
    if pq:
        print(f"\ndifference audibility (PEAQ basic, each DI against the reference engine's render: Total NMR at most {tol['nmr_db']} dB, "
              f"distorted frames at most {tol['rdf']:.0%}; the ODG drop is reported, not gated)")
        for (s_, n), (d, nmr, rdf) in pq.items():
            mn = tone[s_][n].get("music_nmr")
            ok = nmr <= tol["nmr_db"] and rdf <= tol["rdf"] and (mn is None or mn <= tol["music_nmr_db"]); fails += not ok
            print(f"  {'PASS' if ok else 'FAIL'}  {s_} / {n}: Total NMR {nmr:.1f} dB, distorted frames {rdf:.1%}, "
                  + (f"music NMR (aliasing gate) {mn:+.1f} dB (limit {tol['music_nmr_db']:+.0f}), " if mn is not None else "") + f"ODG drop {d:+.3f} (information)")
            rows.append({"peaq": s_, "setting": n, "ok": bool(ok), "odg_drop": d, "nmr": nmr, "rdf": rdf})
    else:
        print("\ndifference audibility: not measured (needs --ref-cli, the reference engine, to render the waveforms PEAQ compares)")
    if sanity is not None: fails += sanity.fails; print(f"\namp_sanity touch and sweep: {sanity.fails} FAIL")
    if res:
        v = np.array(list(res.values()))
        print(f"waveform residual vs the reference engine (information): median {np.median(v[:, 0]):.1f} dB, worst {v[:, 0].max():.1f} dB; "
              f"time-aligned median {np.median(v[:, 1]):.1f} dB, worst {v[:, 1].max():.1f} dB")
    print(f"\nworst band {worst_b:.3f} dB, worst loudness {worst_l:.3f} LU; {fails} failed; {time.time() - t0:.0f} s")
    if a.json: json.dump({"tolerances": tol, "fails": fails, "rows": rows}, open(a.json, "w"), indent=1)
    return min(fails, 100)


if __name__ == "__main__":
    sys.exit(main())
