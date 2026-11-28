#!/usr/bin/env python3
"""amp_sanity: standard sanity checks for a guitar amp plugin, run through its offline command-line renderer.

Usage:  amp_sanity.py <spec.json> [--cli PATH] [--quick] [--only TEST,...] [--json out.json]

The spec names the renderer's calling convention, its knobs, a base setting and which knobs add gain. Every test signal is
synthetic (plucked strings with a realistic pickup noise floor, sines), so the suite runs anywhere, CI included, with no
recordings. Each check prints PASS or FAIL with its numbers; the exit status is the number of failed checks.

What each check catches (all were real bugs in these amps):
  stability    silence in -> silence out at every corner and random settings: self-oscillation, NaN/Inf, DC, ringing tails
  sweep        each gain knob 0..10: blocking (dropouts as the knob rises), level collapse, compression running backwards,
               hiss and hum brought up into the playing
  touch        sines at soft and hard picking levels through the hot corners and presets: the amp must clean up when you
               play softly (a fuzz that ignores touch failed this), and soft-picking distortion must stay under the spec's
               ceiling for what the amp is meant to be
  aliasing     the top notes of a guitar (880, 1318 Hz) through the hot corners: energy off the harmonic series
  continuity   every knob in half steps: sudden level jumps (switch thresholds, taper bugs)
  alive        every knob 0 vs 10 changes the sound (dead or miswired knobs)
  rates        44.1 / 48 / 96 kHz give the same level and spectrum (sample-rate-dependent filters or solvers)
  channels     each output channel measured on its own, at the hot corners with every effect (fx_knobs) at several
               levels: no channel may drop out against the same setting without effects, and the two channels may not
               differ by more than 20 dB while playing (a one-channel collapse hides in a mono sum); an effect may lag the dry by one 10 ms frame, since a delayed
               wet-only channel's note onsets land in the next frame. Effects listed in
               fx_dynamic (a volume swell) change the level on purpose and are only covered by the stability check
  pump         a held note and a held chord whose input envelope only decays, at every setting of the spec's pump_grid,
               speaker signal with the cab off (a cab turns the distortion spectrum's drift into level changes that are
               not gain): the 100 ms loudness may never rise more than 1 dB above its lowest point so far, after the
               first 150 ms and while the input still sounds. A supply or compressor that pulls the level down and lets
               it swell back fails it
  range        each "character" knob in the spec's range_knobs makes a large, measurable difference across its travel in the
               context where it works (a Clip that went inert at high gain, a Sag that only turned the level down, both
               passed every other check). Optional: an amp whose spec has no range_knobs skips it.

Spec fields (all optional unless marked):
  name, cli, io ("f32" raw mono or "wav"), fixed, cab_on, cab_off, base     the renderer and its knobs (required)
  knobs                     every knob, for continuity, alive and the random settings (required)
  gain_knobs                knobs that add gain: swept 0..10 in sweep, and the hot corners (required)
  hot_context               knobs set to 10 as extra sweep contexts
  presets                   [{name, knobs}] added to the hot corners
  level_free                gain knobs allowed to lower the level as they rise
  soft_thd_max_db           soft-picking distortion ceiling (dB re fundamental, default -6)
  alive_context             {knob: {other knobs}} where a knob only acts with another set (e.g. presence needs feedback)
  fx_knobs, fx_dynamic      effects levels for the channels check; effects that shape the level on purpose
  range_knobs               {knob: {...}} for the range check, one entry per character knob:
     measure "saturation"   (a clipper, drive or diode knob) at each of "contexts" (a list of knob dicts on top of base),
                            a 196 Hz sine, cab off: distortion = harmonics re the fundamental at "level" (default 0.1),
                            compression = the 20 dB input step "soft" -> 10 x soft (default 0.01 -> 0.1) minus the output's
                            rise. From the knob at 0 to 10, distortion must rise by "min_distortion_db" (default 2) and
                            compression by "min_compression_db" (default 4), and neither may fall by more than 1 dB from
                            one of the "steps" (default 0, 2.5, 5, 7.5, 10) to the next (a knob that runs backwards midway).
     measure "supply"       (a sag or supply-impedance knob) at each context, the knob at 0, 5 and 10: realistic sag, more
                            breakup when you dig in and some brown-out, never a swell. Soft-picking distortion (a 196 Hz
                            sine at "soft_level", default 0.03, cab off) must rise by "min_soft_distortion_db" (default 3)
                            from 0 to 10 and by "min_half_distortion_db" (default 2) already at 5; the loudness of steady
                            playing (the guitar DI's loud frames, median) may fall by at most "max_level_drop_db" (default
                            3) and must fall by at least "min_level_drop_db" (default 0.5); and a held chord's tail (cab off,
                            0.5-2.5 s) may not decay faster than at 0 (by more than 0.05 dB/s).
  pump_grid                 {knob: [values]} for the pump check, every combination (default: the hot corners)
Added 2026-11-28 (Rindu 2.2; each against a fault that once shipped or nearly did):
  pedal        (spec "pedal") a drive pedal built in front of the amp: switched out at 0 (bit-identical), the amp a pedal
               platform, and at the spec's sensible settings touch, dynamics, chords (intermodulation) and level hold
  pump_fx      pump with the effects in as well as out, each channel on its own: a chord of steady sines in exact ratios
               (no beating of its own), flat and decaying; with effects in, what the grid adds over its first value (Sag 0)
  fuzz         300 seeded random settings of every knob (effects and pedal too), extremes over-weighted: NaN/Inf, DC,
               runaway or self-oscillation (a tail that grows or does not die; sustain_by_design documents the exceptions),
               silence, one channel collapsing, aliasing (effects off), blocking (output dropouts the input does not have)
  cpu          a silent tail costs no more than playing (denormals)
  clicks       random knob moves while a chord rings (renderer key@seconds=value moves; spec automation)
  fxmax        effects at their extremes stay bounded and decay to silence when the input stops
  mono         stereo effects summed to mono: no more than 3 dB lost, no third octave emptied by a comb
  rates_all    44.1, 48, 88.2, 96, 176.4 and 192 kHz agree, effects in and out, random settings included
  presets      every factory preset (renderer --presets; spec presets_cli) rendered and put through the main checks
  range        contexts may carry their own "_limits"
  tone         tone knobs judged by the spectrum's shape across their travel (near-inert FAIL, dead stretch WARN)
Their spec fields: fx_context, stability_knobs, pedal, pump_fx, knob_ranges, fuzz_settings, mute_knobs, sustain_by_design,
automation, presets_cli, fx_max, stereo_fx (each described where it is read, below).
"""

import json, os, subprocess, sys, tempfile, time, argparse
import numpy as np
from concurrent.futures import ThreadPoolExecutor

SR = 48000
LIMITS = {
    "silence_dbfs": -80.0,      # rms with zero input after 1 s of settling
    "tail_dbfs": -70.0,         # rms of the last 0.5 s, 2.5 s after the playing stops (effects off)
    "dc_dbfs": -40.0,
    "level_dip_db": 1.5,        # loud-frame level may not fall by more than this as a gain knob rises
    "dropout_frac": 0.005,      # loud 10 ms frames more than 6 dB under the previous step's envelope
    "dropout_event_ms": 40,
    "crest_rise_db": 1.0,       # crest factor may not rise by more than this from step 4 of a gain knob upward
    "noise_db": -30.0,          # between-note noise vs loud playing, at every step
    "touch_db": 3.0,            # distortion must fall by at least this much from hard (-14 dBFS) to soft (-30 dBFS) picking
    "alias_db": -50.0,          # energy off the harmonic series (beyond +/-250 Hz of each harmonic), share of total, cab on
    "jump_db": 3.0,             # loudness change between adjacent half steps of any knob
    "jump_gain_db": 6.0,        # the same for gain/volume-type knobs (steep tapers are normal there)
    "alive_db": 1.0,            # a knob 0 vs 10 must move some third-octave band by this much
    "rate_level_db": 0.75,
    "rate_band_db": 2.0,        # max third-octave difference 60 Hz - 8 kHz between rates
}

# ---------------------------------------------------------------- test signals
def pluck(f, dur, amp, rng, bright=0.5, mute=False):
    """Karplus-Strong string, picked noise burst, decays naturally; mute shortens the decay (palm mute)."""
    n = int(dur * SR); N = max(2, int(round(SR / f)))
    buf = rng.uniform(-1, 1, N); buf = np.convolve(buf, [bright, 1 - bright], "same")
    out = np.empty(n); idx = 0; loss = 0.990 if mute else 0.9996
    for i in range(n):
        v = buf[idx]; nxt = buf[(idx + 1) % N]; buf[idx] = loss * 0.5 * (v + nxt); out[i] = v; idx = (idx + 1) % N
    out *= np.minimum(1, np.arange(n) / (0.002 * SR))
    return amp * out / (np.abs(out).max() + 1e-12)

def guitar_di(seed=1):
    """About 20 s of guitar-like DI at realistic levels (peaks -6 dBFS hard, -24 soft), with gaps, a long decay to silence and
    a pickup noise floor (white hiss -78 dBFS rms, 60 Hz hum and harmonics -82 dBFS)."""
    rng = np.random.default_rng(seed)
    E2 = 82.41; st = lambda k: E2 * 2 ** (k / 12)
    parts = []
    def add(sig, gap=0.0): parts.append(sig); parts.append(np.zeros(int(gap * SR)))
    for k, a in [(0, .5), (7, .5), (12, .5), (19, .4), (24, .4), (31, .35), (36, .3)]:      # single notes, E2..E5
        add(pluck(st(k), 0.55, a, rng), 0.05)
    add(np.zeros(int(0.8 * SR)))
    for root in [0, 5, 7, 3]:                                                                   # power chords, hard
        add(sum(pluck(st(root + d), 0.9, .45, rng) for d in (0, 7, 12)), 0.05)
    add(np.zeros(int(0.8 * SR)))
    for k in range(8):                                                                          # palm-muted chugs
        add(sum(pluck(st(d), 0.18, .5, rng, mute=True) for d in (0, 7)), 0.04)
    add(np.zeros(int(0.8 * SR)))
    for chord in [(0, 7, 12, 16, 19, 24), (5, 12, 17, 21, 24, 29)]:                             # strummed open chords
        s = np.zeros(int(1.6 * SR))
        for j, d in enumerate(chord):
            p = pluck(st(d), 1.6 - j * 0.012, .3, rng); s[int(j * 0.012 * SR):][:len(p)] += p
        add(s, 0.05)
    for k, a in [(12, .06), (19, .06), (24, .05)]:                                              # soft picking
        add(pluck(st(k), 0.6, a, rng), 0.05)
    add(pluck(st(19), 4.0, .5, rng))                                                            # long note into silence
    add(np.zeros(int(1.5 * SR)))
    x = np.concatenate(parts)
    t = np.arange(len(x)) / SR
    noise = rng.normal(0, 10 ** (-78 / 20), len(x)) + 10 ** (-82 / 20) * np.sqrt(2) * sum(
        np.sin(2 * np.pi * 60 * h * t) / h for h in (1, 2, 3, 5))
    return x + noise

def sine(f, amp, dur=2.0, sr=SR):
    t = np.arange(int(dur * sr)) / sr
    return amp * np.sin(2 * np.pi * f * t) * np.minimum(1, t / 0.02)

# ---------------------------------------------------------------- running the renderer
class Amp:
    def __init__(self, spec, cli=None):
        self.s = spec; self.cli = os.path.expanduser(cli or spec["cli"]); self.tmp = tempfile.mkdtemp(prefix="ampsan_")
        self.n = 0
    def args(self, knobs, cab=True):
        k = dict(self.s.get("fixed", {})); k.update(self.s["base"]); k.update(knobs)
        k.update(self.s["cab_on"] if cab else self.s["cab_off"])
        return [f"{a}={b}" for a, b in k.items()]
    def render(self, x, knobs, cab=True, sr=SR, tail=0.0, keep_channels=False):
        x = np.concatenate([x, np.zeros(int(tail * sr))]).astype(np.float32)
        self.n += 1; i = f"{self.tmp}/{os.getpid()}_{self.n}_{np.random.randint(1e9)}"
        if self.s["io"] == "f32":
            x.tofile(i + ".in"); subprocess.run([self.cli, i + ".in", i + ".out", str(sr)] + self.args(knobs, cab), check=True,
                                                capture_output=True)
            y = np.fromfile(i + ".out", np.float32).astype(float)
        else:
            import soundfile as sf
            sf.write(i + ".in.wav", x, sr, subtype="FLOAT")
            subprocess.run([self.cli, i + ".in.wav", i + ".out.wav"] + self.args(knobs, cab), check=True, capture_output=True)
            y, _ = sf.read(i + ".out.wav")
            if y.ndim == 2 and keep_channels: y = y
            else: y = y if y.ndim == 1 else y.mean(1)
        for f in os.listdir(self.tmp):
            if f.startswith(os.path.basename(i)): os.remove(os.path.join(self.tmp, f))
        if y.ndim == 1 and keep_channels: y = np.stack([y, y], 1)
        if len(y) >= len(x): return y[:len(x)]
        return np.concatenate([y, np.zeros((len(x) - len(y),) + y.shape[1:])])

# ---------------------------------------------------------------- measurements
FL = 480
def env_db(y): return 20 * np.log10(np.sqrt(np.convolve(y ** 2, np.ones(FL) / FL, "same"))[::FL] + 1e-12)
def db(v): return 10 * np.log10(v + 1e-30)
def third_octaves(y, sr=SR):
    Y = np.abs(np.fft.rfft(y * np.hanning(len(y)))) ** 2; fr = np.fft.rfftfreq(len(y), 1 / sr)
    cs = 1000 * 2 ** (np.arange(-14, 10) / 3)
    return cs, np.array([db(Y[(fr >= c / 2 ** (1 / 6)) & (fr < c * 2 ** (1 / 6))].sum() / Y.sum()) for c in cs])
def harmonic_shares(y, f, sr=SR):
    y = y[int(0.6 * sr):int(1.6 * sr)]; y = y - y.mean()
    Y = np.abs(np.fft.rfft(y * np.blackman(len(y)))) ** 2; fr = np.fft.rfftfreq(len(y), 1 / sr)
    H = np.array([Y[np.abs(fr - k * f) < 5].sum() for k in range(1, int(sr / 2 / f) + 1)])
    harm = fr < 300                  # wide mask: supply-ripple sidebands are real hardware, not aliasing
    for k in range(1, int(sr / 2 / f) + 1): harm |= np.abs(fr - k * f) < 250
    return db(H[1:].sum() / H[0]), db(Y[~harm].sum() / Y[fr >= 15].sum())

class Report:
    def __init__(self): self.rows = []; self.fails = 0
    def check(self, test, name, ok, detail, warn_only=False):
        st = "PASS" if ok else ("WARN" if warn_only else "FAIL")
        self.rows.append({"test": test, "case": name, "status": st, "detail": detail}); self.fails += st == "FAIL"
        print(f"  {st}  {name}: {detail}", flush=True)

# ---------------------------------------------------------------- the checks
def t_stability(amp, R, pool, quick):
    print("stability: silence, tails, DC, NaN at corners and random settings")
    ks = amp.s["knobs"] + amp.s.get("fx_knobs", []) + amp.s.get("stability_knobs", []); rng = np.random.default_rng(7)
    cases = [("all 0", {k: 0 for k in ks}), ("all 10", {k: 10 for k in ks}), ("all 5", {k: 5 for k in ks}),
             ("base", {})] + [(f"random {i}", {k: round(float(rng.uniform(0, 10)), 1) for k in ks}) for i in range(4 if quick else 12)]
    burst = np.concatenate([pluck(110, 1.0, .5, np.random.default_rng(3)), np.zeros(int(0.2 * SR))])
    def one(c):
        name, kn = c
        z = amp.render(np.zeros(int(2.0 * SR)), kn)
        y = amp.render(burst, kn, tail=3.0)
        return name, kn, z, y
    for name, kn, z, y in pool.map(one, cases):
        finite = np.all(np.isfinite(z)) and np.all(np.isfinite(y))
        sil = db(np.mean(z[SR:] ** 2)) if finite else 0; tail = db(np.mean(y[-SR // 2:] ** 2)) if finite else 0
        dc = 20 * np.log10(abs(y[int(0.2 * SR):].mean()) + 1e-12) if finite else 0
        fx_on = any(kn.get(f, amp.s.get("base", {}).get(f, 0)) >= 0.05 for f in amp.s.get("fx_knobs", []) if f not in amp.s.get("fx_dynamic", []))   # echoes and reverbs ring on by design
        ok = finite and sil < LIMITS["silence_dbfs"] and (fx_on or tail < LIMITS["tail_dbfs"]) and dc < LIMITS["dc_dbfs"]
        R.check("stability", name, ok, f"finite {finite}, silence {sil:.0f} dBFS, tail {tail:.0f} dBFS, DC {dc:.0f} dBFS"
                + ("" if ok or name.startswith("all") or name == "base" else f"  [{kn}]"))

def t_sweep(amp, R, pool, quick, di):
    print("sweep: each gain knob 0..10 (blocking, level, compression, noise)")
    ex = env_db(di); quiet = ex < np.percentile(ex, 8)
    steps = [0, 2, 4, 6, 8, 10] if quick else list(range(11))
    for g in amp.s["gain_knobs"]:
        for ctxname, ctx in [("base", {})] + [(f"{h}=10", {h: 10}) for h in amp.s.get("hot_context", []) if h != g]:
            ys = list(pool.map(lambda v: amp.render(di, dict(ctx, **{g: v})), steps))
            es = [env_db(y) for y in ys]; prev = None; best = -1e9; msgs = []; ok = True; warns = []
            for v, y, e in zip(steps, ys, es):
                loud = e > e.max() - 15; lvl = np.mean(e[loud]); crest = 20 * np.log10(np.abs(y).max() / np.sqrt(np.mean(y ** 2)))
                noise = np.mean(e[quiet]) - lvl
                drop = ev = 0
                if prev is not None:
                    d = (e - prev)[loud] < -6; drop = d.mean()
                    runs = np.diff(np.flatnonzero(np.diff(np.concatenate([[0], d.astype(int), [0]]))))[::2] if d.any() else [0]
                    ev = max(runs) * FL / SR * 1000
                bad = []
                if g not in amp.s.get("level_free", []) and lvl < best - LIMITS["level_dip_db"]: bad.append(f"level fell {best - lvl:.1f} dB")
                if drop > LIMITS["dropout_frac"] or ev >= LIMITS["dropout_event_ms"]: bad.append(f"dropouts {drop * 100:.1f}% (longest {ev:.0f} ms)")
                if v >= 4 and prev is not None and crest > pcrest + LIMITS["crest_rise_db"] and pv >= 4: bad.append(f"crest rose {crest - pcrest:.1f} dB")
                if noise > LIMITS["noise_db"]: (bad if ctxname == "base" else warns).append(f"noise {noise:.0f} dB")
                if bad: ok = False; msgs.append(f"{g}={v}: " + ", ".join(bad))
                best = max(best, lvl); prev = e; pcrest = crest; pv = v
            if warns: R.check("sweep", f"{g} ({ctxname}) noise", False, "between-note hiss/hum close to the playing: " + ", ".join(warns), warn_only=True)
            R.check("sweep", f"{g} ({ctxname})", ok, "; ".join(msgs) if msgs else
                    f"level {np.mean(es[0][es[0] > es[0].max() - 15]):.1f} -> {np.mean(es[-1][es[-1] > es[-1].max() - 15]):.1f} dB, "
                    f"noise at 10 {np.mean(es[-1][quiet]) - np.mean(es[-1][es[-1] > es[-1].max() - 15]):.0f} dB")

def hot_corners(amp):
    c = [("base", {})] + [(f"{g}=10", {g: 10}) for g in amp.s["gain_knobs"]]
    c.append(("all gain 10", {g: 10 for g in amp.s["gain_knobs"]}))
    c += [(f"{p['name']}", p["knobs"]) for p in amp.s.get("presets", [])]
    return c

def t_touch(amp, R, pool, quick):
    print("touch: the amp cleans up with softer picking, and soft-picking distortion stays under the spec's ceiling")
    ceil = amp.s.get("soft_thd_max_db", -6.0)
    jobs = [(n, k, f, a) for n, k in hot_corners(amp) for f in (110, 196) for a in (0.03, 0.2)]
    res = dict(pool.map(lambda j: ((j[0], j[2], j[3]), harmonic_shares(amp.render(sine(j[2], j[3]), j[1]), j[2])[0]), jobs))
    for n, _ in hot_corners(amp):
        soft = max(res[(n, f, 0.03)] for f in (110, 196)); clean = min(res[(n, f, 0.2)] - res[(n, f, 0.03)] for f in (110, 196))
        maxed = n == "all gain 10"
        ok = clean >= LIMITS["touch_db"] and (maxed or soft <= ceil)
        R.check("touch", n, ok, f"soft-picking distortion {soft:.1f} dB re fundamental (ceiling {ceil}), cleans up by {clean:.1f} dB "
                f"from hard to soft (min {LIMITS['touch_db']})", warn_only=maxed)

def t_alias(amp, R, pool, quick):
    print("aliasing: energy off the harmonic series")
    jobs = [(n, k, f) for n, k in hot_corners(amp) for f in (880, 1318)]
    res = list(pool.map(lambda j: (j, harmonic_shares(amp.render(sine(j[2], 0.2), j[1]), j[2])[1]), jobs))
    for n, _ in hot_corners(amp):
        r = [(j[2], v) for j, v in res if j[0] == n]; worst = max(r, key=lambda t: t[1])
        R.check("aliasing", n, worst[1] < LIMITS["alias_db"], f"worst {worst[1]:.1f} dB at {worst[0]} Hz (limit {LIMITS['alias_db']})",
                warn_only=n == "all gain 10")

def loud_level(y):
    e = env_db(y); return np.mean(e[e > e.max() - 15])

def t_continuity(amp, R, pool, quick, di):
    print("continuity: every knob in half steps, no sudden level jumps")
    clip = di[:int(9 * SR)]
    vals = np.arange(0, 10.01, 1.0 if quick else 0.5)
    for k in amp.s["knobs"]:
        lv = list(pool.map(lambda v: loud_level(amp.render(clip, {k: float(v)})), vals))
        j = np.abs(np.diff(lv))
        if k in amp.s["gain_knobs"]: j[vals[:-1] < 1.0] = 0     # volume-type pots are steep near 0 by design
        i = int(np.argmax(j))
        lim = LIMITS["jump_gain_db"] if k in amp.s["gain_knobs"] else LIMITS["jump_db"]
        R.check("continuity", k, j[i] < lim, f"largest step {j[i]:.1f} dB between {vals[i]} and {vals[i + 1]}; range {min(lv):.1f}..{max(lv):.1f} dB")

def t_alive(amp, R, pool, quick, di):
    print("alive: every knob changes the sound")
    clip = di[:int(9 * SR)]
    for k in amp.s["knobs"]:
        ctx = amp.s.get("alive_context", {}).get(k, {})
        y0, y1 = pool.map(lambda v: amp.render(clip, dict(ctx, **{k: v})), (0, 10))
        _, b0 = third_octaves(y0); _, b1 = third_octaves(y1)
        dl = abs(loud_level(y1) - loud_level(y0)); dmax = max(np.max(np.abs(b1 - b0)), dl)
        R.check("alive", k, dmax >= LIMITS["alive_db"], f"largest change {dmax:.1f} dB")

def t_rates(amp, R, pool, quick, di):
    print("rates: 44.1 / 48 / 96 kHz agree")
    from scipy.signal import resample_poly
    clip = di[:int(9 * SR)]
    for n, kn in hot_corners(amp)[:3]:
        out = {}
        for sr, (u, d) in [(44100, (147, 160)), (48000, (1, 1)), (96000, (2, 1))]:
            x = resample_poly(clip, u, d) if sr != SR else clip
            y = amp.render(x, kn, sr=sr); finite = np.all(np.isfinite(y))
            e = env_db(resample_poly(y, d, u) if sr != SR else y)
            out[sr] = (finite, np.mean(e[e > e.max() - 15]), third_octaves(y, sr)[1])
        cs = third_octaves(clip)[0]; m = (cs >= 60) & (cs <= 8000)
        dl = max(abs(out[s][1] - out[48000][1]) for s in out); dbd = max(np.max(np.abs(out[s][2][m] - out[48000][2][m])) for s in out)
        ok = all(out[s][0] for s in out) and dl < LIMITS["rate_level_db"] and dbd < LIMITS["rate_band_db"]
        R.check("rates", n, ok, f"level spread {dl:.2f} dB, worst band {dbd:.1f} dB")

def t_channels(amp, R, pool, quick, di):
    print("channels: each output channel on its own, with the effects in and out (a collapse in one channel hides in a mono sum)")
    fx = [f for f in amp.s.get("fx_knobs", []) if f not in amp.s.get("fx_dynamic", [])]   # fx_dynamic (e.g. a swell) shape the level by design
    ex = env_db(di); act = ex > ex.max() - 30
    cases = [(n, k) for n, k in hot_corners(amp)]
    levels = [3, 6, 10] if not quick else [5, 10]
    fxc = amp.s.get("fx_context", {})
    jobs = [(n, dict(k), None, 0) for n, k in cases] + [(n, dict(k, **fxc.get(f, {}), **{f: v}), f, v) for n, k in cases for f in fx for v in levels]
    res = list(pool.map(lambda j: (j, amp.render(di, j[1], keep_channels=True)), jobs))
    ref = {j[0]: y for j, y in res if j[2] is None}
    for (n, kn, f, v), y in res:
        bad = []
        for c in range(y.shape[1]):
            e = env_db(y[:, c]); er = env_db(ref[n][:, c]); m = min(len(e), len(er), len(act)); e, er = e[:m], er[:m]
            loud = act[:m] & (er > er.max() - 30)
            erl = np.minimum(er, np.concatenate([er[:1], er[:-1]]))   # an effect may lag the dry by up to one 10 ms frame
            drop = (e - erl)[loud] < -12
            if drop.mean() > LIMITS["dropout_frac"]: bad.append(f"channel {c + 1} drops out on {drop.mean() * 100:.1f}% of the playing")
        if y.shape[1] == 2:
            el, er2 = env_db(y[:, 0]), env_db(y[:, 1]); m = min(len(el), len(act)); loud = act[:m]
            el, er2 = el[:m], er2[:m]; sh = lambda v: np.concatenate([v[:1], v[:-1]])
            gap = np.minimum.reduce([np.abs(el - er2), np.abs(sh(el) - er2), np.abs(el - sh(er2))])[loud]   # same one-frame lag
            if np.mean(gap > 20) > LIMITS["dropout_frac"]: bad.append(f"channels differ by over 20 dB on {np.mean(gap > 20) * 100:.1f}% of the playing")
        name = n + ("" if f is None else f", {f} {v}")
        R.check("channels", name, not bad, "; ".join(bad) if bad else "both channels follow the playing")

def fund_db(y, f, sr=SR):
    """the fundamental's level over 0.6-1.6 s (an exact-bin sum: 1 s holds a whole number of cycles of an integer f)"""
    y = y[int(0.6 * sr):int(1.6 * sr)]; t = np.arange(len(y)) / sr
    return 20 * np.log10(2 * np.hypot((y * np.cos(2 * np.pi * f * t)).mean(), (y * np.sin(2 * np.pi * f * t)).mean()) + 1e-15)

def held_chord():
    """an E5 power chord picked hard and held 2.5 s, then 0.5 s of silence: E2, its just fifth and its octave (string periods
    of 582, 388 and 291 samples, so the strings cannot beat and the input only decays)"""
    rng = np.random.default_rng(5)
    return np.concatenate([sum(pluck(SR / n, 2.5, .45, rng) for n in (582, 388, 291)), np.zeros(SR // 2)])

def loud_level_median(y):
    e = env_db(y); return float(np.median(e[e > e.max() - 20]))

def tail_slope(y):
    """dB per second of a held chord's 10 ms levels from 0.5 to 2.5 s"""
    e = env_db(y); t = np.arange(len(e)) * FL / SR; m = (t >= 0.5) & (t < 2.5); return float(np.polyfit(t[m], e[m], 1)[0])

def held_note():
    """the same chord's top string alone (E3), held"""
    rng = np.random.default_rng(6); return np.concatenate([pluck(SR / 291, 2.5, .5, rng), np.zeros(SR // 2)])

HELD_S = 2.5   # how long held_chord and held_note sound before their 0.5 s of silence

def rise_db(y, skip=0.15, until=HELD_S):
    """how far the 100 ms loudness climbs above its lowest point so far, after the first `skip` s (within 40 dB of its peak),
    over the windows that end by `until` s: while the held input still sounds. (The input then stops dead, and an amp's
    coupling capacitors settling in the silence that follows, 30-40 dB under the note, is not a swell: added for the UH-20,
    whose high-gain settings at Sag 0 measured 1.1-1.2 dB there, and nothing while the notes were held.)"""
    w = SR // 10; h = SR // 100; n = (len(y) - w) // h
    m = np.array([10 * np.log10(np.mean(y[i * h:i * h + w] ** 2) + 1e-20) for i in range(n)])
    lo, r = 1e9, 0.0
    for i, v in enumerate(m):
        if i * h / SR < skip or (until is not None and (i * h + w) / SR > until) or v < m.max() - 40: continue
        lo = min(lo, v); r = max(r, v - lo)
    return r

def t_pump(amp, R, pool, quick, di):
    print("pump: held notes never swell back (speaker signal, cab off)")
    grid = amp.s.get("pump_grid")
    if grid:
        import itertools
        ks = list(grid); cases = [(", ".join(f"{k} {v}" for k, v in zip(ks, vs)), dict(zip(ks, vs))) for vs in itertools.product(*(grid[k] for k in ks))]
    else: cases = hot_corners(amp)
    sigs = {"chord": held_chord(), "note": held_note()}
    for nm, x in sigs.items():
        r_in = rise_db(x); R.check("pump", f"input {nm}", r_in < 0.5, f"the test signal itself rises {r_in:.2f} dB (must be under 0.5)")
    # (2026-11-28) relative to the stiff supply: a test chord whose strings interfere can rise on its own through a distorting
    # amp (2.3-2.7 dB on a stiff Rindu at Volume 7, Master 6-10, where the single note reads 0.05 dB), so a supply knob
    # (pump_supply_knob, default "sag") is judged by what it adds: its rise minus the rise of the same setting with the knob
    # at 0 must stay within 1 dB. At 0 (or on an amp with no such knob) the absolute rule stays, against the dry input's own rise (the held note: see below).
    sk = amp.s.get("pump_supply_knob", "sag"); has = sk in amp.s["knobs"]
    base0 = lambda k: dict(k, **{sk: 0}) if has else dict(k)
    keys = {}
    for c in cases:
        for kn in (c[1], base0(c[1])):
            for s in sigs: keys[(tuple(sorted(kn.items())), s)] = (kn, s)
    res = dict(pool.map(lambda kv: (kv[0], rise_db(amp.render(sigs[kv[1][1]], kv[1][0], cab=False))), keys.items()))
    r_in = {nm: rise_db(x) for nm, x in sigs.items()}
    for c in cases:
        k = tuple(sorted(c[1].items())); k0 = tuple(sorted(base0(c[1]).items()))
        stiff = (not has) or dict(base := {**amp.s.get("fixed", {}), **amp.s["base"], **c[1]}).get(sk, 0) < 0.05
        if stiff:
            # the held note against the dry note. The chord is left out of the absolute rule: a plucked string's period is
            # its delay plus half a sample, so no three strings can be in exact ratio, and a distorting stiff amp turns their
            # slow drift into level (Rindu at Volume 7, Sag 0: 1.2 dB on the chord, 0.05 on the note). Chords at a stiff
            # setting are pump_fx's (steady sines in exact ratios).
            worst = res[(k, 'note')] - r_in['note']
            R.check("pump", c[0], worst <= 1.0, f"the held note rises {worst:.2f} dB more than the dry note after 150 ms ({res[(k, 'note')]:.2f} vs "
                    f"{r_in['note']:.2f}; limit 1.0); the chord {res[(k, 'chord')]:.2f} dB, for the relative rule")
        else:
            d = {s: res[(k, s)] - res[(k0, s)] for s in sigs}; worst = max(d.values())
            R.check("pump", c[0], worst <= 1.0, f"{sk} adds {worst:.2f} dB of rise over {sk} 0 after 150 ms (chord {res[(k, 'chord')]:.2f} vs {res[(k0, 'chord')]:.2f}, "
                    f"note {res[(k, 'note')]:.2f} vs {res[(k0, 'note')]:.2f}; limit 1.0)")

def t_range(amp, R, pool, quick, di):
    rk = amp.s.get("range_knobs", {})
    if not rk: return
    print("range: each character knob makes a large difference across its travel where it works")
    ctxname = lambda c: ", ".join(f"{k} {v}" for k, v in c.items()) or "base"
    for knob, sp in rk.items():
        meas = sp.get("measure", "saturation"); ctxs = sp.get("contexts", [{}])
        if meas == "saturation":
            steps = sp.get("steps", [0, 2.5, 5, 7.5, 10]); f = 196; lvl = sp.get("level", 0.1); soft = sp.get("soft", 0.01)
            jobs = [(i, v, a) for i in range(len(ctxs)) for v in steps for a in sorted({lvl, soft, 10 * soft})]
            res = dict(pool.map(lambda j: ((j[0], j[1], j[2]), amp.render(sine(f, j[2]), dict(ctxs[j[0]], **{knob: j[1]}), cab=False)), jobs))
            for i, c in enumerate(ctxs):
                dist = [harmonic_shares(res[(i, v, lvl)], f)[0] for v in steps]
                comp = [20 - (fund_db(res[(i, v, 10 * soft)], f) - fund_db(res[(i, v, soft)], f)) for v in steps]
                dd, dc = dist[-1] - dist[0], comp[-1] - comp[0]
                back = [f"{nm} falls {a - b:.1f} dB from {knob} {steps[k]} to {steps[k + 1]}" for nm, xs in (("distortion", dist), ("compression", comp))
                        for k, (a, b) in enumerate(zip(xs, xs[1:])) if b < a - 1.0]
                ok = dd >= sp.get("min_distortion_db", 2.0) and dc >= sp.get("min_compression_db", 4.0) and not back
                R.check("range", f"{knob} ({ctxname(c)})", ok, f"distortion {dist[0]:.1f} -> {dist[-1]:.1f} dB re fundamental ({dd:+.1f}, min "
                        f"{sp.get('min_distortion_db', 2.0):+.0f}), compression {comp[0]:.1f} -> {comp[-1]:.1f} dB ({dc:+.1f}, min "
                        f"{sp.get('min_compression_db', 4.0):+.0f})" + ("; " + "; ".join(back) if back else ""))
        elif meas == "supply":
            ch = held_chord(); sl = sp.get("soft_level", 0.03); steps = sp.get("steps", [0, 5, 10])
            jobs = [(i, v, w) for i in range(len(ctxs)) for v in steps for w in ("di", "chord", "soft")]
            def rend(j):
                i, v, w = j; k = dict(ctxs[i], **{knob: v})
                return j, (amp.render(di, k) if w == "di" else amp.render(ch, k, cab=False) if w == "chord" else amp.render(sine(196, sl), k, cab=False))
            res = dict(pool.map(rend, jobs))
            for i, c in enumerate(ctxs):
                d0, d5, d10 = (harmonic_shares(res[(i, v, "soft")], 196)[0] for v in steps)
                lv = [loud_level_median(res[(i, v, "di")]) for v in steps]
                tl = [tail_slope(res[(i, v, "chord")]) for v in steps]
                drop = lv[0] - lv[-1]; ok = (d10 - d0 >= sp.get("min_soft_distortion_db", 3.0) and d5 - d0 >= sp.get("min_half_distortion_db", 2.0)
                       and sp.get("min_level_drop_db", 0.5) <= drop <= sp.get("max_level_drop_db", 3.0) and tl[-1] >= tl[0] - 0.05)
                R.check("range", f"{knob} ({ctxname(c)})", ok, f"soft-picking distortion {d0:.1f} / {d5:.1f} / {d10:.1f} dB re fundamental at "
                        f"{knob} {steps[0]} / {steps[1]} / {steps[2]} (min +{sp.get('min_soft_distortion_db', 3.0):.0f} at 10, +{sp.get('min_half_distortion_db', 2.0):.0f} at 5); "
                        f"steady level {-drop:+.1f} dB (between -{sp.get('max_level_drop_db', 3.0)} and -{sp.get('min_level_drop_db', 0.5)}); "
                        f"held-chord tail {tl[0]:.2f} -> {tl[-1]:.2f} dB/s (may not decay faster)")
        else: R.check("range", knob, False, f"unknown measure {meas!r}")

TESTS = {"stability": t_stability, "sweep": t_sweep, "touch": t_touch, "aliasing": t_alias, "continuity": t_continuity,
         "alive": t_alive, "rates": t_rates, "channels": t_channels, "pump": t_pump, "range": t_range}
NEEDS_DI = {"sweep", "continuity", "alive", "rates", "channels", "pump", "range"}

# ================================================================ Rindu's additions (vendored from rindu/tools since 2.2)
# the pedal in front (t_pedal). Two-note chords, each note a steady integer-Hz sine, so in a 1 s window every harmonic of either
# note lands on a multiple of its frequency and every intermodulation product (m f1 +/- n f2) on some other bin: their share
# of the output, 20 Hz - 8 kHz, is how much the chord turns to mush. Calibration (Rindu 2.2): the amp alone -46 dB, a
# moderate overdrive about -20 dB, a fuzz on 10 with the amp's own gain on 10 about -10 dB.
PEDAL = {
    "dyn_amp_db": 10.0,         # the amp alone (drive 0): output hard (0.2) minus soft (0.03) picking, 16.5 dB apart in
    "dyn_pedal_db": 6.0,        # the same with the pedal at a sensible setting: not squashed to a wall
    "touch_db": 3.0,            # distortion falls by this much from hard to soft picking, pedal + amp
    "imd_db": -14.0,            # intermodulation share of two-note chords (low 100 + 126 Hz, middle 200 + 251 Hz), at 0.12 each
    "level_lo_db": -6.0,        # loudness against the amp alone at the pedal's default level
    "level_hi_db": 9.0,
}

def imd_share(y, f1, f2, sr=SR):
    """share (dB) of a steady two-tone output, 20 Hz - 8 kHz, that is neither note nor a harmonic of either"""
    seg = y[sr:2 * sr]; seg = seg - seg.mean(); Y = np.abs(np.fft.rfft(seg)) ** 2; k = np.arange(len(Y))
    use = (k >= 20) & (k <= 8000); harm = (k % f1 == 0) | (k % f2 == 0)
    return db(Y[use & ~harm].sum() / Y[use].sum())

def two_tone(f1, f2, a, dur=2.0):
    t = np.arange(int(dur * SR)) / SR
    return a * (np.sin(2 * np.pi * f1 * t) + np.sin(2 * np.pi * f2 * t)) * np.minimum(1, t / 0.02)

def t_pedal(amp, R, pool, quick, di):
    ped = amp.s.get("pedal")
    if not ped: return
    print("pedal: switched out at 0, the amp a pedal platform; at sensible settings touch, dynamics, chords and level hold")
    dk, others = ped["drive"], ped.get("others", {})
    ctxs = [("base", {})] + [(c["name"], c["knobs"]) for c in ped.get("contexts", [])]   # the amp's clean settings: a platform
    sens = ped["sensible"]
    # 1. drive 0 is out, whatever the pedal's other knobs say
    for n, k in ctxs:
        a0, a1 = pool.map(lambda kn: amp.render(di[:int(6 * SR)], kn, keep_channels=True), (k, dict(k, **{dk: 0}, **others)))
        d = float(np.max(np.abs(a0 - a1)))
        R.check("pedal", f"{n}: drive 0 switches the pedal out", d == 0, f"largest difference {d:.2g} with {others}")
    def dyn_touch(kn):
        res = {}
        for f in (110, 196):
            for a in (0.03, 0.2):
                y = amp.render(sine(f, a), kn); s = y[int(0.6 * SR):int(1.6 * SR)]
                res[(f, a)] = (harmonic_shares(y, f)[0], 10 * np.log10(np.mean(s ** 2) + 1e-30))
        dyn = min(res[(f, 0.2)][1] - res[(f, 0.03)][1] for f in (110, 196))
        clean = min(res[(f, 0.2)][0] - res[(f, 0.03)][0] for f in (110, 196))
        return dyn, clean
    def chords(kn):
        return max(imd_share(amp.render(two_tone(f1, f2, 0.12), kn), f1, f2) for f1, f2 in ((100, 126), (200, 251)))
    # 2. the amp alone keeps its dynamics (touch is the touch check's)
    for (n, k), (dyn, clean) in zip(ctxs, pool.map(lambda c: dyn_touch(dict(c[1], **{dk: 0})), ctxs)):
        R.check("pedal", f"{n}, drive 0: dynamics", dyn >= PEDAL["dyn_amp_db"], f"hard minus soft picking {dyn:.1f} dB out for 16.5 dB in (min {PEDAL['dyn_amp_db']})")
    # 3. sensible settings
    cases = [(cn, ck, sk) for cn, ck in ctxs for sk in sens]
    lv = lambda kn: loud_level(amp.render(di, kn))
    res = list(pool.map(lambda c: (dyn_touch(dict(c[1], **c[2])), chords(dict(c[1], **c[2])), lv(dict(c[1], **c[2])), lv(dict(c[1], **{dk: 0}))), cases))
    for (cn, ck, sk), ((dyn, clean), imd, l1, l0) in zip(cases, res):
        bad = []
        if clean < PEDAL["touch_db"]: bad.append(f"cleans up only {clean:.1f} dB")
        if dyn < PEDAL["dyn_pedal_db"]: bad.append(f"dynamics {dyn:.1f} dB")
        if imd > PEDAL["imd_db"]: bad.append(f"chords {imd:.1f} dB intermodulation")
        if not PEDAL["level_lo_db"] <= l1 - l0 <= PEDAL["level_hi_db"]: bad.append(f"loudness {l1 - l0:+.1f} dB")
        R.check("pedal", f"{cn}, {', '.join(f'{a} {b}' for a, b in sk.items())}", not bad, "; ".join(bad) if bad else
                f"cleans up {clean:.1f} dB, dynamics {dyn:.1f} dB, chords {imd:.1f} dB intermodulation, loudness {l1 - l0:+.1f} dB")
    # 4. the drive knob 0..10 at each blend: blocking, level collapse, crest (the sweep check; hiss as WARN)
    ex = env_db(di); quiet = ex < np.percentile(ex, 8)
    steps = [0, 2, 4, 6, 8, 10] if quick else list(range(11))
    for bl in ped.get("sweep_blends", [{}]):
        ys = list(pool.map(lambda v: amp.render(di, dict(bl, **{dk: v})), steps))
        prev = None; best = -1e9; msgs = []; warns = []
        for v, y in zip(steps, ys):
            e = env_db(y); loud = e > e.max() - 15; lvl = np.mean(e[loud]); crest = 20 * np.log10(np.abs(y).max() / np.sqrt(np.mean(y ** 2)))
            bad = []
            if prev is not None:
                d = (e - prev)[loud] < -6
                runs = np.diff(np.flatnonzero(np.diff(np.concatenate([[0], d.astype(int), [0]]))))[::2] if d.any() else [0]
                if d.mean() > LIMITS["dropout_frac"] or max(runs) * FL / SR * 1000 >= LIMITS["dropout_event_ms"]: bad.append(f"dropouts {d.mean() * 100:.1f}%")
                if v >= 4 and pv >= 4 and crest > pcrest + LIMITS["crest_rise_db"]: bad.append(f"crest rose {crest - pcrest:.1f} dB")
            if v >= 2 and lvl < best - LIMITS["level_dip_db"]: bad.append(f"level fell {best - lvl:.1f} dB")
            noise = np.mean(e[quiet]) - lvl
            if noise > LIMITS["noise_db"]: warns.append(f"{dk}={v}: {noise:.0f} dB")
            if bad: msgs.append(f"{dk}={v}: " + ", ".join(bad))
            if v >= 2: best = max(best, lvl)
            prev = e; pcrest = crest; pv = v
        name = f"{dk} 0..10" + (f" ({', '.join(f'{a} {b}' for a, b in bl.items())})" if bl else "")
        if warns: R.check("pedal", name + " noise", False, "between-note hiss close to the playing: " + ", ".join(warns), warn_only=True)
        R.check("pedal", name, not msgs, "; ".join(msgs) if msgs else "no blocking, no level collapse")


# ---------------------------------------------------------------- pumping (added 2026-11-28)
def held_tones(a, decay=None, dur=2.5, f0=82.5):
    """a power chord of steady sines in exact ratios (f0, 3/2 f0, 2 f0: the output is periodic, so a distorting amp adds no
    beating of its own), each a peak of a, picked: twice as loud at the onset, settling within about 30 ms, then flat (decay
    None) or dying away with time constant decay (s); then 0.3 s of silence"""
    t = np.arange(int(dur * SR)) / SR
    env = a * (1 + np.exp(-t / 0.03)) * (np.exp(-t / decay) if decay else 1) * np.minimum(1, t / 0.002)
    x = env * sum(np.sin(2 * np.pi * f * t) for f in (f0, 1.5 * f0, 2 * f0))
    return np.concatenate([x, np.zeros(int(0.3 * SR))])

def momentary_db(y, win=0.1, hop=0.01):
    n, h = int(win * SR), int(hop * SR)
    c = np.concatenate([[0], np.cumsum(y.astype(float) ** 2)])
    i = np.arange(0, len(y) - n, h); return 10 * np.log10((c[i + n] - c[i]) / n + 1e-20)

def pump_rise(y, t0=0.15, until=2.5):
    """the largest rise of the 100 ms momentary level (hop 10 ms) above its lowest point so far, from t0 on: a held note's
    output must not swell back"""
    L = momentary_db(y); t = np.arange(len(L)) * 0.01; m = (t >= t0) & (t + 0.1 <= until)
    L = L[m]; k = int(np.argmax(L - np.minimum.accumulate(L))); return float((L - np.minimum.accumulate(L))[k]), float(t[m][k])

def t_pump_fx(amp, R, pool, quick):
    """no pumping: on a held chord (flat or decaying input, with a pick attack) the output's momentary level (100 ms windows)
    must not rise by more than pump_db after the first 150 ms, at any setting of the spec's pumping grid (default: Sag and
    Master 0..10 where the amp has them), cab off (the cab alone makes even a stiff amp read 1.5-2 dB as the harmonics move
    through its peaks), each channel on its own, with the effects off and on. With effects in, the level moves by design (a
    chorus sweeps its comb through the chord's harmonics, a repeat or a reverb's build-up arrives), so there the check is
    on what the grid adds, on the flat chord: the rise at each setting minus the rise at the same setting with the grid's
    first knob at its first value (Sag 0) may not exceed pump_db; the effect's own rise is reported."""
    sp = amp.s.get("pump_fx", {}); ks = amp.s["knobs"]
    grid = sp.get("grid") or {k: [0, 2.5, 5, 7.5, 10] for k in ("sag", "master") if k in ks}
    if not grid or not (sp or amp.s.get("fx_knobs")): return
    print("pump_fx: a held chord's output does not swell back (cab off, each channel, effects off and on)")
    if quick: grid = {k: [v[0], v[len(v) // 2], v[-1]] for k, v in grid.items()}
    ctxs = sp.get("contexts") or [{}] + [{g: 10} for g in amp.s["gain_knobs"] if g not in grid]
    fxc = amp.s.get("fx_context", {}); fxk = [f for f in amp.s.get("fx_knobs", []) if f not in amp.s.get("fx_dynamic", [])]
    fxs = [{}] + (sp.get("fx") or ([dict({k: v for f in fxk for k, v in fxc.get(f, {}).items()}, **{f: 5 for f in fxk})] if fxk else []))   # default: every effect at 5
    import itertools
    names = list(grid); pts = [dict(zip(names, v)) for v in itertools.product(*[grid[k] for k in names])]
    sigs = {(lvl, dec): held_tones(a, dec) for lvl, a in (("hard", 0.15), ("medium", 0.05)) for dec in (None, 1.2)}
    key = lambda p: tuple(sorted(p.items()))
    jobs = [(ci, fi, key(p), sk) for ci in range(len(ctxs)) for fi in range(len(fxs)) for p in pts for sk in sigs if not (fi and sk[1])]
    def run(j):
        ci, fi, p, sk = j; y = amp.render(sigs[sk], dict(ctxs[ci], **fxs[fi], **dict(p)), cab=False, keep_channels=True)
        return j, [pump_rise(y[:, c]) for c in range(y.shape[1])]
    rises = dict(pool.map(run, jobs))
    k0 = names[0]; v0 = grid[k0][0]
    for ci, c in enumerate(ctxs):
        for fi, fx in enumerate(fxs):
            worst = (-1e9, "", 0.0); own = 0.0
            for p in pts:
                for sk in sigs:
                    if fx and sk[1] is not None: continue   # with effects in, the flat chord only (a dying chord's echoes and
                    # reverb rise over it by design, and by how much depends on the dry's decay, which Sag rightly changes)
                    r = rises[(ci, fi, key(p), sk)]; r0 = rises[(ci, fi, key(dict(p, **{k0: v0})), sk)]
                    for chn, (rise, at) in enumerate(r):
                        v = rise if not fx else rise - r0[chn][0]
                        if fx: own = max(own, r0[chn][0])
                        if v > worst[0]: worst = (v, f"{', '.join(f'{a} {b}' for a, b in p.items())}, {sk[0]} {'flat' if sk[1] is None else 'decaying'}, channel {chn + 1}", at)
            nm = (", ".join(f"{k} {v}" for k, v in c.items()) or "base") + ("" if not fx else " + " + ", ".join(f"{k} {v}" for k, v in fx.items()))
            what = "largest rise" if not fx else f"largest rise beyond {k0} {v0}'s"
            R.check("pump_fx", nm, worst[0] <= LIMITS["pump_db"], f"{what} {worst[0]:.2f} dB (limit {LIMITS['pump_db']}) at {worst[2]:.2f} s, {worst[1]}"
                    + (f"; the effects' own rise at {k0} {v0}: up to {own:.1f} dB" if fx else ""))

def t_range_limits(amp, R, pool, quick, di):
    """the range check, with per-context limits: a context in range_knobs may carry "_limits" ({field: value}, any of the
    knob's own fields), e.g. a Clip held to its compression at a Volume where the amp already clips hard. Contexts are grouped
    by their limits and each group goes through t_range as its own spec, so t_range itself is unchanged."""
    rk = amp.s.get("range_knobs", {})
    if not any("_limits" in c for sp in rk.values() for c in sp.get("contexts", [])): return t_range(amp, R, pool, quick, di)
    import copy
    for knob, sp in rk.items():
        groups = {}
        for c in sp.get("contexts", [{}]):
            lim = c.get("_limits", {}); groups.setdefault(json.dumps(lim, sort_keys=True), (lim, []))[1].append({k: v for k, v in c.items() if k != "_limits"})
        for lim, cs in groups.values():
            a2 = copy.copy(amp); a2.s = dict(amp.s, range_knobs={knob: dict(sp, **lim, contexts=cs)}); t_range(a2, R, pool, quick, di)

# ================================================================ checks against slip-throughs (added 2026-11-28, Rindu 2.2)
# Each was written against a fault that once shipped or nearly did: UH-20 Drive 10 blocking, Rindu Torn chime fuzz with no
# clean-up, Hanwell's reverb collapsing one channel, mislabeled and too-quiet samples, an inert Clip and Sag, a pumping Sag,
# the cab's top octave off by 1 dB. They are additive: an amp whose spec or renderer lacks what a check needs skips it and
# says why (a skipped check is reported as WARN "[not covered]", so the gap stays visible).
#
# Spec fields they read (all optional):
#   knob_ranges        {knob: [lo, hi]} for knobs that are not 0..10 (e.g. an echo time in ms)
#   fuzz_settings      how many random settings (default 300; --quick 60)
#   mute_knobs         knobs whose low end silences the amp by design (default: the gain_knobs); a setting with one of them
#                      under 1 is not required to make sound. {knob: {other: min}} limits that to when another is up.
#   sustain_by_design  [{knob: min, ...}]: settings that may ring on after the input stops (e.g. echo repeats at their top);
#                      documented here, they must still stay bounded and may not grow
#   automation         true when the renderer takes key@seconds=value knob moves (the knob-move click check)
#   presets_cli        true when `cli --presets` prints the factory presets as JSON (every preset is then rendered and checked)
#   fx_max             [{name, knobs, tail_s, sustain}] effects at their extremes (default: every fx knob and its context at 10)
#   stereo_fx          [{name, knobs}] stereo effects for the mono check (default: each fx_knob at 3, 6 and 10 with its context)
def t_tone(amp, R, pool, quick, di):
    """(added 2026-11-28) tone knobs judged by the spectrum's shape, not its level: each knob in tone_knobs (default: every knob
    that is not a gain or range knob) at 0, 2.5, 5, 7.5 and 10, on the guitar DI with the cab on, at base and each of
    tone_contexts. Each render's third-octave levels (60 Hz - 10 kHz) less their mean is its shape. From 0 to 10 the shape must
    move by tone_min_db somewhere (FAIL: a near-inert tone knob; alive only asks 1 dB, and level alone misses a knob that tilts
    the spectrum without changing the loudness, or one whose only effect is a cliff at the end); a quarter of the travel that
    moves it by under tone_dead_db everywhere is a dead stretch (WARN)."""
    # (a supply knob is not a tone knob: "sag" is left out of the default, as are gain and range knobs)
    tk = amp.s.get("tone_knobs") or [k for k in amp.s["knobs"] if k not in amp.s["gain_knobs"] and k not in amp.s.get("range_knobs", {}) and k != "sag"]
    if not tk: return
    print("tone: every tone knob moves the spectrum's shape across its travel")
    ctxs = [{}] + amp.s.get("tone_contexts", []); clip = di[:int(9 * SR)]; steps = [0, 2.5, 5, 7.5, 10]
    cs = third_octaves(clip)[0]; band = (cs >= 60) & (cs <= 10000)
    def shape(j):
        k, ci, v = j; ac = amp.s.get("alive_context", {}).get(k, {})   # a knob that only acts with another set (alive_context)
        b = third_octaves(amp.render(clip, dict(ctxs[ci], **ac, **{k: v})))[1][band]; return j, b - b.mean()
    res = dict(pool.map(shape, [(k, ci, v) for k in tk for ci in range(len(ctxs)) for v in steps]))
    for k in tk:
        for ci, c in enumerate(ctxs):
            sh = [res[(k, ci, v)] for v in steps]; tot = float(np.max(np.abs(sh[-1] - sh[0])))
            q = [float(np.max(np.abs(b - a))) for a, b in zip(sh, sh[1:])]
            nm = f"{k} ({', '.join(f'{a} {b}' for a, b in c.items()) or 'base'})"
            R.check("tone", nm, tot >= LIMITS["tone_min_db"], f"shape moves {tot:.1f} dB from 0 to 10 (min {LIMITS['tone_min_db']}); by quarter: "
                    + ", ".join(f"{x:.1f}" for x in q))
            dead = [f"{steps[i]}-{steps[i + 1]}" for i, x in enumerate(q) if x < LIMITS["tone_dead_db"]]
            if dead and tot >= LIMITS["tone_min_db"]:
                R.check("tone", nm + " dead stretch", False, f"{', '.join(dead)} moves the shape under {LIMITS['tone_dead_db']} dB", warn_only=True)

LIMITS.update({
    "pump_db": 1.0,               # t_pump_fx: a held chord may not rise more than this after 150 ms
    "fuzz_dc_dbfs": -40.0,        # DC while playing and in the tail
    "fuzz_tail_fall_db": 1.0,     # the tail must fall at least this much from its first second to its last (unless sustain_by_design)
    "fuzz_tail_grow_db": 0.5,     # and may never grow by more than this
    "fuzz_bound_db": 12.0,        # the loudest 10 ms in the tail may not exceed the loudest while playing by more than this
    "fuzz_silent_dbfs": -75.0,    # rms while playing below this = silent (only allowed with a mute knob down)
    "fuzz_block_db": 12.0,        # a dip of the output this far below its last 50 ms, not in the input, is blocking
    "fuzz_block_ms": 20.0,        # ... lasting at least this long
    "fuzz_alias_db": -40.0,       # aliasing at random settings, effects off (the hot corners are held to alias_db)
    "cpu_tail_ratio": 2.0,        # a silent tail may cost at most this many times the playing (denormals)
    "click_ratio": 3.0,           # largest sample step in the 20 ms after a knob move over the largest before and after it
    "mono_loss_db": -3.0,         # mono sum (L+R)/2 against the channels' average power, stereo effects
    "mono_comb_db": -6.0,         # worst third octave (100 Hz - 8 kHz) of the mono sum against the channels' average
    "fxmax_peak_dbfs": 6.0,       # effects at their extremes: the output's peak stays under this
    "preset_level_db": 9.0,       # every preset's loudness within this of the presets' median
    "preset_peak_dbfs": -1.0,     # and its peak under this (the plug-in's output into a host)
    "tone_min_db": 3.0,           # a tone knob 0 -> 10 moves the spectrum's shape this much somewhere (t_tone)
    "tone_dead_db": 0.5,          # a quarter of its travel moving it less everywhere is a dead stretch (WARN)
})

def all_knobs(amp):
    seen = []
    for k in amp.s["knobs"] + amp.s.get("fx_knobs", []) + amp.s.get("stability_knobs", []):
        if k not in seen: seen.append(k)
    return seen

def knob_value(amp, k, u):   # u in 0..1 -> the knob's own range
    lo, hi = amp.s.get("knob_ranges", {}).get(k, [0, 10]); return round(lo + (hi - lo) * u, 1)

def random_settings(amp, n, seed=2026):
    """n seeded random settings of every knob (effects and pedal included), extremes over-weighted: each knob is at its
    bottom with probability 0.3, its top 0.3, else uniform"""
    rng = np.random.default_rng(seed); ks = all_knobs(amp); out = []
    for _ in range(n):
        s = {}
        for k in ks:
            r = rng.uniform(); s[k] = knob_value(amp, k, 0.0 if r < 0.3 else 1.0 if r < 0.6 else float(rng.uniform()))
        out.append(s)
    return out

def matches(kn, conds):
    return any(all(kn.get(k, 0) >= v for k, v in c.items()) for c in conds)

def muted(amp, kn):
    mk = amp.s.get("mute_knobs", amp.s["gain_knobs"]); base = dict(amp.s.get("fixed", {}), **amp.s["base"])
    if isinstance(mk, dict):
        return any(dict(base, **kn).get(k, 10) < 1 and all(dict(base, **kn).get(o, 0) >= m for o, m in need.items()) for k, need in mk.items())
    return any(dict(base, **kn).get(k, 10) < 1 for k in mk)

def fuzz_signal():
    """4 s of playing from the guitar DI (single notes, a gap, power chords) then 4 s of silence"""
    x = guitar_di(seed=3)[:int(4 * SR)].copy(); x[-int(0.01 * SR):] *= np.linspace(1, 0, int(0.01 * SR))
    return np.concatenate([x, np.zeros(4 * SR)])

def blocking_dips(y, x, loud):
    """output frames (10 ms) that fall fuzz_block_db under the output's own last 50 ms while the input did not fall, in runs:
    the longest run in ms"""
    ey, ex = env_db(y), env_db(x); m = min(len(ey), len(ex)); ey, ex = ey[:m], ex[:m]
    bad = np.zeros(m, bool)
    for i in range(5, m):
        if not loud[i]: continue
        dy = ey[i] - ey[i - 5:i].max(); dx = ex[i] - ex[i - 5:i].max()
        bad[i] = dy - min(dx, 0) < -LIMITS["fuzz_block_db"]
    runs = np.diff(np.flatnonzero(np.diff(np.concatenate([[0], bad.astype(int), [0]]))))[::2] if bad.any() else [0]
    return max(runs) * FL / SR * 1000

def fuzz_one(amp, kn, x, fx_off):
    """every per-setting check on one random setting; returns a list of problems"""
    bad = []; y = amp.render(x, kn, keep_channels=True); n_play = int(4 * SR)
    if not np.all(np.isfinite(y)): return ["NaN/Inf in the output"], -200.0
    mutes = muted(amp, kn); sus = matches(kn, amp.s.get("sustain_by_design", []))
    ex = env_db(x); loud = ex > ex.max() - 30
    for c in range(y.shape[1]):
        yc = y[:, c]; play, tail = yc[:n_play], yc[n_play:]
        rp = db(np.mean(play ** 2)); dc = 20 * np.log10(abs(yc.mean()) + 1e-12)
        if dc > LIMITS["fuzz_dc_dbfs"] and rp > -60: bad.append(f"ch{c + 1} DC {dc:.0f} dBFS")
        if rp < LIMITS["fuzz_silent_dbfs"] and not mutes: bad.append(f"ch{c + 1} silent while playing ({rp:.0f} dBFS)")
        t1, tN = db(np.mean(tail[:SR] ** 2)), db(np.mean(tail[-SR:] ** 2))
        pk_play = 20 * np.log10(np.abs(play).max() + 1e-12); pk_tail = 20 * np.log10(np.abs(tail).max() + 1e-12)
        if tN > -70 and tN > t1 + LIMITS["fuzz_tail_grow_db"]: bad.append(f"ch{c + 1} tail grows {t1:.0f} -> {tN:.0f} dBFS (runaway)")
        elif tN > -70 and not sus and tN > t1 - LIMITS["fuzz_tail_fall_db"]: bad.append(f"ch{c + 1} tail does not die away ({t1:.0f} -> {tN:.0f} dBFS: self-oscillation?)")
        if pk_tail > pk_play + LIMITS["fuzz_bound_db"] and pk_tail > -40: bad.append(f"ch{c + 1} tail peak {pk_tail:.0f} dBFS over the playing's {pk_play:.0f}")
        if not mutes and not any(kn.get(f, 0) > 0.05 for f in amp.s.get("fx_dynamic", [])) and rp > -60:
            ms = blocking_dips(play, x[:n_play], loud[:len(env_db(play))])
            if ms >= LIMITS["fuzz_block_ms"]: bad.append(f"ch{c + 1} blocking: the output drops out for {ms:.0f} ms")
    dyn = any(kn.get(f, 0) > 0.05 for f in amp.s.get("fx_dynamic", []))   # a swell empties the dry at each onset: the echoes' sides differ by design
    if y.shape[1] == 2 and not mutes and not dyn:
        el, er = env_db(y[:n_play, 0]), env_db(y[:n_play, 1]); m = min(len(el), len(loud)); act = loud[:m]
        gap = np.abs(el[:m] - er[:m])[act & (np.maximum(el[:m], er[:m]) > -80)]
        if len(gap) and np.mean(gap > 20) > LIMITS["dropout_frac"]: bad.append(f"one channel collapses (channels > 20 dB apart on {np.mean(gap > 20) * 100:.1f}% of the playing)")
    # aliasing, effects off: a top note at hard picking (reported apart: see t_fuzz)
    alias = harmonic_shares(amp.render(sine(1318, 0.2), dict(kn, **fx_off)), 1318)[1] if not mutes else -200.0
    return bad, alias

def t_fuzz(amp, R, pool, quick):
    n = 60 if quick else amp.s.get("fuzz_settings", 300)
    print(f"fuzz: {n} seeded random settings of every knob, extremes over-weighted (NaN, DC, runaway, silence, one channel, aliasing, blocking)")
    sets = random_settings(amp, n); x = fuzz_signal()
    fx_off = {f: 0 for f in amp.s.get("fx_knobs", [])}
    res = list(pool.map(lambda kn: (kn, fuzz_one(amp, kn, x, fx_off)), sets))
    bad = [(i, kn, b) for i, (kn, (b, _)) in enumerate(res) if b]
    for i, kn, b in bad[:25]:
        R.check("fuzz", f"random setting {i}", False, "; ".join(b) + "  [" + " ".join(f"{k}={v}" for k, v in kn.items()) + "]")
    R.check("fuzz", f"{n} random settings", not bad, f"{len(bad)} of {n} settings with a problem" + (" (first 25 listed)" if len(bad) > 25 else ""))
    # aliasing at random extremes: WARN, not FAIL. The hot corners and presets are held to alias_db (-50 dB, FAIL); random
    # settings reach combinations past every corner (a boost at full level into a cranked, bright amp), where an engine's
    # fixed oversampling shows. Listed so the worst stay visible: above fuzz_alias_db is reported.
    al = sorted(((a, i, kn) for i, (kn, (_, a)) in enumerate(res)), key=lambda t: -t[0])
    over = [t for t in al if t[0] > LIMITS["fuzz_alias_db"]]
    R.check("fuzz", f"{n} random settings: aliasing", not over, (f"{len(over)} above {LIMITS['fuzz_alias_db']} dB at 1318 Hz, worst " + "; ".join(
            f"{a:.0f} dB [" + " ".join(f"{k}={v}" for k, v in kn.items() if v) + "]" for a, i, kn in over[:3])) if over else f"worst {al[0][0]:.0f} dB at 1318 Hz (warn above {LIMITS['fuzz_alias_db']})", warn_only=True)

def t_cpu(amp, R, pool, quick):
    """denormals: a decaying tail into long silence may not cost more than cpu_tail_ratio times as much as playing (render
    time of 20 s of silence after a burst against 20 s more of playing, at the corners and a few random settings; run one at
    a time so the timings are fair)"""
    print("cpu: silence after the playing costs no more than playing (denormals)")
    sets = [("all 10", {k: knob_value(amp, k, 1.0) for k in all_knobs(amp)}), ("base", {})] + [(f"random {i}", kn) for i, kn in enumerate(random_settings(amp, 4 if quick else 10, seed=11))]
    di = guitar_di(seed=4); play = di[:int(2 * SR)]; loop = np.concatenate([play] * 11)
    def timed(x, kn):
        t0 = time.perf_counter(); amp.render(x, kn); return time.perf_counter() - t0
    for name, kn in sets:
        # best of three of each (a busy machine only ever slows a render down), and a floor of 30 ms per second, so the
        # scheduler's noise between two fast renders can't read as a denormal slow-down (one did reach 1.96x under load)
        a = min(timed(play, kn) for _ in range(3)); b = min(timed(np.concatenate([play, np.zeros(20 * SR)]), kn) for _ in range(3)); c = min(timed(loop, kn) for _ in range(3))
        tail, more = (b - a) / 20, (c - a) / 20
        R.check("cpu", name, tail <= LIMITS["cpu_tail_ratio"] * max(more, 1e-3) or tail - more < 0.03, f"a second of silence costs {tail * 1000:.0f} ms, a second of playing {more * 1000:.0f} ms (limit x{LIMITS['cpu_tail_ratio']}, or within 30 ms)")

def max_step(y): return float(np.max(np.abs(np.diff(y)))) if len(y) > 1 else 0.0

def t_clicks(amp, R, pool, quick):
    """a knob moved while a chord rings may not click: the largest sample-to-sample step in the 20 ms after the move over the
    largest in the 0.5 s before it and in 50-300 ms after it, each channel (needs the renderer's key@seconds=value moves: spec
    automation)"""
    if not amp.s.get("automation"):
        R.check("clicks", "knob moves", False, "[not covered] the renderer takes no knob moves (spec automation)", warn_only=True); return
    n = 40 if quick else 200
    print(f"clicks: {n} random knob moves while a chord rings (each from one random setting to another value)")
    rng = np.random.default_rng(31); sets = random_settings(amp, n, seed=32); ks = all_knobs(amp)
    t = np.arange(int(2.0 * SR)) / SR; x = 0.08 * (np.sin(2 * np.pi * 196 * t) + np.sin(2 * np.pi * 294 * t)) * np.minimum(1, t / 0.05)
    jobs = []
    for i, kn in enumerate(sets):
        k = ks[rng.integers(len(ks))]; v = knob_value(amp, k, float(rng.choice([0.0, 1.0, rng.uniform()])))
        jobs.append((i, kn, k, v))
    def run(j):
        i, kn, k, v = j
        y = amp.render(x, dict(kn, **{f"{k}@1.0": v}), keep_channels=True); m = int(1.0 * SR) // 64 * 64
        # against the larger of the playing before the move and the playing 50-300 ms after it (a knob that changes the level
        # changes every step; a click is a step above both)
        r = max(max_step(y[m:m + int(0.02 * SR), c]) / max(max_step(y[m - SR // 2:m, c]), max_step(y[m + int(0.05 * SR):m + int(0.3 * SR), c]), 1e-9) for c in range(y.shape[1]))
        quiet = np.abs(y[m - SR // 2:m + int(0.3 * SR)]).max() < 1e-4   # silent around the move (a mute knob): nothing to click against
        return j, r, quiet
    res = list(pool.map(run, jobs)); worst = []
    for (i, kn, k, v), r, quiet in res:
        if not quiet and r > LIMITS["click_ratio"]: worst.append((r, f"{k} {kn.get(k)} -> {v}", kn))
    worst.sort(key=lambda w: -w[0])
    for r, mv, kn in worst[:15]:
        R.check("clicks", mv, False, f"a step {r:.1f}x the largest before it (limit {LIMITS['click_ratio']})  [" + " ".join(f"{a}={b}" for a, b in kn.items()) + "]")
    R.check("clicks", f"{n} knob moves", not worst, f"{len(worst)} of {n} moves click" if worst else f"the worst step {max(r for _, r, q in res if not q):.1f}x (limit {LIMITS['click_ratio']})")

def t_fxmax(amp, R, pool, quick):
    """effects at their extremes stay bounded and die away to silence when the input stops (unless sustain is documented)"""
    fxs = amp.s.get("fx_max")
    if fxs is None:
        ctx = amp.s.get("fx_context", {})
        fxs = [{"name": f"{f} 10", "knobs": dict({k: 10 for k in ctx.get(f, {})}, **{f: 10})} for f in amp.s.get("fx_knobs", []) if f not in amp.s.get("fx_dynamic", [])]
    if not fxs: return
    print("fx max: effects at their extremes stay bounded and decay to silence")
    burst = np.concatenate([guitar_di(seed=5)[:int(3 * SR)], np.zeros(int(0.01 * SR))])
    def run(f):
        T = f.get("tail_s", 12); y = amp.render(burst, f["knobs"], tail=T, keep_channels=True); return f, y
    for f, y in pool.map(run, fxs):
        T = f.get("tail_s", 12); bad = []; n0 = len(burst)
        if not np.all(np.isfinite(y)): R.check("fxmax", f["name"], False, "NaN/Inf"); continue
        pk = 20 * np.log10(np.abs(y).max() + 1e-12)
        if pk > LIMITS["fxmax_peak_dbfs"]: bad.append(f"peak {pk:.1f} dBFS")
        msgs = []
        for c in range(y.shape[1]):
            tl = y[n0:, c]; secs = [db(np.mean(tl[i * SR:(i + 1) * SR] ** 2)) for i in range(int(T))]
            grow = max([b - a for a, b in zip(secs, secs[1:]) if b > -70] or [0.0])   # (growth far below hearing is rounding)
            if grow > 1.0: bad.append(f"ch{c + 1} tail grows {grow:.1f} dB in a second")
            last = secs[-1]
            if not f.get("sustain") and last > -70: bad.append(f"ch{c + 1} still {last:.0f} dBFS {T} s after the input stops")
            if f.get("sustain") and len(secs) > 4 and secs[-1] > secs[1] - 3 and last > -70: bad.append(f"ch{c + 1} sustains without decaying ({secs[1]:.0f} -> {last:.0f} dBFS)")
            msgs.append(f"ch{c + 1} {secs[0]:.0f} -> {last:.0f} dBFS")
        R.check("fxmax", f["name"], not bad, "; ".join(bad) if bad else f"peak {pk:.1f} dBFS; tail over {T} s: " + ", ".join(msgs) + (" (sustain documented)" if f.get("sustain") else ""))

def t_mono(amp, R, pool, quick, di):
    """stereo effects summed to mono: the sum (L+R)/2 may lose at most mono_loss_db against the channels' average power, and
    no third octave (100 Hz - 8 kHz) may dip more than mono_comb_db (a comb that empties the mono sum)"""
    fxs = amp.s.get("stereo_fx")
    if fxs is None:
        ctx = amp.s.get("fx_context", {})
        fxs = [{"name": f"{f} {v}", "knobs": dict(ctx.get(f, {}), **{f: v})} for f in amp.s.get("fx_knobs", []) if f not in amp.s.get("fx_dynamic", []) for v in (3, 6, 10)]
    if not fxs: return
    print("mono: stereo effects survive a mono sum")
    clip = di[:int(9 * SR)]
    for f, y in pool.map(lambda f: (f, amp.render(clip, f["knobs"], keep_channels=True)), fxs):
        if y.shape[1] < 2: R.check("mono", f["name"], True, "mono output"); continue
        m = 0.5 * (y[:, 0] + y[:, 1]); st = 0.5 * (y[:, 0] ** 2 + y[:, 1] ** 2)
        loss = db(np.mean(m ** 2)) - db(np.mean(st))
        Y = lambda v: np.abs(np.fft.rfft(v * np.hanning(len(v)))) ** 2
        fr = np.fft.rfftfreq(len(m), 1 / SR); PM = Y(m); PS = 0.5 * (Y(y[:, 0]) + Y(y[:, 1]))
        cs = 1000 * 2 ** (np.arange(-10, 10) / 3); worst = 0.0; wf = 0
        for c in cs:
            if c < 100 or c > 8000: continue
            b = (fr >= c / 2 ** (1 / 6)) & (fr < c * 2 ** (1 / 6)); d = db(PM[b].sum()) - db(PS[b].sum())
            if d < worst: worst, wf = d, c
        ok = loss >= LIMITS["mono_loss_db"] and worst >= LIMITS["mono_comb_db"]
        R.check("mono", f["name"], ok, f"mono sum {loss:+.1f} dB (limit {LIMITS['mono_loss_db']}), worst third octave {worst:+.1f} dB at {wf:.0f} Hz (limit {LIMITS['mono_comb_db']})")

def t_rates_all(amp, R, pool, quick, di):
    """every common host rate, 44.1 to 192 kHz: finite, the same level (rate_level_db) and spectrum (rate_band_db, 60 Hz -
    8 kHz) as 48 kHz, at the hot corners, the effects in, and a few random settings (effects included); the tail still dies"""
    from scipy.signal import resample_poly
    print("rates (all): 44.1, 48, 88.2, 96, 176.4 and 192 kHz agree, effects in and out")
    rates = [(44100, (147, 160)), (48000, (1, 1)), (88200, (147, 80)), (96000, (2, 1)), (176400, (147, 40)), (192000, (4, 1))]
    clip = di[:int(6 * SR)]
    fxk = {f: 5 for f in amp.s.get("fx_knobs", []) if f not in amp.s.get("fx_dynamic", [])}
    cases = hot_corners(amp)[:3] + ([("effects 5", dict({k: v for f in fxk for k, v in amp.s.get("fx_context", {}).get(f, {}).items()}, **fxk))] if fxk else [])
    cases += [(f"random {i}", kn) for i, kn in enumerate(random_settings(amp, 2 if quick else 6, seed=41))]
    def run(j):
        (n, kn), (sr, (u, d)) = j; x = resample_poly(clip, u, d) if sr != SR else clip
        y = amp.render(x, kn, sr=sr, keep_channels=True); fin = bool(np.all(np.isfinite(y)))
        yb = resample_poly(y, d, u, axis=0) if sr != SR else y
        return j, (fin, yb[:len(clip)])
    res = dict((j[0][0], j[1][0], ), None) if False else {}
    for j, v in pool.map(run, [(c, r) for c in cases for r in rates]): res[(j[0][0], j[1][0])] = v
    cs = third_octaves(clip)[0]; band = (cs >= 60) & (cs <= 8000)
    for n, kn in cases:
        ref = res[(n, 48000)][1]; bad = []; worst_l = worst_b = 0.0
        if muted(amp, kn) or db(np.mean(ref ** 2)) < -70: R.check("rates_all", n, all(res[(n, sr)][0] for sr, _ in rates), "muted setting: finite at every rate"); continue
        for sr, _ in rates:
            fin, y = res[(n, sr)]
            if not fin: bad.append(f"{sr / 1000:g} kHz NaN/Inf"); continue
            for c in range(y.shape[1]):
                dl = loud_level(y[:, c]) - loud_level(ref[:, c]); bd = np.max(np.abs(third_octaves(y[:, c])[1][band] - third_octaves(ref[:, c])[1][band]))
                worst_l = max(worst_l, abs(dl)); worst_b = max(worst_b, bd)
                if abs(dl) > LIMITS["rate_level_db"] or bd > LIMITS["rate_band_db"]: bad.append(f"{sr / 1000:g} kHz ch{c + 1}: level {dl:+.2f} dB, worst band {bd:.1f} dB")
        R.check("rates_all", n, not bad, "; ".join(bad[:4]) if bad else f"level within {worst_l:.2f} dB, bands within {worst_b:.1f} dB of 48 kHz")

def t_presets(amp, R, pool, quick, di):
    """every factory preset: finite, no DC, not silent, both channels alive, its tail dies away, its loudness near the other
    presets' and its peak under preset_peak_dbfs, no blocking, aliasing (effects off), the touch check's clean-up, and no
    pumping on a held chord (cab off, effects off)"""
    if not amp.s.get("presets_cli"):
        R.check("presets", "factory presets", False, "[not covered] the renderer cannot list its presets (spec presets_cli)", warn_only=True); return
    ps = json.loads(subprocess.run([amp.cli, "--presets"], capture_output=True, text=True, check=True).stdout)
    print(f"presets: all {len(ps)} factory presets rendered and checked")
    fx_off = {f: 0 for f in amp.s.get("fx_knobs", [])}; x = np.concatenate([di[:int(12 * SR)], np.zeros(8 * SR)])
    def run(p):
        kn = p["knobs"]; y = amp.render(x, kn, keep_channels=True)
        soft = [harmonic_shares(amp.render(sine(f, a), dict(kn, **fx_off)), f)[0] for f in (110, 196) for a in (0.03, 0.2)]
        alias = max(harmonic_shares(amp.render(sine(f, 0.2), dict(kn, **fx_off)), f)[1] for f in (880, 1318))
        pump = rise_db(amp.render(held_chord(), dict(kn, **fx_off), cab=False)) if "rise_db" in globals() else 0.0
        return p, y, soft, alias, pump
    out = list(pool.map(run, ps)); lv = {p["name"]: loud_level(0.5 * (y[:, 0] + y[:, -1])) for p, y, *_ in out}; med = float(np.median(list(lv.values())))
    n_play = int(12 * SR); ex = env_db(x[:n_play]); loud = ex > ex.max() - 30
    for p, y, soft, alias, pump in out:
        bad = []; kn = p["knobs"]
        if not np.all(np.isfinite(y)): R.check("presets", p["name"], False, "NaN/Inf"); continue
        pk = 20 * np.log10(np.abs(y).max() + 1e-12)
        if pk > LIMITS["preset_peak_dbfs"]: bad.append(f"peak {pk:.1f} dBFS")
        if abs(lv[p["name"]] - med) > LIMITS["preset_level_db"]: bad.append(f"loudness {lv[p['name']] - med:+.1f} dB from the presets' median")
        for c in range(y.shape[1]):
            yc = y[:, c]; dc = 20 * np.log10(abs(yc.mean()) + 1e-12); tl = db(np.mean(yc[-SR:] ** 2))
            if dc > LIMITS["fuzz_dc_dbfs"]: bad.append(f"ch{c + 1} DC {dc:.0f} dBFS")
            if db(np.mean(yc[:n_play] ** 2)) < LIMITS["fuzz_silent_dbfs"]: bad.append(f"ch{c + 1} silent")
            if tl > -70 and not matches(kn, amp.s.get("sustain_by_design", [])): bad.append(f"ch{c + 1} still {tl:.0f} dBFS 8 s after the playing")
            if not any(kn.get(f, 0) > 0.05 for f in amp.s.get("fx_dynamic", [])):
                ms = blocking_dips(yc[:n_play], x[:n_play], loud)
                if ms >= LIMITS["fuzz_block_ms"]: bad.append(f"ch{c + 1} blocking {ms:.0f} ms")
        clean = min(soft[1] - soft[0], soft[3] - soft[2]); sd = max(soft[0], soft[2])
        if clean < LIMITS["touch_db"]: bad.append(f"cleans up only {clean:.1f} dB from hard to soft picking")
        if sd > amp.s.get("soft_thd_max_db", -6.0): bad.append(f"soft-picking distortion {sd:.1f} dB")
        if alias > LIMITS["alias_db"]: bad.append(f"aliasing {alias:.1f} dB")
        if pump > LIMITS.get("pump_db", 1.0): bad.append(f"pumps {pump:.2f} dB on a held chord")
        R.check("presets", p["name"], not bad, "; ".join(bad) if bad else f"loudness {lv[p['name']] - med:+.1f} dB from the median, peak {pk:.1f} dBFS, "
                f"soft-picking distortion {sd:.1f} dB, cleans up {clean:.1f} dB, aliasing {alias:.0f} dB, held chord rises {pump:.2f} dB")

TESTS.update({"pedal": t_pedal, "pump_fx": t_pump_fx, "range": t_range_limits, "fuzz": t_fuzz, "cpu": t_cpu, "clicks": t_clicks, "fxmax": t_fxmax, "mono": t_mono, "rates_all": t_rates_all, "presets": t_presets})
TESTS["tone"] = t_tone
NEEDS_DI |= {"pedal", "mono", "rates_all", "presets", "tone"}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("spec"); ap.add_argument("--cli"); ap.add_argument("--quick", action="store_true")
    ap.add_argument("--only"); ap.add_argument("--json"); ap.add_argument("--jobs", type=int, default=os.cpu_count())
    a = ap.parse_args()
    spec = json.load(open(a.spec)); amp = Amp(spec, a.cli); R = Report(); di = guitar_di()
    print(f"{spec['name']}: {amp.cli}"); t0 = time.time()
    with ThreadPoolExecutor(a.jobs) as pool:
        for name, fn in TESTS.items():
            if a.only and name not in a.only.split(","): continue
            fn(amp, R, pool, a.quick, di) if name in NEEDS_DI else fn(amp, R, pool, a.quick)
    print(f"\n{spec['name']}: {R.fails} failed of {len(R.rows)} checks, {time.time() - t0:.0f} s")
    if a.json: json.dump({"amp": spec["name"], "limits": LIMITS, "results": R.rows}, open(a.json, "w"), indent=1)
    sys.exit(min(R.fails, 100))

if __name__ == "__main__":
    main()
