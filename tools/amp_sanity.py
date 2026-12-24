#!/usr/bin/env python3
"""amp_sanity: standard sanity checks for a guitar amp plugin, run through its offline command-line renderer.

Usage:  amp_sanity.py <spec.json> [--cli PATH] [--tier quick|full|deep] [--cli32 PATH] [--only TEST,...] [--skip TEST,...]
                      [--json out.json]
        amp_sanity.py --selftest          the known cases every perceptual criterion and detector was calibrated on
Tiers (round 3, 2026-11-28): quick (CI: --quick is the same), full (the default: before any demo or release), deep (full, plus
the ngspice null test and the largest grids). A 32x build of the same engine (--cli32 or spec cli_32x) is the ground truth for
the convergence and standard checks; without one they are reported as WARN [not covered].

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
  (round 2, 2026-11-28: the UH-20 and Hanwell listening reviews' gaps) switches, ghost, cliffs, switch_in, quarters,
               small_signal, default_shape, dynamics, knee, level_switches, aliasing_loud, output, stereo_input, claims: each
               described at its definition, with the spec fields it reads
  expansion    (2026-12-23) a sine climbing evenly from -60 to -2 dBFS: the output may not rise much faster than the input, compared with
               the same setting without the stage under test (a fuzz stage nearly off at rest gated soft notes and crackled)
  range        each "character" knob in the spec's range_knobs makes a large, measurable difference across its travel in the
               context where it works (a Clip that went inert at high gain, a Sag that only turned the level down, both
               passed every other check). Optional: an amp whose spec has no range_knobs skips it.

Spec fields (all optional unless marked):
  name, cli, io ("f32" raw mono or "wav"), fixed, cab_on, cab_off, base     the renderer and its knobs (required)
  cab_switch                (2026-12-04) the speaker-out switch, a plug-in parameter that is also the cab_on / cab_off key (Clay's
                            4-position "Speaker out", param cabmode: Line / Cab / Mic (classic) / Mic (SM57)):
                            {"param": "cabmode", "positions": {"Line": 0, "Cab": 1, "Mic (classic)": 2, "Mic (SM57)": 3}}
                            (positions: {name: value} or a list of values); a plain key string ("cab") is the 2-position case,
                            its values from cab_on and cab_off. The param must be a key of both cab_on and cab_off, and both of
                            their values must be positions. A render may set it as a knob (that value wins over cab_on /
                            cab_off) and move it (cabmode@t=v): switches moves between every ordered pair of positions at every
                            context, clicks makes one random position change at every tenth random setting. Any other cab
                            key used as a knob still raises; a malformed cab_switch is a [not covered] FAIL in both checks
  clip_ceiling              (2026-12-06, the lead's rulings) Clip's internal caps: a fixed diagnostic upper bound and the shipped
                            (certified) caps, with the renderer's test-only argument as a template, e.g. Rindu's
                            {"arg": "clip_cap={pedal_out},{pedal_in}", "pedal_out": 2.0, "pedal_in": 1.0,
                             "shipped": {"pedal_out": 1.5, "pedal_in": 0.5}} (top level, else under clip_character). Where a
                            clip_character / clip_wide audibility rule fails at the shipped cap and the hold passes there, the
                            suite finds the context's HOLD-LEGAL ceiling (the largest cap, shipped + t x (ceiling - shipped),
                            whose hold still passes, the same hold rules, bisected to 0.05 of a cap) and judges audibility there:
                            still inert = WARN "[inert at the ceiling]" (R at both, and that cap), audible = FAIL. Guards
                            ([not covered], nothing waived): the shipped caps as the argument must reproduce the shipped render,
                            Clip 0 must not change, and the ceiling must change Clip 10 somewhere.
                            (2026-12-07, the lead's rulings) the ceiling is bisected in ABSOLUTE caps ('arg' at s x the ceiling,
                            from 0) under the check's own hold AND clip_ceiling.hold_set, the amp's cap procedure's hold set
                            (stimuli, Clip steps, Speaker out positions, loudness bands, pdl floors, limit_frac; see
                            hold_set_cfg), declared once for the builder's search and the suite; audibility is owed at
                            clip_ceiling.clip_margin x that ceiling: audible there = FAIL "audible at margin x hold-legal ceiling
                            but not at the shipped cap"; audible only between it and the ceiling = WARN "[within the design
                            margin]"; R printed at the cap, at margin x ceiling and at the ceiling. Undeclared margin = 1 and
                            undeclared hold set = the check's own hold, each a [not covered] WARN (both err strict)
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
                            "compression_ref" {"steps", "db", "tol_db" (1.5), "source"} (usually in a context's _limits):
                            compression must match those reference figures (the netlist's, same measure) within tol_db at
                            each of its steps, in place of compression's min-rise and no-fall rules (a fuzz that expands
                            by design); distortion keeps its rules. The row says the limit is reference-derived.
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
Added 2026-11-28 (UH-20, for all three amps' Clip):
  clip_character  Clip as a character knob (spec clip_character): at each context Clip 0 -> 10 holds BS.1770 loudness (+/-1 LU)
               and the perceived distortion (Rnonlin as pdl_db, perceptual.py) within one unit of the gain knob there, and,
               unless the context is clean, changes audibly in both halves of its travel (the difference's own Rnonlin) with at
               least one texture descriptor past its JND, all on the cab-on output. Replaces Clip's range_knobs entry. See its
               block comment for the fields and the calibration.
Their spec fields: fx_context, stability_knobs, pedal, pump_fx, knob_ranges, fuzz_settings, mute_knobs, sustain_by_design,
automation, presets_cli, fx_max, stereo_fx (each described where it is read, below).
Round 3 (2026-11-28, the suite's owner, after an audit of the suite itself; block comment "round 3" below):
  alias_music     (2026-11-29: THE aliasing gate) Clay's DIs through the engine and its 32x build at the hot corners and
                  random settings: the engine's error against the 32x output's own masking threshold (worst 200 ms, any
                  critical band, 96 dB SPL), 0 dB limit; calibrated on Clay's blind UH-20 verdict (perceptual.music_alias_nmr)
  alias_masked    (a diagnostic since 2026-11-29: WARN) aliasing judged by audibility: each aliased line against the masked threshold of the amp's own harmonics
                  and the pickup's hiss (a published masking model, calibrated), over regions (every hot corner with its
                  knobs at 8, 9 and 10, the presets, the random settings), notes 880-2637 Hz at 0.1-0.5, cab on AND off, 44.1
                  AND 48 kHz; reported below the fundamental, to 5 kHz, 5-20 kHz, above 20 kHz (not counted). The raw-share
                  checks (aliasing, aliasing_loud) remain as diagnostics only.
  touch_region    soft picking never more than 3 dB more distorted than hard, anywhere in the hot region (all gain 10 too)
  automation      random knob walks at 44.1-192 kHz in odd plug-in-style block sizes: clicks, NaN, bounds, divergence
  nan_recovery    one NaN or Inf sample in: back to normal within 100 ms
  convergence     the shipping engine against its 32x build, third octaves to 20 kHz within 0.5 dB
  standard        SMPTE, CCIF and musical-pair IMD, THD+N, the exponential sweep's orders and off-diagonal energy
  spice_null      (deep) the repo's netlist in ngspice on a real DI against the 32x engine, residual per third octave
  known_exceptions are no longer accepted: each entry is a FAIL (no point exceptions).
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
    "rate_low_level_db": 0.75,  # (2026-12-03, ruled) 8 / 11.025 / 16 kHz against 48 kHz on the same band-limited input: level, plus the
                                # row's own 44.1-vs-48 level spread; the bands: the natural spread plus spec rate_low_band_allowance_db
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
RENDER_KEYWORDS = {"cab", "sr", "tail", "keep_channels", "guard_allow"}

def spec_arg_names(spec):
    """(2026-12-03) every name a render may pass to this amp's renderer: the spec's knobs (knobs, fx_knobs, stability_knobs,
    switch_knobs, base, fixed, knob_ranges, contexts' and corners' knobs, clip_character's, quarter_overlay's, heard_outputs'),
    the suite's own arguments it declares (pedal_tap_arg, knob_snap.arg, seed_arg, block with block_arg) and spec render_args
    (a list, for anything else the renderer takes)"""
    names = set()
    for key in ("knobs", "fx_knobs", "stability_knobs", "gain_knobs", "level_knobs", "quarter_knobs", "walk_knobs", "render_args"):
        names |= set(spec.get(key) or [])
    for key in ("switch_knobs", "base", "fixed", "knob_ranges", "cab_on", "cab_off", "seed_arg"):
        names |= set((spec.get(key) or {}).keys())
    for c in (spec.get("contexts") or []) + (spec.get("alias_corners") or []): names |= set((c.get("knobs") or {}).keys())
    for v in (spec.get("quarter_overlay") or {}).values(): names |= set(v.keys()) if isinstance(v, dict) else set()
    cc = spec.get("clip_character") or {}
    for c in cc.get("contexts", []): names |= set((c.get("knobs") or {}).keys())
    names |= set((cc.get("preamp_knobs") or {}).keys())
    for o in cc.get("heard_outputs", []): names |= set(o.keys())
    if spec.get("pedal_tap_arg"): names.add(spec["pedal_tap_arg"])
    if (spec.get("stereo_input") or {}).get("arg"): names.add(str(spec["stereo_input"]["arg"]).split("=")[0])
    cca_, _ = clip_ceiling_args(spec); names |= set(cca_ or {})   # (2026-12-06) the Clip ceiling's test-only argument   # (2026-12-06) the suite supplies it (stereo_input)
    names |= set(((spec.get("knob_snap") or {}).get("arg") or {}).keys())
    if spec.get("block_arg"): names.add("block")
    return names

def cab_switch_spec(spec):
    """(2026-12-04) the spec's cab_switch: (param, [(name, value)], error). A plain key string is the 2-position case (its cab_on
    and cab_off values); {"param", "positions"} the multi-position switch (positions {name: value} or a list of values). error
    (a string) when the param is not a key of both cab_on and cab_off, there are fewer than two distinct positions, or cab_on's /
    cab_off's value is not one of them. (None, [], None) without the field"""
    cs = spec.get("cab_switch")
    if not cs: return None, [], None
    on_, off_ = spec.get("cab_on") or {}, spec.get("cab_off") or {}
    if isinstance(cs, str):
        param = cs; pos = [("on", on_.get(cs)), ("off", off_.get(cs))]
    elif isinstance(cs, dict) and cs.get("param"):
        param = cs["param"]; ps = cs.get("positions") or []
        pos = list(ps.items()) if isinstance(ps, dict) else [(str(v), v) for v in ps]
    else: return None, [], f"cab_switch {cs!r} is neither a key nor {{param, positions}}"
    if param not in on_ or param not in off_: return param, pos, f"cab_switch '{param}' is not a key of both cab_on and cab_off"
    vals = [v for _, v in pos]
    if len(set(map(str, vals))) < 2 or any(v is None for v in vals): return param, pos, f"cab_switch '{param}' needs at least two distinct positions (has {vals})"
    miss = [f"{n_} {v}" for n_, v in (("cab_on", on_[param]), ("cab_off", off_[param])) if str(v) not in set(map(str, vals))]
    if miss: return param, pos, f"cab_switch '{param}': {', '.join(miss)} is not one of its positions {vals}"
    return param, pos, None

def clip_ceiling_cfg(spec):
    """(2026-12-06, the lead's rulings) the spec's clip_ceiling (top level, else clip_character.clip_ceiling): Clip's internal caps,
    a fixed diagnostic upper bound, and the shipped (certified) caps, e.g. Rindu's
    {"arg": "clip_cap={pedal_out},{pedal_in}", "pedal_out": 2.0, "pedal_in": 1.0, "shipped": {"pedal_out": 1.5, "pedal_in": 0.5}}.
    ("arg" is the renderer's test-only argument, a template over the cap names.) (at, span, error): at(t) is the {name: value}
    to lay over a render with every cap at shipped + t x (ceiling - shipped), t in [0, 1]; span the largest ceiling - shipped (for
    the 0.05 bisection); (None, 0, None) without the field"""
    cfg = spec.get("clip_ceiling") or (spec.get("clip_character") or {}).get("clip_ceiling")
    if not cfg: return None, 0.0, None
    if not isinstance(cfg, dict) or not cfg.get("arg"): return None, 0.0, "clip_ceiling needs 'arg', the renderer's test-only argument template (e.g. \"clip_cap={pedal_out},{pedal_in}\")"
    ceil = {k: v for k, v in cfg.items() if k not in CLIP_CEILING_KEYS and not str(k).startswith("_")}; sh = cfg.get("shipped")   # (keys starting "_" are notes)
    if sh == "taper":   # (2026-12-06, Rindu: its shipped caps are C1 tapers of the context's knobs) the renderer interpolates from its own
        # taper: lift_arg over the ceiling caps and t, e.g. "clip_lift={pedal_out},{pedal_in},{t}" (each cap = taper + t x (ceiling -
        # taper) at the context; t 0 = the shipped render). The bisection's 0.05 is over the widest gap: ceiling - taper_min (the
        # taper's lowest values, optional; else the ceiling itself, which only adds steps)
        if not cfg.get("lift_arg"): return None, 0.0, "clip_ceiling 'shipped': \"taper\" needs 'lift_arg', the renderer's argument over the ceiling caps and {t} (e.g. \"clip_lift={pedal_out},{pedal_in},{t}\")"
        try: ceil = {k: float(v) for k, v in ceil.items()}; tm = {k: float(v) for k, v in (cfg.get("taper_min") or {}).items()}
        except (TypeError, ValueError) as e: return None, 0.0, f"clip_ceiling's caps must be numbers ({e})"
        def at_l(t):
            a = str(cfg["lift_arg"]).format(**ceil, t=round(float(t), 4)); n_, v_ = a.split("=", 1); return {n_.strip(): v_.strip()}
        try: at_l(1.0)
        except (KeyError, IndexError, ValueError) as e: return None, 0.0, f"clip_ceiling's lift_arg {cfg['lift_arg']!r} doesn't format from its caps and t ({e})"
        return at_l, max(ceil[k] - tm.get(k, 0.0) for k in ceil), None
    if not isinstance(sh, dict) or set(sh) != set(ceil): return None, 0.0, f"clip_ceiling needs 'shipped' with the same caps as its ceiling ({', '.join(sorted(ceil))}): the hold-legal ceiling is bisected between them"
    try:
        ceil = {k: float(v) for k, v in ceil.items()}; sh = {k: float(v) for k, v in sh.items()}
    except (TypeError, ValueError) as e: return None, 0.0, f"clip_ceiling's caps must be numbers ({e})"
    if any(sh[k] > ceil[k] for k in ceil): return None, 0.0, "clip_ceiling: a shipped cap is over its ceiling"
    def at(t):
        a = str(cfg["arg"]).format(**{k: round(sh[k] + t * (ceil[k] - sh[k]), 4) for k in ceil}); n_, v_ = a.split("=", 1); return {n_.strip(): v_.strip()}
    try: a1 = at(1.0)
    except (KeyError, IndexError, ValueError) as e: return None, 0.0, f"clip_ceiling's arg {cfg['arg']!r} doesn't format from its caps ({e})"
    return at, max(ceil[k] - sh[k] for k in ceil), None

def clip_ceiling_args(spec):
    """the ceiling's argument at the full ceiling ({name: value}, error), for the knob-name check"""
    at, _, err = clip_ceiling_cfg(spec)
    if not at: return None, err
    out = dict(at(1.0)); cfg = spec.get("clip_ceiling") or (spec.get("clip_character") or {}).get("clip_ceiling") or {}
    if cfg.get("arg"): out.setdefault(str(cfg["arg"]).split("=")[0].strip(), None)   # (the absolute-cap argument's name is known too)
    return out, err

def clip_ceiling_guard(amp, cc, check, R, ctx_knobs, x):
    """(2026-12-06) the ceiling is trusted only if (a) the shipped caps passed as the argument reproduce the shipped render (Clip 10,
    the first context), (b) Clip 0 is the same at the ceiling (its renders are shared), and (c) the ceiling changes Clip 10 at some
    context (else the renderer ignores the argument). Any miss: a [not covered] FAIL row and no waiver (returns None); else the at()"""
    at, span, err = clip_ceiling_cfg(amp.s)
    if err: R.check(check, "clip_ceiling", False, f"[not covered] {err}: the audibility rows gate as without it"); return None, 0.0
    if not at: return None, 0.0
    knob = cc.get("knob", "clip"); k0 = ctx_knobs[0]
    def d(a, b): a, b = np.asarray(a, float), np.asarray(b, float); return float(np.max(np.abs(a - b))) / max(float(np.max(np.abs(b))), 1e-12)
    ship10 = amp.render(x, dict(k0, **{knob: 10})); e_a = d(amp.render(x, dict(k0, **{knob: 10}, **at(0.0))), ship10)
    e_b = d(amp.render(x, dict(k0, **{knob: 0}, **at(1.0))), amp.render(x, dict(k0, **{knob: 0})))
    e_c = max(d(amp.render(x, dict(k_, **{knob: 10}, **at(1.0))), amp.render(x, dict(k_, **{knob: 10}))) for k_ in ctx_knobs)
    why = ([f"the shipped caps as the argument ({at(0.0)}) differ from the shipped render by {e_a:.1e} (re peak)"] if e_a > 1e-6 else []) + \
          ([f"Clip 0 changes at the ceiling ({e_b:.1e} re peak)"] if e_b > 1e-6 else []) + ([f"the ceiling ({at(1.0)}) changes Clip 10 at no context: the renderer ignores the argument"] if e_c <= 1e-7 else [])
    if why: R.check(check, "clip_ceiling", False, "[not covered] " + "; ".join(why) + ": nothing is waived"); return None, 0.0
    return at, span

def clip_ceiling_ray(spec):
    """(2026-12-07, the lead's rulings) the hold-legal ceiling in ABSOLUTE caps: ray(s) is the {name: value} of the spec's absolute
    test argument ('arg', e.g. "clip_cap={pedal_out},{pedal_in}") with every cap at s x its clip_ceiling value, s in (0, 1]; the
    bisection runs from 0 (Clip does nothing) up the ray, as the amp's cap procedure searches c from 0, so "margin x the ceiling"
    is a cap, whatever form the shipped caps take (a taper's per-context value is the renderer's own). (ray, the widest ceiling cap
    for the 0.05 resolution); (None, 0) without a clip_ceiling"""
    cfg = spec.get("clip_ceiling") or (spec.get("clip_character") or {}).get("clip_ceiling")
    if not isinstance(cfg, dict) or not cfg.get("arg"): return None, 0.0
    try: ceil = {k: float(v) for k, v in cfg.items() if k not in CLIP_CEILING_KEYS and not str(k).startswith("_")}
    except (TypeError, ValueError): return None, 0.0
    if not ceil: return None, 0.0
    def ray(s):
        a = str(cfg["arg"]).format(**{k: round(float(s) * v, 4) for k, v in ceil.items()}); n_, v_ = a.split("=", 1); return {n_.strip(): v_.strip()}
    return ray, max(ceil.values())

CLIP_CEILING_KEYS = ("arg", "reason", "shipped", "lift_arg", "taper_min", "clip_margin", "hold_set")

def clip_margin_cfg(spec):
    """(2026-12-07, the lead's ruling) the amp's declared design margin, clip_ceiling.clip_margin (or clip_margin at the top level):
    the shipped cap is meant to sit at margin x the hold-legal ceiling, so audibility is owed at margin x the ceiling, not at the
    ceiling itself. (margin, error, missing): undeclared = 1.0 (the strictest: judged at the full ceiling) and missing True"""
    cfg = spec.get("clip_ceiling") or (spec.get("clip_character") or {}).get("clip_ceiling") or {}
    cc_ = spec.get("clip_character") or {}   # (2026-12-07: clip_ceiling.clip_margin, else clip_character.clip_margin, else top level)
    m = (cfg.get("clip_margin") if isinstance(cfg, dict) else None)
    if m is None: m = cc_.get("clip_margin", spec.get("clip_margin"))
    if m is None: return 1.0, None, True
    try: m = float(m)
    except (TypeError, ValueError): return 1.0, f"clip_margin {m!r} is not a number", False
    if not (0.0 < m <= 1.0): return 1.0, f"clip_margin {m:g} is outside (0, 1]", False
    return m, None, False

HOLD_SET_STIMULI = ("dis", "held_notes", "held_chord", "soft_picks")
HOLD_SET_FIELDS = ("pdl_rule", "pdl_mean_over", "stimuli", "di_seconds", "soft_picks_db", "clip_steps", "positions", "max_lu", "loudness_band", "pdl_positions", "pdl_floor_db", "pdl_mean_floor_db", "pdl_skip", "gain_knob", "limit_frac", "t_max")

def hold_set_cfg(spec):
    """(2026-12-07, the lead's ruling) clip_ceiling.hold_set: the hold set the amp's own cap procedure applies, declared once so the
    builder's search and the suite's hold-legal ceiling use the same rules. Fields (defaults):
      stimuli        ["dis", "held_notes", "held_chord", "soft_picks"]: the loudness DIs (clip_character.loudness_dis, each its
                     first di_seconds), the held notes (clip_character.held_notes), the held chord, the first DI soft_picks_db down
      di_seconds 8, soft_picks_db -12
      clip_steps     [5, 10]: the Clip knob values judged against Clip 0 (Clip 10 = the cap c, Clip 5 = c/2 on a linear travel)
      positions      every cab_switch position name (or, without a cab_switch, "cab" and "cab off")
      max_lu 1.0     each stimulus's loudness change at each position (Clip 0 at the same position)
      loudness_band  {position: {"highpass": [hz, order], "lowpass": [hz, order]}}: that position's loudness measured through
                     Butterworth filters (Rindu's Line: a bright speaker band, 60 Hz 2nd order / 8 kHz 4th order)
      pdl_positions  the positions whose apparent distortion is judged (default all)
      pdl_floor_db 0.4, pdl_mean_floor_db 0.2: each stimulus's pdl change within max(W, floor), the stimuli's mean change within
                     max(mean W, mean floor); W the one-gain-unit window at that position (gain_knob +/- 0.5 at Clip 0, inside 0-10)
      pdl_skip       ["soft_picks"]: stimuli judged on loudness only
      pdl_rule       "both" (each stimulus's pdl and the mean), "per_stimulus", or "mean" (the mean over pdl_mean_over only, each
                     stimulus's pdl reported as information: the UH-20's rule c); pdl_mean_over: the stimuli the mean is over
                     (default the DIs, ["dis"], for "mean"; every pdl stimulus otherwise)
      gain_knob      clip_character.gain_knob
      limit_frac 1.0 the fraction of each limit the procedure works to (Rindu's search: t <= 0.9)
    (cfg normalised, error); (None, None) without the field"""
    cc = spec.get("clip_character") or {}
    top = spec.get("clip_ceiling") or cc.get("clip_ceiling") or {}
    hs = top.get("hold_set") if isinstance(top, dict) else None
    if hs is None: hs = cc.get("hold_set", cc.get("clip_hold_set"))   # (2026-12-07: clip_ceiling.hold_set, else clip_character.hold_set / clip_hold_set)
    if hs is None: return None, None
    if not isinstance(hs, dict): return None, "clip_ceiling.hold_set must be an object"
    out = {"stimuli": list(hs.get("stimuli", HOLD_SET_STIMULI)), "di_seconds": hs.get("di_seconds", 8), "soft_picks_db": hs.get("soft_picks_db", -12),
           "clip_steps": list(hs.get("clip_steps", [5, 10])), "max_lu": hs.get("max_lu", 1.0), "loudness_band": dict(hs.get("loudness_band") or {}),
           "pdl_floor_db": hs.get("pdl_floor_db", 0.4), "pdl_mean_floor_db": hs.get("pdl_mean_floor_db", 0.2), "pdl_skip": list(hs.get("pdl_skip", ["soft_picks"])),
           "gain_knob": hs.get("gain_knob", cc.get("gain_knob")), "limit_frac": hs.get("limit_frac", hs.get("t_max", 1.0)),
           "pdl_rule": hs.get("pdl_rule", "both")}
    if out["pdl_rule"] not in ("both", "per_stimulus", "mean"): return None, f"clip_ceiling.hold_set.pdl_rule {out['pdl_rule']!r} is not one of both, per_stimulus, mean"
    out["pdl_mean_over"] = list(hs.get("pdl_mean_over", ["dis"] if out["pdl_rule"] == "mean" else list(HOLD_SET_STIMULI)))   # (t_max: the procedure's name for it)
    bad = [s_ for s_ in out["stimuli"] + out["pdl_skip"] + out["pdl_mean_over"] if s_ not in HOLD_SET_STIMULI]
    unk_ = sorted(k for k in hs if not str(k).startswith("_") and k not in HOLD_SET_FIELDS)
    if unk_: return None, f"clip_ceiling.hold_set has fields the suite doesn't read: {unk_} (it reads {', '.join(HOLD_SET_FIELDS)}): a rule it can't apply would be silently dropped"
    if bad: return None, f"clip_ceiling.hold_set names unknown stimuli {bad} (known: {', '.join(HOLD_SET_STIMULI)})"
    if not out["stimuli"]: return None, "clip_ceiling.hold_set has no stimuli"
    try:
        for k in ("di_seconds", "soft_picks_db", "max_lu", "pdl_floor_db", "pdl_mean_floor_db", "limit_frac"): out[k] = float(out[k])
        out["clip_steps"] = [float(v) for v in out["clip_steps"]]
    except (TypeError, ValueError) as e: return None, f"clip_ceiling.hold_set: a number field isn't a number ({e})"
    if not (0 < out["limit_frac"] <= 1): return None, f"clip_ceiling.hold_set.limit_frac {out['limit_frac']:g} is outside (0, 1]"
    if not out["clip_steps"]: return None, "clip_ceiling.hold_set.clip_steps is empty"
    if not out["gain_knob"]: return None, "clip_ceiling.hold_set needs a gain_knob (or clip_character.gain_knob) for the pdl window"
    cs, pos, cerr = cab_switch_spec(spec)
    names = [n_ for n_, _ in pos] if cs and not cerr else ["cab", "cab off"]
    out["positions"] = list(hs.get("positions", names)); out["pdl_positions"] = list(hs.get("pdl_positions", out["positions"]))
    unk = [p_ for p_ in out["positions"] + out["pdl_positions"] + list(out["loudness_band"]) if p_ not in names]
    if unk: return None, f"clip_ceiling.hold_set names positions {unk} that the amp doesn't have ({', '.join(names)})"
    for p_, b_ in out["loudness_band"].items():
        if not isinstance(b_, dict) or not set(b_) <= {"highpass", "lowpass"} or not all(isinstance(v, (list, tuple)) and len(v) == 2 for v in b_.values()):
            return None, f"clip_ceiling.hold_set.loudness_band[{p_!r}] must be {{\"highpass\": [hz, order], \"lowpass\": [hz, order]}}"
    out["_switch"] = dict(pos) if cs and not cerr else None; out["_param"] = cs if cs and not cerr else None
    return out, None

# ---------------------------------------------------------------- the ear-calibrated Clip delta (2026-12-09)
# (2026-12-09, the lead's ruling, from Clay's blind test on Hanwell 1.4's B1 Clip: Clip 10 sounds as distorted as Clip 0 at +4.0 dB of pdl
# at Gain 6 and -1.0 at Gain 9: the pdl metric is not the ear there) clip_character.clip_calib.ear_delta: [{"gain", "delta_db",
# "provenance": {"date", "trials", "di", "test_id"}}]. Clip v at a context whose gain knob (clip_character.gain_knob) is within the
# declared range is judged against Clip 0's pdl + delta(gain) x v / 10: delta by PCHIP over the declared gains (monotone between points,
# no overshoot; two points = linear; one point = that gain only), shared over the Clip travel by clip_calib.ear_delta_scale (default v / 10;
# {"from": 5}: max(0, v - 5) / 5, B1's; or per-position shares); the delta is in pdl dB (the builder converts an ear hold offset); outside
# the declared range, the generic rule (pdl against Clip 0's) unchanged. Applies to clip_character's pdl window, clip_wide's pdl hold
# and the declared hold set (the ceiling search judges the same hold). Without the field nothing changes (bit-identical rows)
EAR_STEP_MAX = 6.0   # the largest delta step between adjacent declared gains (a sanity cap)

def ear_delta_cfg(spec):
    """(2026-12-09) (cfg or None, errors): cfg {"g": gains, "d": deltas, "gk": the gain knob, "prov": [provenance texts]}; a bad
    declaration is refused whole (errors; the generic hold applies)"""
    cc = spec.get("clip_character") or {}; cal = cc.get("clip_calib") if isinstance(cc, dict) else None
    ed = cal.get("ear_delta") if isinstance(cal, dict) else None
    if ed is None: return None, []
    E = []; pts = []
    if not (isinstance(ed, list) and ed): return None, ["clip_calib.ear_delta must be a non-empty list of {gain, delta_db, provenance}"]
    for i, e in enumerate(ed):
        if not isinstance(e, dict): E.append(f"ear_delta[{i}] is not an object"); continue
        try: g_, d_ = float(e.get("gain")), float(e.get("delta_db"))
        except (TypeError, ValueError): E.append(f"ear_delta[{i}]: gain and delta_db must be numbers"); continue
        if not (np.isfinite(g_) and 0 <= g_ <= 10 and np.isfinite(d_)): E.append(f"ear_delta[{i}]: gain {e.get('gain')!r} must be in 0-10 and delta_db {e.get('delta_db')!r} finite"); continue
        pv = e.get("provenance")
        miss = [f for f in ("date", "trials", "di", "test_id") if not (isinstance(pv, dict) and pv.get(f) not in (None, "") and (f != "trials" or (isinstance(pv.get(f), int) and pv.get(f) > 0)))]
        if miss: E.append(f"ear_delta[{i}] (gain {g_:g}): provenance needs {', '.join(miss)}" + (" (trials a positive integer)" if "trials" in miss else "")); continue
        pts.append((g_, d_, f"gain {g_:g}: {pv['test_id']} {pv['date']}, {pv['trials']} trials, {pv['di']}"))
    pts.sort()
    for a, b in zip(pts, pts[1:]):
        if b[0] - a[0] < 1e-9: E.append(f"ear_delta: gain {a[0]:g} declared twice")
        elif abs(b[1] - a[1]) > EAR_STEP_MAX + 1e-9: E.append(f"ear_delta: {b[1] - a[1]:+.1f} dB from gain {a[0]:g} to {b[0]:g}, over the {EAR_STEP_MAX:g} dB step cap")
    if E: return None, E
    gk = cc.get("gain_knob") or (spec.get("gain_knobs") or [None])[0]
    if not gk: return None, ["ear_delta: no clip_character.gain_knob (or gain_knobs) to read the context's gain from"]
    # (2026-12-09, the Hanwell 1.4 builder: B1 applies its ear offset only over positions 6-10, (s - 5) / 5) the share of the delta at Clip v:
    # clip_calib.ear_delta_scale {"from": a} = max(0, v - a) / (10 - a); or {"positions": {"0": 0, ..., "10": 1}} (linear between, non-
    # decreasing, 0 at 0 and 1 at 10); default v / 10
    sc = cal.get("ear_delta_scale"); fr = None; stxt = "x v / 10"
    if sc is not None:
        if isinstance(sc, dict) and set(sc) == {"from"} and isinstance(sc["from"], (int, float)) and 0 <= sc["from"] < 10:
            a_ = float(sc["from"]); fr = (lambda v, a_=a_: max(0.0, float(v) - a_) / (10.0 - a_)); stxt = f"x max(0, v - {a_:g}) / {10 - a_:g}"
        elif isinstance(sc, dict) and set(sc) == {"positions"} and isinstance(sc["positions"], dict):
            try: pp = sorted((float(k), float(v)) for k, v in sc["positions"].items())
            except (TypeError, ValueError): pp = []
            xs = [q[0] for q in pp]; ys = [q[1] for q in pp]
            if not (pp and xs[0] == 0 and xs[-1] == 10 and ys[0] == 0 and ys[-1] == 1 and all(np.isfinite(ys)) and all(b >= a for a, b in zip(ys, ys[1:])) and len(set(xs)) == len(xs)):
                return None, ["ear_delta_scale.positions must run from Clip 0 (share 0) to Clip 10 (share 1), non-decreasing, finite"]
            fr = (lambda v, xs=xs, ys=ys: float(np.interp(float(v), xs, ys))); stxt = "x the declared position shares (" + ", ".join(f"{x:g}: {y:g}" for x, y in pp) + ")"
        else: return None, ["ear_delta_scale must be {\"from\": a (0 <= a < 10)} or {\"positions\": {clip position: share}}"]
    return {"g": np.array([q[0] for q in pts]), "d": np.array([q[1] for q in pts]), "gk": gk, "prov": [q[2] for q in pts], "frac": fr or (lambda v: float(v) / 10.0), "stxt": stxt}, []

def ear_delta_at(cfg, gain):
    """(2026-12-09) the declared delta at this gain (dB), or None outside the declared range"""
    g, d = cfg["g"], cfg["d"]
    if not (g[0] - 1e-9 <= gain <= g[-1] + 1e-9): return None
    if len(g) == 1: return float(d[0])
    if len(g) == 2: return float(np.interp(gain, g, d))
    from scipy.interpolate import PchipInterpolator
    return float(PchipInterpolator(g, d)(min(max(gain, g[0]), g[-1])))

def ear_delta_fn(spec, ck):
    """(2026-12-09) at a context's knobs ck: (fn(clip_v) -> the pdl offset Clip v is judged against, tag) or (None, "") when no
    valid declaration or the context's gain is outside the declared range"""
    cfg, E = ear_delta_cfg(spec)
    if cfg is None or E: return None, ""
    try: gain = float(dict(spec.get("base", {}), **ck).get(cfg["gk"]))
    except (TypeError, ValueError): return None, ""
    d = ear_delta_at(cfg, gain)
    if d is None: return None, ""
    return (lambda v, d=d, f=cfg["frac"]: d * f(v)), f"[ear delta {d:+.2f} dB at {cfg['gk']} {gain:g}: Clip v judged against Clip 0's pdl + delta {cfg['stxt']}; PCHIP over {', '.join(f'{x:g}' for x in cfg['g'])}]"

class HoldSet:
    """(2026-12-07) the declared hold set, judged at one context and one set of cap arguments against Clip 0 there (Clip 0's renders
    and the pdl windows are cached per context: guard (b) shows the caps leave Clip 0 alone). fails(ck, extra) -> [failure texts]"""
    def __init__(s_, amp, cc, hs, pool):
        from scipy.signal import butter
        s_.amp, s_.cc, s_.hs, s_.pool = amp, cc, hs, pool; s_.PM = _perceptual(); s_.knob = cc.get("knob", "clip"); s_.alin = 10 ** (cc.get("linear_db", -40.0) / 20)
        s_.notes = []; st = []; ld = clip_loudness_dis(cc); dis = [(n_, x_[:int(hs["di_seconds"] * SR)]) for n_, x_ in (ld[0] if ld else [])]
        s_.env = envelope_cfg(amp.s)[0]   # (2026-12-11, the lead) a declared accepted_envelope: its stimuli and its bands replace rule c here
        if s_.env is not None:
            ed, em = envelope_stimuli(cc, s_.env); dis = ed; ld = (ed, em)
            hs = dict(hs, soft_picks_db=s_.env["soft_db"]); s_.hs = hs
        if ld and ld[1]: s_.notes.append(missing_di_note(ld[1]))
        for k in hs["stimuli"]:
            if k == "dis": st += [(n_, x_, k) for n_, x_ in dis]
            elif k == "held_notes":
                hn_ = clip_held_notes(cc); st += [(n_, x_, k) for n_, x_, _ in hn_]
                if not hn_: s_.notes.append("the held notes' DI is not here")
            elif k == "held_chord": st.append(("held chord", held_chord(), k))
            elif k == "soft_picks":
                if dis: st.append((f"{dis[0][0]} soft ({hs['soft_picks_db']:g} dB)", dis[0][1] * 10 ** (hs["soft_picks_db"] / 20), k))
                else: s_.notes.append("no DI for the soft picks")
        if "dis" in hs["stimuli"] and not dis: s_.notes.append("no loudness DI here (clip_character.loudness_dis)")
        if hs.get("pdl_rule") == "mean" and not any(k_ in hs["pdl_mean_over"] and k_ not in hs["pdl_skip"] for _, _, k_ in st): s_.notes.append("no stimulus for the mean pdl rule here: pdl not judged")
        s_.st = st; s_.pos = []
        for p_ in hs["positions"]:
            if hs["_switch"] is not None: s_.pos.append((p_, {hs["_param"]: hs["_switch"][p_]}, True))
            else: s_.pos.append((p_, {}, p_ == "cab"))
        s_.band = {p_: [butter(int(b_[1]), float(b_[0]), "highpass" if k_ == "highpass" else "lowpass", fs=SR, output="sos") for k_, b_ in d_.items()] for p_, d_ in hs["loudness_band"].items()}
        s_.ref = {}
    def _lu(s_, y, p_):
        from scipy.signal import sosfilt
        for sos in s_.band.get(p_, []): y = sosfilt(sos, np.asarray(y, float), axis=0)
        return s_.PM.loudness(y)
    def _pj(s_, si): return s_.st[si][2] not in s_.hs["pdl_skip"]
    def _one(s_, si, pi, kn):   # (loudness, pdl or None) of one stimulus at one position
        x = s_.st[si][1]; p_, ov, cab = s_.pos[pi]; k_ = dict(kn, **ov); y = s_.amp.render(x, k_, cab=cab)
        pd = s_.PM.pdl_of(y, s_.amp.render(x * s_.alin, k_, cab=cab) / s_.alin) if (p_ in s_.hs["pdl_positions"] and s_._pj(si)) else None
        return s_._lu(y, p_), pd
    def _refs(s_, ck, gk=None):
        # (2026-12-08, the lead's ruling, from the UH-20: its procedures take the window from the context's own gain knob, Drive on a
        # Drive context; the hold set's Volume window there fell to the floor and inflated t 2.7x) the context's gain knob, else the set's
        gk = gk or s_.hs["gain_knob"]; key = json.dumps([ck, gk], sort_keys=True, default=str)
        if key in s_.ref: return s_.ref[key]
        g0 = float(ck.get(gk, s_.amp.s["base"].get(gk, 5))); a, b = g0 - 0.5, g0 + 0.5
        gp = (0.0, 1.0) if a < 0 else (9.0, 10.0) if b > 10 else (a, b)
        J = [(si, pi, None) for si in range(len(s_.st)) for pi in range(len(s_.pos))] + \
            ([] if s_.env is not None else [(si, pi, g) for si in range(len(s_.st)) if s_._pj(si) for pi, (p_, _, _) in enumerate(s_.pos) if p_ in s_.hs["pdl_positions"] for g in gp])
        def rj(j):
            si, pi, g = j; kn = dict(ck, **{s_.knob: 0}); kn.update({gk: g} if g is not None else {})
            if g is None: return j, s_._one(si, pi, kn)
            x = s_.st[si][1]; p_, ov, cab = s_.pos[pi]; k_ = dict(kn, **ov)
            return j, s_.PM.pdl_of(s_.amp.render(x, k_, cab=cab), s_.amp.render(x * s_.alin, k_, cab=cab) / s_.alin)
        o = dict(s_.pool.map(rj, J))
        W = {(si, pi): abs(o[(si, pi, gp[1])] - o[(si, pi, gp[0])]) for (si, pi, g) in J if g is not None}
        s_.ref[key] = ({(si, pi): o[(si, pi, None)] for si in range(len(s_.st)) for pi in range(len(s_.pos))}, W)
        return s_.ref[key]
    def fails(s_, ck, extra, info=None, tout=None, gk=None):
        """the hold set's failures at these knobs and cap arguments, each 'stimulus @ position, Clip v: ... (limit ...)'; a NaN
        measure is a failure (never a pass). info (a list): the rows the pdl_rule reports as information"""
        r0, W = s_._refs(ck, gk)
        J = [(si, pi, v) for si in range(len(s_.st)) for pi in range(len(s_.pos)) for v in s_.hs["clip_steps"]]
        o = dict(s_.pool.map(lambda j: (j, s_._one(j[0], j[1], dict(ck, **{s_.knob: j[2]}, **extra))), J))
        ear = ear_delta_fn(s_.amp.s, ck)   # (2026-12-09) the ear-calibrated delta at this context's gain, if declared
        if s_.env is not None: return envelope_hold_judge(s_.env, s_.hs, s_.st, s_.pos, o, r0, s_.PM.loud_delta, info, tout)   # (2026-12-11) rule c replaced
        return hold_set_judge(s_.hs, s_.st, s_.pos, o, r0, W, s_.PM.loud_delta, info, tout, ear=ear if ear[0] else None)

def hold_set_judge(hs, st, pos, o, r0, W, loud_delta, info=None, tout=None, ear=None):
    """(2026-12-07) the hold set's rules on measured values: o {(si, pi, Clip v): (loudness, pdl or None)}, r0 {(si, pi): Clip 0's},
    W {(si, pi): the pdl window}. pdl_rule "both" (the default, as before): each stimulus's pdl AND the mean over the pdl stimuli;
    "per_stimulus": each only; "mean" (the lead's ruling, the UH-20's rule c): the mean over the pdl_mean_over stimuli (default the
    DIs) only, each stimulus's pdl reported in info. Loudness always per stimulus. ear (2026-12-09): (fn, tag) from ear_delta_fn: the
    pdl change judged against fn(Clip v) instead of 0, the tag on its rows"""
    f = hs["limit_frac"]; out = []; rule = hs.get("pdl_rule", "both"); info = [] if info is None else info
    tout = {} if tout is None else tout; tout.update(t=0.0, row="")   # (2026-12-08) t = the largest |value| / its (unscaled) limit over the judged rules; NaN = inf
    def tk(val, lim, row):
        t_ = abs(val) / lim if (np.isfinite(val) and lim > 0) else float("inf")
        if not t_ <= tout["t"]: tout["t"], tout["row"] = t_, row
    mo = set(hs.get("pdl_mean_over") or HOLD_SET_STIMULI); fr = f" x {f:g}" if f < 1 else ""
    pj_ = lambda si: st[si][2] not in hs["pdl_skip"]
    for (si, pi, v), (lu, pd) in o.items():
        sn, p_ = st[si][0], pos[pi][0]; dl = loud_delta(lu, r0[(si, pi)][0])
        tk(dl, hs["max_lu"], f"{sn} @ {p_}, Clip {v:g}: loudness {dl:+.2f} LU (limit {hs['max_lu']:g})")
        if not abs(dl) <= f * hs["max_lu"]: out.append(f"{sn} @ {p_}, Clip {v:g}: loudness {dl:+.2f} LU (limit {hs['max_lu']:g}{fr})")
        if pd is not None:
            dp = pd - r0[(si, pi)][1]; L = max(W[(si, pi)], hs["pdl_floor_db"]); et_ = ""
            if ear: dp = dp - ear[0](v); et_ = f" re the ear delta {ear[0](v):+.2f}"
            if rule != "mean": tk(dp, L, f"{sn} @ {p_}, Clip {v:g}: pdl {dp:+.2f} dB{et_} (limit {L:.2f})")
            if not abs(dp) <= f * L:
                m_ = f"{sn} @ {p_}, Clip {v:g}: pdl {dp:+.2f} dB{et_} (limit {L:.2f}{fr})"
                if rule == "mean": info.append(m_ + " [information: pdl_rule mean]")
                else: out.append(m_)
    if rule == "per_stimulus": return out
    for pi, (p_, _, _) in enumerate(pos):
        if p_ not in hs["pdl_positions"]: continue
        for v in hs["clip_steps"]:
            pj = [(o[(si, pi, v)][1] - r0[(si, pi)][1] - (ear[0](v) if ear else 0.0), W[(si, pi)]) for si in range(len(st)) if pj_(si) and st[si][2] in mo] if ear else \
                 [(o[(si, pi, v)][1] - r0[(si, pi)][1], W[(si, pi)]) for si in range(len(st)) if pj_(si) and st[si][2] in mo]
            if not pj: continue
            m_, L = float(np.mean([q for q, _ in pj])), max(float(np.mean([w for _, w in pj])), hs["pdl_mean_floor_db"]); et_ = f" re the ear delta {ear[0](v):+.2f}" if ear else ""
            tk(m_, L, f"mean pdl @ {p_}, Clip {v:g}: {m_:+.2f} dB{et_} (limit {L:.2f})")
            if not abs(m_) <= f * L: out.append(f"mean pdl @ {p_}, Clip {v:g}: {m_:+.2f} dB{et_} (limit {L:.2f}{fr})")
    return out

def envelope_hold_judge(env, hs, st, pos, o, r0, loud_delta, info=None, tout=None):
    """(2026-12-11, the lead) the hold set under a declared accepted_envelope: rule c's windows replaced by the envelope's bands at every
    Clip step: each DI's loudness change within each_lu_max, the soft picks' within soft_lu_max, the DIs' mean within mean_lu_max at each
    position, the DIs' mean pdl change (pdl positions) inside pdl_mean_db; each DI's own pdl change is information. t as hold_set_judge's
    (|value| / its limit; the pdl band by its side)"""
    f = hs["limit_frac"]; out = []; info = [] if info is None else info; tout = {} if tout is None else tout; tout.update(t=0.0, row="")
    def tk(t_, row):
        t_ = t_ if np.isfinite(t_) else float("inf")
        if not t_ <= tout["t"]: tout["t"], tout["row"] = t_, row
    lo, hi = env["pdl"]; dis_ = [si for si in range(len(st)) if st[si][2] == "dis"]
    for v in hs["clip_steps"]:
        for pi, (p_, _, _) in enumerate(pos):
            dls = []
            for si in range(len(st)):
                sn = st[si][0]; dl = loud_delta(o[(si, pi, v)][0], r0[(si, pi)][0]); L = env["soft"] if st[si][2] == "soft_picks" else env["each"]
                if si in dis_: dls.append(dl)
                tk(abs(dl) / L, f"{sn} @ {p_}, Clip {v:g}: loudness {dl:+.2f} LU (envelope {L:g})")
                if not abs(dl) <= f * L: out.append(f"{sn} @ {p_}, Clip {v:g}: loudness {dl:+.2f} LU (envelope {L:g})")
            if dls:
                m_ = float(np.mean(dls)); tk(abs(m_) / env["mean"], f"mean loudness @ {p_}, Clip {v:g}: {m_:+.2f} LU (envelope {env['mean']:g})")
                if not abs(m_) <= f * env["mean"]: out.append(f"mean loudness @ {p_}, Clip {v:g}: {m_:+.2f} LU (envelope {env['mean']:g})")
            if p_ in hs["pdl_positions"]:
                dp = [o[(si, pi, v)][1] - r0[(si, pi)][1] for si in dis_ if o[(si, pi, v)][1] is not None and r0[(si, pi)][1] is not None]
                info.extend(f"{st[si][0]} @ {p_}, Clip {v:g}: pdl {o[(si, pi, v)][1] - r0[(si, pi)][1]:+.2f} dB [information: accepted_envelope]" for si in dis_ if o[(si, pi, v)][1] is not None and r0[(si, pi)][1] is not None and abs(o[(si, pi, v)][1] - r0[(si, pi)][1]) > hi)
                if dp:
                    m_ = float(np.mean(dp)); tk(m_ / hi if m_ >= 0 else m_ / lo, f"mean pdl @ {p_}, Clip {v:g}: {m_:+.2f} dB (envelope [{lo:g}, {hi:g}])")
                    if not (f * lo <= m_ <= f * hi): out.append(f"mean pdl @ {p_}, Clip {v:g}: {m_:+.2f} dB (envelope [{lo:g}, {hi:g}])")
    return out

def hold_set_shipped_verdict(t, t_max):
    """(2026-12-08, the lead's ruling) the declared hold set at the shipped cap: t > 1 = the shipped Clip breaks the design's own hold
    contract: "FAIL"; t in (t_max, 1]: "WARN" [within t_max margin]; t <= t_max: None (no row). NaN t counts as over 1"""
    if not t <= 1.0: return "FAIL"
    if t > t_max: return "WARN"
    return None

def hold_set_shipped_row(R, check, name, H, ck, gk=None):
    """(2026-12-08, the lead's ruling) the declared hold set judged at the shipped cap at one context (every context of the check):
    FAIL (a release blocker) past the full limit, WARN "[within t_max margin]" between t_max and it, no row at or under t_max; the
    pdl_rule's information rows as a PASS row"""
    info = []; to = {}; H.fails(ck, {}, info, to, gk); t = to.get("t", float("inf"))
    if info: R.check(check, f"{name}: hold set at the shipped cap (information)", True, "; ".join(info[:6]) + (f" (+{len(info) - 6} more)" if len(info) > 6 else ""))
    v = hold_set_shipped_verdict(t, H.hs["limit_frac"])
    if v == "FAIL": R.check(check, f"{name}: hold set at the shipped cap", False, f"t {t:.2f} > 1 at the shipped cap: the shipped Clip breaks the design's own hold contract (the declared hold set's full limit); worst: {to.get('row', '?')}")
    elif v == "WARN": R.check(check, f"{name}: hold set at the shipped cap", False, f"[within t_max margin] t {t:.2f} at the shipped cap, over t_max {H.hs['limit_frac']:g} but within the full limit (reported, not gating); worst: {to.get('row', '?')}", warn_only=True)
    return t

STRICT = {"on": False}   # (2026-12-07, the lead) --strict: declaration gaps that are a [not covered] WARN by default FAIL

# (2026-12-11, the lead) spec clip_mode: "character" (the default: Clip holds the apparent distortion and the loudness while the
# texture moves, judged by clip_character, clip_wide and clip_ceiling, with clip_margin and a hold set declared) or "plain" (a plain
# clipper on its pot, no character hold: Rindu 2.2 back to 2.1.1's passive LED strings on a reverse-log pot, since Clay's
# no-controller ruling makes the character hold unbuildable there). A plain Clip is judged as any other knob: it must be listed in
# quarter_knobs (knobs clearly audible); clip_margin, a hold set and clip_ceiling are not required, and declaring them FAILs (nothing
# would read them); clip_character's hold rows, clip_wide and clip_ceiling are skipped with the note PLAIN_NOTE; the touch Clip-0
# gate and the quarters' clip_character measure (both for a character Clip) don't apply. clip_character may stay for its knob,
# contexts and loudness DIs (read by other checks). The Jubilee comparison stays available: declare it at the top level (jubilee).
CLIP_MODES = ("character", "plain")
PLAIN_NOTE = "plain clipper, not a character knob"

def clip_mode(spec):
    """the spec's clip_mode; an unknown value reads as "character" (the strict path) and clip_decl_check FAILs it"""
    m = spec.get("clip_mode", "character"); return m if m in CLIP_MODES else "character"

def clip_cc_char(spec):
    """clip_character as a character Clip's declaration: None for a plain clipper (its knob is then judged as any other knob)"""
    return spec.get("clip_character") if clip_mode(spec) == "character" else None

def clip_knob_names(spec):
    """the knobs the suite treats as Clip: clip_character's knob, and any knob named clip"""
    cc = spec.get("clip_character")
    return ({cc.get("knob", "clip")} if cc else set()) | {k for k in (spec.get("knobs") or []) if str(k).lower() == "clip"}

def clip_decl_gap(spec):
    """(2026-12-07, the lead's ruling) the missing parts of the design-margin declaration (clip_margin, and a hold set: under
    clip_ceiling or clip_character) for an amp with a Clip knob; [] when declared or when there is no Clip knob"""
    if not clip_knob_names(spec) or clip_mode(spec) == "plain": return []   # (2026-12-11) a plain clipper: clip_plain_rows instead
    _, merr, mmiss = clip_margin_cfg(spec); hs, herr = hold_set_cfg(spec)
    return (["clip_margin"] if mmiss else []) + (["hold set (hold_set / clip_hold_set)"] if hs is None and not herr else [])

def clip_decl_check(spec, check, R):
    """(2026-12-07, the lead's ruling) an amp must not pass the audibility-at-margin rule by leaving the declaration out: a Clip knob
    without clip_margin and a hold set is a [not covered] row (WARN; FAIL under --strict). (2026-12-11) clip_mode: an unknown value
    FAILs (judged as character); "plain": clip_plain_rows instead"""
    raw = spec.get("clip_mode", "character")
    if raw not in CLIP_MODES: R.check(check, "clip_mode", False, f"clip_mode {raw!r} must be one of {', '.join(CLIP_MODES)}: refused, Clip is judged as a character knob")
    if clip_mode(spec) == "plain": return clip_plain_rows(spec, check, R)
    gap = clip_decl_gap(spec)
    if gap: R.check(check, "clip_margin + hold set", False, f"[not covered] Clip ({', '.join(sorted(clip_knob_names(spec)))}) is here but the spec declares no {' and no '.join(gap)} (clip_ceiling or clip_character): "
                    "audibility at clip_margin x the hold-legal ceiling under the amp's own hold set can't be judged" + ("" if spec.get("clip_ceiling") or (spec.get("clip_character") or {}).get("clip_ceiling") else
                    "; nor is there a clip_ceiling, so every audibility row gates at the shipped cap") + " (WARN; FAIL under --strict)", warn_only=not STRICT["on"])
    return gap

# (2026-12-11, the lead) clip_character.accepted_envelope: a regression guard at an envelope the owner accepted. It replaces rule c
# (clip_character's per-context loudness / pdl hold windows and the hold set's rule-c check) for that amp only, by declaration, never
# globally; clip_ceiling, the audibility rules and the envelope's own audibility allow-list stay in force. At every listed context
# (laid over fixed and base, as Amp.args), Clip 10 against Clip 0 on clip_character.loudness_dis (each DI from its start_s, else the
# file start, di_seconds 8 s; the soft pick: the first DI at soft_db -12 dB), at the cab (REC, cab on) and with the cab off (AMP):
#   pdl_mean_db [lo, hi]: the DIs' mean pdl change at REC (perceptual.pdl_of against the linear_db copy), inside the band
#   each_lu_max: every DI's |loudness change| (perceptual.loud_delta(Clip 10, Clip 0)) at both positions
#   mean_lu_max: the DIs' mean loudness change, |.|, at each position
#   soft_lu_max: the soft pick's |loudness change| at both positions
#   audibility.r_max: difference_R(Clip 0, Clip 10) on the first DI at REC; inaudible = R over 1 - w (1 - audible_r), w the clean weight
#     (clip_hd_weight on the DIs' mean playing distortion at Clip 0, REC; 1 where the spec has no clean_hd pair); only the contexts
#     in audibility.inaudible_allowed may be inaudible
# The declaration must carry its provenance (provenance.date, provenance.decision: the owner decision) and its measured distribution
# (quantiles_pct with 0 and 100, and pdl_mean_db, each_lu, mean_lu, soft_lu, R); each limit must contain its own measured extreme
# and stay within the rounding rule (the extreme +- 0.05 rounded outward to 0.1; R rounded up to 0.01): wider is envelope growth, a
# FAIL, so an envelope can't quietly widen limits. clip_envelope (deep tier) judges it; a declaration error FAILs in every tier.
ENV_FIELDS = ("label", "provenance", "compare", "stimuli", "pdl_mean_db", "each_lu_max", "mean_lu_max", "soft_lu_max", "audibility", "rounding",
              "distribution", "contexts", "definitions", "di_seconds", "soft_db")
ENV_DIST = ("quantiles_pct", "pdl_mean_db", "each_lu", "mean_lu", "soft_lu", "R")

def _env_out(v, q, up):   # v rounded outward to the grid q (up: towards +inf)
    import math
    k = round(v / q, 6); return (math.ceil(k) if up else math.floor(k)) * q

def envelope_cfg(spec):
    """(cfg or None, errors): clip_character.accepted_envelope, validated (see the block comment). (None, []) when not declared"""
    import re
    cc = spec.get("clip_character") or {}; e = cc.get("accepted_envelope") if isinstance(cc, dict) else None
    if e is None: return None, []
    if clip_mode(spec) == "plain": return None, ["clip_character.accepted_envelope is declared but clip_mode is plain: only a character Clip reads it"]
    if not isinstance(e, dict): return None, ["clip_character.accepted_envelope must be an object"]
    E = []; isnum = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and np.isfinite(v)
    xf = sorted(k for k in e if k not in ENV_FIELDS and not k.startswith("_") and not k.endswith("_note"))
    if xf: E.append(f"accepted_envelope has fields the suite doesn't read: {xf}")
    pv = e.get("provenance")
    if not (isinstance(pv, dict) and isinstance(pv.get("date"), str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", pv["date"]) and isinstance(pv.get("decision"), str) and pv["decision"].strip()):
        E.append("accepted_envelope.provenance needs date (YYYY-MM-DD) and decision (the owner decision it records): an envelope without its provenance is refused")
    d = e.get("distribution"); dist = None
    if not (isinstance(d, dict) and all(isinstance(d.get(k), list) for k in ENV_DIST)):
        E.append(f"accepted_envelope.distribution needs {', '.join(ENV_DIST)} (lists): an envelope without its measured distribution is refused")
    else:
        q = d["quantiles_pct"]
        if not (all(isnum(v) for k in ENV_DIST for v in d[k]) and all(len(d[k]) == len(q) for k in ENV_DIST) and 0 in q and 100 in q and q == sorted(q)
                and all(d[k] == sorted(d[k]) for k in ENV_DIST)):
            E.append("accepted_envelope.distribution: every list numeric, as long as quantiles_pct, ascending, with the 0 and 100 % rows")
        else: dist = {k: (d[k][q.index(0)], d[k][q.index(100)]) for k in ENV_DIST if k != "quantiles_pct"}
    pm = e.get("pdl_mean_db"); lim = {k: e.get(k) for k in ("each_lu_max", "mean_lu_max", "soft_lu_max")}; au = e.get("audibility")
    if not (isinstance(pm, list) and len(pm) == 2 and all(isnum(v) for v in pm) and pm[0] < pm[1]): E.append("accepted_envelope.pdl_mean_db must be [lo, hi] dB, lo < hi")
    for k, v in lim.items():
        if not (isnum(v) and v > 0): E.append(f"accepted_envelope.{k} must be a positive number (LU)")
    if not (isinstance(au, dict) and isnum(au.get("r_max")) and 0 < au["r_max"] <= 1 and isinstance(au.get("inaudible_allowed", []), list)):
        E.append("accepted_envelope.audibility needs r_max in (0, 1] and inaudible_allowed (a list of context names)")
    elif sorted(k for k in au if k not in ("r_max", "inaudible_allowed") and not k.startswith("_") and not k.endswith("_note")):
        E.append(f"accepted_envelope.audibility has fields the suite doesn't read: {sorted(k for k in au if k not in ('r_max', 'inaudible_allowed') and not k.startswith('_') and not k.endswith('_note'))}")
    ctx = e.get("contexts")
    if not (isinstance(ctx, dict) and ctx and all(isinstance(v, dict) for v in ctx.values())): E.append("accepted_envelope.contexts must be {name: knobs} (non-empty)")
    elif isinstance(au, dict) and isinstance(au.get("inaudible_allowed"), list):
        miss = [n for n in au["inaudible_allowed"] if n not in ctx]
        if miss: E.append(f"accepted_envelope.audibility.inaudible_allowed names contexts the envelope doesn't list: {miss}")
    for k, lo_, hi_ in (("di_seconds", 1, 60), ("soft_db", -40, 0)):
        if k in e and not (isnum(e[k]) and lo_ <= e[k] <= hi_): E.append(f"accepted_envelope.{k} must be in [{lo_}, {hi_}]")
    if not E and dist:   # (the envelope contains its own measurement, and no more than the rounding rule allows: else growth)
        chk_ = [("pdl_mean_db lo", pm[0], dist["pdl_mean_db"][0], _env_out(dist["pdl_mean_db"][0] - 0.05, 0.1, False), False),
                ("pdl_mean_db hi", pm[1], dist["pdl_mean_db"][1], _env_out(dist["pdl_mean_db"][1] + 0.05, 0.1, True), True),
                ("each_lu_max", lim["each_lu_max"], dist["each_lu"][1], _env_out(dist["each_lu"][1] + 0.05, 0.1, True), True),
                ("mean_lu_max", lim["mean_lu_max"], dist["mean_lu"][1], _env_out(dist["mean_lu"][1] + 0.05, 0.1, True), True),
                ("soft_lu_max", lim["soft_lu_max"], dist["soft_lu"][1], _env_out(dist["soft_lu"][1] + 0.05, 0.1, True), True),
                ("audibility.r_max", au["r_max"], dist["R"][1], _env_out(dist["R"][1], 0.01, True), True)]
        for nm, v, ext, rnd, up in chk_:
            if (v < ext - 1e-9) if up else (v > ext + 1e-9): E.append(f"accepted_envelope.{nm} {v:g} doesn't contain its own measured extreme {ext:g}")
            elif (v > rnd + 1e-9) if up else (v < rnd - 1e-9): E.append(f"envelope growth: accepted_envelope.{nm} {v:g} is wider than the rounding rule allows from its measured extreme {ext:g} ({rnd:.2f})")
    if E: return None, E
    return {"pdl": (float(pm[0]), float(pm[1])), "each": float(lim["each_lu_max"]), "mean": float(lim["mean_lu_max"]), "soft": float(lim["soft_lu_max"]),
            "r_max": float(au["r_max"]), "allowed": list(au.get("inaudible_allowed", [])), "contexts": ctx, "dist": dist, "di_seconds": float(e.get("di_seconds", 8)),
            "soft_db": float(e.get("soft_db", -12)), "label": e.get("label", ""), "provenance": pv}, []

def envelope_on(spec):
    """True when a valid accepted_envelope replaces rule c for this amp"""
    return envelope_cfg(spec)[0] is not None

def envelope_stimuli(cc, cfg):
    """([(name, x)] the DIs from their start_s (else the file start) for di_seconds, [missing paths]) of clip_character.loudness_dis"""
    ld = loudness_dis_spec(cc); out, miss = [], []
    for e in (ld["dis"] if ld else []):
        e = {"path": e} if isinstance(e, str) else e; x, path = load_real_di(e["path"], float(e.get("start_s", 0.0)), cfg["di_seconds"])
        if x is None: miss.append(e["path"]); continue
        out.append((os.path.splitext(os.path.basename(path))[0], x))
    return out, miss

def envelope_judge(cfg, name, m):
    """the envelope's rules at one context on its measures m {"dpdl": [per DI], "lu": [(REC, AMP) per DI], "soft": (REC, AMP), "R", "w",
    "aud"}: (failures, text). A NaN measure fails"""
    bad = []; fin = lambda v: v is not None and np.isfinite(v)
    pm = float(np.mean(m["dpdl"])) if m["dpdl"] else float("nan"); each = max((abs(v) for p in m["lu"] for v in p), default=float("nan"))
    mean = max(abs(float(np.mean([p[i] for p in m["lu"]]))) for i in range(2)) if m["lu"] else float("nan"); soft = max(abs(v) for v in m["soft"])
    line = 1 - m["w"] * (1 - m["aud"]); inaud = fin(m["R"]) and m["R"] > line
    if not (fin(pm) and cfg["pdl"][0] <= pm <= cfg["pdl"][1]): bad.append(f"mean pdl change {pm:+.2f} dB outside [{cfg['pdl'][0]:g}, {cfg['pdl'][1]:g}]")
    if not (fin(each) and each <= cfg["each"]): bad.append(f"a DI's loudness change {each:.2f} LU over {cfg['each']:g}")
    if not (fin(mean) and mean <= cfg["mean"]): bad.append(f"the DIs' mean loudness change {mean:.2f} LU over {cfg['mean']:g}")
    if not (fin(soft) and soft <= cfg["soft"]): bad.append(f"the soft pick's loudness change {soft:.2f} LU over {cfg['soft']:g}")
    if not (fin(m["R"]) and m["R"] <= cfg["r_max"]): bad.append(f"difference R {m['R']:.4f} over r_max {cfg['r_max']:g}")
    if inaud and name not in cfg["allowed"]: bad.append(f"Clip inaudible here (R {m['R']:.4f} over {line:.4f} at weight {m['w']:.2f}), not in inaudible_allowed")
    txt = (f"mean pdl {pm:+.2f} dB [{cfg['pdl'][0]:g}, {cfg['pdl'][1]:g}]; each {each:.2f} LU (max {cfg['each']:g}); mean {mean:.2f} LU (max {cfg['mean']:g}); "
           f"soft {soft:.2f} LU (max {cfg['soft']:g}); R {m['R']:.4f} (max {cfg['r_max']:g}; inaudible over {line:.4f} at weight {m['w']:.2f}"
           + (", inaudible: allowed" if inaud and name in cfg["allowed"] else ", inaudible" if inaud else "") + ")")
    return bad, txt, {"pdl_mean_db": pm, "each_lu": each, "mean_lu": mean, "soft_lu": soft, "R": m["R"], "w": m["w"], "inaudible": bool(inaud)}

def envelope_measure(amp, cc, cfg, ck, v, st):
    """one context at Clip v: {"y": the first DI at REC, "pdl": [per DI, REC], "lu": [(REC, AMP) per DI], "soft": (REC, AMP), "hd": the DIs'
    mean playing distortion at REC (dB)}"""
    PM = _perceptual(); knob = cc.get("knob", "clip"); alin = 10 ** (cc.get("linear_db", -40.0) / 20); k_ = dict(ck, **{knob: v})
    o = {"pdl": [], "lu": [], "hd": []}
    for i, (_, x) in enumerate(st):
        y = amp.render(x, k_, cab=True); yl = amp.render(x * alin, k_, cab=True) / alin
        if i == 0: o["y"] = y
        o["pdl"].append(float(PM.pdl_of(y, yl))); o["hd"].append(float(playing_hd_db(y, yl))); o["lu"].append((PM.loudness(y), PM.loudness(amp.render(x, k_, cab=False))))
    xs = st[0][1] * 10 ** (cfg["soft_db"] / 20); o["soft"] = (PM.loudness(amp.render(xs, k_, cab=True)), PM.loudness(amp.render(xs, k_, cab=False)))
    o["hd"] = float(np.mean(o["hd"])); return o

def t_clip_envelope(amp, R, pool, quick, di=None):
    """(2026-12-11, the lead) clip_character.accepted_envelope at every listed context (deep tier): see the block comment"""
    cc = amp.s.get("clip_character") or {}
    if not isinstance(cc, dict) or "accepted_envelope" not in cc: return
    cfg, E = envelope_cfg(amp.s)
    print("clip_envelope: Clip 10 against Clip 0 at every context of the accepted envelope (rule c's replacement for this amp)")
    if E: R.check("clip_envelope", "declaration", False, "; ".join(E)); return
    st, miss = envelope_stimuli(cc, cfg)
    if miss or not st:
        R.check("clip_envelope", "stimuli", False, f"[not covered: private DI] {missing_di_note(miss) if miss else 'no loudness_dis'}: the envelope is not judged (WARN; FAIL under --strict)", warn_only=not STRICT["on"]); return
    PM = _perceptual(); aud = cc.get("audible_r", LIMITS["cc_audible_r"]); names = list(cfg["contexts"])
    M = dict(pool.map(lambda j: (j, envelope_measure(amp, cc, cfg, cfg["contexts"][j[0]], j[1], st)), [(n, v) for n in names for v in (0, 10)]))
    got = []; bads = 0
    for n in names:
        a, b = M[(n, 0)], M[(n, 10)]; w = clip_hd_weight(cc, a["hd"]); w = 1.0 if w is None else w
        m = {"dpdl": [q - p for p, q in zip(a["pdl"], b["pdl"])], "lu": [(PM.loud_delta(q[0], p[0]), PM.loud_delta(q[1], p[1])) for p, q in zip(a["lu"], b["lu"])],
             "soft": (PM.loud_delta(b["soft"][0], a["soft"][0]), PM.loud_delta(b["soft"][1], a["soft"][1])), "R": float(PM.difference_R(a["y"], b["y"])), "w": float(w), "aud": aud}
        bad, txt, vals = envelope_judge(cfg, n, m); bads += bool(bad); got.append((n, vals))
        R.check("clip_envelope", n, not bad, ("; ".join(bad) + " | " if bad else "") + txt); R.rows[-1]["data"] = dict(vals, knobs=cfg["contexts"][n])
    for n in cfg["allowed"]:   # (2026-12-11, the coordinator) an allow-list entry the suite measures audible is stale: visible, so it can't go inaudible later unseen
        v_ = dict(got).get(n)
        if v_ is not None and not v_["inaudible"]:
            R.check("clip_envelope", f"{n}: inaudible_allowed entry (stale)", False, f"listed in audibility.inaudible_allowed but measured audible here (R {v_['R']:.4f}, weight {v_['w']:.2f}): drop it from the list, "
                    "or a later drift to inaudible would pass unseen", warn_only=True)
    qs = [0, 5, 25, 50, 75, 95, 100]; pct = lambda k: [float(np.percentile([v[k] for _, v in got], q_)) for q_ in qs]
    inaud = [n for n, v in got if v["inaudible"]]
    R.check("clip_envelope", "summary (data)", True, f"[data] {cfg['label']} ({cfg['provenance'].get('date')}): {len(names)} contexts, {bads} outside; measured 0/100 %: "
            + "; ".join(f"{k} {pct(k)[0]:.3g} .. {pct(k)[-1]:.3g} (declared {cfg['dist'][k][0]:.3g} .. {cfg['dist'][k][1]:.3g})" for k in ("pdl_mean_db", "each_lu", "mean_lu", "soft_lu", "R"))
            + f"; inaudible {len(inaud)}: {', '.join(inaud) or 'none'}")
    R.rows[-1]["data"] = {"quantiles_pct": qs, **{k: pct(k) for k in ("pdl_mean_db", "each_lu", "mean_lu", "soft_lu", "R")}, "inaudible": inaud}

# (2026-12-11, the lead, from Rindu's ruling) clip_character.halves_guard {limit, minimax_worst, date, ruling, law?}: a plain Clip
# keeps the written halves exemption ("pure level knobs and Clip are exempt") only under a regression guard: one uniform half-share
# limit, the minimax law's worst + 1 point (limit = minimax_worst + 0.01), at every quarters context, on the measure t_quarters uses
# for the Clip's declared class (gain: the gain composite PDL + onset; tone, sag likewise), with the same quarter_half_min_db gate.
# Dated and labelled a delegated ruling. Without it a plain Clip gets the generic 60 % half rule: the exemption never becomes no check.
HG_FIELDS = ("limit", "minimax_worst", "date", "ruling", "law")

def halves_guard_cfg(spec):
    """(cfg or None, errors): clip_character.halves_guard validated; (None, []) when not declared. cfg {knob, limit, worst, date, ruling, law}"""
    import re
    cc = spec.get("clip_character") or {}; g = cc.get("halves_guard") if isinstance(cc, dict) else None
    if g is None: return None, []
    if clip_mode(spec) != "plain": return None, ["clip_character.halves_guard is declared but clip_mode is not plain: only a plain Clip keeps the halves exemption under a guard (nothing reads it here)"]
    if not isinstance(g, dict): return None, ["clip_character.halves_guard must be an object"]
    E = []; isnum = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and np.isfinite(v); knob = cc.get("knob", "clip")
    xf = sorted(k for k in g if k not in HG_FIELDS and not k.startswith("_") and not k.endswith("_note"))
    if xf: E.append(f"halves_guard has fields the suite doesn't read: {xf}")
    L, W = g.get("limit"), g.get("minimax_worst")
    if not (isnum(L) and 0.5 < L <= 1.0): E.append("halves_guard.limit must be a fraction in (0.5, 1]")
    if not (isnum(W) and 0.5 <= W < 1.0): E.append("halves_guard.minimax_worst must be a fraction in [0.5, 1)")
    if not (isinstance(g.get("date"), str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", g["date"])): E.append("halves_guard.date (YYYY-MM-DD) is required")
    if not (isinstance(g.get("ruling"), str) and "delegated" in g["ruling"].lower()): E.append("halves_guard.ruling is required and must label it a delegated ruling")
    if "law" in g and not isinstance(g["law"], str): E.append("halves_guard.law must be a string")
    kc = (spec.get("knob_class") or {}).get(knob)
    if kc not in ("gain", "tone", "sag"): E.append(f"halves_guard: the Clip knob {knob!r} is class {kc!r}: the half rule (and so its guard) judges only gain, tone and sag knobs; declare its knob_class")
    if knob not in (spec.get("quarter_knobs") or []): E.append(f"halves_guard: the Clip knob {knob!r} is not in quarter_knobs: nothing would judge the guard")
    if knob in (spec.get("quarter_half_max") or {}): E.append(f"halves_guard and quarter_half_max both set {knob!r}'s half limit: declare one")
    if isnum(L) and isnum(W) and not E:
        if L < W + 0.01 - 1e-6: E.append(f"halves_guard.limit {L:g} is under minimax_worst + 0.01 ({W + 0.01:.4f}): the guard is the minimax worst + 1 point")
        elif L > W + 0.01 + 1e-6: E.append(f"guard growth: halves_guard.limit {L:g} is over minimax_worst + 0.01 ({W + 0.01:.4f})")
    if E: return None, E
    return {"knob": knob, "limit": float(L), "worst": float(W), "date": g["date"], "ruling": g["ruling"], "law": g.get("law", "")}, []

# (2026-12-12, the coordinator's approval) spec "halves_watch" {knob: {"recorded": fraction, "date": "YYYY-MM-DD", "_note"}}: a knob the
# half rule judges (in quarter_knobs, class gain, tone or sag; not under quarter_half_max or a Clip halves guard) has its measured worst
# half share (the largest over the gated contexts, unrounded: the value its PASS / FAIL rows round) held near the recorded one: more than
# HW_TOL over it FAILs (drift towards the limit shows before the limit fails), more than HW_TOL under it WARNs (the record is stale:
# re-record it). The half rule itself stays the gate. Every halves-judged knob gets the measured-worst row (data only) either way.
HW_TOL = 0.005
HW_FIELDS = ("recorded", "date")

def halves_watch_cfg(spec):
    """({knob: {recorded, date}}, errors); ({}, []) without the key"""
    import re
    w = spec.get("halves_watch")
    if w is None: return {}, []
    if not isinstance(w, dict) or not w: return {}, ["halves_watch must be a non-empty {knob: {recorded, date}} object"]
    E = []; out = {}; ks = spec.get("quarter_knobs") or spec.get("knobs", []); kc = spec.get("knob_class") or {}
    hg = halves_guard_cfg(spec)[0]; qhm = spec.get("quarter_half_max") or {}
    for k, v in w.items():
        if k.startswith("_"): continue
        if not isinstance(v, dict): E.append(f"halves_watch.{k} must be an object {{recorded, date}}"); continue
        xf = sorted(f for f in v if f not in HW_FIELDS and not f.startswith("_") and not f.endswith("_note"))
        if xf: E.append(f"halves_watch.{k} has fields the suite doesn't read: {xf}")
        r_ = v.get("recorded")
        if not (isinstance(r_, (int, float)) and not isinstance(r_, bool) and np.isfinite(r_) and 0.5 <= r_ <= 1.0): E.append(f"halves_watch.{k}.recorded must be a half share in [0.5, 1]")
        if not (isinstance(v.get("date"), str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v["date"])): E.append(f"halves_watch.{k}.date (YYYY-MM-DD) is required")
        if k not in ks: E.append(f"halves_watch: {k!r} is not a quarters knob: nothing measures its halves")
        elif kc.get(k) not in ("gain", "tone", "sag"): E.append(f"halves_watch: {k!r} is class {kc.get(k)!r}: the half rule judges only gain, tone and sag knobs")
        if k in qhm: E.append(f"halves_watch: {k!r} has a quarter_half_max override: its limit is reference-derived, watch one or the other")
        if hg and k == hg["knob"]: E.append(f"halves_watch: {k!r} is the Clip under halves_guard, which already holds its worst (the measured-worst row there)")
        out[k] = v
    return ({} if E else out), E

def halves_watch_rows(R, HW, seen, judged):
    """the measured-worst row (data) for every halves-judged knob, and the watch verdict for the watched ones"""
    for k in sorted(judged | set(HW)):
        sk = seen.get(k, [])
        if not sk:
            R.check("quarters", f"{k} halves: measured worst", True, "[data] no context moves its measure past the gate (quarter_half_min_db): no half share measured")
            if k in HW: R.check("quarters", f"{k} halves watch", False, f"[not covered] recorded {HW[k]['recorded']:.4f} ({HW[k]['date']}) but no context passes the gate here: the watch judged nothing", warn_only=not STRICT["on"])
            continue
        cn, h1, h2 = max(sk, key=lambda t_: max(t_[1], t_[2])); w = max(h1, h2)
        R.check("quarters", f"{k} halves: measured worst", True, f"[data] measured worst {w:.4f} ({cn}, 0-5 {h1:.1%} / 5-10 {h2:.1%}) over {len(sk)} gated contexts"); R.rows[-1]["data"] = {"worst": w, "context": cn, "h1": h1, "h2": h2}
        if k in HW:
            r_ = float(HW[k]["recorded"]); d = w - r_
            if d > HW_TOL + 1e-12: R.check("quarters", f"{k} halves watch", False, f"measured worst {w:.4f} ({cn}) is {d:+.4f} over the recorded {r_:.4f} ({HW[k]['date']}; tolerance {HW_TOL:g}): drifting towards the half limit")
            elif d < -HW_TOL - 1e-12: R.check("quarters", f"{k} halves watch", False, f"measured worst {w:.4f} ({cn}) is {d:+.4f} under the recorded {r_:.4f} ({HW[k]['date']}): the record is stale, re-record it", warn_only=True)
            else: R.check("quarters", f"{k} halves watch", True, f"measured worst {w:.4f} ({cn}) within {HW_TOL:g} of the recorded {r_:.4f} ({HW[k]['date']}; {d:+.4f})")

def halves_guard_worst_row(R, HG, seen):
    """(2026-12-11, the coordinator) the guard's measured worst (the largest half share over the gated contexts, to 4 places: the
    number to declare as minimax_worst) against the declared one: a WARN when they differ by more than half a point (a stale guard,
    or one declared from another measure); no gated context: [not covered] WARN (FAIL under --strict)"""
    if not seen:
        R.check("quarters", "Clip halves guard: measured worst", False, "[not covered] no context moves Clip's measure past the gate: the guard judged nothing", warn_only=not STRICT["on"]); return
    cn, h1, h2 = max(seen, key=lambda t_: max(t_[1], t_[2])); w = max(h1, h2); d = w - HG["worst"]
    R.check("quarters", "Clip halves guard: measured worst", abs(d) <= 0.005, f"measured worst {w:.4f} at {cn} (0-5 {h1:.1%} / 5-10 {h2:.1%}) over {len(seen)} gated contexts; declared minimax_worst "
            f"{HG['worst']:.4f} ({d:+.4f}){': they differ by more than half a point: re-declare from this measure (minimax_worst = the suite measured worst)' if abs(d) > 0.005 else ''}", warn_only=True)

# (2026-12-12, the coordinator's ruling) per-half audibility on an envelope amp: clip_character's halves and clip_wide's kind change are
# judged at the shipped cap against the standard threshold (1 - w (1 - audible_r)); the clip_ceiling comparison ("audible at margin x
# hold-legal ceiling") is not made there, the envelope being the ceiling; a context on audibility.inaudible_allowed (its name, or the
# same knobs laid over fixed and base, the Clip knob aside) is exempt and says so; every other inaudible half FAILs
def envelope_aud_exempt(spec, name, knobs):
    """the inaudible_allowed entry this context is (its name, else the same knobs over fixed and base, the Clip knob aside), or None"""
    cfg = envelope_cfg(spec)[0]
    if cfg is None: return None
    if name in cfg["allowed"]: return name
    kb = (spec.get("clip_character") or {}).get("knob", "clip")
    norm = lambda kn: {k_: float(v_) for k_, v_ in {**spec.get("fixed", {}), **spec.get("base", {}), **kn}.items() if k_ != kb and isinstance(v_, (int, float))}
    me = norm(knobs)
    return next((n for n in cfg["allowed"] if norm(cfg["contexts"].get(n, {})) == me), None)

def envelope_aud_rows(spec, name, knobs, msgs):
    """(failures, information) for the per-half audibility messages msgs (the halves not audible at the shipped cap) on an envelope amp"""
    if not msgs: return [], []
    ex = envelope_aud_exempt(spec, name, knobs)
    if ex is not None:
        return [], [f"[accepted_envelope inaudible_allowed: {ex}] per-half audibility exempt here (reported): " + "; ".join(msgs)]
    return [m_ + " (accepted_envelope: judged at the shipped cap; the envelope is the ceiling, and this context is not on its inaudible_allowed)" for m_ in msgs], []

# (2026-12-11, the lead) the clip_character keys the suite reads; any other key (not a "_" note, not "..._note") is refused
CC_KEYS = frozenset("accepted_envelope halves_guard audibility_steps audible_r clean_hd_full_db clean_hd_full_db_ci clean_hd_max_db clean_hd_max_db_ci clean_thd_max clip_calib "
                    "clip_ceiling clip_hold_set clip_margin contexts exempt_pdl_db exempt_width_db gain_knob half_rule heard_outputs held_notes hold_set jubilee knob level "
                    "linear_db loudness loudness_dis max_lu min_attack_db min_crest_db min_descriptors min_rough_rel min_sharp_rel min_spread_db pdl_floor_db pdl_window "
                    "preamp_knobs real_di steps symmetric_arg wide_gain_knobs wide_hot_master wide_low_knob wide_low_master window_units".split())

def cc_key_rows(spec, check, R):
    """(2026-12-11, the lead) a clip_character key the suite doesn't read FAILs (it used to be ignored silently); its envelope's
    declaration errors FAIL here too, in every tier"""
    cc = spec.get("clip_character")
    if not isinstance(cc, dict): return
    unk = sorted(k for k in cc if k not in CC_KEYS and not k.startswith("_") and not k.endswith("_note"))
    if unk: R.check(check, "clip_character keys", False, f"clip_character has keys the suite doesn't read: {unk} (an unread declaration is refused; notes start with _ or end with _note)")
    if "accepted_envelope" in cc:
        cfg, E = envelope_cfg(spec)
        R.check(check, "accepted_envelope", not E, "; ".join(E) if E else f"declared: {cfg['label']} ({cfg['provenance']['date']}; {cfg['provenance']['decision']}): rule c (the loudness / pdl hold windows "
                f"and the hold set's rule-c check) is replaced for this amp by the envelope over {len(cfg['contexts'])} contexts (clip_envelope, deep tier)")
    if "halves_guard" in cc:
        hg, he = halves_guard_cfg(spec)
        R.check(check, "Clip halves guard", not he, ("; ".join(he) + ": the generic half rule applies to Clip") if he else
                f"declared ({hg['date']}; {hg['ruling']}): Clip's half rule is the uniform limit {hg['limit']:.1%} (minimax worst {hg['worst']:.1%} + 1 point) at every quarters context")

def clip_plain_rows(spec, check, R):
    """(2026-12-11, the lead) a plain Clip's declaration: a Clip knob exists, every Clip knob is listed in quarter_knobs (so the
    knobs-clearly-audible checks judge it), and none of the character Clip's declarations (clip_margin, a hold set, clip_ceiling)
    is made, since nothing would read them. FAIL rows otherwise; one PASS row with PLAIN_NOTE. Returns the problems ([] if none)"""
    ks = sorted(clip_knob_names(spec)); qk = spec.get("quarter_knobs"); E = []
    if not ks: E.append("clip_mode is plain but there is no Clip knob (a knob named clip, or clip_character.knob)")
    miss = [k for k in ks if not (isinstance(qk, list) and k in qk)]
    if miss: E.append(f"{', '.join(miss)} not listed in quarter_knobs" + ("" if isinstance(qk, list) else " (the spec has no quarter_knobs list)") + ": a plain Clip is judged by the knobs-clearly-audible checks, so it must be a quarter knob")
    cc = spec.get("clip_character") or {}; cfg = spec.get("clip_ceiling") or cc.get("clip_ceiling") or {}
    used = (["clip_ceiling"] if spec.get("clip_ceiling") or cc.get("clip_ceiling") else []) + (["clip_margin"] if any("clip_margin" in d for d in (spec, cc, cfg)) else []) \
        + (["a hold set"] if any(k_ in d for d in (spec, cc, cfg) for k_ in ("hold_set", "clip_hold_set")) else [])
    if used: E.append(f"clip_mode is plain but the spec declares {', '.join(used)}: only a character Clip reads them (remove them, or declare clip_mode character)")
    if E: R.check(check, f"clip_mode plain", False, "; ".join(E))
    else: R.check(check, "clip_mode plain", True, f"{PLAIN_NOTE}: {', '.join(ks)} in quarter_knobs (knobs clearly audible); clip_margin, a hold set and clip_ceiling not required; "
                  "clip_character's loudness / apparent-distortion hold rows, clip_wide and clip_ceiling skipped")
    return E

def clip_ceiling_search(legal, cmax):
    """(2026-12-07) the hold-legal ceiling up the ray: legal(s) -> (passes, payload, why). The full ceiling if it passes there; else
    bisected from 0 (Clip does nothing: the hold passes trivially) to 0.05 of a cap. (s, the payload at s or None at s 0, the
    binding failure just above s)"""
    ok, pay, why = legal(1.0)
    if ok: return 1.0, pay, ""
    lo, hi, plo, bind = 0.0, 1.0, None, why
    while (hi - lo) * cmax > 0.05:
        mid = (lo + hi) / 2; ok, pay, why = legal(mid)
        if ok: lo, plo = mid, pay
        else: hi, bind = mid, why
    return lo, plo, bind

def clip_ceiling_setup(amp, cc, check, R, ctx_knobs, x, pool):
    """(2026-12-06; 2026-12-07, the lead's rulings) the guard, then: (d) the absolute argument on the ray reproduces the shipped
    form's own argument at the full ceiling (the lift at t 1, or the same caps); the declared clip_margin (undeclared: 1, judged at
    the full ceiling, a [not covered] WARN); the declared hold set (undeclared: this check's own hold only, a [not covered] WARN;
    the ceiling can then sit above the amp's own procedure's, so it errs strict). A malformed field is a [not covered] FAIL and
    nothing is waived. {"ray", "cmax", "margin", "hs"} or None"""
    clip_decl_check(amp.s, check, R)   # (2026-12-07) with or without a clip_ceiling
    at, span = clip_ceiling_guard(amp, cc, check, R, ctx_knobs, x)
    if not at: return None
    ray, cmax = clip_ceiling_ray(amp.s)
    if ray is None: R.check(check, "clip_ceiling", False, "[not covered] clip_ceiling has no absolute caps for 'arg': margin x the ceiling can't be rendered; nothing is waived"); return None
    knob = cc.get("knob", "clip"); k0 = ctx_knobs[0]
    a_, b_ = np.asarray(amp.render(x, dict(k0, **{knob: 10}, **ray(1.0))), float), np.asarray(amp.render(x, dict(k0, **{knob: 10}, **at(1.0))), float)
    e_d = float(np.max(np.abs(a_ - b_))) / max(float(np.max(np.abs(b_))), 1e-12)
    if not e_d <= 1e-6: R.check(check, "clip_ceiling", False, f"[not covered] the absolute caps at the ceiling ({ray(1.0)}) differ from {at(1.0)} by {e_d:.1e} (re peak): the ray isn't the ceiling the shipped form lifts to; nothing is waived"); return None
    margin, merr, mmiss = clip_margin_cfg(amp.s)
    if merr: R.check(check, "clip_margin", False, f"[not covered] {merr}: nothing is waived"); return None
    # (an undeclared margin: 1, the full ceiling, the strictest; reported by clip_decl_check above)
    hs, herr = hold_set_cfg(amp.s)
    if herr: R.check(check, "clip_ceiling.hold_set", False, f"[not covered] {herr}: nothing is waived"); return None
    H = None
    if hs is not None:   # (an undeclared hold set: this check's own hold only, which errs strict; reported by clip_decl_check above)
        H = HoldSet(amp, cc, hs, pool)
        if not H.st: R.check(check, "clip_ceiling.hold_set", False, "[not covered: private DI] none of the hold set's stimuli is here (" + "; ".join(H.notes) + "): this check's own hold only (it errs strict)", warn_only=True); H = None
        elif H.notes: R.check(check, "clip_ceiling.hold_set", False, f"[not covered: private DI] the hold set runs on {len(H.st)} stimuli without: " + "; ".join(H.notes) + " (a missing stimulus can only raise the ceiling: it errs strict)", warn_only=True)
    return {"ray": ray, "cmax": cmax, "margin": margin, "hs": H}

def clip_cap_txt(CE, s): return ", ".join(f"{k}={v}" for k, v in CE["ray"](s).items())

def check_knob_names(spec, knobs, extra=()):
    """raise ValueError on a knob name the spec doesn't declare (a typo renders the default silently), or one that collides with a
    render keyword or the cab_on / cab_off keys (Rindu: cab=0 as a knob was overridden by cab_on, the cab stayed on)"""
    allowed = spec_arg_names(spec) | set(extra); cabk = set((spec.get("cab_on") or {}).keys()) | set((spec.get("cab_off") or {}).keys())
    cs, _, cerr = cab_switch_spec(spec); cs = None if cerr else cs; cabk -= {cs}   # (2026-12-04) the declared cab switch is a plug-in parameter: set and moved as a knob
    for k in knobs:
        name = str(k).split("@")[0]
        if name == cs and cs in (set((spec.get("cab_on") or {}).keys()) & set((spec.get("cab_off") or {}).keys())): continue   # (even when it is named "cab")
        if name in RENDER_KEYWORDS or name in cabk:
            raise ValueError(f"'{name}' is a render keyword or the cab switch: pass cab=True/False (or the keyword) to render, not a knob")
        if name not in allowed:
            raise ValueError(f"unknown knob '{name}' for {spec.get('name', 'this amp')}: not in the spec's knobs, switch_knobs, fixed, base, contexts or render_args")

class Amp:
    def __init__(self, spec, cli=None):
        self.s = spec; self.cli = os.path.expanduser(cli or spec["cli"]); self.tmp = tempfile.mkdtemp(prefix="ampsan_")
        self.n = 0
    def args(self, knobs, cab=True):
        check_knob_names(self.s, knobs, getattr(self, "extra_names", ()))   # (2026-12-03; 2026-12-06: plus the renderer's own preset parameters, extra_names) an unknown or colliding name raises: it used to render the default silently
        k = dict(self.s.get("fixed", {})); k.update(self.s["base"]); k.update(knobs); cs, _, cerr = cab_switch_spec(self.s); cs = None if cerr else cs
        k.update({a: b for a, b in (self.s["cab_on"] if cab else self.s["cab_off"]).items() if not (a == cs and a in knobs)})   # (2026-12-04: a cab_switch value set as a knob wins)
        return [f"{a}={b}" for a, b in k.items()]
    def render(self, x, knobs, cab=True, sr=SR, tail=0.0, keep_channels=False, guard_allow=False):
        x = np.concatenate([x, np.zeros(int(tail * sr))]).astype(np.float32)
        self.n += 1; i = f"{self.tmp}/{os.getpid()}_{self.n}_{np.random.randint(1e9)}"
        if self.s["io"] == "f32":
            x.tofile(i + ".in"); pr = subprocess.run([self.cli, i + ".in", i + ".out", str(sr)] + self.args(knobs, cab), check=True,
                                                     capture_output=True)
            y = np.fromfile(i + ".out", np.float32).astype(float)
        else:
            import soundfile as sf
            sf.write(i + ".in.wav", x, sr, subtype="FLOAT")
            pr = subprocess.run([self.cli, i + ".in.wav", i + ".out.wav"] + self.args(knobs, cab), check=True, capture_output=True)
            y, _ = sf.read(i + ".out.wav")
            if y.ndim == 2 and keep_channels: y = y
            else: y = y if y.ndim == 1 else y.mean(1)
        guard_record(self, pr.stderr, knobs, sr, guard_allow)   # (2026-12-03) the engine's guard trips, from stderr; guard_allow per render (nan_recovery)
        for f in os.listdir(self.tmp):
            if f.startswith(os.path.basename(i)): os.remove(os.path.join(self.tmp, f))
        if y.ndim == 1 and keep_channels: y = np.stack([y, y], 1)
        if len(y) >= len(x): return y[:len(x)]
        return np.concatenate([y, np.zeros((len(x) - len(y),) + y.shape[1:])])

# ---------------------------------------------------------------- engine guard trips (2026-12-03)
# (2026-12-03, the lead's ruling, after Hanwell 1.3.0 shipped a crash: below ~20 kHz host rate an output pole designed above
# Nyquist went unstable and NaN reached (int) table indices, an out-of-bounds read on x86; on arm64 the cast saturates and the
# engine's guard hid it, so the rates checks passed) a guard trip (a sanitize, a DivergenceGuard reset) in any check but
# nan_recovery is a FAIL (nan_recovery's renders pass guard_allow=True: per render, so concurrent checks or deferred renders can't
# put a trip in the wrong bucket). The renderer reports its trips on stderr in every render (spec guard_report: {"stderr_regex": a regex
# whose group 1 is the render's trip count, e.g. "^guard_trips=(\\d+)$"}); a render that reports nothing is a FAIL too
# (never a silent pass), and a spec without guard_report FAILs "[not covered]". The log goes into shard files and the merge.
GUARD = {"log": [], "allow": False, "renders": 0}

def guard_record(amp, stderr, knobs, sr, allowed=False):
    gr = amp.s.get("guard_report")
    if not gr: return
    import re
    txt = stderr.decode("utf-8", "replace") if isinstance(stderr, (bytes, bytearray)) else str(stderr or "")
    ms = re.findall(gr["stderr_regex"], txt, re.M); GUARD["renders"] += 1
    setting = " ".join(f"{k}={v}" for k, v in sorted(knobs.items()) if "@" not in str(k))[:160] + (" (+moves)" if any("@" in str(k) for k in knobs) else "")
    if not ms: GUARD["log"].append({"kind": "unreported", "setting": setting, "sr": sr}); return
    n = sum(int(m if isinstance(m, str) else m[0]) for m in ms)
    if n: GUARD["log"].append({"kind": "trip", "n": n, "setting": setting, "sr": sr, "allowed": bool(allowed)})

def guard_rows(amp, R, logs=()):
    """the guard verdict at the end of a run (or a merge, with the shards' logs): zero trips outside nan_recovery, and every
    render reported its count"""
    if not amp.s.get("guard_report"):
        R.check("guard", "trips", False, "[not covered] the spec names no guard report (guard_report: {\"stderr_regex\": ...}): the engine's sanitize / divergence-guard trips can't be seen, so a NaN it hides passes"); return
    seen = set(); log = []
    for e in list(GUARD["log"]) + [e for l in logs for e in l]:
        k = json.dumps(e, sort_keys=True)
        if k not in seen: seen.add(k); log.append(e)
    trips = [e for e in log if e["kind"] == "trip" and not e.get("allowed")]; unrep = [e for e in log if e["kind"] == "unreported"]
    allowed = sum(e["n"] for e in log if e["kind"] == "trip" and e.get("allowed"))
    R.check("guard", "trips outside nan_recovery", not trips, (f"{sum(e['n'] for e in trips)} trip(s) in {len(trips)} render(s), e.g. " + "; ".join(f"{e['n']} at {e['sr'] / 1000:g} kHz [{e['setting']}]" for e in trips[:4]))
            if trips else f"none in {GUARD['renders']} render(s) here" + (f" plus the shards'" if logs else "") + f" ({allowed} in nan_recovery, where they are the point)")
    R.check("guard", "every render reports its count", not unrep, (f"{len(unrep)} render(s) printed no line matching {amp.s['guard_report']['stderr_regex']!r}, e.g. " + "; ".join(f"{e['sr'] / 1000:g} kHz [{e['setting']}]" for e in unrep[:3]))
            if unrep else "every render reported")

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
    # (2026-11-28, Hanwell) known_exceptions let a failing check at one named setting pass as WARN. (round 3, 2026-11-28) Removed:
    # Clay, "if you turn down any knob by an infinitesimal amount, you're no longer in that exception territory". Behaviour is
    # continuous, so no single setting can be excused; a spec that still lists known_exceptions gets one FAIL per entry (main),
    # and the entries are not applied. Fix the cause, or make the criterion continuous and perceptual over a region.
    def __init__(self, known=None): self.rows = []; self.fails = 0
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

NOISE_LINE_DI = ["~/Documents/REAPER Media/studio-tools/web-recordings/the-puzzle-remains-lead.wav", "tests/reference/signals/the-puzzle-remains-lead.flac"]

def noise_line(amp):
    """(2026-11-29, Hanwell; approved) spec noise_line: the sweep's noise limit from the reference captures, in place of the fixed
    noise_db. {"knob": "gain" (default: the first gain knob), "points": [[knob value, dB], ...] (linear between them, flat past
    the ends), "di": path or [paths] (the first that exists; relative to the working directory, ~ expanded; default the puzzle
    lead from web-recordings or tests/reference/signals), "start_s" (0), "seconds" (42), "reference": text} or a plain list of
    points. The measure is the sweep's own between-note level re playing (the mean envelope over the input's quietest 8 % of
    frames less the mean over the output frames within 15 dB of its maximum), on that real DI; the limit at a row is the line
    at the setting's value of the knob (base, context and step together). It applies in every context (no WARN band).
    Returns None without the field; {"err": text} when no DI file is found."""
    nl = amp.s.get("noise_line")
    if not nl: return None
    if isinstance(nl, list): nl = {"points": nl}
    pts = sorted((float(a), float(b)) for a, b in nl["points"]); k = nl.get("knob", amp.s["gain_knobs"][0])
    cands = nl.get("di", NOISE_LINE_DI); cands = [cands] if isinstance(cands, str) else cands
    path = next((os.path.expanduser(c) for c in cands if os.path.exists(os.path.expanduser(c))), None)
    if path is None: return {"err": f"no noise_line DI here ({', '.join(cands)})", "knob": k, "pts": pts}
    import soundfile as sf
    x, fs = sf.read(path, dtype="float64"); x = x.mean(1) if x.ndim == 2 else x
    if fs != SR:
        from scipy.signal import resample_poly
        g = np.gcd(SR, fs); x = resample_poly(x, SR // g, fs // g)
    st = int(nl.get("start_s", 0) * SR); x = x[st:st + int(nl.get("seconds", 42) * SR)]
    return {"knob": k, "pts": pts, "x": x, "path": path, "ref": nl.get("reference", ""),
            "lim": lambda v: float(np.interp(v, [a for a, _ in pts], [b for _, b in pts]))}

def t_sweep(amp, R, pool, quick, di):
    print("sweep: each gain knob 0..10 (blocking, level, compression, noise)")
    ex = env_db(di); quiet = ex < np.percentile(ex, 8)
    steps = [0, 2, 4, 6, 8, 10] if quick else list(range(11))
    nl = noise_line(amp)
    if nl and "err" in nl:
        R.check("sweep", "noise_line", False, f"[not covered] {nl['err']}: the reference-derived noise limit cannot run; the fixed noise_db ({LIMITS['noise_db']:g} dB) is used instead", warn_only=True); nl = None
    if nl:
        exr = env_db(nl["x"]); quiet_r = exr < np.percentile(exr, 8); full = lambda kn: {**amp.s.get("fixed", {}), **amp.s["base"], **kn}
    for g in amp.s["gain_knobs"]:
        for ctxname, ctx in [("base", {})] + [(f"{h}=10", {h: 10}) for h in amp.s.get("hot_context", []) if h != g]:
            ys = list(pool.map(lambda v: amp.render(di, dict(ctx, **{g: v})), steps))
            es = [env_db(y) for y in ys]; prev = None; best = -1e9; msgs = []; ok = True; warns = []; nrep = []
            if nl:
                def nmeas(v):
                    er = env_db(amp.render(nl["x"], dict(ctx, **{g: v}))); return float(np.mean(er[quiet_r]) - np.mean(er[er > er.max() - 15]))
                nr = list(pool.map(nmeas, steps))
            for si, (v, y, e) in enumerate(zip(steps, ys, es)):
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
                if nl:   # (2026-11-29) the reference-derived line, on the real DI, in every context
                    nv = full(dict(ctx, **{g: v})).get(nl["knob"], 0.0); lim_ = nl["lim"](nv); nrep.append(f"{nr[si]:.1f}/{lim_:.1f}")
                    if nr[si] > lim_: bad.append(f"noise {nr[si]:.1f} dB on the real DI, over the reference line's {lim_:.1f} at {nl['knob']} {nv:g}")
                elif noise > LIMITS["noise_db"]: (bad if ctxname == "base" or noise > LIMITS.get("noise_hot_db", 0.0) else warns).append(f"noise {noise:.0f} dB")   # (round 2: FAIL within noise_hot_db at a hot context)
                if bad: ok = False; msgs.append(f"{g}={v}: " + ", ".join(bad))
                best = max(best, lvl); prev = e; pcrest = crest; pv = v
            if warns: R.check("sweep", f"{g} ({ctxname}) noise", False, "between-note hiss/hum close to the playing: " + ", ".join(warns), warn_only=True)
            nl_txt = (f"; noise on the real DI / the reference line (noise_line, {os.path.basename(nl['path'])}) at {g} {'/'.join(f'{v:g}' for v in steps)}: "
                      + " ".join(nrep) + " dB" + (f" ({nl['ref']})" if nl["ref"] else "")) if nl else ""
            R.check("sweep", f"{g} ({ctxname})", ok, ("; ".join(msgs) if msgs else
                    f"level {np.mean(es[0][es[0] > es[0].max() - 15]):.1f} -> {np.mean(es[-1][es[-1] > es[-1].max() - 15]):.1f} dB, "
                    f"noise at 10 {np.mean(es[-1][quiet]) - np.mean(es[-1][es[-1] > es[-1].max() - 15]):.0f} dB") + nl_txt)

def hot_corners(amp):
    c = [("base", {})] + [(f"{g}=10", {g: 10}) for g in amp.s["gain_knobs"]]
    c.append(("all gain 10", {g: 10 for g in amp.s["gain_knobs"]}))
    c += [(f"{p['name']}", p["knobs"]) for p in amp.s.get("presets", [])]
    return c

def touch_clip_rows(amp, rows):
    """(2026-12-06, ruled) (rows, info, comp) for the touch check: info {row name: the gated Clip 0 row's name} for each row whose
    character Clip (clip_character.knob, base laid under) is above 0; comp {companion name: its row's name} for the "<row> at
    Clip 0" rows added where no row already has those settings at Clip 0. Without clip_character, rows unchanged (2026-12-11: and for a
    plain Clip, clip_mode plain: its touch is judged as set)"""
    cck = (clip_cc_char(amp.s) or {}).get("knob", "clip") if clip_cc_char(amp.s) else None
    if not cck: return rows, {}, {}
    eff = lambda k: json.dumps({**amp.s.get("base", {}), **k}, sort_keys=True, default=str)
    out = list(rows); info = {}; comp = {}
    for n, k in rows:
        try: cv = float({**amp.s.get("base", {}), **k}.get(cck, 0) or 0)
        except (TypeError, ValueError): cv = 0.0
        if cv <= 0: continue
        k0 = dict(k, **{cck: 0}); hit = [n2 for n2, k2 in out if eff(k2) == eff(k0)]
        if hit: info[n] = hit[0]
        else: nn = f"{n} at Clip 0"; out.append((nn, k0)); comp[nn] = n; info[n] = nn
    return out, info, comp

def soft_thd_ceiling(amp, kn):
    """(2026-12-22, the coordinator's ruling) a touch row's soft-picking ceiling and the words for it: (dB, text). The spec's
    soft_thd_max_db, or, with soft_thd_reference {"source", "knobs": [..], "grid": {knob: [values]}, "soft_db": nested list in
    the knobs' order}, the higher of it and the released amp's own soft-pick distortion interpolated linearly at the row's
    settings. The reference was measured with every other knob at the spec's base: a row outside its grid, or with another knob
    off the base, is judged by the ceiling alone"""
    ceil = amp.s.get("soft_thd_max_db", -6.0); ref = amp.s.get("soft_thd_reference")
    if not ref: return ceil, f"ceiling {ceil}"
    base = {**amp.s.get("fixed", {}), **amp.s.get("base", {})}; full = {**base, **kn}; ks = list(ref["knobs"])
    if any(k not in ks and full[k] != base.get(k) for k in full): return ceil, f"ceiling {ceil}; off the reference's settings"
    axes = [[float(v) for v in ref["grid"][k]] for k in ks]; at = [float(full[k]) for k in ks]
    if any(not (a[0] <= v <= a[-1]) for a, v in zip(axes, at)): return ceil, f"ceiling {ceil}; outside the reference's grid"
    from scipy.interpolate import RegularGridInterpolator
    r = float(RegularGridInterpolator(axes, np.asarray(ref["soft_db"], float))(at)[0])
    if r <= ceil: return ceil, f"ceiling {ceil}; the reference is {r:.1f}"
    return r, f"ceiling {r:.1f}: the reference's own at these settings, {ref.get('source', '?')}; over the spec's {ceil}"

def t_touch(amp, R, pool, quick):
    print("touch: the amp cleans up with softer picking, and soft-picking distortion stays under the spec's ceiling")
    ceil = amp.s.get("soft_thd_max_db", -6.0)
    # (2026-11-29) touch_contexts [{"name", "knobs"}]: extra touch rows, e.g. the settings aimed at a reference capture, where
    # touch_min_cleanup puts that capture's floor (the UH-20's "drive=8" at Dusty Bite, "volume=7.5, master=7.5" at the JTM45 crunch)
    rows = hot_corners(amp) + [(c["name"], c["knobs"]) for c in amp.s.get("touch_contexts", [])]
    # (2026-12-06, the lead's ruling, every amp) touch is gated at Clip 0. A row with the character Clip (clip_character.knob)
    # above 0 is information: soft picks under Clip are gated by clip_wide's soft-pick loudness rule (<= max_lu; the 2026-12-03
    # ruling: a fixed-drive hard clipper dirtying soft notes is the change of kind itself). Each such row gets a gated Clip 0
    # companion ("<row> at Clip 0", the same knobs with Clip 0) unless a row already has those settings, so nothing loses coverage
    rows, info, comp = touch_clip_rows(amp, rows)
    jobs = [(n, k, f, a) for n, k in rows for f in (110, 196) for a in (0.03, 0.2)]
    res = dict(pool.map(lambda j: ((j[0], j[2], j[3]), harmonic_shares(amp.render(sine(j[2], j[3]), j[1]), j[2])[0]), jobs))
    # (2026-11-29, UH-20; approved) touch_min_cleanup {context: dB | {"floor_db"} | {"reference_cleanup_db", "margin_db" (0.5),
    # "reference"}}: at a context aimed at a named reference capture, the clean-up floor is that capture's own clean-up in this
    # measure, less a margin, in place of the general touch_db (3 dB). Context names as the rows print them (hot_corners: "base",
    # "<knob>=10", preset names); "all gain 10" keeps its own touch_maxed_db rule. A name that matches no row is a FAIL.
    tmc = amp.s.get("touch_min_cleanup", {}); names = [n for n, _ in rows]
    def tfloor(v):
        if isinstance(v, (int, float)): return float(v), ""
        if "floor_db" in v and "reference_cleanup_db" not in v: return float(v["floor_db"]), (f"; {v['reason']}" if v.get("reason") else "")
        fl = v["floor_db"] if "floor_db" in v else v["reference_cleanup_db"] - v.get("margin_db", 0.5)
        src = (f"; reference-derived: {v.get('reference', '?')}" + (f", its clean-up {v['reference_cleanup_db']:.1f} dB less {v.get('margin_db', 0.5):g}"
               if "reference_cleanup_db" in v else ""))
        return float(fl), src
    for k in tmc:
        if k.startswith("_"): continue
        if k not in names or k == "all gain 10":
            R.check("touch", f"touch_min_cleanup {k!r}", False, f"names no touch row this floor can apply to (rows: {', '.join(n for n in names if n != 'all gain 10')})")
    for n, kn_ in rows:
        ceil_r, ct = soft_thd_ceiling(amp, kn_)
        soft = max(res[(n, f, 0.03)] for f in (110, 196)); clean = min(res[(n, f, 0.2)] - res[(n, f, 0.03)] for f in (110, 196))
        if n in info:
            R.check("touch", f"{n} (information: Clip > 0)", True, f"soft-picking distortion {soft:.1f} dB re fundamental (ceiling {ceil} applies at Clip 0), cleans up by "
                    f"{clean:.1f} dB from hard to soft; not gated: touch is judged at Clip 0 (row {info[n]!r}), soft picks under Clip by clip_wide's soft-pick loudness"); continue
        nb = comp.get(n, n); maxed = nb == "all gain 10"   # (a Clip 0 companion keeps its row's floor and rule)
        if not maxed and nb in tmc:
            fl, src = tfloor(tmc[nb])
            R.check("touch", n, clean >= fl and soft <= ceil_r, f"soft-picking distortion {soft:.1f} dB re fundamental ({ct}), cleans up by {clean:.1f} dB "
                    f"from hard to soft (min {fl:.1f}, touch_min_cleanup{src})"); continue
        # (round 2, UH-20 review 11) at all gain 10 the soft-picking ceiling and the 3 dB clean-up are waived, but the amp must
        # still clean up at least touch_maxed_db: FAIL. (round 3) touch_maxed_db is -3: soft may not distort more than hard by
        # over 3 dB, the touch_region rule, which holds over the whole hot region (no exception at all gain 10)
        ok = (clean >= LIMITS["touch_db"] and soft <= ceil_r) if not maxed else clean >= LIMITS.get("touch_maxed_db", 0.0)
        R.check("touch", n, ok, f"soft-picking distortion {soft:.1f} dB re fundamental ({ct}), cleans up by {clean:.1f} dB "
                f"from hard to soft (min {LIMITS['touch_db'] if not maxed else LIMITS.get('touch_maxed_db', 0.0)})")

def t_alias(amp, R, pool, quick):
    print("aliasing: energy off the harmonic series")
    jobs = [(n, k, f) for n, k in hot_corners(amp) for f in (880, 1318)]
    res = list(pool.map(lambda j: (j, harmonic_shares(amp.render(sine(j[2], 0.2), j[1]), j[2])[1]), jobs))
    for n, _ in hot_corners(amp):
        r = [(j[2], v) for j, v in res if j[0] == n]; worst = max(r, key=lambda t: t[1])
        R.check("aliasing", n, worst[1] < LIMITS["alias_db"], f"worst {worst[1]:.1f} dB at {worst[0]} Hz (limit {LIMITS['alias_db']})")   # (round 2: all gain 10 too)

def loud_level(y):
    e = env_db(y); return np.mean(e[e > e.max() - 15])

def t_continuity(amp, R, pool, quick, di):
    print("continuity: every knob in half steps, no sudden level jumps")
    clip = di[:int(9 * SR)]
    for k in amp.s["knobs"]:
        # (2026-11-29, Hanwell's builder) gain knobs always in half steps: jump_gain_db is a half-step limit, and whole steps
        # in the quick tier read a steep taper's 1 -> 2 as one 8 dB jump (two half steps of 4.6 and 3.6 dB, both within it)
        vals = np.arange(0, 10.01, 0.5 if (k in amp.s["gain_knobs"] or not quick) else 1.0)
        lv = list(pool.map(lambda v: loud_level(amp.render(clip, {k: float(v)})), vals))
        j = np.abs(np.diff(lv))
        if k in amp.s["gain_knobs"]: j[vals[:-1] < 1.0] = 0     # volume-type pots are steep near 0 by design
        i = int(np.argmax(j))
        lim = LIMITS["jump_gain_db"] if k in amp.s["gain_knobs"] else LIMITS["jump_db"]
        R.check("continuity", k, j[i] < lim, f"largest step {j[i]:.1f} dB between {vals[i]} and {vals[i + 1]}; range {min(lv):.1f}..{max(lv):.1f} dB")

def t_alive(amp, R, pool, quick, di):
    print("alive: every knob changes the sound")
    clip = di[:int(9 * SR)]
    sw = amp.s.get("switch_knobs", {})
    for k in amp.s["knobs"] + list(sw):   # (round 2, Hanwell 2) every switch too: its first value against its last
        ctx = amp.s.get("alive_context", {}).get(k, {}); lo, hi = (sw[k][0], sw[k][-1]) if k in sw else (0, 10)
        y0, y1 = pool.map(lambda v: amp.render(clip, dict(ctx, **{k: v})), (lo, hi))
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

def pump_pluck(f=196.0, a=0.3, dur=2.5, tau=0.8, seed=0):
    """(2026-12-02) the UH-20 knob table's pluck: 11 harmonics at 1/h, each decaying with tau / (1 + 0.3 h), peak a in the first
    100 ms, a 2 ms fade-in, after 100 ms of silence"""
    rng = np.random.default_rng(seed); t = np.arange(int(dur * SR)) / SR; x = np.zeros_like(t)
    for h in range(1, 12): x += (1 / h) * np.sin(2 * np.pi * f * h * t + rng.uniform(0, 6.28)) * np.exp(-t / (tau / (1 + 0.3 * h)))
    x *= a / np.abs(x[:SR // 10]).max(); n = int(0.002 * SR); x[:n] *= np.linspace(0, 1, n)
    return np.concatenate([np.zeros(SR // 10), x])

def pluck_late_rise(y, onset_s=0.1):
    """(2026-12-02) the pluck's late rise, dB: the 5 ms rms envelope's largest from 30 to 300 ms after the onset, less its largest in
    the first 10 ms (the attack)"""
    n = int(0.005 * SR); e = 20 * np.log10(np.sqrt(np.convolve(np.asarray(y, float) ** 2, np.ones(n) / n, "same")) + 1e-12)
    i0 = int(onset_s * SR); seg = e[i0:i0 + int(0.3 * SR)]
    return float(seg[int(0.03 * SR):].max() - seg[:int(0.01 * SR)].max())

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
    # (2026-12-02, the lead via the UH-20 builder) a pluck's late rise is the "dip that swells back" case, gated with the same limit
    pl = pump_pluck(); lr = dict(pool.map(lambda c: (c[0], pluck_late_rise(amp.render(pl, c[1], cab=False))), cases))
    for c in cases:
        R.check("pump", f"{c[0]}: pluck", lr[c[0]] <= LIMITS["pump_db"], f"a 0.3 FS pluck at 196 Hz rises {lr[c[0]]:+.2f} dB from its attack (the 5 ms envelope's largest in the first 10 ms) to its largest 30-300 ms after the onset (limit {LIMITS['pump_db']:g})")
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
            # (2026-11-29, Rindu: Drive at Fuzz 10) compression_ref {"steps", "db", "tol_db" (default 1.5), "source"}: compression
            # judged against reference figures (the netlist's, measured the same way) at the reference's own steps, in place of
            # the min-rise and no-fall rules; distortion keeps both. For a knob whose circuit expands by design (a starved,
            # gated fuzz: soft notes sputter down while hard ones saturate, so compression is negative and deepens with Drive).
            cref = sp.get("compression_ref"); csteps = list(cref.get("steps", [])) if cref else steps
            jobs = [(i, v, a) for i in range(len(ctxs)) for v in sorted(set(steps) | set(csteps)) for a in sorted({lvl, soft, 10 * soft})]
            res = dict(pool.map(lambda j: ((j[0], j[1], j[2]), amp.render(sine(f, j[2]), dict(ctxs[j[0]], **{knob: j[1]}), cab=False)), jobs))
            for i, c in enumerate(ctxs):
                dist = [harmonic_shares(res[(i, v, lvl)], f)[0] for v in steps]
                comp = [20 - (fund_db(res[(i, v, 10 * soft)], f) - fund_db(res[(i, v, soft)], f)) for v in csteps] if csteps else [0.0]
                dd, dc = dist[-1] - dist[0], comp[-1] - comp[0]
                back = [f"{nm} falls {a - b:.1f} dB from {knob} {st[k]} to {st[k + 1]}" for nm, xs, st in (("distortion", dist, steps), ("compression", comp, csteps))
                        for k, (a, b) in enumerate(zip(xs, xs[1:])) if b < a - 1.0 and not (cref and nm == "compression")]
                cmiss = []
                if cref:
                    cdb = cref.get("db"); ctol = cref.get("tol_db", 1.5)
                    if not csteps or not isinstance(cdb, list) or len(cdb) != len(csteps) or any(not isinstance(x, (int, float)) for x in cdb):
                        cmiss.append(f"compression_ref needs equal-length numeric steps and db (got steps {csteps}, db {cdb})")
                    else:
                        cmiss += [f"compression {x:.1f} dB at {knob} {v:g}, reference {t:g} +/- {ctol:g}" for v, x, t in zip(csteps, comp, cdb) if abs(x - t) > ctol]
                # (round 2, Hanwell 6 / UH-20 6) the THD rise is at least min_distortion_db (now 3 by default), no 0.5 step takes
                # more than max_step_share of it (default 0.3: a knob that does its work in one place), and, where the spec asks
                # (max_level_change_db), the guitar DI's loudness stays within that across the travel (a level-held clipper)
                extra = []
                mss = sp.get("max_step_share", 0.3)
                if mss and dd > 0:
                    fine = np.arange(0, 10.01, 0.5); fine = np.r_[steps[0], fine[fine > steps[0]]]   # (from the spec's first step: a knob whose 0 is a bypass, e.g. Drive with the fuzz on, starts past it; its 0 -> 0.1 is switch_in's)
                    fd = list(pool.map(lambda v: harmonic_shares(amp.render(sine(f, lvl), dict(c, **{knob: float(v)}), cab=False), f)[0], fine))
                    stp = np.diff(fd); w = int(np.argmax(stp))
                    if stp[w] > mss * (max(fd) - fd[0]): extra.append(f"{stp[w]:.1f} dB of the {max(fd) - fd[0]:.1f} dB rise in one half step ({fine[w]:g}-{fine[w + 1]:g}; max {mss * 100:.0f}%)")
                if "max_level_change_db" in sp:
                    lv = list(pool.map(lambda v: loud_level(amp.render(di[:int(9 * SR)], dict(c, **{knob: v}))), steps)); dlv = max(abs(x - lv[0]) for x in lv)
                    if dlv > sp["max_level_change_db"]: extra.append(f"loudness moves {dlv:.1f} dB across the travel (max {sp['max_level_change_db']})")
                if cref:
                    ok = dd >= sp.get("min_distortion_db", 3.0) and not back and not extra and not cmiss
                    ctxt = (f"compression {' / '.join(f'{x:.1f}' for x in comp)} dB at {knob} {'/'.join(f'{v:g}' for v in csteps)}, against the "
                            f"reference-derived limit {' / '.join(f'{t:g}' if isinstance(t, (int, float)) else str(t) for t in (cref.get('db') or []))} +/- {cref.get('tol_db', 1.5):g} dB"
                            + (f" ({cref['source']})" if cref.get("source") else "") + " (compression_ref: in place of the min-rise and no-fall rules)")
                else:
                    ok = dd >= sp.get("min_distortion_db", 3.0) and dc >= sp.get("min_compression_db", 4.0) and not back and not extra
                    ctxt = f"compression {comp[0]:.1f} -> {comp[-1]:.1f} dB ({dc:+.1f}, min {sp.get('min_compression_db', 4.0):+.0f})"
                R.check("range", f"{knob} ({ctxname(c)})", ok, f"distortion {dist[0]:.1f} -> {dist[-1]:.1f} dB re fundamental ({dd:+.1f}, min "
                        f"{sp.get('min_distortion_db', 3.0):+.0f}), " + ctxt + ("; " + "; ".join(cmiss + back + extra) if cmiss or back or extra else ""))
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
                # (round 2, UH-20 review 6 / Hanwell 10) more than volume: the soft-picking THD rise, or (level-matched) the
                # spectrum's shape by 1 dB, or the held chord's attack over its body by 1.5 dB; the upper half does its share
                # (d10 - d5 at least a third of d10 - d0); and the level drop at most max_level_drop_db (3 again by default)
                s0, s10 = shape_of(res[(i, steps[0], "di")]), shape_of(res[(i, steps[-1], "di")]); dsh = float(np.max(np.abs(s10 - s0)))
                a0, a10 = attack_db(res[(i, steps[0], "chord")], ch)[0], attack_db(res[(i, steps[-1], "chord")], ch)[0]
                thd_ok = d10 - d0 >= sp.get("min_soft_distortion_db", 3.0) and d5 - d0 >= sp.get("min_half_distortion_db", 2.0)
                effect = thd_ok or dsh >= 1.0 or abs(a10 - a0) >= 1.5
                upper = (d10 - d5) >= (d10 - d0) / 3 - 1e-9 if thd_ok else True
                drop = lv[0] - lv[-1]; ok = (effect and upper
                       and sp.get("min_level_drop_db", 0.5) <= drop <= sp.get("max_level_drop_db", 3.0) and tl[-1] >= tl[0] - 0.05)
                R.check("range", f"{knob} ({ctxname(c)})", ok, f"soft-picking distortion {d0:.1f} / {d5:.1f} / {d10:.1f} dB re fundamental at "
                        f"{knob} {steps[0]} / {steps[1]} / {steps[2]} (min +{sp.get('min_soft_distortion_db', 3.0):.0f} at 10, +{sp.get('min_half_distortion_db', 2.0):.0f} at 5); "
                        f"steady level {-drop:+.1f} dB (between -{sp.get('max_level_drop_db', 3.0)} and -{sp.get('min_level_drop_db', 0.5)}); "
                        f"held-chord tail {tl[0]:.2f} -> {tl[-1]:.2f} dB/s (may not decay faster); level-matched shape {dsh:.1f} dB, attack {a0:.1f} -> {a10:.1f} dB"
                        + ("" if upper else f"; the upper half adds only {d10 - d5:.1f} of the {d10 - d0:.1f} dB"))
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

PUMP_WET_WIN_S = 1.0    # (2026-12-06, ruled) the wet-gain rule's window length (s)
PUMP_WET_MAX_S = 12.0   # the longest held chord the wet-gain rule renders; a context that can't settle by then is [not covered]

def contour_rise(Ln, L0, until):
    """(2026-12-06, ruled) the largest rise of delta = Ln - L0 (momentary dB, 10 ms hop) above its own running minimum, from the
    start (no skip: the running minimum covers a droop of any length) to the windows ending by `until` s: (rise dB, at s)"""
    n = min(len(Ln), len(L0)); t = np.arange(n) * 0.01; m = t + 0.1 <= until
    d = (np.asarray(Ln[:n]) - np.asarray(L0[:n]))[m]; r = d - np.minimum.accumulate(d); k = int(np.argmax(r)); return float(r[k]), float(t[m][k])

def settle_time(delta, until, tol=0.25):
    """the earliest time (s) after which delta (dB, 10 ms hop) stays within tol of its final value (the mean of its last 0.3 s
    before `until`), or None if it is still moving at the end"""
    t = np.arange(len(delta)) * 0.01; m = t + 0.1 <= until; d = np.asarray(delta)[m]
    if len(d) < 40: return None
    fin = float(np.mean(d[-30:])); off = np.flatnonzero(np.abs(d - fin) > tol)
    if not len(off): return 0.0
    ts = float(t[m][off[-1]] + 0.01); return ts if ts < float(t[m][-1]) - 0.3 else None

def attack_wet_time(y_att, y_flat, db=20.0):
    """(2026-12-06, ruled) how long the effects' response to the pick attack takes to fall `db` under its own peak and stay there:
    the envelope of (the held chord with its attack) - (the same chord without it), each the full mix less the dry (time effects
    bypassed), at Sag 0. None if it never does"""
    L = momentary_db(np.asarray(y_att, float) - np.asarray(y_flat, float)); k0 = int(np.argmax(L)); thr = L[k0] - db
    above = np.flatnonzero(L[k0:] > thr)
    if not len(above): return 0.0
    last = k0 + int(above[-1]); return None if last >= len(L) - 30 else (last + 1) * 0.01

def held_tones_flat(a, dur=2.5, f0=82.5):
    """held_tones without the pick: the same steady chord from the first sample (a 2 ms fade-in), for attack_wet_time"""
    t = np.arange(int(dur * SR)) / SR; x = a * np.minimum(1, t / 0.002) * sum(np.sin(2 * np.pi * f * t) for f in (f0, 1.5 * f0, 2 * f0))
    return np.concatenate([x, np.zeros(int(0.3 * SR))])

PUMP_REF_TOL_MAX = 0.5   # (2026-12-09, QA owner) no declared netlist tolerance above this (the lead suggested 0.25 dB)

def pump_netlist_cfg(amp, row_names, grid, k0, v0, nch=None):
    """(2026-12-09, the lead's ruling) spec pump_fx.netlist_ref: the per-amp netlist-reference mode for the wet-gain rows. In it a
    wet-gain row passes when the engine's wet gain matches the amp's own netlist (its circuit, measured the suite's way) within the
    declared tolerance, instead of the generic pump_db limit. {"provenance": {"netlist_commit": "...", "script": "..."},
    "tol_db": 0.25 (0 < tol <= 0.5), "rows": {"<the row name as the suite prints it, e.g. base + echo 5, reverb 5>": [{"at":
    {grid knob: value, ...} (a point of the grid, not the reference point), "level": "hard" | "medium" (the flat chord), "db":
    [one value per output channel]}, ...]}}. Each wet-gain row needs its own references (a row's list identical to another's is
    refused: no reusing the base row's values for gain 10 or clip 10). (None if the mode is off, else {"tol", "prov", "rows":
    {row: {(point key, level): [db, ...]}}, "errors": [...]})"""
    nr = (amp.s.get("pump_fx") or {}).get("netlist_ref")
    if nr is None: return None
    E = []; out = {"tol": None, "prov": "", "rows": {}, "errors": E}
    if not isinstance(nr, dict): E.append(f"netlist_ref must be an object, not {type(nr).__name__}"); return out
    unk = sorted(set(nr) - {"provenance", "tol_db", "rows"} - {k for k in nr if k.startswith("_")})
    if unk: E.append(f"unknown field(s) {', '.join(unk)}")
    pv = nr.get("provenance")
    if not (isinstance(pv, dict) and all(isinstance(pv.get(f), str) and pv.get(f).strip() for f in ("netlist_commit", "script"))):
        E.append("provenance needs non-empty netlist_commit and script (the netlist commit and the script that measured it)")
    else: out["prov"] = f"netlist {pv['netlist_commit']}, {pv['script']}"
    try: tol = float(nr.get("tol_db"))
    except (TypeError, ValueError): tol = float("nan")
    if not (np.isfinite(tol) and 0 < tol <= PUMP_REF_TOL_MAX): E.append(f"tol_db {nr.get('tol_db')!r} must be declared, over 0 and at most {PUMP_REF_TOL_MAX} dB")
    else: out["tol"] = tol
    rows = nr.get("rows")
    if not isinstance(rows, dict): E.append("rows must be an object {row name: [references]}"); return out
    names = list(grid); seen = {}
    for rn, lst in rows.items():
        if rn not in row_names: E.append(f"rows: {rn!r} is not a wet-gain row here (they are: {'; '.join(row_names)})"); continue
        if not isinstance(lst, list) or not lst: E.append(f"{rn}: needs a non-empty list of references"); continue
        sig = json.dumps(lst, sort_keys=True)
        if sig in seen: E.append(f"{rn}: its references are identical to {seen[sig]}'s: each row needs its own netlist values"); continue
        seen[sig] = rn; d = {}
        for i, e in enumerate(lst):
            w = f"{rn} [{i}]"
            if not isinstance(e, dict) or set(e) - {"at", "level", "db", "_note"}: E.append(f"{w}: fields are at, level, db"); continue
            at = e.get("at")
            if not isinstance(at, dict) or set(at) != set(names) or any(not isinstance(v, (int, float)) or not any(abs(float(v) - g) < 1e-9 for g in grid[k]) for k, v in at.items()):
                E.append(f"{w}: at {at!r} must give every grid knob ({', '.join(names)}) a value on its grid"); continue
            if abs(float(at[k0]) - v0) < 1e-9: E.append(f"{w}: at {k0} {v0} is the reference point itself (its wet gain is 0 by definition)"); continue
            if e.get("level") not in ("hard", "medium"): E.append(f"{w}: level must be hard or medium (the flat chord)"); continue
            db_ = e.get("db")
            if not isinstance(db_, list) or not db_ or any(not isinstance(v, (int, float)) or not np.isfinite(v) for v in db_) or (nch and len(db_) != nch):
                E.append(f"{w}: db must be a list of finite values, one per output channel" + (f" ({nch})" if nch else "")); continue
            kk = (tuple(sorted((k, float(v)) for k, v in at.items())), e["level"])
            if kk in d: E.append(f"{w}: a second reference at the same point and level"); continue
            d[kk] = [float(v) for v in db_]
        out["rows"][rn] = d
    return out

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
    grid_full = {k: list(v) for k, v in grid.items()}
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
    # (2026-12-09, the lead's ruling) the per-amp netlist-reference mode (spec pump_fx.netlist_ref; pump_netlist_cfg)
    nm_of = lambda c, fx: (", ".join(f"{k} {v}" for k, v in c.items()) or "base") + ("" if not fx else " + " + ", ".join(f"{k} {v}" for k, v in fx.items()))
    wet_rows = [nm_of(c, fx) for c in ctxs for fx in fxs if fx]
    NR = pump_netlist_cfg(amp, wet_rows, grid_full, k0, v0)
    if NR is not None:
        R.check("pump_fx", "netlist reference (declaration)", not NR["errors"], ("; ".join(NR["errors"]) + ": every wet-gain row is judged on the generic limit" if NR["errors"] else
                f"netlist-reference mode: {NR['prov']}, tolerance {NR['tol']:g} dB; references for " + "; ".join(f"{r_} ({len(d_)})" for r_, d_ in NR["rows"].items())))
        if NR["errors"]: NR = None   # (refused: the FAIL above; every row on the generic limit)
    fkey = lambda kp: tuple(sorted((k, float(v)) for k, v in kp))
    # (2026-12-06, the lead's ruling) with effects in, a delay or reverb repeating the unsagged attack over a sagged sustain is what the
    # hardware does: the old rule (each render's rise above its own running minimum from 150 ms, less Sag 0's) failed it, and so would
    # the full-mix contour. The gates are now: (1) the dry, the time effects bypassed, its contour against the grid's first value
    # (delta = Sag N - Sag 0, momentary dB) rising above its own running minimum by at most pump_db, from the start; (2) the wet gain:
    # the full-mix / dry level ratio at Sag N less at Sag 0, its mean over a late window, may not rise past pump_db: the window
    # (PUMP_WET_WIN_S) starts once the dry contour has settled (within 0.25 dB) and the wet's response to the pick attack has fallen
    # 20 dB (on the Sag 0 render: with the attack less without it); the chord is held longer when the window needs it, up to
    # PUMP_WET_MAX_S, past which the row is [not covered] (WARN). The old rise and the full-mix contour are information rows.
    fx_time = {f: 0 for f in amp.s.get("fx_knobs", []) if f not in amp.s.get("fx_pre", [])}
    flat = [sk for sk in sigs if sk[1] is None]; amps_ = {"hard": 0.15, "medium": 0.05}
    def env(x, kn): y = amp.render(x, kn, cab=False, keep_channels=True); return [momentary_db(y[:, c]) for c in range(y.shape[1])]
    def twet(j):   # the attack's wet decay at the grid's first value (per context, effect, other knobs, level)
        ci, fi, p0, sk = j; kn = dict(ctxs[ci], **fxs[fi], **dict(p0)); a = amps_[sk[0]]
        xa, xf = held_tones(a, None, dur=PUMP_WET_MAX_S), held_tones_flat(a, dur=PUMP_WET_MAX_S); kd = {**kn, **fx_time}   # (the effects' own response: full less dry)
        ya, yf, da, df = (amp.render(x_, k_, cab=False, keep_channels=True) for x_, k_ in ((xa, kn), (xf, kn), (xa, kd), (xf, kd)))
        tt = [attack_wet_time(ya[:, c] - da[:, min(c, da.shape[1] - 1)], yf[:, c] - df[:, min(c, df.shape[1] - 1)]) for c in range(ya.shape[1])]; return j, max(1e9 if v is None else v for v in tt)
    p0s = lambda p: key(dict(dict(p), **{k0: v0}))
    tw = dict(pool.map(twet, list({(ci, fi, p0s(p), sk) for ci in range(len(ctxs)) for fi in range(1, len(fxs)) for p in pts for sk in flat})))
    def group(ci, fi, sk, dur):   # full and dry envelopes at every grid point, the chord held `dur` s
        x = held_tones(amps_[sk[0]], None, dur=dur)
        jobs_ = [(key(p), w) for p in pts for w in ("full", "dry")]
        o = dict(pool.map(lambda jw: (jw, env(x, {**ctxs[ci], **fxs[fi], **dict(jw[0]), **(fx_time if jw[1] == "dry" else {})})), jobs_))   # (the dry: the time effects' levels laid over at 0)
        return o
    for ci, c in enumerate(ctxs):
        for fi, fx in enumerate(fxs):
            nm = (", ".join(f"{k} {v}" for k, v in c.items()) or "base") + ("" if not fx else " + " + ", ".join(f"{k} {v}" for k, v in fx.items()))
            if not fx:   # effects off: the absolute rise of each render, as before
                worst = (-1e9, "", 0.0)
                for p in pts:
                    for sk in sigs:
                        for chn, (rise, at) in enumerate(rises[(ci, fi, key(p), sk)]):
                            if rise > worst[0]: worst = (rise, f"{', '.join(f'{a} {b}' for a, b in p.items())}, {sk[0]} {'flat' if sk[1] is None else 'decaying'}, channel {chn + 1}", at)
                R.check("pump_fx", nm, worst[0] <= LIMITS["pump_db"], f"largest rise {worst[0]:.2f} dB (limit {LIMITS['pump_db']}) at {worst[2]:.2f} s, {worst[1]}"); continue
            dry_w = (-1e9, "", 0.0); wet_w = (-1e9, "", ""); old_w = (-1e9, ""); con_w = (-1e9, ""); own = 0.0; nc = []; wet_all = {}
            for sk in flat:
                need = max([tw[(ci, fi, p0s(p), sk)] for p in pts])
                dur = 2.5 if need + PUMP_WET_WIN_S + 0.3 <= 2.5 else min(PUMP_WET_MAX_S, need + PUMP_WET_WIN_S + 0.4)
                G = group(ci, fi, sk, dur); hold = dur
                for p in pts:
                    kp, kz = key(p), p0s(p); pl = f"{', '.join(f'{a} {b}' for a, b in p.items())}, {sk[0]} flat"
                    for chn in range(len(G[(kp, "dry")])):
                        Ld, Ld0, Lf, Lf0 = G[(kp, "dry")][chn], G[(kz, "dry")][chn], G[(kp, "full")][chn], G[(kz, "full")][chn]
                        r_, at_ = contour_rise(Ld, Ld0, hold)
                        if r_ > dry_w[0]: dry_w = (r_, f"{pl}, channel {chn + 1}", at_)
                        rc_, atc = contour_rise(Lf, Lf0, 2.5)
                        if rc_ > con_w[0]: con_w = (rc_, f"{pl}, channel {chn + 1}, at {atc:.2f} s")
                        ro = rises[(ci, fi, kp, sk)][chn][0] - rises[(ci, fi, kz, sk)][chn][0]; own = max(own, rises[(ci, fi, kz, sk)][chn][0])
                        if ro > old_w[0]: old_w = (ro, f"{pl}, channel {chn + 1}")
                        if kp == kz: continue
                        n_ = min(len(Ld), len(Ld0)); ts = settle_time((np.asarray(Ld[:n_]) - np.asarray(Ld0[:n_])), hold)
                        t0w = tw[(ci, fi, kz, sk)]
                        if ts is None or t0w >= 1e8 or max(ts, t0w) + PUMP_WET_WIN_S > hold - 0.1:
                            nc.append(f"{pl}, channel {chn + 1}: " + ("the dry never settles" if ts is None else "the attack's wet never falls 20 dB" if t0w >= 1e8 else f"the window ({max(ts, t0w):.1f} s on) doesn't fit {hold:.1f} s") + f" within {PUMP_WET_MAX_S:g} s"); continue
                        a_ = max(ts, t0w); ia, ib = int(round(a_ * 100)), int(round((a_ + PUMP_WET_WIN_S) * 100))
                        g_ = float(np.mean((np.asarray(Lf) - np.asarray(Ld))[ia:ib]) - np.mean((np.asarray(Lf0) - np.asarray(Ld0))[ia:ib]))
                        wet_all[(fkey(kp), sk[0], chn)] = (g_, f"window {a_:.2f}-{a_ + PUMP_WET_WIN_S:.2f} s")
                        if g_ > wet_w[0]: wet_w = (g_, f"{pl}, channel {chn + 1}", f"window {a_:.2f}-{a_ + PUMP_WET_WIN_S:.2f} s (dry settled at {ts:.2f}, the attack's wet 20 dB down at {t0w:.2f}; held {hold:.1f} s)")
            R.check("pump_fx", nm, dry_w[0] <= LIMITS["pump_db"], f"the dry (time effects bypassed) against {k0} {v0}: its contour rises {dry_w[0]:.2f} dB above its running minimum (limit {LIMITS['pump_db']}) at {dry_w[2]:.2f} s, {dry_w[1]}")
            if getattr(R, "pump_wet", None) is not None: R.pump_wet[nm] = dict(wet_all)   # (selftests read the per-point values)
            refs = NR["rows"].get(nm) if NR else None
            if NR and refs is None:
                R.check("pump_fx", f"{nm}: wet gain netlist reference [not covered]", False, f"[not covered] the amp is in netlist-reference mode but declares no netlist values for this row: it is judged on the generic limit "
                        f"({LIMITS['pump_db']} dB); each row needs its own (WARN; FAIL under --strict)", warn_only=not STRICT["on"])
            if refs:   # (2026-12-09) every declared point and channel within tol of the netlist; any other point over pump_db needs a reference
                pl_ = lambda kk: ", ".join(f"{a} {b:g}" for a, b in kk[0]) + f", {kk[1]} flat"; tol = NR["tol"]
                mism, okl, skip, over = [], [], [], []
                for kk, vals in refs.items():
                    if not all(any(abs(v_ - g) < 1e-9 for g in grid[k_]) for k_, v_ in kk[0]): skip.append(pl_(kk)); continue
                    for chn, rv in enumerate(vals):
                        e_ = wet_all.get((kk[0], kk[1], chn))
                        if e_ is None: mism.append(f"{pl_(kk)}, channel {chn + 1}: not measured here (see [not covered]) against netlist {rv:+.2f}"); continue
                        t_ = f"{pl_(kk)}, channel {chn + 1}: engine {e_[0]:+.2f} vs netlist {rv:+.2f} ({e_[0] - rv:+.2f}, {e_[1]})"
                        (mism if abs(e_[0] - rv) > tol + 1e-9 else okl).append(t_)
                    nchk = {c_ for (pk_, lv_, c_) in wet_all if pk_ == kk[0] and lv_ == kk[1]}
                    if nchk and len(vals) != len(nchk): mism.append(f"{pl_(kk)}: {len(vals)} netlist value(s) for {len(nchk)} output channel(s)")
                for (pk_, lv_, c_), (g_, w_) in sorted(wet_all.items()):
                    if g_ > LIMITS["pump_db"] and (pk_, lv_) not in refs: over.append(f"{pl_((pk_, lv_))}, channel {c_ + 1}: {g_:+.2f} dB ({w_}), no netlist value here")
                if not okl and not mism: mism.append("no declared reference point is on this tier's grid")
                R.check("pump_fx", f"{nm}: wet gain", not mism and not over, f"[netlist reference ±{tol:g} dB; {NR['prov']}] "
                        + ("differs: " + "; ".join(mism) + "; " if mism else "") + ("over the generic limit " + f"{LIMITS['pump_db']} dB with no reference: " + "; ".join(over[:4]) + (f" (+{len(over) - 4} more)" if len(over) > 4 else "") + "; " if over else "")
                        + ("matches: " + "; ".join(okl) if okl else "") + (f"; not on this tier's grid: {'; '.join(skip)}" if skip else "")
                        + (f"; the worst against {k0} {v0}: {wet_w[0]:+.2f} dB, {wet_w[1]}" if wet_w[0] > -1e8 else ""))
            elif wet_w[0] > -1e8: R.check("pump_fx", f"{nm}: wet gain", wet_w[0] <= LIMITS["pump_db"], f"the full-mix / dry ratio rises {wet_w[0]:+.2f} dB at its worst against {k0} {v0} (limit {LIMITS['pump_db']}), {wet_w[1]}, {wet_w[2]}"
                                        + (f"; [not covered] at {len(nc)}: " + "; ".join(nc[:3]) if nc else ""))
            if nc: R.check("pump_fx", f"{nm}: wet gain [not covered]", False, f"[not covered] the wet-gain window can't be measured at {len(nc)} grid point(s): " + "; ".join(nc[:4]) + (f" (+{len(nc) - 4} more)" if len(nc) > 4 else ""), warn_only=True)
            R.check("pump_fx", f"{nm}: full mix (information)", True, f"the old rule, each render's rise from 150 ms less {k0} {v0}'s: {old_w[0]:+.2f} dB at {old_w[1]}; the full-mix contour against {k0} {v0}: {con_w[0]:.2f} dB at {con_w[1]}; "
                    f"the effects' own rise at {k0} {v0}: up to {own:.1f} dB (not gates: a delay or reverb repeating the unsagged attack over a sagged sustain is the hardware's behaviour)")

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
def tone_floor(amp, k, ci, c):
    """(2026-11-28, Hanwell) the tone check's floors for knob k at context ci (c its knobs): LIMITS tone_min_db and
    tone_dead_share, unless the spec sets per-amp floors measured from the amp's own reference circuit (e.g. a stock Marshall
    TMB, whose Middle cannot reach 5 dB of shape and whose Bass does most of its work in the first half whatever the taper):
      tone_min_db      {knob: dB} or {knob: {context name: dB}} (context names as printed: "base", "gain 8, master 8")
      tone_dead_share  {knob: share} (each quarter at least this share of the 0 -> 10 move, at base)
    Only lower than the suite's defaults where the reference circuit itself measures lower, with a margin: say so in the spec."""
    name = ", ".join(f"{a} {b}" for a, b in c.items()) or "base"
    tm = amp.s.get("tone_min_db", {}).get(k, LIMITS["tone_min_db"])
    if isinstance(tm, dict): tm = tm.get(name, LIMITS["tone_min_db"])
    return float(tm), float(amp.s.get("tone_dead_share", {}).get(k, LIMITS.get("tone_dead_share", 0)))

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
            # (2026-11-28, Clay: "clearly discernible across the whole travel") at the base setting a tone knob must move the
            # shape by tone_min_db, every quarter of its travel by tone_dead_db, and no quarter may carry more than
            # tone_bunch of the total: FAIL. In the other contexts (another knob far from its default, where the two may mask
            # each other in the circuit) only the total is required; a dead or bunched quarter there is a WARN.
            # (round 2, Hanwell review 4) a quarter is dead under tone_dead_db or under tone_dead_share of the total
            # (2026-11-28, Hanwell) per-amp floors from the amp's own reference circuit (spec tone_min_db, tone_dead_share): see tone_floor
            tmin, dshare = tone_floor(amp, k, ci, c)
            dead = [f"{steps[i]}-{steps[i + 1]}" for i, x in enumerate(q) if x < max(LIMITS["tone_dead_db"], dshare * tot)]
            bunch = max(q) / max(tot, 1e-9)
            detail = f"shape moves {tot:.1f} dB from 0 to 10 (min {tmin}); by quarter: " + ", ".join(f"{x:.1f}" for x in q) + f" (strongest {100 * bunch:.0f}% of the total, max {100 * LIMITS['tone_bunch']:.0f}%)"
            if ci == 0:
                bad = (["near-inert"] if tot < tmin else []) + ([f"{', '.join(dead)} under {LIMITS['tone_dead_db']} dB"] if dead else []) + (["bunched"] if bunch > LIMITS["tone_bunch"] else [])
                R.check("tone", nm, not bad, ("; ".join(bad) + ": " if bad else "") + detail)
            else:
                R.check("tone", nm, tot >= tmin, detail)
                if dead or bunch > LIMITS["tone_bunch"]:
                    R.check("tone", nm + " spread", False, (f"{', '.join(dead)} moves the shape under {LIMITS['tone_dead_db']} dB" if dead else "") + ("; " if dead and bunch > LIMITS["tone_bunch"] else "") + (f"{100 * bunch:.0f}% in one quarter" if bunch > LIMITS["tone_bunch"] else ""), warn_only=True)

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
    "tone_min_db": 5.0,           # a tone knob 0 -> 10 moves the spectrum's shape this much somewhere (t_tone; 3 until 2026-11-28)
    "tone_dead_db": 1.0,          # each quarter of its travel must move it this much (at base: FAIL; 0.5 and WARN until 2026-11-28)
    "tone_bunch": 0.6,            # and no quarter may carry more than this share of the 0 -> 10 move (at base: FAIL)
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
    sw = amp.s.get("switch_knobs", {}); rs = np.random.default_rng(seed + 1)   # (round 2, Hanwell 2) switches too, from their own stream
    for _ in range(n):
        s = {}
        for k in ks:
            r = rng.uniform(); s[k] = knob_value(amp, k, 0.0 if r < 0.3 else 1.0 if r < 0.6 else float(rng.uniform()))
        for k, vals in sw.items(): s[k] = vals[int(rs.integers(len(vals)))]
        out.append(s)
    return out

def matches(kn, conds):
    return any(all(kn.get(k, 0) >= v for k, v in c.items()) for c in conds)

MUTE_SKIPS = []   # (2026-12-03) every row a check skipped as muted: (check, setting, level re base dB)
LIMITS.update({"mute_level_db": 60.0})   # (2026-12-03) a mute candidate is skipped only when it measures this far under the base
_MUTE_BASE = {}

def muted_probe(amp, kn, check=""):
    """(2026-12-03, the lead's ruling) a setting is muted only when the spec's mute_knobs make it a candidate AND it measures
    at least mute_level_db under the base (effects off) on a 2 s guitar phrase, rendered as the check renders it (effects as
    given: a return after the mute knob still plays); a declared mute knob that still plays is judged.
    Every skip is logged (MUTE_SKIPS) and counted in the report"""
    if not muted(amp, kn): return False
    fx_off = {f: 0 for f in amp.s.get("fx_knobs", [])}; x = guitar_di(seed=11)[:int(2 * SR)]
    key = id(amp)
    if key not in _MUTE_BASE: _MUTE_BASE[key] = loud_level(amp.render(x, dict(fx_off), cab=False))
    lv = loud_level(amp.render(x, dict(kn), cab=False)) - _MUTE_BASE[key]   # (the setting as the check renders it: an effect after the mute knob still plays)
    if lv <= -LIMITS["mute_level_db"]:
        MUTE_SKIPS.append({"check": check, "setting": " ".join(f"{k}={v}" for k, v in sorted(kn.items()))[:160], "level_db": round(float(lv), 1)}); return True
    return False

def mute_rows(amp, R, logs=()):
    """(2026-12-03) the mute rows at the end of a run: mute_knobs declared ([not covered] FAIL otherwise; [] declares none),
    and every skipped row reported with a count"""
    if amp.s.get("mute_knobs") is None:
        R.check("mute", "mute_knobs", False, "[not covered] the spec declares no mute_knobs (a list or {knob: {other: min}}; [] for none): nothing is skipped as muted, and the old fallback to gain_knobs is gone")
    seen = set(); sk = []
    for e in list(MUTE_SKIPS) + [e for l in logs for e in l]:
        k_ = json.dumps(e, sort_keys=True)
        if k_ not in seen: seen.add(k_); sk.append(e)
    R.check("mute", "rows skipped as muted", True, (f"{len(sk)} skipped (each measured at least {LIMITS['mute_level_db']:g} dB under the base): " + "; ".join(f"{e['check']} [{e['setting']}] {e['level_db']:+.0f} dB" for e in sk[:8]) + (" ..." if len(sk) > 8 else "")) if sk else "none skipped")

def muted(amp, kn):
    """the spec's mute_knobs say this setting may be silent (a candidate only: muted_probe measures it). (2026-12-03, the lead's
    ruling) no fallback to gain_knobs: on Hanwell every Clip 0 row, base included, was skipped as "muted" while it played; a
    spec without mute_knobs gets a FAIL row (mute_rows) and nothing is a candidate"""
    mk = amp.s.get("mute_knobs")
    if mk is None: return False
    base = dict(amp.s.get("fixed", {}), **amp.s["base"])
    if isinstance(mk, dict):
        return any(dict(base, **kn).get(k, 10) < 1 and all(dict(base, **kn).get(o, 0) >= m for o, m in need.items()) for k, need in mk.items())
    return any(dict(base, **kn).get(k, 10) < 1 for k in mk)

def fuzz_signal():
    """4 s of playing from the guitar DI (single notes, a gap, power chords) then 4 s of silence"""
    x = guitar_di(seed=3)[:int(4 * SR)].copy(); x[-int(0.01 * SR):] *= np.linspace(1, 0, int(0.01 * SR))
    return np.concatenate([x, np.zeros(4 * SR)])

def render_with_tap(amp, x, kn):
    """(2026-12-02) a render that also writes the pedal-output tap (spec pedal_tap_arg names the renderer's argument): (output,
    the tap's first channel), the tap None if the renderer wrote none"""
    import soundfile as sf
    tp = os.path.join(amp.tmp, f"tap_{os.getpid()}_{np.random.randint(1 << 30)}.wav")
    y = amp.render(x, dict(kn, **{amp.s["pedal_tap_arg"]: tp}), keep_channels=True)
    if not os.path.exists(tp): return y, None
    t, _ = sf.read(tp, dtype="float64"); os.remove(tp); return y, (t[:, 0] if t.ndim == 2 else t)

def tap_active(xin, sr=SR):
    """(2026-12-03, the lead's ruling, from Rindu random 295: the 20 Hz high-passed tap still read -59 to -66 dB in the gaps between
    notes, the pedal's coupling settling at 20-60 Hz, under anything heard) the env_db frames where the amp's own input (the pedal
    tap) plays: its K-weighted level (BS.1770's filter) within 30 dB of its loudest frame AND audible: some third-octave band of
    the frame (a 21 ms Hann window centred on it) over the ISO 389-7 threshold of hearing at the 96 dB SPL calibration (a
    full-scale sine). The collapse and blocking masks, where the spec names a pedal tap"""
    from scipy.signal import lfilter, sosfilt, butter
    PM = _perceptual(); x = np.asarray(xin, float)
    A_ = 10 ** (3.99984 / 40); w = 2 * np.pi * 1681.97 / sr; al = np.sin(w) / (2 * 0.7071752); c = np.cos(w)
    b = np.array([A_ * ((A_ + 1) + (A_ - 1) * c + 2 * np.sqrt(A_) * al), -2 * A_ * ((A_ - 1) + (A_ + 1) * c), A_ * ((A_ + 1) + (A_ - 1) * c - 2 * np.sqrt(A_) * al)])
    a = np.array([(A_ + 1) - (A_ - 1) * c + 2 * np.sqrt(A_) * al, 2 * ((A_ - 1) - (A_ + 1) * c), (A_ + 1) - (A_ - 1) * c - 2 * np.sqrt(A_) * al])
    kd = env_db(sosfilt(butter(2, 38.13547, "hp", fs=sr, output="sos"), lfilter(b / a[0], a / a[0], x))); near = kd > kd.max() - 30
    n = 1024; wv = np.hanning(n); fr = np.fft.rfftfreq(n, 1 / sr); cs = 1000 * 2 ** (np.arange(-14, 11) / 3); cs = cs[cs < 0.45 * sr]
    edges = [(fr >= f / 2 ** (1 / 6)) & (fr < f * 2 ** (1 / 6)) for f in cs]; tq = PM.tq_iso389_7(cs); aud = np.zeros(len(kd), bool)
    for i in np.flatnonzero(near):
        a0 = max(0, min(len(x) - n, i * FL - n // 2)); P = 2 * np.abs(np.fft.rfft(x[a0:a0 + n] * wv)) ** 2 / (n * np.sum(wv ** 2))
        spl = np.array([10 * np.log10(P[m].sum() / 0.5 + 1e-30) + 96.0 for m in edges]); aud[i] = bool(np.any(spl > tq))
    return near & aud

def blocking_dips(y, x, loud):
    """output frames (10 ms) that fall fuzz_block_db under the output's own last 50 ms while the input did not fall, in runs:
    the longest run in ms"""
    ey, ex = env_db(y), env_db(x); m = min(len(ey), len(ex)); ey, ex = ey[:m], ex[:m]
    bad = np.zeros(m, bool)
    for i in range(5, m):
        if not loud[i]: continue
        # (2026-12-02) both drops clamped at fuzz_block_floor_db (40 dB): past it a frame is silent, and comparing two silences'
        # depths (an amp output of exact zeros against a pedal tap's residue) would read a gated pedal as the amp blocking
        dy = max(ey[i] - ey[i - 5:i].max(), -LIMITS["fuzz_block_floor_db"]); dx = max(ex[i] - ex[i - 5:i].max(), -LIMITS["fuzz_block_floor_db"])
        bad[i] = dy - min(dx, 0) < -LIMITS["fuzz_block_db"]
    runs = np.diff(np.flatnonzero(np.diff(np.concatenate([[0], bad.astype(int), [0]]))))[::2] if bad.any() else [0]
    return max(runs) * FL / SR * 1000

LIMITS.update({"fuzz_silent_margin_db": 6.0, "fuzz_block_floor_db": 40.0})
_LAWS = {}
def level_laws(amp, x, fx_off):
    """(cached per amp) each level knob's small-signal law: the fuzz signal's playing level at base with that knob at 0, 0.25, 0.5,
    1, 1.5, 2, 3, 4, 6, 8, 10, relative to base (dB)"""
    key = id(amp)
    if key in _LAWS: return _LAWS[key]
    ks = amp.s.get("level_knobs", amp.s.get("cliff_lu_exempt", [])); grid = [0, 0.25, 0.5, 1, 1.5, 2, 3, 4, 6, 8, 10]; n_play = int(4 * SR)
    lv = lambda kn: db(np.mean(amp.render(x, dict(fx_off, **kn))[:n_play] ** 2))
    ref = lv({}); laws = {k: (grid, [lv({k: v}) - ref for v in grid]) for k in ks if k in amp.s["knobs"]}
    _LAWS[key] = laws; return laws

def predicted_level(amp, kn, x, fx_off, ch=0):
    """(the setting's playing level as its turned-down level knobs predict it, the level of the render they were predicted from):
    the setting rendered with every level knob whose law at its value is below its law at base put at base, plus each of those
    knobs' laws from base to its value. (2026-12-22, the coordinator's ruling) a level knob turned UP stays where the setting has
    it: its small-signal law adds gain a clamped preamp never delivers (Rindu random 152: Volume 10, Clip 10, Master 0.7
    predicted -68 dBFS and measured -78)"""
    laws = level_laws(amp, x, fx_off)
    if not laws: return None
    n_play = int(4 * SR); kb = dict(kn); base = {**amp.s.get("fixed", {}), **amp.s["base"]}
    down = {}
    for k, (g, l) in laws.items():
        d = float(np.interp(kn.get(k, base.get(k, 5)), g, l)) - float(np.interp(base.get(k, 5), g, l))
        if d < 0: down[k] = d; kb[k] = base.get(k, 5)
    y = amp.render(x, kb, keep_channels=True); ref = db(np.mean(y[:n_play, min(ch, y.shape[1] - 1)] ** 2))
    return ref + sum(down.values()), ref


def fuzz_one(amp, kn, x, fx_off):
    """every per-setting check on one random setting; returns a list of problems"""
    bad = []; y = amp.render(x, kn, keep_channels=True); n_play = int(4 * SR)
    if not np.all(np.isfinite(y)): return ["NaN/Inf in the output"], -200.0
    # (2026-12-01, ruled) blocking is a bias shift in the amp: measured at the amp's output with the time-based effects after it
    # bypassed (fx_knobs, less any the spec lists in fx_pre: ahead of the gain stages, kept in); pedals and the amp stay in. An
    # effect's tail ending can only mimic blocking (Rindu random 129: a starved fuzz's sputter plus one echo repeat ending)
    fx_time = {f: 0 for f in amp.s.get("fx_knobs", []) if f not in amp.s.get("fx_pre", [])}
    # (2026-12-02, the lead's refinement) blocking is judged against the amp's own input: where the spec names the renderer's
    # pedal-output tap (pedal_tap_arg, e.g. "pedal_tap": it writes what the amp's input sees, after the pedal, to that file), the
    # output's dip counts only beyond the tap's own dip over the same window (a starved fuzz's gating, verified in its netlist and
    # passed straight through by a linear amp, is not the amp blocking); the tap high-passed at 20 Hz first (a starved fuzz leaves
    # DC the amp's input coupling blocks, which would hold the tap's envelope up through decays). Without a tap: the guitar input
    xin = x
    if amp.s.get("pedal_tap_arg"):
        yb, tp = render_with_tap(amp, x, dict(kn, **fx_time))
        if tp is None or not np.all(np.isfinite(tp)): return ["no finite pedal-output tap (spec pedal_tap_arg)"], -200.0
        from scipy.signal import butter, sosfilt
        xin = sosfilt(butter(2, 20, "hp", fs=SR, output="sos"), tp)
    else:
        yb = y if not any(float(kn.get(f, 0)) > 0 for f in fx_time) else amp.render(x, dict(kn, **fx_time), keep_channels=True)
    if not np.all(np.isfinite(yb)): return ["NaN/Inf in the output (effects bypassed)"], -200.0
    mutes = muted_probe(amp, kn, "fuzz"); sus = matches(kn, amp.s.get("sustain_by_design", []))
    ex = env_db(x); loud = ex > ex.max() - 30
    block_mask = None
    if xin is not x:
        loud = tap_active(xin[:len(x)])   # (2026-12-03, ruled) with a tap: where the amp's own input audibly plays
        # (2026-12-03, ruled) blocking is collapse under SUSTAINED input: its frames are the audible ones where the tap falls no faster
        # than its natural decay (the median per-frame fall while it plays); a note's release (Rindu 11 / 135: the tap falling
        # 7-14 dB per 10 ms, the amp's output twice that) belongs elsewhere
        et_ = env_db(xin[:len(x)]); d_ = np.r_[0.0, np.diff(et_)]; fall_ = d_[loud & (d_ < 0)]
        nat_ = float(np.median(fall_)) if len(fall_) else 0.0; block_mask = loud & (d_ >= nat_)
    for c in range(y.shape[1]):
        yc = y[:, c]; play, tail = yc[:n_play], yc[n_play:]
        rp = db(np.mean(play ** 2)); dc = 20 * np.log10(abs(yc.mean()) + 1e-12)
        if dc > LIMITS["fuzz_dc_dbfs"] and rp > -60: bad.append(f"ch{c + 1} DC {dc:.0f} dBFS")
        if rp < LIMITS["fuzz_silent_dbfs"] and not mutes:
            # (2026-11-29) not a fault when the level knobs (level_knobs, else cliff_lu_exempt) near their minimum predict it: the
            # same setting with the turned-down ones at base, less each one's measured small-signal law from base to its value
            # (predicted_level), under the floor + fuzz_silent_margin_db. An amp the level knobs say should be heard, yet silent,
            # is the bug. (2026-12-22, the coordinator's ruling) and an amp silent even with them at base is a fault, not its own
            # prediction
            pred = predicted_level(amp, kn, x, fx_off, c)
            why = None
            if pred is None: why = ""
            elif pred[1] < LIMITS["fuzz_silent_dbfs"]: why = f"; still {pred[1]:.0f} with the turned-down level knobs at base"
            elif pred[0] >= LIMITS["fuzz_silent_dbfs"] + LIMITS["fuzz_silent_margin_db"]: why = f"; the level knobs predict {pred[0]:.0f}"
            if why is not None: bad.append(f"ch{c + 1} silent while playing ({rp:.0f} dBFS{why})")
        t1, tN = db(np.mean(tail[:SR] ** 2)), db(np.mean(tail[-SR:] ** 2))
        pk_play = 20 * np.log10(np.abs(play).max() + 1e-12); pk_tail = 20 * np.log10(np.abs(tail).max() + 1e-12)
        if tN > -70 and tN > t1 + LIMITS["fuzz_tail_grow_db"]: bad.append(f"ch{c + 1} tail grows {t1:.0f} -> {tN:.0f} dBFS (runaway)")
        elif tN > -70 and not sus and tN > t1 - LIMITS["fuzz_tail_fall_db"]: bad.append(f"ch{c + 1} tail does not die away ({t1:.0f} -> {tN:.0f} dBFS: self-oscillation?)")
        if pk_tail > pk_play + LIMITS["fuzz_bound_db"] and pk_tail > -40: bad.append(f"ch{c + 1} tail peak {pk_tail:.0f} dBFS over the playing's {pk_play:.0f}")
        pb = yb[:n_play, min(c, yb.shape[1] - 1)]
        if not mutes and db(np.mean(pb ** 2)) > -60:
            ms = blocking_dips(pb, xin[:n_play], (loud if block_mask is None else block_mask)[:len(env_db(pb))])
            if ms >= LIMITS["fuzz_block_ms"]: bad.append(f"ch{c + 1} blocking: the amp's output drops out for {ms:.0f} ms" + (" beyond its input (the pedal's output)" if xin is not x else "") + (" (time-based effects bypassed)" if yb is not y else ""))
    dyn = any(kn.get(f, 0) > 0.05 for f in amp.s.get("fx_dynamic", []))   # a swell empties the dry at each onset: the echoes' sides differ by design
    if y.shape[1] == 2 and not mutes and not dyn:
        # (2026-12-03, the lead's ruling, from Rindu random 129, as blocking ruling (a)) judged where the amp's own input plays: with
        # a pedal-output tap, the frames within 30 dB of the tap's loudest (the 20 Hz high-passed tap blocking uses); a pedal that
        # has gated, as its netlist says, leaves only the echoes' tails, whose sides differ by design. No other exemption. Without
        # a tap: the guitar input, as before
        # (2026-12-03, ruled: the tap's audible activity, tap_active, where there is a tap; else the guitar's. Then, ruled the same day after
        # Rindu 295's netlist matched the engine's 40 dB dry release within 0.8 dB: like blocking, only frames where the tap falls no
        # faster than its natural decay; once the dry has released, the echoes' sides differ by design)
        act_in = loud if block_mask is None else block_mask
        el, er = env_db(y[:n_play, 0]), env_db(y[:n_play, 1]); m = min(len(el), len(act_in)); act = act_in[:m]
        gap = np.abs(el[:m] - er[:m])[act & (np.maximum(el[:m], er[:m]) > -80)]
        if len(gap) and np.mean(gap > 20) > LIMITS["dropout_frac"]: bad.append(f"one channel collapses (channels > 20 dB apart on {np.mean(gap > 20) * 100:.1f}% of the playing)")
    # aliasing, effects off: a top note at hard picking (reported apart: see t_fuzz)
    alias = harmonic_shares(amp.render(sine(1318, 0.2), dict(kn, **fx_off)), 1318)[1] if not mutes else -200.0
    return bad, alias

def fuzz_silent_selftest(verbose=True):
    """(2026-12-22) the fuzz check's "silent while playing": a dead amp FAILs (it used to predict its own silence); a preamp that
    clamps, turned up with the clamp on and Master low, passes (its Volume's small-signal law is gain the clamp never delivers);
    the same amp with a fault that mutes it at an audible Master FAILs. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class SMock:
        def __init__(s_, mode):
            s_.mode = mode; s_.s = {"knobs": ["volume", "master", "clip"], "gain_knobs": ["volume", "master", "clip"], "level_knobs": ["volume", "master"],
                                    "base": {"volume": 3, "master": 7, "clip": 0}, "fixed": {}}
        def render(s_, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            k = dict(s_.s["base"], **kn); x = np.asarray(x, float); y = x * 10 ** (3 * (float(k["volume"]) - 3) / 20)
            if float(k["clip"]) > 0: y = np.clip(y, -0.004, 0.004)
            y = y * 10 ** (5 * (float(k["master"]) - 7) / 20)
            if s_.mode == "dead" or (s_.mode == "cut" and float(k["clip"]) > 0): y = y * 1e-6
            return np.stack([y, y], 1) if keep_channels else y
    x = fuzz_signal(); ms = {m: SMock(m) for m in ("dead", "clamp", "cut")}   # (kept alive: level_laws caches by id)
    for m in ms.values(): _LAWS.pop(id(m), None)
    silent = lambda bad: [b for b in bad if "silent while playing" in b]
    d = silent(fuzz_one(ms["dead"], {"volume": 3, "master": 7, "clip": 0}, x, {})[0])
    chk("a dead amp FAILs", bool(d), "; ".join(d) or "no fault")
    kn = {"volume": 10, "master": 1, "clip": 10}
    c_ = silent(fuzz_one(ms["clamp"], kn, x, {})[0]); rp = db(np.mean(ms["clamp"].render(x, kn)[:int(4 * SR)] ** 2))
    chk("a clamped preamp with Master low passes (and is under the silence floor)", not c_ and rp < LIMITS["fuzz_silent_dbfs"], f"{rp:.0f} dBFS; " + ("; ".join(c_) or "no fault"))
    q = silent(fuzz_one(ms["cut"], kn, x, {})[0])
    chk("an amp muted by a fault at its Clip FAILs with Master low too", bool(q), "; ".join(q) or "no fault")
    for m in ms.values(): _LAWS.pop(id(m), None)
    return fails

def t_fuzz(amp, R, pool, quick):
    n = 16 if TIER["name"] == "ci" else 60 if quick else amp.s.get("fuzz_settings", 300)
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
        # (round 2, Hanwell review 12) the renderer's own CPU time (getrusage of the children), not the wall clock, which a busy
        # machine inflates
        import resource
        r0 = resource.getrusage(resource.RUSAGE_CHILDREN); amp.render(x, kn); r1 = resource.getrusage(resource.RUSAGE_CHILDREN)
        return (r1.ru_utime + r1.ru_stime) - (r0.ru_utime + r0.ru_stime)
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
    csp, cpos, cerr = cab_switch_spec(amp.s)
    print(f"clicks: {n} random knob moves while a chord rings (each from one random setting to another value)" + (f", and a speaker-out position change ({csp}) at every tenth" if csp and not cerr else ""))
    rng = np.random.default_rng(31); sets = random_settings(amp, n, seed=32); ks = all_knobs(amp)
    t = np.arange(int(2.0 * SR)) / SR; x = 0.08 * (np.sin(2 * np.pi * 196 * t) + np.sin(2 * np.pi * 294 * t)) * np.minimum(1, t / 0.05)
    jobs = []
    for i, kn in enumerate(sets):
        k = ks[rng.integers(len(ks))]; v = knob_value(amp, k, float(rng.choice([0.0, 1.0, rng.uniform()])))
        jobs.append((i, kn, k, v))
    if cerr: R.check("clicks", "speaker-out switch", False, f"[not covered] {cerr}")   # (2026-12-04) the declared speaker-out switch: one random position change at every tenth random setting
    elif csp:
        rc = np.random.default_rng(33)
        for j in range(max(1, n // 10)):
            a_ = int(rc.integers(len(cpos))); b_ = int(rc.integers(len(cpos) - 1)); b_ += b_ >= a_
            jobs.append((n + j, dict(sets[j * 10], **{csp: cpos[a_][1]}), csp, cpos[b_][1]))
    def run(j):
        i, kn, k, v = j
        y = amp.render(x, dict(kn, **{f"{k}@1.0": v}), keep_channels=True); m = int(1.0 * SR) // 64 * 64
        # against the larger of the playing before the move and the playing 50-300 ms after it (a knob that changes the level
        # changes every step; a click is a step above both)
        r = max(max_step(y[m:m + int(0.02 * SR), c]) / max(max_step(y[m - SR // 2:m, c]), max_step(y[m + int(0.05 * SR):m + int(0.3 * SR), c]), 1e-9) for c in range(y.shape[1]))
        quiet = np.abs(y[m - SR // 2:m]).max() < 1e-4   # silent before the move (a mute knob): judged by the pop it makes instead
        if quiet:   # (round 2, UH-20 review gap 1) the peak in the 50 ms after may not pass switch_silence_dbfs
            pk = 20 * np.log10(np.abs(y[m:m + int(0.05 * SR)]).max() + 1e-12); r = pk if pk > LIMITS.get("switch_silence_dbfs", -60.0) else 0.0
        return j, r, quiet
    res = list(pool.map(run, jobs)); worst = []
    for (i, kn, k, v), r, quiet in res:
        if not quiet and r > LIMITS["click_ratio"]: worst.append((r, f"{k} {kn.get(k)} -> {v}", kn))
        if quiet and r > 0: worst.append((r, f"{k} {kn.get(k)} -> {v} (in silence)", kn))   # (round 2: a quiet move is not skipped)
    worst.sort(key=lambda w: -w[0])
    for r, mv, kn in worst[:15]:
        R.check("clicks", mv, False, f"a step {r:.1f}x the largest before it (limit {LIMITS['click_ratio']})  [" + " ".join(f"{a}={b}" for a, b in kn.items()) + "]")
    R.check("clicks", f"{len(jobs)} knob moves", not worst, f"{len(worst)} of {len(jobs)} moves click" if worst else f"the worst step {max([r for _, r, q in res if not q] or [0]):.1f}x (limit {LIMITS['click_ratio']})")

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

def band_spl(y):
    """(2026-12-06) third-octave band levels in dB SPL at the suite's design calibration: a full-scale sine (peak 1) = ALIAS_REF_SPL
    (96 dB SPL, Clay's design playback level). (centres, levels)"""
    PM = _perceptual(); cs, sh = third_octaves(y); y = np.asarray(y, float)
    return cs, sh + 10 * np.log10(np.mean(y ** 2) / 0.5 + 1e-30) + PM.ALIAS_REF_SPL

def audible_in_quiet(cs, *renders_spl):
    """(2026-12-06, the lead's ruling, every amp) the bands whose level in the louder of the renders is over the threshold in quiet
    (Terhardt's approximation of ISO 226, perceptual.threshold_quiet_db): (mask, louder levels, threshold)"""
    PM = _perceptual(); L = np.max(np.vstack(renders_spl), 0); tq = PM.threshold_quiet_db(cs); return L > tq, L, tq

def t_rates_all(amp, R, pool, quick, di):
    """every common host rate, 44.1 to 192 kHz: finite, the same level (rate_level_db) and spectrum (rate_band_db, 60 Hz -
    8 kHz) as 48 kHz, at the hot corners, the effects in, and a few random settings (effects included); the tail still dies"""
    from scipy.signal import resample_poly
    print("rates (all): 44.1, 48, 88.2, 96, 176.4 and 192 kHz agree, effects in and out; 8, 11.025 and 16 kHz finite, bounded and in level and band with 48 kHz")
    rates = [(44100, (147, 160)), (48000, (1, 1)), (88200, (147, 80)), (96000, (2, 1)), (176400, (147, 40)), (192000, (4, 1))]
    # (2026-12-02, the lead via Rindu's review) the low host rates: Rindu's effects set filters above Nyquist there and blew up
    # (1e25 / inf). Judged finite, bounded (walk_peak_dbfs) and with a tail that dies; their level and bands against 48 kHz are a
    # diagnostic (the input itself loses everything over a quarter of 16 kHz, so the distortion they drive differs by design)
    low = [(8000, (1, 6)), (11025, (147, 640)), (16000, (1, 3))]; rates = rates + low; lowset = {sr for sr, _ in low}
    clip = di[:int(6 * SR)]
    fxk = {f: 5 for f in amp.s.get("fx_knobs", []) if f not in amp.s.get("fx_dynamic", [])}
    cases = hot_corners(amp)[:3] + ([("effects 5", dict({k: v for f in fxk for k, v in amp.s.get("fx_context", {}).get(f, {}).items()}, **fxk))] if fxk else [])
    cases += [(f"random {i}", kn) for i, kn in enumerate(random_settings(amp, 2 if quick else 6, seed=41))]
    def run(j):
        (n, kn), (sr, (u, d)) = j; x = resample_poly(clip, u, d) if sr != SR else clip
        y = amp.render(x, kn, sr=sr, keep_channels=True); fin = bool(np.all(np.isfinite(y)))
        yb = resample_poly(y, d, u, axis=0) if sr != SR else y
        # (2026-12-03, the lead's ruling) a low rate is judged against 48 kHz fed the same band-limited input (the low-rate input
        # brought back to 48 kHz), so what differs is the engine at that rate, not the input it was given
        yl = None
        if sr in lowset:   # (2026-12-03, ruled) and the natural rate-to-rate spread on that same input: 44.1 vs 48, 88.2 vs 96 kHz
            xb = resample_poly(x, d, u)[:len(clip)]; yl = {48000: amp.render(xb, kn, keep_channels=True)[:len(clip)]}
            # (2026-12-22, the coordinator's ruling) and the same input 10 ms later, realigned: the low-rate path arrives a few ms
            # late, so a time-variant effect (the chorus's sweep) meets the note elsewhere; the rate pairs below are all in step
            # with it. 0 for anything that does not move with time
            nl = int(0.01 * SR); yl["late"] = amp.render(np.concatenate([np.zeros(nl), xb]), kn, keep_channels=True)[nl:nl + len(clip)]
            for r2, (u2, d2) in ((44100, (147, 160)), (88200, (147, 80)), (96000, (2, 1))):
                yl[r2] = resample_poly(amp.render(resample_poly(xb, u2, d2), kn, sr=r2, keep_channels=True), d2, u2, axis=0)[:len(clip)]
        return j, (fin, yb[:len(clip)], yl)
    res = dict((j[0][0], j[1][0], ), None) if False else {}
    for j, v in pool.map(run, [(c, r) for c in cases for r in rates]): res[(j[0][0], j[1][0])] = v
    cs = third_octaves(clip)[0]; band = (cs >= 60) & (cs <= 8000)
    base_l = loud_level(amp.render(clip, {f: 0 for f in amp.s.get("fx_knobs", [])}, keep_channels=True)[:, 0])   # (2026-12-03) the base, for the measured silence rule
    for n, kn in cases:
        ref = res[(n, 48000)][1]; bad = []; worst_l = worst_b = 0.0
        # (2026-12-03, the lead: Rindu's pedal level 0 renders digital silence, -230 dBFS, and its level ratios at the low rates were
        # rounding residue) a row is silent when its own 48 kHz render measures mute_level_db under the base on the same input,
        # whatever the knobs (mute_knobs or not): finite at every rate is all that is judged, and the skip is logged
        rl = loud_level(ref[:, 0]) - base_l
        if rl <= -LIMITS["mute_level_db"]:
            MUTE_SKIPS.append({"check": "rates_all", "setting": " ".join(f"{k}={v}" for k, v in sorted(kn.items()))[:160], "level_db": round(float(rl), 1)})
            R.check("rates_all", n, all(res[(n, sr)][0] for sr, _ in rates), f"silent setting ({rl:.0f} dB re the base, measured): finite at every rate"); continue
        lowd = []; quiet_x = []
        for sr, _ in rates:
            fin, y, yl = res[(n, sr)]
            if not fin: bad.append(f"{sr / 1000:g} kHz NaN/Inf"); continue
            if sr in lowset:
                pk = 20 * np.log10(np.abs(y).max() + 1e-12)
                if pk > LIMITS["walk_peak_dbfs"]: bad.append(f"{sr / 1000:g} kHz peak {pk:.1f} dBFS (limit {LIMITS['walk_peak_dbfs']:g})")
                # (2026-12-03, the lead's ruling) level and the bands both rates carry (60 Hz to 0.4 x the low rate) against 48 kHz on
                # the same band-limited input: "finite and bounded" let Hanwell 1.3.0's unstable output pole through
                # (2026-12-03, the lead's rulings) the limits are the row's own natural rate-to-rate spread on the same band-limited
                # input plus an allowance: level 0.75 dB + the 44.1-vs-48 level spread; bands the larger of the 44.1-vs-48 and
                # 88.2-vs-96 band spreads + the spec's rate_low_band_allowance_db (required, no default: the allowance is to be set from
                # each amp's healthy excess once its converter fix is in, not a number vendored silently)
                # (2026-12-03, the lead's ruling, from Rindu's re-vendor: bands 60-67 dB under the row's loudest read 3 dB) only the bands
                # audible in the row's own 48 kHz render are judged: over its masked threshold (masked_bands: the masked shape's model), or
                # where the low-rate render puts a band over that threshold
                bl0 = (cs >= 60) & (cs <= 0.4 * sr); ld = []; alw = amp.s.get("rate_low_band_allowance_db")
                for c in range(y.shape[1]):
                    r48, r44, r88, r96, rlt = (yl[k][:, min(c, yl[k].shape[1] - 1)] for k in (48000, 44100, 88200, 96000, "late"))
                    B48, By = third_octaves(r48)[1], third_octaves(y[:, c])[1]; bm = bl0 & masked_bands(cs, B48, By)
                    # (2026-12-06, the lead's ruling, every amp) and only where the louder of the two renders puts the band over the
                    # threshold in quiet at the design calibration (a band at -125 dBFS is no difference anyone hears)
                    aq, Lq, tq = audible_in_quiet(cs, band_spl(y[:, c])[1], band_spl(r48)[1]); bl = bm & aq
                    for b_ in np.flatnonzero(bm & ~aq):
                        dq = abs(By[b_] - B48[b_])
                        if alw is not None and dq > float(alw): quiet_x.append(f"{sr / 1000:g} kHz ch{c + 1} {cs[b_]:.0f} Hz: {dq:.1f} dB apart, at {Lq[b_]:.0f} dB SPL under the threshold in quiet {tq[b_]:.0f}")
                    T = lambda v: third_octaves(v)[1][bl]
                    dl = loud_level(y[:, c]) - loud_level(r48); sl = max(abs(loud_level(r44) - loud_level(r48)), abs(loud_level(rlt) - loud_level(r48)))
                    if bl.any(): bd = float(np.max(np.abs(T(y[:, c]) - T(r48)))); sb = max(float(np.max(np.abs(T(a_) - T(b_)))) for a_, b_ in ((r44, r48), (r88, r96), (rlt, r48)))
                    else: bd = sb = 0.0   # (no audible band in range: the level rule still judges)
                    ld.append((dl, bd, sl, sb)); lim_l = LIMITS["rate_low_level_db"] + sl
                    if not abs(dl) <= lim_l: bad.append(f"{sr / 1000:g} kHz ch{c + 1}: level {dl:+.2f} dB against 48 kHz on the same band-limited input (limit {LIMITS['rate_low_level_db']:g} + the natural spread {sl:.2f})")
                    if alw is not None and not bd <= sb + float(alw): bad.append(f"{sr / 1000:g} kHz ch{c + 1}: worst band {bd:.1f} dB (60 Hz - {0.4 * sr / 1000:.1f} kHz) against 48 kHz on the same band-limited input (limit: the natural spread {sb:.1f} + the allowance {float(alw):g})")
                if alw is None: bad.append("[not covered] the spec sets no rate_low_band_allowance_db (required, no default): the low rates' bands can't be judged")
                lowd.append(f"{sr / 1000:g} kHz level {max(ld, key=lambda t: abs(t[0]))[0]:+.2f} dB (spread {max(t[2] for t in ld):.2f}), bands {max(t[1] for t in ld):.1f} dB (spread {max(t[3] for t in ld):.1f})")
                continue
            for c in range(y.shape[1]):
                dl = loud_level(y[:, c]) - loud_level(ref[:, c]); By_, Br_ = third_octaves(y[:, c])[1], third_octaves(ref[:, c])[1]
                aq, Lq, tq = audible_in_quiet(cs, band_spl(y[:, c])[1], band_spl(ref[:, c])[1])   # (2026-12-06, ruled) bands over the threshold in quiet only
                bd = float(np.max(np.abs(By_ - Br_)[band & aq])) if (band & aq).any() else 0.0
                for b_ in np.flatnonzero(band & ~aq):
                    if abs(By_[b_] - Br_[b_]) > LIMITS["rate_band_db"]: quiet_x.append(f"{sr / 1000:g} kHz ch{c + 1} {cs[b_]:.0f} Hz: {abs(By_[b_] - Br_[b_]):.1f} dB apart, at {Lq[b_]:.0f} dB SPL under the threshold in quiet {tq[b_]:.0f}")
                worst_l = max(worst_l, abs(dl)); worst_b = max(worst_b, bd)
                if not (abs(dl) <= LIMITS["rate_level_db"] and bd <= LIMITS["rate_band_db"]): bad.append(f"{sr / 1000:g} kHz ch{c + 1}: level {dl:+.2f} dB, worst band {bd:.1f} dB")
        R.check("rates_all", n, not bad, ("; ".join(bad[:4]) if bad else f"level within {worst_l:.2f} dB, bands within {worst_b:.1f} dB of 48 kHz") + ("; low rates against 48 kHz on their band-limited input: " + ", ".join(lowd) if lowd else "")
                + (f"; {len(quiet_x)} band(s) past the limit but under the threshold in quiet, not counted (information)" if quiet_x else ""))
        if quiet_x: R.check("rates_all", f"{n}: bands under the threshold in quiet (information)", True, "not counted (2026-12-06 ruling: Terhardt's threshold in quiet, full scale = 96 dB SPL): " + "; ".join(quiet_x[:12]) + (f" (+{len(quiet_x) - 12} more)" if len(quiet_x) > 12 else ""))

def t_presets(amp, R, pool, quick, di):
    """every factory preset: finite, no DC, not silent, both channels alive, its tail dies away, its loudness near the other
    presets' and its peak under preset_peak_dbfs, no blocking, aliasing (effects off), the touch check's clean-up, and no
    pumping on a held chord (cab off, effects off)"""
    if not amp.s.get("presets_cli"):
        R.check("presets", "factory presets", False, "[not covered] the renderer cannot list its presets (spec presets_cli)", warn_only=True); return
    ps = json.loads(subprocess.run([amp.cli, "--presets"], capture_output=True, text=True, check=True).stdout)
    # (2026-12-06, the lead) a factory preset carries every plug-in parameter the renderer has (Rindu's output, stereo_in): the
    # renderer's own names, not the spec's, so the knob-name check accepts them for this amp (a typo can't come from the renderer)
    amp.extra_names = set(getattr(amp, "extra_names", ())) | {str(k_) for p_ in ps for k_ in p_.get("knobs", {})}
    print(f"presets: all {len(ps)} factory presets rendered and checked")
    fx_off = {f: 0 for f in amp.s.get("fx_knobs", [])}; x = np.concatenate([di[:int(12 * SR)], np.zeros(8 * SR)])
    pcck = (clip_cc_char(amp.s) or {}).get("knob", "clip") if clip_cc_char(amp.s) else None   # (2026-12-11) a character Clip only
    def run(p):
        kn = p["knobs"]; y = amp.render(x, kn, keep_channels=True)
        soft = [harmonic_shares(amp.render(sine(f, a), dict(kn, **fx_off)), f)[0] for f in (110, 196) for a in (0.03, 0.2)]
        if pcck and float({**amp.s.get("base", {}), **kn}.get(pcck, 0) or 0) > 0:   # (2026-12-06, ruled) touch gated at Clip 0: the preset's own touch is information
            soft = ([harmonic_shares(amp.render(sine(f, a), dict(kn, **fx_off, **{pcck: 0})), f)[0] for f in (110, 196) for a in (0.03, 0.2)], soft)
        alias = max(harmonic_shares(amp.render(sine(f, 0.2), dict(kn, **fx_off)), f)[1] for f in (880, 1318))
        pump = rise_db(amp.render(held_chord(), dict(kn, **fx_off), cab=False)) if "rise_db" in globals() else 0.0
        fx_time = {f: 0 for f in amp.s.get("fx_knobs", []) if f not in amp.s.get("fx_pre", [])}   # (2026-12-01, ruled) blocking's scope
        yb = y if not any(float(kn.get(f, 0)) > 0 for f in fx_time) else amp.render(x, dict(kn, **fx_time), keep_channels=True)
        return p, y, soft, alias, pump, yb
    out6 = list(pool.map(run, ps)); ybs = {p["name"]: yb for p, y, soft, alias, pump, yb in out6}
    out = [(p, y, soft, alias, pump) for p, y, soft, alias, pump, yb in out6]; lv = {p["name"]: loud_level(0.5 * (y[:, 0] + y[:, -1])) for p, y, *_ in out}; med = float(np.median(list(lv.values())))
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
            yb_ = ybs[p["name"]]
            ms = blocking_dips(yb_[:n_play, min(c, yb_.shape[1] - 1)], x[:n_play], loud)   # (2026-12-01) the amp's output, time-based effects bypassed
            if ms >= LIMITS["fuzz_block_ms"]: bad.append(f"ch{c + 1} blocking {ms:.0f} ms" + (" (time-based effects bypassed)" if yb_ is not y else ""))
        tinfo = ""
        if isinstance(soft, tuple):   # (2026-12-06, ruled) Clip > 0: touch judged at the preset's settings with Clip 0; its own is information
            s1 = soft[1]; soft = soft[0]
            tinfo = f"; at its Clip (information): soft-picking distortion {max(s1[0], s1[2]):.1f} dB, cleans up {min(s1[1] - s1[0], s1[3] - s1[2]):.1f} dB (touch judged at Clip 0)"
        clean = min(soft[1] - soft[0], soft[3] - soft[2]); sd = max(soft[0], soft[2])
        if clean < LIMITS["touch_db"]: bad.append(f"cleans up only {clean:.1f} dB from hard to soft picking" + (" (at Clip 0)" if tinfo else ""))
        if sd > amp.s.get("soft_thd_max_db", -6.0): bad.append(f"soft-picking distortion {sd:.1f} dB" + (" (at Clip 0)" if tinfo else ""))
        # (round 3) the raw aliasing share is a diagnostic here (in the detail); alias_masked judges every preset by audibility
        if pump > LIMITS.get("pump_db", 1.0): bad.append(f"pumps {pump:.2f} dB on a held chord")
        R.check("presets", p["name"], not bad, ("; ".join(bad) if bad else f"loudness {lv[p['name']] - med:+.1f} dB from the median, peak {pk:.1f} dBFS, "
                f"soft-picking distortion {sd:.1f} dB{' at Clip 0' if tinfo else ''}, cleans up {clean:.1f} dB, raw aliasing share {alias:.0f} dB (diagnostic), held chord rises {pump:.2f} dB") + tinfo)

TESTS.update({"pedal": t_pedal, "pump_fx": t_pump_fx, "range": t_range_limits, "fuzz": t_fuzz, "cpu": t_cpu, "clicks": t_clicks, "fxmax": t_fxmax, "mono": t_mono, "rates_all": t_rates_all, "presets": t_presets})
TESTS["tone"] = t_tone
NEEDS_DI |= {"pedal", "mono", "rates_all", "presets", "tone"}

# ================================================================ round 2 (2026-11-28): the UH-20 and Hanwell reviews' gaps
# Two independent listening reviews found 24 faults that every check above passed: switch pops, mid-travel cliffs from a
# two-segment taper, a Drive whose bottom was "less than off", tone knobs that fade out with gain, Sag as a volume knob, a Clip
# that darkened by 15 dB, aliasing at a clean preamp into a cranked power amp, a stereo input halved. Each check below is aimed
# at one of them and is general: an amp's spec tunes it with the fields named in each docstring, and where the two reviews
# asked for the same thing the stricter limit is used.
#
# Spec fields read here (all optional):
#   contexts           [{name, knobs}] the settings the per-context checks run at (default: base and each gain knob at 10);
#                      e.g. clean at Master 3 / 6.5 / 9.5, crunch, lead, lead at Master 9.5
#   switches           [{knob, from, to}] switch toggles and threshold crossings (bright, a loop relay, Drive 0 <-> 0.1) for
#                      the switches check; their knobs also join the random settings, the alive check and the clicks check
#   switch_knobs       {knob: [values]} switch-type knobs (bright, shift) for fuzz and alive (not the cab_on / cab_off
#                      output, which every render sets)
#   switch_in          {knob: {at, min_level_db, max_level_db, min_thd_db, max_shape_db, each_margin_db, dead_to}}: the knob just
#                      past its switch, on the real DIs (switch_in_dis, switch_in_seconds); switched knobs named in switches or
#                      fx_knobs join automatically (see t_switch_in)
#   quarter_knobs      knobs for the per-quarter effect floor (default: every knob; a supply knob only at its supply contexts)
#   cliff_lu_exempt    level and gain knobs: judged on THD along their small-signal gain in the cliffs check (see there)
#   level_knobs        knobs whose quarters may count loudness as their effect (default: cliff_lu_exempt)
#   dynamics_exempt    preset or context names (high-gain leads) that skip the 6 dB dynamics rule and keep the clean-up rule
#   small_signal       {knob: {freq, ref, min_range_db, min_each_quarter_db, min_top_quarter_db, each_way_db, from_mid, max_side_db,
#                      vs_knob}} small-signal checks (a low-level noise burst's transfer at freq, re ref if given)
#   default_knobs      the plug-in's own defaults (for the default_shape and output checks)
#   default_shape      {knob: min_db}: the knob 0 vs 10 at the plug-in's defaults moves the spectrum's shape this much
#   dynamics_contexts  [{knobs}] where a 15.6 dB pick difference must give dynamics_min_db of output difference (default: presets)
#   knee_contexts      [{knobs}] where THD may rise at most knee_db per 1 dB of input from -30 to -10 dBFS (default: base)
#   level_switches     {knob: max_db}: on vs off within max_db of loudness at every gain step
#   alias_corners      [{name, knobs}] extra aliasing corners, also checked at the louder amplitudes
#   output             {hot: [knobs], hot_max_dbfs, default_peak_dbfs, default_tol_db}: the output ceiling and the default level
#   stereo_input       {arg}: the renderer's argument for a two-channel interleaved input (L, R), to check L-only = mono
#   claims             [{name, knobs, measure: thd_medium | gain_at, freq, min, max, ref_knobs}]: what the README says, measured
LIMITS.update({
    "tone_dead_share": 0.15,      # (Hanwell review 4) each quarter of a tone knob at least this share of the 0 -> 10 move (t_tone)
    "tone_half_step_db": 3.0,     # shape change between adjacent half steps of any tone knob
    "switch_silence_dbfs": -60.0, # a switch or threshold toggled in silence: the peak in the 50 ms after
    "hf_click_db": 6.0,           # HF (above 4 kHz) in 2 ms frames after a toggle, over the steady HF ...
    "hf_click_floor_db": -45.0,   # ... and over this, re the note's rms, both: a click
    "ghost_dbfs": -90.0,          # an effect switched off for 3 s of silence and on again: what comes back
    "cliff_ratio": 2.5,           # one knob unit's change over the knob's median per-unit change ...
    "cliff_neighbour_ratio": 1.8,  # (2026-11-30) ... and over this times the larger of its neighbouring unit steps (a local jump)
    "cliff_floor_lu": 1.0, "cliff_floor_thd_db": 2.0, "cliff_floor_shape_db": 1.5,   # ... and above these floors: a cliff
    "cliff_max_lu": 3.0, "cliff_max_thd_db": 6.0,          # hard limits per unit, anywhere the amp is not near mute
    # (2026-11-30) THD on one continuous offset-log scale: 20 log10((THD_b + c) / (THD_a + c)), THD in %, c = cliff_thd_offset_pct
    "cliff_thd_offset_pct": 1.0, "cliff_max_thd_scale": 4.5, "cliff_floor_thd_scale": 2.0,
    "cliff_low_thd_db": -40.0, "cliff_max_thd_pp": 0.5, "cliff_floor_thd_pp": 0.4,   # (deprecated 2026-11-30: no longer read; kept so old references resolve)
    "quarter_thd_floor_db": -60.0,   # (2026-11-29) the THD criterion counts only where a quarter's larger end THD is at least this
    "quarter_shape_db": 1.0, "quarter_thd_db": 2.0, "quarter_attack_db": 1.0,   # a quarter of any knob, in any context: one of these
    "quarter_level_db": 1.0,      # ... or, for a level or gain knob (level_knobs), this much loudness
    "dynamics_min_db": 6.0,       # output difference for a 15.6 dB pick difference
    "knee_db": 6.0,               # THD rise per 1 dB of input, -30 to -10 dBFS
    "alias_db_03": -50.0, "alias_db_05": -45.0,   # aliasing at hard (0.3) and very hard (0.5) picking
    "touch_maxed_db": 0.0,        # at all gain 10 the amp must still clean up at least this much (FAIL)
    "noise_hot_db": -20.0,        # between-note hiss within this of the playing at a hot context: FAIL
    "stereo_db": 0.1,             # a stereo input with only L against the mono input
})

def ctx_list(amp):
    c = amp.s.get("contexts")
    if c: return [(x["name"], x["knobs"]) for x in c]
    return [("base", {})] + [(f"{g} 10", {g: 10}) for g in amp.s["gain_knobs"]]

SHAPE_SPL = 96.0   # (2026-11-30) the render's total level for the masking floor (the design playback level, as alias_masked)

def masked_bands(cs, b_ref, b_other=None):
    """(2026-12-03, ruled) the third-octave bands (centres cs) audible in a render whose band shares are b_ref (third_octaves: dB re
    its total), with shape_of's masking model (the total at SHAPE_SPL; each band masked by the others at -27 dB/Bark below a
    masker and -24 above, 10 dB down; the ISO 389-7 threshold in quiet): a band over its masked threshold there, or (b_other) a
    band another render puts over that threshold"""
    PM = _perceptual(); L = np.asarray(b_ref, float) + SHAPE_SPL; z = PM.bark_zt(cs); dz = z[None, :] - z[:, None]
    S = L[:, None] - 10.0 + np.where(dz >= 0, -24.0, -27.0) * np.abs(dz); np.fill_diagonal(S, -300.0)
    M = np.maximum(S.max(0), PM.tq_iso389_7(cs)); out = L > M
    if b_other is not None: out = out | (np.asarray(b_other, float) + SHAPE_SPL > M)
    return out

def shape_of(y, band_lo=60, band_hi=10000, masked=True):
    """the level-normalised third-octave shape (dB). (2026-11-30, ruled, for cliffs, quarters and the tone check) masking-aware:
    each band is floored at its masked threshold in the render itself, max(level, threshold), before normalising, so a band
    under the other bands' masking (spreading at -27 dB/Bark below a masker and -24 above, 10 dB down, the ISO 389-7 threshold
    in quiet, the total at SHAPE_SPL) counts only by how far it rises above it: continuous, no edges. The UH-20's Volume 1 -> 2 "cliff" at
    clean M9.5 was a 62 Hz band moving -65 -> -61 dB, 29 dB under the 79 Hz band: the power section's difference tones out of
    the DI's floor, inaudible. masked=False: the plain shape"""
    cs, b = third_octaves(y); m = (cs >= band_lo) & (cs <= band_hi); c = cs[m]; b = b[m]
    if not masked: return b - b.mean()
    PM = _perceptual(); L = b + SHAPE_SPL; z = PM.bark_zt(c); dz = z[None, :] - z[:, None]   # [masker, target]
    # (fixed slopes, -27 dB/Bark below a masker and -24 above: a level-dependent upper slope would move a masker's skirt more than
    # the masker itself, and count one audible change twice over)
    S = L[:, None] - 10.0 + np.where(dz >= 0, -24.0, -27.0) * np.abs(dz); np.fill_diagonal(S, -300.0)
    M = np.maximum(S.max(0), PM.tq_iso389_7(c)); a = np.maximum(L, M) - SHAPE_SPL
    return a - a.mean()

def medium_thd(amp, kn, a=0.1, f=196):
    return harmonic_shares(amp.render(sine(f, a), kn, cab=False), f)[0]

def render_lag(x, y, max_ms=10.0):
    """(2026-12-02) the samples by which a render y lags its input x: the cross-correlation peak within +-max_ms (the same search
    as onset_duck_measure, kept separate so the onset measure's version hash does not change)"""
    x = np.asarray(x, float); y = np.asarray(y, float); m = min(len(x), len(y)); w = int(max_ms * 1e-3 * SR)
    X = np.fft.rfft(x[:m], 2 * m); Y = np.fft.rfft(y[:m], 2 * m); cc = np.fft.irfft(Y * np.conj(X), 2 * m)
    lag = int(np.argmax(np.abs(np.r_[cc[:w], cc[-w:]]))); return lag if lag < w else lag - 2 * w

def onset_lag(y, below_db=40.0):
    """(2026-12-02) without the input: the first sample within below_db of the render's peak (0 for silence)"""
    a = np.abs(np.asarray(y, float)); pk = a.max() if len(a) else 0.0
    return int(np.argmax(a >= pk * 10 ** (-below_db / 20))) if pk > 0 else 0

def shift_earlier(y, lag):
    """y moved lag samples earlier (zeros at the end), or later for a negative lag (zeros at the start); same length"""
    y = np.asarray(y, float)
    if lag > 0: return np.r_[y[lag:], np.zeros(lag)]
    if lag < 0: return np.r_[np.zeros(-lag), y[:len(y) + lag]]
    return y

def attack_db(y, x=None):
    """(attack, decay) of a held chord: the first 30 ms over 100-400 ms, and 100-400 ms over 1.8-2.3 s, dB.
    (2026-12-02, the lead's ruling, from the Rindu builder) the windows start at the note, not at the render's first sample: y is
    aligned to its input x by the renderer's latency (render_lag), or without x to its first sample within 40 dB of its peak
    (onset_lag). An engine's converters and lookahead (Rindu: about 1 ms) otherwise shifted the 30 ms window against a netlist
    render of the same circuit (0.2 dB on Rindu's held chord), so floors derived from the netlist read a different window"""
    y = shift_earlier(y, render_lag(x, y) if x is not None else onset_lag(y))
    e = env_db(y); t = np.arange(len(e)) * FL / SR
    return float(e[t < 0.03].mean() - e[(t >= 0.1) & (t < 0.4)].mean()), float(e[(t >= 0.1) & (t < 0.4)].mean() - e[(t >= 1.8) & (t < 2.3)].mean())

def hf_frames(y, sr=SR):
    from scipy.signal import butter, sosfilt
    h = sosfilt(butter(4, min(4000.0, 0.35 * sr), "hp", fs=sr, output="sos"), y); n = int(0.002 * sr)   # (2026-12-02) under Nyquist at 8 kHz
    k = len(h) // n; return 10 * np.log10(np.mean(h[:k * n].reshape(k, n) ** 2, 1) + 1e-30)

def t_switches(amp, R, pool, quick):
    """(UH-20 review 1, Hanwell 2-3) every switch toggle and threshold crossing in the spec's switches, at every context: in
    silence the peak in the 50 ms after may not pass switch_silence_dbfs (a pop); while a clean A2 + E3 chord rings, the largest
    sample step in the 20 ms after may not pass click_ratio times the steady ones, and the energy above 4 kHz in 2 ms frames may
    not rise hf_click_db over the steady HF, both before the toggle and after it (0.1-0.5 s), while above hf_click_floor_db re
    the note (a click). Needs spec automation."""
    sw = list(amp.s.get("switches", [])); cs, cpos, cerr = cab_switch_spec(amp.s)
    if cerr: R.check("switches", "speaker-out switch", False, f"[not covered] {cerr}"); cs = None
    elif cs:   # (2026-12-04, the lead) the declared speaker-out switch: every ordered pair of positions at every context, beside the spec's own entries
        for (na, va), (nb, vb) in [(a_, b_) for a_ in cpos for b_ in cpos if a_ is not b_]:
            if not any(x_.get("knob") == cs and str(x_.get("from")) == str(va) and str(x_.get("to")) == str(vb) for x_ in sw): sw.append({"knob": cs, "from": va, "to": vb, "name": f"{cs} {na} -> {nb}"})
    if not sw: return
    if not amp.s.get("automation"):
        R.check("switches", "toggles", False, "[not covered] the renderer takes no knob moves (spec automation)", warn_only=True); return
    cabk = (set((amp.s.get("cab_on") or {}).keys()) | set((amp.s.get("cab_off") or {}).keys())) - {cs}
    for s_ in [s_ for s_ in sw if s_["knob"] in cabk]:   # (2026-12-04) a cab key is movable only once the spec declares it cab_switch
        R.check("switches", f"{s_['knob']} {s_['from']} -> {s_['to']}", False, f"[not covered] '{s_['knob']}' is a cab_on / cab_off key: declare it the spec's cab_switch (a plug-in parameter) so a render can set and move it")
    sw = [s_ for s_ in sw if s_["knob"] not in cabk]
    print("switches: every switch and threshold, toggled in silence and while a clean chord rings")
    t = np.arange(int(2.0 * SR)) / SR
    chord = 0.08 * (np.sin(2 * np.pi * 110 * t) + np.sin(2 * np.pi * 164.81 * t)) * np.minimum(1, t / 0.05)
    sil = np.zeros(len(t)); m = int(1.0 * SR) // 64 * 64
    cl = ctx_list(amp); jobs = [(ci, si) for ci in range(len(cl)) for si in range(len(sw))]
    def run(j):
        ck, s = cl[j[0]][1], sw[j[1]]; kn = dict(ck, **{s["knob"]: s["from"], f"{s['knob']}@1.0": s["to"]})
        ys = amp.render(sil, kn, keep_channels=True); yp = amp.render(chord, kn, keep_channels=True)
        pk = max(20 * np.log10(np.abs(ys[m:m + int(0.05 * SR), c]).max() + 1e-12) for c in range(ys.shape[1]))
        ratio = 0.0; hf = -200.0
        for c in range(yp.shape[1]):
            y = yp[:, c]; quiet = np.abs(y[m - SR // 2:m]).max() < 1e-4
            if not quiet:
                ratio = max(ratio, max_step(y[m:m + int(0.02 * SR)]) / max(max_step(y[m - SR // 2:m]), max_step(y[m + int(0.05 * SR):m + int(0.3 * SR)]), 1e-9))
            # steady: the loudest 2 ms of HF in the 0.4 s before the toggle (a distorted chord's HF swings from frame to frame;
            # a click is HF above anything the steady playing reaches); the toggle: the 20 ms after it
            # (2026-11-29, Rindu) and against the steady HF after it too (the loudest 2 ms in 0.1-0.5 s after): a switch that
            # raises the HF for good (a heavy pedal switched in: -41 dB in the first 20 ms against -29 dB steady after) is no
            # burst; a burst is HF over BOTH steady levels by hf_click_db
            fr = hf_frames(y); i0 = m // int(0.002 * SR); steady = fr[i0 - 200:i0 - 2].max(); after = fr[i0 + 50:i0 + 250].max()
            note = 10 * np.log10(np.mean(y[m - SR // 2:m] ** 2) + 1e-30); jump = fr[i0:i0 + 10].max()
            if jump - steady > LIMITS["hf_click_db"] and jump - after > LIMITS["hf_click_db"]: hf = max(hf, jump - note)
        return j, pk, ratio, hf
    for (ci, si), pk, ratio, hf in pool.map(run, jobs):
        cn, s = cl[ci][0], sw[si]
        bad = []
        if pk > LIMITS["switch_silence_dbfs"]: bad.append(f"pops to {pk:.0f} dBFS in silence")
        if ratio > LIMITS["click_ratio"]: bad.append(f"a step {ratio:.1f}x the steady ones while playing")
        if hf > LIMITS["hf_click_floor_db"]: bad.append(f"an HF burst {hf:.0f} dB re the note")
        R.check("switches", f"{s.get('name') or (s['knob'] + ' ' + str(s['from']) + ' -> ' + str(s['to']))} ({cn})", not bad, "; ".join(bad) if bad else
                f"silence peak {pk:.0f} dBFS, step {ratio:.1f}x, no HF burst")

def switches_selftest(verbose=True):
    """(2026-11-29) the switch check's HF burst rule on mock amps: a switch that adds a permanent HF hiss (up 20 dB, no
    transient) passes; the same with a 5 ms HF click at the toggle fails. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    from scipy.signal import butter, sosfilt
    hp = sosfilt(butter(4, 6000, "hp", fs=SR, output="sos"), np.random.default_rng(7).normal(0, 1, int(2.0 * SR)))
    class Mock:
        def __init__(s, click): s.click = click; s.s = {"switches": [{"knob": "sw", "from": 0, "to": 1}], "automation": True, "gain_knobs": ["gain"],
                                                         "contexts": [{"name": "base", "knobs": {}}]}
        def render(s, x, kn, keep_channels=False, **k):
            n = len(x); t0 = int(1.0 * SR); on = np.zeros(n); on[t0:] = 1.0 if kn.get("sw@1.0", kn.get("sw", 0)) else 0.0
            env = np.convolve(np.abs(x), np.ones(480) / 480, "same")   # (HF made by the playing, as a pedal's: none in silence)
            pre = 1e-3 * hp[:n] * env; post = 1e-2 * hp[:n] * env * on   # the HF 20 dB up for good after the toggle, no step
            y = x + pre + post
            if s.click: y[t0:t0 + int(0.005 * SR)] += 0.05 * hp[t0:t0 + int(0.005 * SR)]
            return np.stack([y, y], 1) if keep_channels else y
    class Pool:
        def map(s, f, it): return iter(list(map(f, it)))   # (2026-12-02) a one-shot iterator, as ThreadPoolExecutor.map
    import io, contextlib
    for click, want in ((False, "PASS"), (True, "FAIL")):
        Rp = Report()
        with contextlib.redirect_stdout(io.StringIO()): t_switches(Mock(click), Rp, Pool(), True)
        st = [r["status"] for r in Rp.rows]
        chk(f"HF burst rule, {'a 5 ms click at the toggle' if click else 'a permanent HF rise, no transient'}", st == [want], f"{st} (want {want}): {Rp.rows[0]['detail'] if Rp.rows else ''}")
    return fails

def t_ghost(amp, R, pool, quick):
    """(Hanwell review 1) ghost buffers: each effect at 6 for 1 s of playing, then 0 for 3 s of silence, then 6 again: nothing
    of the old playing may come back (under ghost_dbfs). Needs spec automation and fx_knobs."""
    fx = amp.s.get("fx_knobs", [])
    if not fx or not amp.s.get("automation"): return
    print("ghost: an effect switched off and on again after silence brings back nothing of the old playing")
    x = np.concatenate([guitar_di(seed=5)[:SR], np.zeros(5 * SR)])
    def run(f):
        y = amp.render(x, {f: 6, f"{f}@1.0": 0, f"{f}@4.0": 6}, keep_channels=True); return f, 20 * np.log10(np.abs(y[int(4.0 * SR):]).max() + 1e-12)
    for f, pk in pool.map(run, fx):
        R.check("ghost", f, pk < LIMITS["ghost_dbfs"], f"after 3 s off, back on: peak {pk:.0f} dBFS (limit {LIMITS['ghost_dbfs']})")

def cliff_local(d, lm, per, ratio, nfac, floor):
    """(2026-11-30, ruled) the cliffs' relative test: the steps (indices) over floor, over ratio x the knob's global median (over
    lm) AND over nfac x the larger of their neighbouring unit steps (i - per, i + per; one at the ends): a local discontinuity,
    not a change of regime (a ramp into a plateau has even steps on each side of the corner). Returns (indices, median)"""
    if not lm.any(): return [], 0.0
    med = float(np.median(d[lm])); out = []
    for i in np.flatnonzero(lm):
        nb = [d[j] for j in (i - per, i + per) if 0 <= j < len(d) and lm[j]]
        if d[i] > floor and d[i] > ratio * med and (not nb or d[i] > nfac * max(nb)): out.append(int(i))
    return out, med

def t_cliffs(amp, R, pool, quick, di):
    """(UH-20 review 2, Hanwell 9) every knob in half steps at every context: no cliff. Per knob unit, the change in loudness,
    medium-picking THD (196 Hz at 0.1) and spectral shape may not exceed cliff_ratio times the knob's median per-unit change
    while above the floors (a two-segment taper's kink), nor cliff_max_lu / cliff_max_thd_db per unit, over the steps where the
    loudness is within 20 dB of the knob's loudest in that context (below that the amp is near mute); the shape may not change by
    more than tone_half_step_db between adjacent half steps. Knobs in cliff_lu_exempt (level and gain knobs, whose job is
    loudness and drive) are judged on THD along their small-signal gain instead: per unit, the THD change over that unit's
    small-signal gain change (196 Hz at 0.003, cab off) at most knee_db dB per dB (the knee check, along the knob; a power
    knee rises 2-4 dB per dB, so a per-unit THD cap would ask for a nearly dead knob there), and the small-signal gain change per
    unit within cliff_ratio times its median (a taper's kink still fails). They skip the absolute LU-per-unit limit and (2026-11-29)
    the relative loudness rule too (a saturated context flattens loudness by physics, so its median is near zero), and keep the
    shape rules; tone knobs and Clip keep every rule.""" 
    print("cliffs: every knob in half steps, no sudden jump in level, distortion or tone anywhere in its travel")
    clip = di[:int(9 * SR)]; vals = np.arange(0, 10.01, 1.0 if quick else 0.5); per = 1 if quick else 2
    ks = [k for k in amp.s["knobs"]]
    cl = ctx_list(amp); jobs = [(ci, k, float(v)) for ci in range(len(cl)) for k in ks for v in vals]
    def run(j):
        ci, k, v = j; kn = dict(cl[ci][1], **{k: v}); y = amp.render(clip, kn)
        ss = fund_db(amp.render(sine(196, 0.003), kn, cab=False), 196) if k in amp.s.get("cliff_lu_exempt", []) else 0.0
        return j, (loud_level(y), medium_thd(amp, kn), shape_of(y), ss)
    res = dict(pool.map(run, jobs))
    for ci, (cn, ck) in enumerate(cl):
        for k in ks:
            r = [res[(ci, k, float(v))] for v in vals]
            lv = np.array([x[0] for x in r]); th = np.array([x[1] for x in r]); sh = [x[2] for x in r]
            dl = np.abs(lv[per:] - lv[:-per]); dt = np.abs(th[per:] - th[:-per]); ds = np.array([np.max(np.abs(sh[i + per] - sh[i])) for i in range(len(sh) - per)])
            live = lv[:-per] > lv.max() - 20; live &= lv[per:] > lv.max() - 20
            # (2026-11-30, ruled) the half-step shape rule on the live steps too: both ends within 20 dB of the knob's loudest (Hanwell's
            # Gain 0 -> 0.5 read 17 dB of shape from a wiper at ground, -63 LU, to sound at -39 LU: silence to sound, not a tone jump)
            hlive = (lv[:-1] > lv.max() - 20) & (lv[1:] > lv.max() - 20)
            hs = max([float(np.max(np.abs(b - a))) for (a, b), ok_ in zip(zip(sh, sh[1:]), hlive) if ok_] or [0.0]) if not quick else 0.0
            bad = []
            exempt = k in amp.s.get("cliff_lu_exempt", []); lu_hard = None if exempt else LIMITS["cliff_max_lu"]
            if exempt and live.any():
                gs = np.array([x[3] for x in r]); dg = np.abs(gs[per:] - gs[:-per])
                ratio = np.where(dg > 0.25, dt / np.maximum(dg, 1e-9), np.where(dt > LIMITS["cliff_floor_thd_db"], 99.0, 0.0))
                i = int(np.argmax(np.where(live, ratio, -1)))
                if ratio[i] > LIMITS["knee_db"]: bad.append(f"THD rises {dt[i]:.1f} dB for {dg[i]:.1f} dB of small-signal gain from {vals[i]:g} to {vals[i + per]:g} ({ratio[i]:.1f} dB per dB, limit {LIMITS['knee_db']})")
                ix, mg = cliff_local(dg, live, per, LIMITS["cliff_ratio"], LIMITS["cliff_neighbour_ratio"], LIMITS["cliff_floor_lu"])
                if ix:
                    i = max(ix, key=lambda j: dg[j]); bad.append(f"small-signal gain jumps {dg[i]:.1f} dB from {vals[i]:g} to {vals[i + per]:g} ({dg[i] / max(mg, 1e-9):.1f}x its median {mg:.1f}, over {LIMITS['cliff_neighbour_ratio']:g}x its neighbours)")
            # (2026-11-30, ruled) THD on one continuous offset-log scale, step = 20 log10((THD_b + c) / (THD_a + c)) with THD in % and c
            # cliff_thd_offset_pct (1 %): about percentage points under 1 %, about dB well above it, no switch between them (the
            # -40 dB switch was itself a discontinuity: Hanwell's Bass at clean M9.5, 1.06 -> 0.81 % from 6 to 7, fell to the dB rule
            # because Bass 6 sat 0.5 dB over it). The cliff criteria apply on it: over cliff_max_thd_scale (4.5) per unit, or
            # cliff_ratio x its median and over cliff_floor_thd_scale (2.0). Gain and level knobs keep their THD-along-gain rule
            pc = 100 * 10 ** (th / 20); cth = LIMITS["cliff_thd_offset_pct"]; dts = np.abs(20 * np.log10((pc[per:] + cth) / (pc[:-per] + cth)))
            dbm = live
            for nm, d, floor, hard, lm in (("loudness", dl, LIMITS["cliff_floor_lu"], lu_hard, live), ("THD", dt if exempt else dts, LIMITS["cliff_floor_thd_db"] if exempt else LIMITS["cliff_floor_thd_scale"], None if exempt else LIMITS["cliff_max_thd_scale"], dbm),
                                           ("shape", ds, LIMITS["cliff_floor_shape_db"], None, live)):
                if not lm.any(): continue
                med = float(np.median(d[lm])); i = int(np.argmax(np.where(lm, d, -1))); a, b = vals[i], vals[i + per]
                ix, _ = cliff_local(d, lm, per, LIMITS["cliff_ratio"], LIMITS["cliff_neighbour_ratio"], floor)
                # a gain or level knob (cliff_lu_exempt) is judged on THD along its gain (above), not per unit
                # (2026-11-29, Hanwell) nor on loudness relative to its own median: in a saturated context (lead at Master 9.5) the
                # power stage flattens the loudness by physics, the median per-unit LU change is near zero and an ordinary 1 -> 2
                # step reads 18-20x it; the small-signal gain rule above catches a taper's kink there
                rel = not (exempt and nm in ("THD", "loudness"))
                if rel and ix:
                    j = max(ix, key=lambda q: d[q]); nb = [d[q] for q in (j - per, j + per) if 0 <= q < len(d) and lm[q]]
                    bad.append(f"{nm} jumps {d[j]:.1f} from {vals[j]:g} to {vals[j + per]:g} ({d[j] / max(med, 1e-9):.1f}x its median {med:.1f}, {d[j] / max(max(nb) if nb else 1e-9, 1e-9):.1f}x its larger neighbour)")
                elif hard is not None and d[i] > hard: bad.append(f"{nm} moves {d[i]:.1f} from {a:g} to {b:g} (limit {hard})")
            if hs > LIMITS["tone_half_step_db"]: bad.append(f"shape moves {hs:.1f} dB in one half step (limit {LIMITS['tone_half_step_db']})")
            R.check("cliffs", f"{k} ({cn})", not bad, "; ".join(bad) if bad else
                    f"per unit at most {dl[live].max() if live.any() else 0:.1f} LU, " + (f"{dt[live].max() if live.any() else 0:.1f} dB THD" if exempt else f"{dts[live].max() if live.any() else 0:.2f} THD (offset-log, c {LIMITS['cliff_thd_offset_pct']:g} %)") + f", {ds[live].max() if live.any() else 0:.1f} dB shape")

# (2026-12-01, the lead's ruling, from Rindu's independent review) switch_in judges level and shape on Clay's real DIs:
# Rindu's Drive 0 -> 0.1 jumps +1.5 to +2.2 LU on them in every context, but the synthetic DI's top-15-dB envelope (loud_level)
# read it within +/-0.5, so the check passed. Now:
#   - knobs: every spec switch_in entry, plus every switched knob the spec names elsewhere: a switches entry from 0 to at most 0.1
#     (a threshold crossing: Hanwell's Clip, Sag, the loop relay's Echo and Reverb at 0.06) and every fx knob (its 0 is a bypass),
#     at 0.1 unless the entry says; binary switch_knobs (Bright, Shift) are level_switches' (they are meant to change the sound);
#   - level: BS.1770 integrated loudness (perceptual.loudness / loud_delta) on the real DIs (switch_in_dis, else
#     clip_character.loudness_dis's, else Clay's four web-recordings; each DI's loudest switch_in_seconds, default 20 s), the mean
#     change within [min_level_db (-0.5), max_level_db (+0.5)], each DI within that widened by each_margin_db (0.5);
#   - shape: shape_of (masked) on the same renders, the mean within max_shape_db (LIMITS switch_in_shape_db, 1.0 dB), each DI
#     within it + each_margin_db;
#   - THD: min_thd_db on medium picking, as before;
#   - the synthetic DI's level and shape are reported as a diagnostic; without the real DIs (CI mode) the real-DI rule is a
#     [not covered] WARN and the synthetic numbers stay a diagnostic; locally the synthetic judges, with a WARN that the DIs are missing;
#   - a dead stretch after the switch (switch_dead): for each quarter knob (quarter_knobs, default knobs; others get a [not
#     covered] WARN), from the switch point to dead_to (at + 2.5, a quarter of the travel) the knob must move a quarter's worth by
#     the quarters rule (shape, THD, attack or decay, a level knob's loudness, the spec's extra
#     measures; a character Clip by its difference R under audible_r, and skipped in the contexts the quarters skip as clean).
LIMITS.update({"switch_in_shape_db": 1.0, "switch_in_each_margin_db": 0.5})

def switch_in_knobs(amp):
    """{knob: entry} the knobs switch_in judges (the comment above), each entry with "at" set, and the list added automatically"""
    si = {k: dict(v) for k, v in amp.s.get("switch_in", {}).items()}; sk = amp.s.get("switch_knobs", {}); auto = []
    for sw in amp.s.get("switches", []):
        k = sw.get("knob"); lo, hi = sorted((float(sw.get("from", 0)), float(sw.get("to", 0))))
        if k in sk or k in si or lo != 0 or not (0 < hi <= 0.1 + 1e-9): continue
        si[k] = {"at": hi}; auto.append(k)
    for k in amp.s.get("fx_knobs", []):
        if k not in sk and k not in si: si[k] = {"at": 0.1}; auto.append(k)
    for k in si: si[k].setdefault("at", 0.1)
    return si, auto

def switch_in_dis(amp, secs):
    """([(name, x)], [missing]) the real DIs for switch_in (switch_in_dis, else clip_character.loudness_dis's, else Clay's four)"""
    cc = amp.s.get("clip_character") or {}; ld = loudness_dis_spec(cc) if cc else None
    dis = amp.s.get("switch_in_dis") or (ld["dis"] if ld else ALIAS_MUSIC_DIS)
    return clip_loudness_dis({"loudness_dis": {"dis": dis, "seconds": secs}})

def t_switch_in(amp, R, pool, quick, di):
    """(UH-20 review 3, Hanwell 6; 2026-12-01 on the real DIs) a knob just past its switch is the same amp as at 0, not "less
    than off", and the stretch after the switch is not dead: see the block comment above for the knobs, measures and limits."""
    si, auto = switch_in_knobs(amp)
    if not si: return
    PM = _perceptual()
    print("switch-in: just past a switch the amp is what it was at 0 (loudness and shape on the real DIs), and the stretch after it moves")
    secs = float(amp.s.get("switch_in_seconds", 10.0 if quick else 20.0)); lds, miss = switch_in_dis(amp, secs)
    if miss: R.check("switch_in", "real DIs", False, missing_di_note(miss) + (f"; judged on the {len(lds)} present" if lds else
                     ("; the real-DI rule is not judged (CI mode); the synthetic DI is a diagnostic" if CI["on"] else "; the synthetic DI judges instead")), warn_only=True)
    clip = di[:int(9 * SR)]; cl = ctx_list(amp); emg0 = LIMITS["switch_in_each_margin_db"]
    def key(kn): return json.dumps(kn, sort_keys=True)
    sets = {}
    for ci, (cn, ck) in enumerate(cl):
        for k, sp in si.items():
            for v in (0.0, sp["at"]): kn = dict(ck, **{k: v}); sets[key(kn)] = kn
    def syn(kz): kn = sets[kz]; y = amp.render(clip, kn); return kz, (PM.loudness(y), shape_of(y), medium_thd(amp, kn), loud_level(y))
    rs = dict(pool.map(syn, list(sets)))
    rr = dict(pool.map(lambda j: (j, (lambda y: (PM.loudness(y), shape_of(y)))(amp.render(lds[j[1]][1], sets[j[0]]))), [(kz, d) for kz in sets for d in range(len(lds))])) if lds else {}
    for ci, (cn, ck) in enumerate(cl):
        for k, sp in si.items():
            at = sp["at"]; a = key(dict(ck, **{k: 0.0})); b = key(dict(ck, **{k: at}))
            lo, hi = float(sp.get("min_level_db", -0.5)), float(sp.get("max_level_db", 0.5)); mx = float(sp.get("max_shape_db", LIMITS["switch_in_shape_db"])); em = float(sp.get("each_margin_db", emg0))
            bad = []; txt = []
            dt = rs[b][2] - rs[a][2]
            if dt < sp.get("min_thd_db", -1.0): bad.append(f"THD {dt:+.1f} dB (min {sp.get('min_thd_db', -1.0)})")
            sdl = PM.loud_delta(rs[b][0], rs[a][0]); sds = float(np.max(np.abs(rs[b][1] - rs[a][1]))); senv = rs[b][3] - rs[a][3]
            if not np.isfinite(sdl) or not np.isfinite(sds): bad.append("NaN on the synthetic DI")
            if lds:
                dl = [PM.loud_delta(rr[(b, d)][0], rr[(a, d)][0]) for d in range(len(lds))]; ds = [float(np.max(np.abs(rr[(b, d)][1] - rr[(a, d)][1]))) for d in range(len(lds))]
                if not all(np.isfinite(dl + ds)): bad.append("NaN on a real DI")
                else:
                    ml, ms = float(np.mean(dl)), float(np.mean(ds))
                    if ml < lo - 1e-9 or ml > hi + 1e-9: bad.append(f"loudness {ml:+.2f} LU on average over the real DIs (within {lo:+g} to {hi:+g})")
                    out = [f"{lds[d][0].split(' ')[0]} {dl[d]:+.2f}" for d in range(len(lds)) if dl[d] < lo - em - 1e-9 or dl[d] > hi + em + 1e-9]
                    if out: bad.append(f"loudness on one real DI out of {lo - em:+g} to {hi + em:+g} LU: {', '.join(out)}")
                    if ms > mx + 1e-9: bad.append(f"shape {ms:.2f} dB on average over the real DIs (max {mx:g})")
                    outs = [f"{lds[d][0].split(' ')[0]} {ds[d]:.2f}" for d in range(len(lds)) if ds[d] > mx + em + 1e-9]
                    if outs: bad.append(f"shape on one real DI over {mx + em:g} dB: {', '.join(outs)}")
                    txt.append(f"real DIs: loudness mean {ml:+.2f} LU (" + ", ".join(f"{x:+.2f}" for x in dl) + f"), shape mean {ms:.2f} dB (" + ", ".join(f"{x:.2f}" for x in ds) + ")")
            elif not CI["on"]:   # locally without the DIs the synthetic DI judges (with the WARN above)
                if sdl < lo - 1e-9 or sdl > hi + 1e-9: bad.append(f"loudness {sdl:+.2f} LU on the synthetic DI (within {lo:+g} to {hi:+g}; no real DI here)")
                if sds > mx + 1e-9: bad.append(f"shape {sds:.2f} dB on the synthetic DI (max {mx:g}; no real DI here)")
            txt.append(f"THD {dt:+.1f} dB; synthetic DI (diagnostic): loudness {sdl:+.2f} LU, top-15-dB envelope {senv:+.2f} dB, shape {sds:.2f} dB")
            R.check("switch_in", f"{k} 0 -> {at:g} ({cn})" + (" [auto: a switched knob of the spec]" if k in auto else ""), not bad, "; ".join(bad + txt) if bad else "; ".join(txt))
    t_switch_dead(amp, R, pool, si, clip, cl)

def t_switch_dead(amp, R, pool, si, clip, cl):
    """(2026-12-01, the lead's ruling) no dead stretch after a switch: from the switch point to dead_to (default at + 2.5) the knob
    moves a quarter's worth by the quarters rule (the comment above t_switch_in)"""
    def dead_to(k, sp):   # a quarter of the travel past the switch; a half for a character Clip judged by halves (audibility_steps 2)
        half = cc and k == cck and int(cc.get("audibility_steps", 4)) == 2
        return float(sp.get("dead_to", sp["at"] + (5.0 if half else 2.5)))
    PM = _perceptual(); ch = held_chord(); ov = amp.s.get("quarter_overlay", {}); xm = dict(amp.s.get("quarter_extra_measures", {}), **amp.s.get("quarters", {}).get("extra_measures", {}))
    cc = clip_cc_char(amp.s); cck = cc.get("knob", "clip") if cc else None; lvks = amp.s.get("level_knobs", amp.s.get("cliff_lu_exempt", []))   # (2026-12-11) a plain Clip: as any knob
    sk = amp.s.get("pump_supply_knob", "sag"); rk = amp.s.get("range_knobs", {}).get(sk, {})
    supply_ctx = [(", ".join(f"{a} {b}" for a, b in c.items() if a != "_limits"), {a: b for a, b in c.items() if a != "_limits"}) for c in rk.get("contexts", [])] if rk.get("measure") == "supply" else None
    jobs = []; qk = amp.s.get("quarter_knobs") or amp.s["knobs"]
    for k in [k for k in si if k not in qk]:   # the quarters do not judge it (an effect, or a knob another check owns): no rule to apply
        R.check("switch_dead", f"{k} after its switch", False, f"[not covered] {k} is not a quarter knob (spec quarter_knobs / knobs), so the quarters rule does not apply to it", warn_only=True)
    for k, sp in [(k, sp) for k, sp in si.items() if k in qk]:
        ctxs = supply_ctx if (k == sk and supply_ctx) else cl; to = dead_to(k, sp)
        for cn, ck in ctxs: jobs += [(k, cn, json.dumps(dict(ck, **ov.get(k, {})), sort_keys=True), v) for v in (sp["at"], to)]
    def run(j):
        k, cn, ckz, v = j; kn = dict(json.loads(ckz), **{k: v}); y = amp.render(clip, kn)
        return j, (y, shape_of(y), medium_thd(amp, kn), attack_db(amp.render(ch, kn, cab=False), ch), loud_level(y), quarter_extra(amp, kn) if k in xm else None)
    res = dict(pool.map(run, jobs)); done = set()
    for k, cn, ckz, v in jobs:
        if (k, cn) in done: continue
        done.add((k, cn)); sp = si[k]; to = dead_to(k, sp); a = res[(k, cn, ckz, sp["at"])]; b = res[(k, cn, ckz, to)]
        s_ = float(np.max(np.abs(b[1] - a[1]))); t_ = abs(b[2] - a[2]) if max(a[2], b[2]) >= LIMITS["quarter_thd_floor_db"] else 0.0
        at_ = max(abs(b[3][0] - a[3][0]), abs(b[3][1] - a[3][1])); lu = abs(b[4] - a[4]) if k in lvks else 0.0
        fs_, ft_, fa_ = quarter_floor(amp, k, cn); moved = s_ >= fs_ or t_ >= ft_ or at_ >= fa_ or lu >= LIMITS["quarter_level_db"]; extra = ""
        if k in xm and a[5] is not None:
            dsu = abs(b[5]["sustain"] - a[5]["sustain"]) if "sustain" in xm[k] else 0.0; dc6 = abs(b[5]["comp6"] - a[5]["comp6"]) if "comp6" in xm[k] else 0.0
            moved |= dsu >= QUARTER_SUSTAIN_DBS or dc6 >= QUARTER_COMP6_DB; extra = f", sustain {dsu:.2f} dB/s, comp6 {dc6:.1f} dB"
        if k == cck and cc:   # a character Clip: by clip_character's measure, as the quarters judge it (R alone, by halves with audibility_steps 2)
            w = clip_clean_weight(amp, cc, json.loads(ckz), clip)[0]   # (2026-12-03, ruled: Clip 0's playing distortion, real DIs; CI the synthetic)
            if w <= 0.0:
                R.check("switch_dead", f"{k} {sp['at']:g} -> {to:g} ({cn})", True, "skipped: clean by clip_character's rule (as the quarters)"); continue
            r_ = PM.difference_R(a[0], b[0]); aud = cc.get("audible_r", LIMITS["cc_audible_r"]); moved = r_ < 1 - w * (1 - aud); extra += f", difference R {r_:.4f} (under {1 - w * (1 - aud):.4f} at weight {w:.2f}; R is the measure here)"
        R.check("switch_dead", f"{k} {sp['at']:g} -> {to:g} ({cn})", moved, ("dead after the switch: " if not moved else "") + f"shape {s_:.1f} (floor {fs_:g}), THD {t_:.1f} (floor {ft_:g}), attack or decay {at_:.1f} dB (floor {fa_:g})"
                + (f", loudness {lu:.1f} LU (floor {LIMITS['quarter_level_db']:g})" if k in lvks else "") + extra)

def quarter_floor(amp, k, cn):
    """(2026-11-28, UH-20) the quarters check's floors for knob k at the context named cn: LIMITS quarter_shape_db, quarter_thd_db and
    quarter_attack_db, unless the spec's quarter_floors sets per-amp floors measured from the amp's own reference circuit, as
    {knob: {context name: {"shape_db": x, "thd_db": y, "attack_db": z}}} (any of the three; the others stay at the suite's). The
    principle (Clay, through the coordinator): when a check fights the reference circuit, the per-amp limit comes from the reference
    (e.g. a stock tone stack ahead of the same saturating stages, at a lead setting, where every stack fades) with a margin, and the
    feel from the tapers. Say in the spec how each was measured. Only ever lower than the suite's where the reference measures lower."""
    f = amp.s.get("quarter_floors", {}).get(k, {}).get(cn, {})
    return (float(f.get("shape_db", LIMITS["quarter_shape_db"])), float(f.get("thd_db", LIMITS["quarter_thd_db"])), float(f.get("attack_db", LIMITS["quarter_attack_db"])))

LIMITS.update({"quarter_pdl_db": 1.0, "quarter_pdl_floor_db": -30.0, "quarter_half_max": 0.60, "quarter_half_min_db": 2.0, "quarter_onset_db": 1.0})   # (2026-12-01, ruled)
QUARTER_ROLES = ("clean", "crunch", "lead", "hot")
KNOB_CLASSES = ("gain", "volume", "tone", "level", "sag", "clip")   # (2026-12-02, ruled) "volume": a post-stage preamp volume

QUARTER_HALF_CAP = 0.95   # (2026-12-09, ruled) no per-knob half limit above this, however derived

def quarter_half_max_cfg(spec):
    """(2026-12-09, the lead's ruling) spec quarter_half_max {knob: limit}: a per-knob override of LIMITS["quarter_half_max"],
    derived from the amp's reference (Hanwell's Gain, pinned to the AC30 / Plexi / Recto gain-map waypoints, whose own 0-5
    share is 83.1-83.7 %). Accepted only with a _quarter_half_max_note holding the derivation; each limit in [0.5, 0.95] (a
    half is always at least 0.5 of the move; 0.95 is the ruled cap); only for a knob the half rule judges (class gain, tone or
    sag). Every other quarters rule is unchanged. {knob: limit}; raises ValueError on anything else (main stops the run)"""
    ov = spec.get("quarter_half_max")
    if ov is None: return {}
    if not isinstance(ov, dict) or not ov: raise ValueError(f"quarter_half_max must be a non-empty {{knob: limit}} object, not {ov!r}")
    note = spec.get("_quarter_half_max_note")
    if not isinstance(note, str) or not note.strip():
        raise ValueError("quarter_half_max overrides " + ", ".join(sorted(ov)) + " but the spec has no _quarter_half_max_note (the derivation from the reference): an override is not accepted without it")
    kn = set(spec.get("knobs", [])) | set(spec.get("quarter_knobs", [])); out = {}
    cc = clip_cc_char(spec) or {}   # (2026-12-11) a plain Clip has its declared knob_class
    for k, v in ov.items():
        if k not in kn: raise ValueError(f"quarter_half_max: {k!r} is not a knob of the spec")
        kc = "clip" if cc and k == cc.get("knob", "clip") else spec.get("knob_class", {}).get(k)
        if kc not in ("gain", "tone", "sag"): raise ValueError(f"quarter_half_max: {k!r} is class {kc}: the half rule judges only gain, tone and sag knobs, so an override there means nothing")
        try: v = float(v)
        except (TypeError, ValueError): raise ValueError(f"quarter_half_max: {k!r} has a non-numeric limit {v!r}")
        if not np.isfinite(v) or not 0.5 <= v <= QUARTER_HALF_CAP: raise ValueError(f"quarter_half_max: {k!r} {v} is outside [0.5, {QUARTER_HALF_CAP}] (the ruled cap)")
        out[k] = v
    return out

def knob_class(amp, k):
    """(2026-12-01, ruled) the spec's knob_class for k (gain, tone, level, sag, clip); the clip_character knob is clip (2026-12-11: a
    character Clip; a plain Clip has its declared knob_class); None if unset"""
    cc = clip_cc_char(amp.s)
    if cc and k == cc.get("knob", "clip"): return "clip"
    c = amp.s.get("knob_class", {}).get(k)
    return c if c in KNOB_CLASSES else None

ONSET_LEVELS = np.arange(-66.0, 0.1, 3.0)   # (2026-12-01, ruled) the stepped 196 Hz sine's levels, dBFS

def breakup_onset(amp, kn, f0=196.0, step_s=0.15):
    """(2026-12-01, ruled) the breakup onset: the input level (dBFS) where a 196 Hz sine's THD (H2-H10 over the fundamental, cab
    off) first crosses -30 dB, and where it crosses -20 dB, from one render of a sine stepped up in 3 dB steps (ONSET_LEVELS, 150
    ms each, each step's last 100 ms Hann-windowed), linear between steps in dB. It is what a player feels as gain, moves in dB
    with the preamp gain, and does not saturate until even the softest pick is clipped. (on30, on20); a crossing below the lowest
    step reads that step (fully distorted even there), and none by 0 dBFS reads +3 (clean at every level)"""
    n = int(step_s * SR); t = np.arange(n) / SR; ramp = np.minimum(1, t / 0.005)
    x = np.concatenate([10 ** (L / 20) * np.sin(2 * np.pi * f0 * t) * ramp for L in ONSET_LEVELS]); y = amp.render(x, kn, cab=False)
    m = int(0.1 * SR); w = np.hanning(m); tt = np.arange(m) / SR; thd = []
    for i in range(len(ONSET_LEVELS)):
        sg = y[i * n + n - m:i * n + n] * w
        h = [np.hypot(np.sum(sg * np.cos(2 * np.pi * f0 * k * tt)), np.sum(sg * np.sin(2 * np.pi * f0 * k * tt))) for k in range(1, 11) if f0 * k < SR / 2]
        thd.append(20 * np.log10(np.sqrt(sum(v * v for v in h[1:])) / max(h[0], 1e-15) + 1e-15))
    thd = np.array(thd)
    def cross(lim):
        above = np.flatnonzero(thd >= lim)
        if not len(above): return 3.0
        i = int(above[0])
        if i == 0: return float(ONSET_LEVELS[0])
        a, b = thd[i - 1], thd[i]; return float(ONSET_LEVELS[i - 1] + (lim - a) / max(b - a, 1e-9) * 3.0)
    return cross(-30.0), cross(-20.0)

LIMITS.update({"tone_reverse_db": 0.5})   # (2026-12-02)

LIMITS.update({"quarter_sag_db": 1.0})   # (2026-12-02, ruled)

def sag_components(r, xres, key, st, i):
    """(2026-12-02, ruled) a supply knob's quarter i: the |change| (dB, sustain dB/s) of soft-pick THD (0.03 of a 196 Hz sine), comp6
    (compression at -6 dBFS), squash (the held chord's first 30 ms over 100-400 ms) and sustain (the P4 pluck's decay rate); their
    sum is its main measure for the half rule in every context (soft THD alone sits still where the supply barely moves at soft
    levels: the UH-20 at Master 10 / Volume 7, 87 % in 5-10, while the others move evenly)"""
    ci, k = key; x0, x1 = xres.get((ci, k, st[i])), xres.get((ci, k, st[i + 1]))
    out = {"soft THD": abs(r[i + 1][4] - r[i][4]), "squash": abs(r[i + 1][2][0] - r[i][2][0])}
    if x0 is not None and x1 is not None: out.update({"comp6": abs(x1["comp6"] - x0["comp6"]), "sustain": abs(x1["sustain"] - x0["sustain"])})
    else: out.update({"comp6": float("nan"), "sustain": float("nan")})
    return out

def tone_reversals(r, bandm):
    """(2026-12-02, the lead via the UH-20 builder: its Bass shelf lifted 63-80 Hz but lowered 200-400 Hz in the top quarter, and
    80-100 Hz by 0.8 / 1.5 dB at crunch, while every quarter's largest change passed; ruled the same day: on the knob's CORE band,
    within 3 dB of its peak, which the caller passes, since a level-matched treble move tilts every band) each band given must
    move with its own 0 -> 10 change in every quarter: [(band centre Hz, quarter index, the reversing change dB)] wherever a
    quarter moves a band against its 0 -> 10 direction by more than tone_reverse_db (0.5 dB), level-matched (shape_of)"""
    shp = [x[0] for x in r]; cs = shape_bands(); out = []
    d010 = shp[4] - shp[0]
    for b in np.flatnonzero(bandm):
        sg = np.sign(d010[b])
        for i in range(4):
            d = shp[i + 1][b] - shp[i][b]
            if sg != 0 and d * sg < -LIMITS["tone_reverse_db"]: out.append((float(cs[b]), i, float(d)))
    return sorted(out, key=lambda t: -abs(t[2]))

MONO_REF_TOL_MAX = 0.5   # (2026-12-09, the lead) the monotone netlist tolerance cap, as pump_fx's
QUARTER_NAMES = ("0-2.5", "2.5-5", "5-7.5", "7.5-10")

def mono_netlist_cfg(spec, knob_ctx):
    """(2026-12-09, the lead's rulings, Hanwell's Presence: its normalised shape dips at 5-8 kHz over 0-2.5 while its 0 -> 10 move
    there is +7 dB, and the netlist's 2203-style network does the same, lifting broadband first, then treble) spec
    quarter_monotone_netlist: the per-amp netlist-reference mode of the quarters' monotone rule for tone knobs, the pattern of
    pump_fx.netlist_ref. The QUANTITY compared is the plain level-normalised third-octave shape (shape_of masked=False: the band
    levels at 62.5 Hz-8 kHz less their mean), which a netlist .ac gives directly; the generic rule keeps the masked shape.
    {"provenance": {"netlist_commit", "script"}, "tol_db": (0, 0.5], "quantity": "shape", "bands_hz": [the 22 shape bands],
    "knobs": {knob: {"direction": "up" | "down" (optional: the intended sign of its main band's 0 -> 10 move), "contexts":
    {quarters context name: {"0" | "2.5" | "5" | "7.5" | "10": [22 dB] or {"shape_db": [22 dB], ...}}}}}}. Every context needs
    all five knob values; one context's values identical to another's are refused (no reuse across contexts). knob_ctx: {tone
    knob: [its quarters context names]}. None if the mode is off, else {"tol", "prov", "knobs": {knob: {"direction": +1/-1/None,
    "ctx": {context: array (5, 22)}}}, "errors": [...]}"""
    nr = spec.get("quarter_monotone_netlist")
    if nr is None: return None
    E = []; out = {"tol": None, "prov": "", "knobs": {}, "errors": E}
    if not isinstance(nr, dict): E.append(f"quarter_monotone_netlist must be an object, not {type(nr).__name__}"); return out
    unk = sorted(set(nr) - {"provenance", "tol_db", "knobs", "quantity", "bands_hz"} - {k for k in nr if k.startswith("_")})
    if unk: E.append(f"unknown field(s) {', '.join(unk)}")
    pv = nr.get("provenance")
    if not (isinstance(pv, dict) and all(isinstance(pv.get(f), str) and pv.get(f).strip() for f in ("netlist_commit", "script"))):
        E.append("provenance needs non-empty netlist_commit and script")
    else: out["prov"] = f"netlist {pv['netlist_commit']}, {pv['script']}"
    try: tol = float(nr.get("tol_db"))
    except (TypeError, ValueError): tol = float("nan")
    if not (np.isfinite(tol) and 0 < tol <= MONO_REF_TOL_MAX): E.append(f"tol_db {nr.get('tol_db')!r} must be declared, over 0 and at most {MONO_REF_TOL_MAX} dB")
    else: out["tol"] = tol
    if nr.get("quantity") != "shape": E.append(f"quantity {nr.get('quantity')!r}: must be 'shape' (the plain level-normalised third-octave shape, 62.5 Hz-8 kHz, less its mean)")
    cs = shape_bands(); bh = nr.get("bands_hz")
    if not (isinstance(bh, list) and len(bh) == len(cs) and all(isinstance(v, (int, float)) and v > 0 and abs(v / c - 1) < 0.01 for v, c in zip(bh, cs))):
        E.append(f"bands_hz must list the {len(cs)} shape bands ({', '.join(f'{c:.0f}' for c in cs)})")
    kd = nr.get("knobs")
    if not isinstance(kd, dict) or not kd: E.append("knobs must be a non-empty object {knob: {contexts: ...}}"); return out
    for k, kv in kd.items():
        if k not in knob_ctx: E.append(f"{k!r} is not a tone knob the quarters check judges here (those are: {', '.join(knob_ctx) or 'none'})"); continue
        if not isinstance(kv, dict) or set(kv) - {"direction", "contexts"} - {x for x in kv if x.startswith("_")}: E.append(f"{k}: fields are contexts and direction"); continue
        dr = kv.get("direction")
        if dr not in (None, "up", "down"): E.append(f"{k}: direction must be up or down"); continue
        cd = kv.get("contexts")
        if not isinstance(cd, dict) or not cd: E.append(f"{k}: needs contexts {{context: {{knob value: shape}}}}"); continue
        seen = {}; kc = {}
        for cn, vals in cd.items():
            w = f"{k} ({cn})"
            if cn not in knob_ctx[k]: E.append(f"{w}: not one of its quarters contexts ({'; '.join(knob_ctx[k])})"); continue
            if not isinstance(vals, dict) or set(vals) != {"0", "2.5", "5", "7.5", "10"}: E.append(f"{w}: needs exactly the knob values 0, 2.5, 5, 7.5, 10"); continue
            arr = []
            for v in ("0", "2.5", "5", "7.5", "10"):
                x = vals[v]; x = x.get("shape_db") if isinstance(x, dict) else x
                if not (isinstance(x, list) and len(x) == len(cs) and all(isinstance(u, (int, float)) and np.isfinite(u) for u in x)): arr = None; break
                arr.append([float(u) for u in x])
            if arr is None: E.append(f"{w}: each knob value needs {len(cs)} finite shape values (a list, or shape_db)"); continue
            sig = json.dumps(arr)
            if sig in seen: E.append(f"{w}: identical to {k} ({seen[sig]}): each context needs its own netlist values"); continue
            seen[sig] = cn; kc[cn] = np.array(arr)
        out["knobs"][k] = {"direction": {"up": 1.0, "down": -1.0}.get(dr), "ctx": kc}
    return out

def mono_main_band(ds, corem, direction=None):
    """(2026-12-09, the lead's rulings) a tone knob's main band for the monotone netlist mode: ds the 0 -> 10 masked-shape change per
    band, corem its core. The peak: with a declared direction (+1 / -1) the core band moving furthest that way (a level-matched
    treble control's largest change can be the bass falling, as Hanwell's Presence's is), else the core's largest change either
    way; with its contiguous neighbours whose |change| is within 3 dB of the peak's and at least half of it (the quarters' own
    band rule, so a small peak does not take in bands barely moving). (bands, intended sign, the bands moving the other way); bands
    None if no core band moves the declared way"""
    ds = np.asarray(ds, float)
    cand = np.where(corem & (ds * direction > 0), ds * direction, -np.inf) if direction is not None else np.where(corem, np.abs(ds), -np.inf)
    if not np.isfinite(cand.max()): return None, direction, []
    pk = int(np.argmax(cand)); sg = direction if direction is not None else float(np.sign(ds[pk])); pv = abs(float(ds[pk])); thr = max(pv - 3.0, pv / 2); mb = [pk]
    for stp in (-1, 1):
        j = pk + stp
        while 0 <= j < len(ds) and abs(ds[j]) >= thr: mb.append(j); j += stp
    mb = sorted(mb); return mb, sg, [b for b in mb if ds[b] * sg <= 0]

def shape_bands(band_lo=60, band_hi=10000):
    """the third-octave centres shape_of reports"""
    cs = 1000 * 2 ** (np.arange(-14, 10) / 3); return cs[(cs >= band_lo) & (cs <= band_hi)]

def att_ms(y):
    """(2026-12-01, ruled) the held chord's attack time: from its onset (the envelope's first frame within 40 dB of its maximum)
    to the first frame within 0.5 dB of the maximum, so a flat limiter plateau is not read as a long swell"""
    e = env_db(y); m = e.max(); i0 = int(np.argmax(e > m - 40)); i1 = int(np.argmax(e >= m - 0.5))
    return float((i1 - i0) * FL / SR * 1000)

def quarters_spec_rows(amp, R, ks):
    """(2026-12-01, ruled) the spec must declare clean, crunch, lead and hot contexts (contexts[].role), and classify every quarter
    knob (knob_class): FAIL rows otherwise; the suite does not guess from knob names"""
    roles = {c.get("role") for c in amp.s.get("contexts", [])}; miss = [r_ for r_ in QUARTER_ROLES if r_ not in roles]
    R.check("quarters", "contexts (roles)", not miss, (f"the spec's contexts lack the role(s) {', '.join(miss)}: every amp declares clean, crunch, lead and hot contexts (contexts[].role), anchored to its brief" if miss else
            "clean, crunch, lead and hot contexts declared: " + "; ".join(f"{c['name']} ({c['role']})" for c in amp.s.get("contexts", []) if c.get("role"))))
    bad = [k for k in ks if knob_class(amp, k) is None]
    # (2026-12-02, ruled) a "volume" knob needs its one-line circuit reason (spec knob_class_reason), so a pure level knob cannot hide there
    nor = [k for k in ks if knob_class(amp, k) == "volume" and not str(amp.s.get("knob_class_reason", {}).get(k, "")).strip()]
    R.check("quarters", "knob classes", not bad and not nor, ((f"no knob_class for {', '.join(bad)} (one of {', '.join(KNOB_CLASSES)}); " if bad else "")
            + (f"no knob_class_reason for the volume knob(s) {', '.join(nor)} (the circuit reason its bottom range is a level control); " if nor else ""))
            + "; ".join(f"{k} {knob_class(amp, k)}" + (f" ({amp.s.get('knob_class_reason', {}).get(k)})" if knob_class(amp, k) == "volume" else "") for k in ks))

QUARTER_SUSTAIN_DBS = 0.5   # (2026-11-29, ruled) quarters' sustain measure: the pluck's decay rate moves 0.5 dB/s (1 dB over its 2 s)
QUARTER_COMP6_DB = 1.0      # ... and comp6: compression at -6 dBFS moves 1 dB

def quarter_extra(amp, kn):
    """(2026-11-29) the quarters' extra measures at a setting, AMP output (cab off), as pristine.py measures them: sustain, the
    P4 pluck's decay rate (dB/s over 0.3-2.0 s: 196 Hz from -12 dBFS, decaying 10 dB/s), and comp6, the 220 Hz steps'
    compression at -6 dBFS (jfet-pre/lead_targets.py's "comp")"""
    PR = _pristine_mod(); t = np.arange(int(2.5 * SR)) / SR
    pl = np.r_[np.zeros(int(0.3 * SR)), PR.a(-12) * 10 ** (-10 * t / 20) * np.sin(2 * np.pi * 196 * t), np.zeros(int(0.2 * SR))]
    y = amp.render(pl, kn, cab=False)[int(0.3 * SR):int(2.8 * SR)]; FL_ = 480
    e = 20 * np.log10(np.sqrt(np.convolve(y ** 2, np.ones(FL_) / FL_, "same"))[::FL_] + 1e-12); te = np.arange(len(e)) * FL_ / SR; m = (te > 0.3) & (te < 2.0)
    rate = float(np.polyfit(te[m], e[m], 1)[0])
    st = np.zeros(int(12.5 * SR))
    for i, L in enumerate(PR.LV):
        i0 = int((0.5 + 2 * i) * SR); st[i0:i0 + int(1.5 * SR)] = PR.sines([220], [PR.a(L)], 1.5)
    c6 = PR.compression(amp.render(st, kn, cab=False))[-6]
    return {"sustain": rate, "comp6": float(c6)}

def clip_clean_thd_selftest(verbose=True):
    """(2026-12-03, the lead's ruling) the clean weight graded on Clip 0's playing distortion (clip_hd_weight / clip_clean_weight) on
    mocks whose Clip does nothing: (a) the weight is C1: 0 at and under clean_hd_max_db, 1 at and over clean_hd_full_db, no step and
    a zero slope at both ends, monotone between; (b) a hard clip at 0.15 (a -18 dBFS sine passes clean, the playing's peaks clip)
    is NOT exempt (FAIL); a linear amp is (PASS); (c) a spec without the four fields gets the [not covered] FAIL row; (d) a spec
    still naming clean_thd_max gets the retirement FAIL row; (e) with Clay's puzzle DI here, a _ci pair that exempts what the real
    DIs judge FAILs "CI clean verdicts", and an agreeing pair PASSes it. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    # (a) C1
    cw_ = {"clean_hd_max_db": -21.0, "clean_hd_full_db": -16.5, "clean_hd_max_db_ci": -12.0, "clean_hd_full_db_ci": -9.5}
    w = lambda h, ci=False: clip_hd_weight(cw_, h, ci); d = 1e-4; a, b = -21.0, -16.5
    sl = lambda h: (w(h + d) - w(h - d)) / (2 * d); grid = np.linspace(-30, -10, 2001); wg = np.array([w(h) for h in grid])
    ok_a = (w(a) == 0 and w(a - 5) == 0 and w(b) == 1 and w(b + 5) == 1 and abs(w(a + d) - w(a)) < 1e-6 and abs(w(b) - w(b - d)) < 1e-6
            and abs(sl(a)) < 1e-3 and abs(sl(b)) < 1e-3 and np.all(np.diff(wg) >= -1e-12) and np.max(np.abs(np.diff(wg))) < 0.01
            and abs(w(-12.0, True)) < 1e-12 and abs(w(-9.5, True) - 1) < 1e-12 and clip_hd_weight({"clean_hd_max_db": -21.0}, -18.0) is None)
    chk("clean weight C1 (smoothstep in hd)", ok_a, f"w(h0) {w(a):.3g}, w(h0+1e-4) {w(a + d):.2e}, slope at h0 {sl(a):.2e}, at h1 {sl(b):.2e}, mid {w((a + b) / 2):.3f}, "
        f"max step on a 0.01 dB grid {np.max(np.abs(np.diff(wg))):.4f}; CI pair w(-12) {w(-12.0, True):.3g}, w(-9.5) {w(-9.5, True):.3g}; a half pair gives None")
    class Mock:
        def __init__(s, c, cc): s.c = c; s.s = {"knobs": ["clip"], "gain_knobs": ["clip"], "base": {"clip": 0}, "fixed": {}, "clip_character": cc}
        def render(s, x, kn, cab=True, **a): return np.clip(np.asarray(x, float), -s.c, s.c) if s.c else 0.5 * np.asarray(x, float)
    import io, contextlib
    from concurrent.futures import ThreadPoolExecutor
    def run(c, cc):
        Rp = Report(); m = Mock(c, cc)
        with ThreadPoolExecutor(2) as pool, contextlib.redirect_stdout(io.StringIO()): t_clip_character(m, Rp, pool, True, guitar_di(seed=2))
        return Rp.rows
    ctx = lambda rows: [r for r in rows if r["test"] == "clip_character" and r["case"] == "ctx"][-1]
    row = lambda rows, c: ([r for r in rows if r["test"] == "clip_character" and r["case"] == c] or [None])[0]
    base = {"knob": "clip", "contexts": [{"name": "ctx", "knobs": {}}]}
    hd4 = {"clean_hd_max_db": -40.0, "clean_hd_full_db": -30.0, "clean_hd_max_db_ci": -40.0, "clean_hd_full_db_ci": -30.0}
    r1 = ctx(run(0.15, dict(base, **hd4))); r2 = ctx(run(None, dict(base, **hd4))); r3 = run(0.15, dict(base, clean_hd_max_db=-40.0)); r3n = row(r3, "clean weight")
    r4 = run(0.15, dict(base, **hd4, clean_thd_max=1.0)); r4r = row(r4, "clean_thd_max")
    det = lambda r: r["detail"][r["detail"].find("Clip 0 "):][:160]
    chk("clean on a sine but distorting on the playing: NOT exempt", r1["status"] == "FAIL" and "(clean: exempt)" not in r1["detail"], f"{r1['status']}: {det(r1)}")
    chk("a linear amp: exempt", r2["status"] == "PASS" and "(clean: exempt)" in r2["detail"], f"{r2['status']}: {det(r2)}")
    chk("a spec without the four fields: [not covered] FAIL", r3n is not None and r3n["status"] == "FAIL" and "not covered" in r3n["detail"], r3n["detail"][:140] if r3n else "no row")
    chk("a spec naming clean_thd_max: the retirement FAIL", r4r is not None and r4r["status"] == "FAIL", r4r["detail"][:100] if r4r else "no row")
    pz = os.path.expanduser(ALIAS_MUSIC_DIS[0])
    if not os.path.exists(pz):
        if verbose: print("  SKIP  CI clean verdicts: the puzzle DI is not here")
        return fails
    ld = {"loudness_dis": {"dis": [pz], "seconds": 8}}
    rd = run(0.15, dict(base, **ld, **dict(hd4, clean_hd_max_db_ci=40.0, clean_hd_full_db_ci=50.0))); rg = run(0.15, dict(base, **ld, **hd4))
    xd, xg = row(rd, "CI clean verdicts"), row(rg, "CI clean verdicts")
    chk("CI clean verdicts: a _ci pair that exempts what the real DIs judge FAILs", xd is not None and xd["status"] == "FAIL" and "real judged" in xd["detail"] and "CI exempt" in xd["detail"], xd["detail"][:160] if xd else "no row")
    chk("CI clean verdicts: an agreeing pair PASSes", xg is not None and xg["status"] == "PASS", xg["detail"][:160] if xg else "no row")
    return fails

def ci_mode_selftest(verbose=True):
    """(2026-11-29) CI mode: (a) clip_character's loudness_dis with a private DI missing: in CI a [not covered: private DI] WARN,
    judged on the DI present; (b) with no real DI at all: in CI the demoted synthetic loudness rule stays a diagnostic (PASS),
    outside CI it is the gate (FAIL); (c) a measured onset JSON whose stimulus differs only by a private DI being absent: usable
    in CI, stale (FAIL) outside it. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    import io, contextlib, tempfile
    from concurrent.futures import ThreadPoolExecutor
    class Mock:   # Clip only turns the level up 1.5 dB over its travel (linear: clean by playing distortion, so exempt by clean_hd_max_db)
        def __init__(s, cc): s.s = {"knobs": ["clip"], "gain_knobs": ["clip"], "base": {"clip": 0}, "fixed": {}, "clip_character": cc}
        def render(s, x, kn, cab=True, **a): return np.asarray(x, float) * 10 ** (0.15 * {**s.s["base"], **kn}.get("clip", 0) / 20)
    pz = os.path.expanduser(ALIAS_MUSIC_DIS[0]); priv = "/nonexistent/red-rocks-riff.wav"
    def run(cc, ci):
        old = CI["on"]; CI["on"] = ci; Rp = Report()
        try:
            with ThreadPoolExecutor(2) as pool, contextlib.redirect_stdout(io.StringIO()): t_clip_character(Mock(cc), Rp, pool, True, guitar_di(seed=2))
        finally: CI["on"] = old
        return Rp.rows
    base = {"knob": "clip", "contexts": [{"name": "ctx", "knobs": {}}], "clean_hd_max_db": -40.0, "clean_hd_full_db": -30.0, "clean_hd_max_db_ci": -40.0, "clean_hd_full_db_ci": -30.0}
    if os.path.exists(pz):
        r = run(dict(base, loudness_dis={"dis": [pz, priv], "seconds": 6}), True); w = [x for x in r if x["case"] == "loudness_dis"]
        chk("CI: a private DI missing", w and w[0]["status"] == "WARN" and "not covered: private DI" in w[0]["detail"] and "judged on the 1 present" in w[0]["detail"], w[0]["detail"][:150] if w else "no row")
    r_ci = run(dict(base, loudness_dis={"dis": [priv], "seconds": 6}), True); r_lo = run(dict(base, loudness_dis={"dis": [priv], "seconds": 6}), False)
    m_ci = [x for x in r_ci if x["case"] == "ctx"][0]; m_lo = [x for x in r_lo if x["case"] == "ctx"][0]
    chk("CI: no real DI, the demoted synthetic rule stays a diagnostic", m_ci["status"] == "PASS" and any("diagnostic" in x["case"] for x in r_ci) and m_lo["status"] == "FAIL",
        f"CI {m_ci['status']}, outside CI {m_lo['status']} ({m_lo['detail'][:80]})")
    # (c) a measured onset JSON, then a private DI made absent
    d = tempfile.mkdtemp(prefix="cimode_"); import soundfile as sf
    xs, ons = onset_stimulus(False); sf.write(os.path.join(d, "r.wav"), (np.tanh(3 * xs) / 3).astype(np.float32), SR, subtype="FLOAT")
    measure_onset_refs({"renders": {"t": os.path.join(d, "r.wav")}}, os.path.join(d, "m.json"))
    keep = list(ALIAS_MUSIC_DIS); res = {}
    try:
        ALIAS_MUSIC_DIS[1] = "/nonexistent/red-rocks-riff.wav"
        for ci in (True, False):
            _MEASURED.clear(); CI["on"] = ci
            try: _measured_entry(f"measured:{os.path.join(d, 'm.json')}#t"); res[ci] = "usable"
            except OnsetRefStale: res[ci] = "stale"
    finally:
        ALIAS_MUSIC_DIS[:] = keep; CI["on"] = False; _MEASURED.clear(); onset_stimulus(False)
    chk("CI: a measured JSON without a private DI's segment", res == {True: "usable", False: "stale"}, f"CI {res.get(True)}, outside CI {res.get(False)}")
    return fails

def speaker_dc_zero_selftest(verbose=True):
    """(2026-11-29) speaker_dc with half-cycles of exactly 0 (a gate shuts the output to digital silence after the playing): a
    mock that stays silent must PASS without a crash; one that steps to 100 mV, falls to digital silence, then steps to -75 mV (a half-cycle of exactly 0 between: the old code
    divided by it) must FAIL, with no crash, the -75 mV judged on its absolute value.
    Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class Mock:
        def __init__(s, blip): s.blip = blip; s.s = {"knobs": ["g"], "gain_knobs": ["g"], "base": {"g": 5}, "fixed": {}, "speaker_v_per_fs": 50.0, "speaker_model": {"zout_ohm": 0.1}}
        def render(s, x, kn, cab=True, keep_channels=False, **a):
            x = np.asarray(x, float); nz = np.flatnonzero(np.abs(x) > 1e-9); y = x.copy()
            if len(nz):
                e = nz[-1] + 1; y[e:] = 0.0
                if s.blip:   # a 100 mV step, digital silence, then a -75 mV one (at 50 V per full scale): a half-cycle of exactly 0
                    y[e + SR:e + SR + int(0.2 * SR)] = 0.002; y[e + SR + int(0.5 * SR):e + SR + int(0.7 * SR)] = -0.0015
            return np.stack([y, y], 1) if keep_channels else y
    class Pool:
        def map(s, f, it): return iter(list(map(f, it)))   # (2026-12-02) a one-shot iterator, as ThreadPoolExecutor.map
    import io, contextlib
    for blip, want in ((False, "PASS"), (True, "FAIL")):
        Rp = Report(); err = None
        try:
            with contextlib.redirect_stdout(io.StringIO()): t_speaker_dc(Mock(blip), Rp, Pool(), True)
        except Exception as e: err = f"{type(e).__name__}: {e}"
        rows = [r for r in Rp.rows if r["test"] == "speaker_dc" and r["status"] in ("PASS", "FAIL")]
        st = "FAIL" if any(r["status"] == "FAIL" for r in rows) else "PASS" if rows else "none"
        chk(f"speaker_dc after digital silence, {'100 mV, silence, -75 mV' if blip else 'nothing'}", err is None and st == want, err or f"{st} (want {want}): " + "; ".join(r["detail"][:90] for r in rows if r["status"] == "FAIL")[:200])
    return fails

def clip_halves_selftest(verbose=True):
    """(2026-11-29, Clay's ruling) a character Clip judged by halves: a mock whose Clip moves the texture only in 0-2.5 and 5-7.5
    (a hard-clip blend stepping 0 -> 0.5 -> 0.5 -> 1 -> 1) FAILs the quarters check by quarters (2.5-5 and 7.5-10 dead) and PASSes
    with clip_character.audibility_steps 2. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class Mock:
        def __init__(s, steps): s.s = {"knobs": ["clip"], "quarter_knobs": ["clip"], "gain_knobs": ["clip"], "base": {"clip": 0}, "fixed": {}, "contexts": [{"name": "ctx", "knobs": {}}],
                                       "clip_character": dict({"knob": "clip", "contexts": [{"name": "ctx", "knobs": {}}]}, **({"audibility_steps": steps} if steps else {}))}
        def render(s, x, kn, cab=True, **a):
            x = np.asarray(x, float); v = {**s.s["base"], **kn}.get("clip", 0); m = float(np.interp(v, [0, 2.5, 5, 7.5, 10], [0, 1, 1, 2, 2])) / 2
            return (1 - m) * np.tanh(6 * x) / 6 + m * np.clip(x, -0.03, 0.03) * (np.tanh(6 * 0.03) / 6 / 0.03)
    from concurrent.futures import ThreadPoolExecutor
    import io, contextlib
    out = {}
    for steps in (None, 2):
        Rp = Report()
        with ThreadPoolExecutor(2) as pool, contextlib.redirect_stdout(io.StringIO()): t_quarters(Mock(steps), Rp, pool, True, guitar_di(seed=2))
        out[steps] = {r["case"]: r for r in Rp.rows}.get("clip (ctx)")
    a, b = out[None], out[2]
    chk("Clip by quarters (default)", a is not None and a["status"] == "FAIL", (a["detail"][:170] if a else "no row"))
    chk("Clip by halves (audibility_steps 2)", b is not None and b["status"] == "PASS", (b["detail"][:170] if b else "no row"))
    # clip_character itself: with audibility_steps 2 each half must move a descriptor; a Clip that moves only in 0-5 fails 5-10
    class Mock1(Mock):
        def render(s, x, kn, cab=True, **a):
            x = np.asarray(x, float); v = {**s.s["base"], **kn}.get("clip", 0); m = float(np.clip(v / 5, 0, 1))
            return (1 - m) * np.tanh(6 * x) / 6 + m * np.clip(x, -0.03, 0.03) * (np.tanh(6 * 0.03) / 6 / 0.03)
    res = {}
    for nm, M in (("both halves", Mock), ("0-5 only", Mock1)):
        Rp = Report()
        with ThreadPoolExecutor(2) as pool, contextlib.redirect_stdout(io.StringIO()): t_clip_character(M(2), Rp, pool, True, guitar_di(seed=2))
        res[nm] = [r for r in Rp.rows if r["test"] == "clip_character" and r["case"] == "ctx"][0]
    h_ok = "(audibility_steps 2)" not in res["both halves"]["detail"].split("|")[0]
    h_bad = "Clip 5 -> 10" in res["0-5 only"]["detail"].split("|")[0]
    chk("clip_character by halves", h_ok and h_bad, f"both halves move: no half without a descriptor; 0-5 only: {res['0-5 only']['detail'].split('|')[0][:150]}")
    return fails

def clip_pdl_real_selftest(verbose=True):
    """(2026-11-29) clip_character.pdl_window "real": a mock whose Clip adds a hard clip only the synthetic DI's peaks reach (inputs
    over 0.51; the puzzle windows peak at 0.50) moves pdl on the synthetic DI alone: judged on the real DI it PASSes (the synthetic
    a WARN diagnostic); by default it FAILs on the synthetic pdl. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    pz = os.path.expanduser(ALIAS_MUSIC_DIS[0])
    if not os.path.exists(pz):
        if verbose: print("  SKIP  pdl_window real: the puzzle DI is not here")
        return 0
    class Mock:
        def __init__(s, cc): s.s = {"knobs": ["clip"], "gain_knobs": ["clip"], "base": {"clip": 0}, "fixed": {}, "clip_character": cc}
        def render(s, x, kn, cab=True, **a):
            x = np.asarray(x, float); m = {**s.s["base"], **kn}.get("clip", 0) / 10; f0 = np.tanh(2 * x) / 2
            return f0 - m * 4 * np.sign(x) * np.maximum(np.abs(x) - 0.51, 0.0)   # (a soft base; Clip folds back only inputs over 0.51)
    from concurrent.futures import ThreadPoolExecutor
    import io, contextlib
    xs = load_real_di(pz)[0]; cc0 = {"knob": "clip", "contexts": [{"name": "ctx", "knobs": {}}], "clean_hd_max_db": 0.0, "clean_hd_full_db": 1.0, "clean_hd_max_db_ci": 0.0, "clean_hd_full_db_ci": 1.0, "loudness_dis": {"dis": [pz], "seconds": 8}}
    out = {}
    for nm, cc in (("default", dict(cc0)), ("real", dict(cc0, pdl_window="real"))):
        Rp = Report()
        with ThreadPoolExecutor(2) as pool, contextlib.redirect_stdout(io.StringIO()): t_clip_character(Mock(cc), Rp, pool, True, guitar_di(seed=2))
        out[nm] = Rp.rows
    rd = [r for r in out["default"] if r["case"] == "ctx"][0]; rr = [r for r in out["real"] if r["case"] == "ctx"][0]
    chk("pdl window on the synthetic DI (default)", rd["status"] == "FAIL" and "dB pdl, more than" in rd["detail"], rd["detail"].split("|")[0][:140])
    chk("pdl window on the real DI (pdl_window real)", rr["status"] == "PASS" and any("synthetic-DI pdl (diagnostic)" in r["case"] for r in out["real"]),
        f"{rr['status']}; " + rr["detail"][rr["detail"].find("pdl on 1 real"):][:100])
    return fails

def cliffs_thd_selftest(verbose=True):
    """(2026-11-30, ruled) cliffs' THD on the offset-log scale: a mock whose medium-picking THD follows a set curve (an H2 term)
    with no level or shape change. Hanwell's Bass at clean M9.5 (1.06 -> 0.81 %: 1.12 on the scale) and a harmonic null (0.8 ->
    0.5 %: 1.58) must PASS; a near-clean jump (0.1 -> 0.9 %: 4.75) and a distorted cliff (2 -> 6 %: 7.36) must FAIL."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class Mock:
        def __init__(s, curve): s.curve = curve; s.s = {"knobs": ["bass"], "gain_knobs": [], "base": {"bass": 5}, "fixed": {}, "contexts": [{"name": "ctx", "knobs": {}}]}
        def render(s, x, kn, cab=True, **a):
            x = np.asarray(x, float); v = {**s.s["base"], **kn}.get("bass", 5); p_ = float(np.interp(v, np.arange(11), s.curve)) / 100
            return x + 2 * p_ / 0.1 * x ** 2   # (x + k x^2: H2 re H1 = k a / 2 = p at the medium sine's 0.1)
    class Pool:
        def map(s, f, it): return iter(list(map(f, it)))   # (2026-12-02) a one-shot iterator, as ThreadPoolExecutor.map
    import io, contextlib
    cases = (("Hanwell's Bass at clean M9.5 (1.06 -> 0.81 % from 6 to 7, then the null)", [1.4, 1.35, 1.3, 1.25, 1.18, 1.12, 1.06, 0.81, 0.5, 0.55, 0.6], "PASS"),
             ("a harmonic null, 0.8 -> 0.5 %", [0.6, 0.62, 0.64, 0.66, 0.7, 0.72, 0.76, 0.8, 0.5, 0.55, 0.6], "PASS"),
             ("a near-clean jump, 0.1 -> 0.9 %", [0.05, 0.06, 0.07, 0.08, 0.09, 0.1, 0.9, 0.92, 0.94, 0.96, 0.98], "FAIL"),
             ("a distorted cliff, 2 -> 6 %", [1.6, 1.7, 1.8, 1.9, 2.0, 6.0, 6.2, 6.4, 6.6, 6.8, 7.0], "FAIL"))
    for nm, curve, want in cases:
        Rp = Report()
        with contextlib.redirect_stdout(io.StringIO()): t_cliffs(Mock(curve), Rp, Pool(), True, guitar_di(seed=2))
        r = {x["case"]: x for x in Rp.rows}.get("bass (ctx)")
        chk(f"cliffs THD: {nm}", r is not None and r["status"] == want, f"{r['status'] if r else '?'} (want {want}): {r['detail'][:150] if r else ''}")
    return fails

def std_music_selftest(verbose=True):
    """(2026-11-30) the standard check's tone rows against alias_music: a mock engine whose only difference from its 32x build is
    an x^2 term raises the tone figures over the 32x's; with the term small (masked on the real DIs) the row is a WARN diagnostic,
    with it large (audible on them) it stays a FAIL. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    if alias_music_stimulus(type("A", (), {"s": {}})(), 2.0)[0] is None:
        if verbose: print("  SKIP  standard vs alias_music: no real DI here")
        return 0
    class Mock:
        def __init__(s, e): s.e = e; s.s = {"knobs": ["g"], "gain_knobs": ["g"], "base": {"g": 5}, "fixed": {}, "std_contexts": [{"name": "ctx", "knobs": {}}]}
        def render(s, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            x = np.asarray(x, float); y = np.tanh(3 * x) / 3 + s.e * x ** 2; return np.stack([y, y], 1) if keep_channels else y
    class Pool:
        def map(s, f, it): return iter(list(map(f, it)))   # (2026-12-02) a one-shot iterator, as ThreadPoolExecutor.map
    import io, contextlib
    out = {}
    for e in (0.003, 0.3):
        m = Mock(e); ref = Mock(0.0); old = globals()["amp32"]; globals()["amp32"] = lambda a, ref=ref: ref; _STD_MUSIC.clear(); Rp = Report()
        try:
            with contextlib.redirect_stdout(io.StringIO()): t_standard(m, Rp, Pool(), True)
        finally: globals()["amp32"] = old
        out[e] = [r for r in Rp.rows if r["test"] == "standard" and r["case"].startswith("ctx")]
    a, b = out[0.003], out[0.3]
    chk("tone rows over the 32x, masked on the real DIs: WARN", a and a[0]["status"] == "WARN" and "alias_music passes" in a[0]["detail"], (a[0]["status"] + ": " + a[0]["detail"][:60] + " ... " + a[0]["detail"][-120:]) if a else "no row")
    chk("tone rows over the 32x, audible on the real DIs: FAIL", b and b[0]["status"] == "FAIL", (b[0]["status"] + ": " + b[0]["detail"][-140:]) if b else "no row")
    return fails

def _qmock_shelf(x, db):   # (quarters_strict_selftest) an RBJ low shelf at 150 Hz
    from scipy.signal import lfilter
    A = 10 ** (db / 40); w0 = 2 * np.pi * 150 / SR; al = np.sin(w0) / 2 * np.sqrt(2); c = np.cos(w0)
    b = [A * ((A + 1) - (A - 1) * c + 2 * np.sqrt(A) * al), 2 * A * ((A - 1) - (A + 1) * c), A * ((A + 1) - (A - 1) * c - 2 * np.sqrt(A) * al)]
    a = [(A + 1) + (A - 1) * c + 2 * np.sqrt(A) * al, -2 * ((A - 1) + (A + 1) * c), (A + 1) + (A - 1) * c - 2 * np.sqrt(A) * al]
    return lfilter(b, a, x)

def _qmock_hshelf(x, db, f0=3000.0):   # (quarters_strict_selftest) an RBJ high shelf
    from scipy.signal import lfilter
    A = 10 ** (db / 40); w0 = 2 * np.pi * f0 / SR; al = np.sin(w0) / 2 * np.sqrt(2); c = np.cos(w0)
    b = [A * ((A + 1) + (A - 1) * c + 2 * np.sqrt(A) * al), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - 2 * np.sqrt(A) * al)]
    a = [(A + 1) - (A - 1) * c + 2 * np.sqrt(A) * al, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - 2 * np.sqrt(A) * al]
    return lfilter(b, a, x)

def _qmock_peak(x, f0, db, q=2.0):   # (quarters_strict_selftest) an RBJ peaking filter
    from scipy.signal import lfilter
    A = 10 ** (db / 40); w0 = 2 * np.pi * f0 / SR; al = np.sin(w0) / (2 * q); c = np.cos(w0)
    return lfilter([1 + al * A, -2 * c, 1 - al * A], [1 + al / A, -2 * c, 1 - al / A], x)

class _QMock:
    """(quarters_strict_selftest) a gain knob (a tanh drive) and a tone knob (a 150 Hz shelf): "even" (the drive 3 dB per unit, so
    its breakup onset moves evenly; the shelf 1.2 dB per unit), "bunched" (the drive 0, 24, 30, 31.5, 33 dB at the quarter points:
    nearly full onset by 5; the shelf
    -8, +4, +7, +9.5, +12 dB): every quarter still moves past its floor, but 0-5 carries over 60 %"""
    def __init__(s, kind, spec_extra=None):
        s.kind = kind; s.s = {"knobs": ["gain", "bass"], "gain_knobs": ["gain"], "base": {"gain": 5, "bass": 5}, "fixed": {},
                              "contexts": [{"name": n, "role": n, "knobs": {}} for n in QUARTER_ROLES], "knob_class": {"gain": "gain", "bass": "tone"}}
        s.s.update(spec_extra or {})
    def render(s, x, kn, cab=True, sr=SR, keep_channels=False, **a):
        k = dict(s.s["base"], **kn); g, b = float(k["gain"]), float(k["bass"]); x = np.asarray(x, float); qs = [0, 2.5, 5, 7.5, 10]
        gdb = 3.0 * g if s.kind in ("even", "reverse", "treble", "volume", "purelevel", "presence", "presence2", "presence_main") else float(np.interp(g, qs, [0, 24, 30, 31.5, 33]))   # the drive in dB: its breakup onset moves with it
        db = 1.2 * (b - 5) if s.kind in ("even", "reverse", "treble", "volume", "purelevel", "presence", "presence2", "presence_main") else float(np.interp(b, qs, [-8, 4, 7, 9.5, 12]))
        if s.kind == "treble":   # a 2 kHz high shelf, 1.2 dB a unit (its level match moves the low bands about half as far, so 62 Hz
            # is in the derived band but not the core), with a 62 Hz wobble of +2 dB at 5 only: a reversal outside the core
            xs = _qmock_hshelf(x, 1.2 * (b - 5), 2000.0); xs = _qmock_peak(xs, 62.0, 2.0 * max(0.0, 1 - abs(b - 5) / 2.5))
        elif s.kind in ("presence", "presence2", "presence_main"):   # (mono_netlist_selftest) a 2 kHz high shelf, 1.2 dB a unit, and a dip
            # that opens over 0-2.5 and closes by 5 (5 kHz 5 dB: a core band, not the main one, reverses in 0-2.5; presence2 6 dB: 4 kHz
            # too; presence_main: 6.3 kHz, the main band, 6 dB)
            f0_, dp_ = {"presence": (5000.0, 5.0), "presence2": (5000.0, 6.0), "presence_main": (6300.0, 6.0)}[s.kind]
            xs = _qmock_peak(_qmock_hshelf(x, db, 2000.0), f0_, -dp_ * max(0.0, 1 - abs(b - 2.5) / 2.5))
        else: xs = _qmock_shelf(x, db)
        if s.kind == "reverse": xs = _qmock_peak(xs, 80.0, -9.0 * max(0.0, (b - 7.5) / 2.5))   # the top quarter cuts 80 Hz, inside its core, against the shelf
        if s.kind == "volume":      # a post-stage volume: 0-5 sets the level into a fixed stage (gain 4), 5-10 adds 3 dB of drive a unit
            gg = 4.0 * 10 ** (3 * max(0.0, g - 5) / 20); y = np.tanh(gg * min(1.0, g / 5 + 1e-3) * xs) / np.tanh(gg)
        elif s.kind == "purelevel": # a level control after the distortion, classed volume: its top half moves no gain measure
            y = (g / 10 + 1e-3) * np.tanh(4 * xs) / np.tanh(4)
        else: gg = 10 ** (gdb / 20); y = np.tanh(gg * xs) / np.tanh(gg)
        return np.stack([y, y], 1) if keep_channels else y

def quarters_strict_selftest(verbose=True):
    """(2026-12-01, ruled) the stricter quarters rule, on _QMock: (a) "even": every quarter and half PASSes; (b) "bunched": every
    quarter still moves past its floor (the floor alone passes it, as the old rule did) but the half rule FAILs both knobs;
    (c) a spec without context roles or knob classes FAILs those rows; (e) "reverse": the even shelf plus a 125 Hz cut growing to
    -9 dB over 7.5-10, so its band turns back in the top quarter, FAILs as not monotone; (d) att_ms reads a limiter plateau (a 5 ms rise, then
    +0.3 dB of drift to 250 ms) as about 5-10 ms, not 250. Returns the number of failures."""
    import io, contextlib
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class Pool:
        def map(s, f, it): return iter(list(map(f, it)))   # (2026-12-02) a one-shot iterator, as ThreadPoolExecutor.map
    out = {}
    one = {"contexts": [{"name": "clean", "role": "clean", "knobs": {"gain": 0}}]}   # (one context is enough for the rule's rows; roles judged in (c))
    for kind, extra, key in (("even", one, "even"), ("bunched", one, "bunched"), ("even", {"contexts": [{"name": "c", "knobs": {}}], "knob_class": {}, "quarter_knobs": ["bass"]}, "spec"),
                             ("reverse", dict(one, quarter_knobs=["bass"]), "reverse"), ("treble", dict(one, quarter_knobs=["bass"]), "treble"),
                             ("volume", dict(one, quarter_knobs=["gain"], knob_class={"gain": "volume", "bass": "tone"}, knob_class_reason={"gain": "sets the level into the fixed stage after it"}), "volume"),
                             ("purelevel", dict(one, quarter_knobs=["gain"], knob_class={"gain": "volume", "bass": "tone"}, knob_class_reason={"gain": "claimed"}), "purelevel"),
                             ("volume", dict(one, quarter_knobs=["gain"], knob_class={"gain": "volume", "bass": "tone"}), "noreason")):
        Rp = Report()
        with contextlib.redirect_stdout(io.StringIO()): t_quarters(_QMock(kind, extra), Rp, Pool(), True, guitar_di(seed=2))
        out[key] = [r for r in Rp.rows if not r["case"].endswith("halves: measured worst")]   # (2026-12-13: the halves watch's data rows are judged by halves_watch_selftest)
    ev = [r for r in out["even"] if r["case"] not in ("contexts (roles)", "knob classes")]
    bu = [r for r in out["bunched"] if r["case"] not in ("contexts (roles)", "knob classes")]
    chk("even knobs: every quarter and half PASS", ev and all(r["status"] == "PASS" for r in ev), " | ".join(f"{r['case']} {r['status']}: " + r["detail"][r["detail"].find("by quarter"):][:230] for r in ev))
    bg = [r for r in bu if r["case"].startswith("gain")]; bb = [r for r in bu if r["case"].startswith("bass")]
    chk("bunched knobs: the half rule FAILs both, no quarter dead", bg and bb and all(r["status"] == "FAIL" and "bunched" in r["detail"] and "dead:" not in r["detail"] for r in bg + bb),
        " | ".join(r["detail"][:200] for r in bg + bb))
    rv = [r for r in out["reverse"] if r["case"].startswith("bass")]
    chk("a tone knob that turns back inside its core FAILs (monotone)", rv and all(r["status"] == "FAIL" and "not monotone" in r["detail"] for r in rv), (rv[0]["detail"][:200] if rv else "no row"))
    tb = [r for r in out["treble"] if r["case"].startswith("bass")]
    m_ = _QMock("treble"); c_ = guitar_di(seed=2)[:int(9 * SR)]; sh = [shape_of(m_.render(c_, {"gain": 0, "bass": v})) for v in (0, 2.5, 5, 7.5, 10)]
    d_ = np.abs(sh[4] - sh[0]); der = d_ >= min(d_.max() - 6, d_.max() / 2); core = d_ >= d_.max() - 3; i62 = int(np.argmin(np.abs(shape_bands() - 62)))
    old_rev = tone_reversals([(x_,) for x_ in sh], der)
    chk("a treble control with a small level-matched 62 Hz counter-move PASSes (outside its core)", tb and all("not monotone" not in r["detail"] for r in tb) and der[i62] and not core[i62] and bool(old_rev),
        f"62 Hz in the derived band {bool(der[i62])}, in the core {bool(core[i62])}; on the derived band it read {len(old_rev)} reversal(s); " + ((tb[0]["status"] + ": " + tb[0]["detail"][:120]) if tb else "no row"))
    # (2026-12-02, ruled) the volume class: a post-stage volume PASSes without the half rule; a pure level knob classed volume FAILs;
    # a volume knob without its circuit reason FAILs the classes row
    vo = [r for r in out["volume"] if r["case"].startswith("gain")]; pl = [r for r in out["purelevel"] if r["case"].startswith("gain")]
    nr = {r["case"]: r for r in out["noreason"]}.get("knob classes", {})
    chk("volume class: a post-stage volume passes; a level knob classed volume fails; no reason fails", vo and all(r["status"] == "PASS" for r in vo) and pl and all("moves no gain measure" in r["detail"] for r in pl) and nr.get("status") == "FAIL",
        f"volume: {vo[0]['status'] if vo else '?'} ({vo[0]['detail'][-120:] if vo else ''}); level as volume: {pl[0]['detail'][:110] if pl else '?'}; no reason: {nr.get('detail', '')[:90]}")
    # (2026-12-02, ruled) the gain class's composite on real and constructed numbers: Hanwell e8e51d5's Gain (onset -8.1 / -21.5 /
    # -33.2 / -37.0 / -41.2 dBFS, PDL by quarter 19.4 / 3.2 / 0.4 / 0.3 dB) still FAILs; an even onset with a flat PDL passes; a blend
    # drive (PDL even, onset top-loaded) is judged on the sum
    def gshare(on, pq): q = [abs(on[i + 1] - on[i]) + pq[i] for i in range(4)]; return (q[0] + q[1]) / sum(q)
    hw, ev, bl = gshare([-8.1, -21.5, -33.2, -37.0, -41.2], [19.4, 3.2, 0.4, 0.3]), gshare([-10, -17.5, -25, -32.5, -40], [0, 0, 0, 0]), gshare([-20, -20, -20, -21, -29], [4, 4, 4, 4])
    chk("gain composite: Hanwell's Gain fails, an even onset passes, a blend drive is judged on the sum", hw > LIMITS["quarter_half_max"] and abs(ev - 0.5) < 1e-9 and abs(bl - 8 / 25) < 1e-9,
        f"Hanwell 0-5 {hw:.0%}; even onset, flat PDL {ev:.0%}; blend (PDL 4 a quarter, onset 0/0/1/8) 0-5 {bl:.0%}, so 5-10 {1 - bl:.0%}: FAIL on the sum, where onset alone read 100 % and PDL alone 50 %")
    # (2026-12-02, ruled) the supply's composite: soft THD still until the top while comp6, squash and sustain move evenly is not
    # bunched; all four bunched is
    def comp(thd, oth):
        r_ = [[None, None, (oth[i], 0.0), None, thd[i]] for i in range(5)]; xr = {(0, "s", v): {"comp6": oth[i], "sustain": oth[i]} for i, v in enumerate([0, 2.5, 5, 7.5, 10])}
        q = [sum(sag_components(r_, xr, (0, "s"), [0, 2.5, 5, 7.5, 10], i).values()) for i in range(4)]; return (q[2] + q[3]) / sum(q), q
    h_even, q1 = comp([0, 0, 0.1, 0.2, 4.0], [0, 2, 4, 6, 8]); h_bunch, q2 = comp([0, 0, 0.1, 0.2, 4.0], [0, 0.2, 0.4, 4, 8])
    chk("sag: the composite sees an even supply where soft THD alone is bunched", h_even <= LIMITS["quarter_half_max"] and h_bunch > LIMITS["quarter_half_max"],
        f"soft THD alone 5-10 {(3.9 / 4.0):.0%}; composite 5-10 {h_even:.0%} (quarters {', '.join(f'{v:.1f}' for v in q1)}); all four bunched {h_bunch:.0%}")
    sp = {r["case"]: r for r in out["spec"]}
    chk("no context roles or knob classes: FAIL", sp.get("contexts (roles)", {}).get("status") == "FAIL" and sp.get("knob classes", {}).get("status") == "FAIL",
        f"{sp.get('contexts (roles)', {}).get('detail', '')[:90]} | {sp.get('knob classes', {}).get('detail', '')[:80]}")
    t = np.arange(int(1.0 * SR)) / SR; env = np.where(t < 0.005, t / 0.005, 10 ** ((0.3 * np.minimum(t, 0.25) / 0.25) / 20)) * np.where(t > 0.6, np.exp(-(t - 0.6) * 8), 1)
    y = np.r_[np.zeros(SR // 10), env * np.sin(2 * np.pi * 196 * t)]; a_ = att_ms(y)
    chk("att: a limiter plateau is not a swell", a_ < 30, f"{a_:.0f} ms (time to the maximum itself: 250 ms)")
    return fails

def quarter_half_override_selftest(verbose=True, old_suite=None):
    """(2026-12-09, the lead's ruling) the per-knob half limit, on _QMock "bunched" (the bass shelf -8 / +4 / +7 / +9.5 / +12 dB:
    0-5 carries 75 % of its in-band move): (a) no override: the rows are bit-identical to the 39e9725c suite's (old_suite, a path;
    else the copy in work/suite_versions) and bass FAILs at 60 %; (b) bass 0.80 with the note: bass PASSes, its row shows
    "[ref-derived 0.800]", the gain knob (no override) still FAILs on 60 %; (c) bass 0.70 with the note: FAILs on 70 %, tagged;
    (d) no note, past the cap (0.96), under 0.5, a knob not in the spec, a level knob: each raises, and t_quarters with it;
    0.95 itself is accepted; (e) main stops before any render on an override without its note. Returns the number of failures."""
    import io, contextlib, importlib.util, subprocess
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class Pool:
        def map(s, f, it): return iter(list(map(f, it)))
    one = {"contexts": [{"name": "clean", "role": "clean", "knobs": {"gain": 0}}]}; NOTE = {"_quarter_half_max_note": "selftest: the reference's own 0-5 share plus a margin"}
    def run(extra, fn=None):
        Rp = Report()
        with contextlib.redirect_stdout(io.StringIO()): (fn or t_quarters)(_QMock("bunched", dict(one, **extra)), Rp, Pool(), True, guitar_di(seed=2))
        return {r["case"]: r for r in Rp.rows if not r["case"].endswith("halves: measured worst")}   # (2026-12-13: the data rows aside)
    base = run({})
    op = old_suite or os.path.join(os.path.dirname(os.path.abspath(__file__)), "work", "suite_versions", "amp_sanity_39e9725c.py")
    if os.path.exists(op):
        sp_ = importlib.util.spec_from_file_location("_as_39e9725c", op); om = importlib.util.module_from_spec(sp_); sp_.loader.exec_module(om)
        Ro = om.Report()
        with contextlib.redirect_stdout(io.StringIO()): om.t_quarters(om._QMock("bunched", dict(one)), Ro, Pool(), True, om.guitar_di(seed=2))
        same = [(r["case"], r["status"], r["detail"]) for r in Ro.rows] == [(r["case"], r["status"], r["detail"]) for r in base.values()]
    else: same = False
    bb = [r for c_, r in base.items() if c_.startswith("bass")]
    chk("(a) no override: rows bit-identical to 39e9725c, bass FAILs at 60 %", same and bb and all(r["status"] == "FAIL" and "max 60%" in r["detail"] and "ref-derived" not in r["detail"] for r in bb),
        f"identical {same} ({op if os.path.exists(op) else 'no 39e9725c copy'}); " + (bb[0]["detail"][:150] if bb else "no bass row"))
    o8 = run(dict(NOTE, quarter_half_max={"bass": 0.80})); b8 = [r for c_, r in o8.items() if c_.startswith("bass")]; g8 = [r for c_, r in o8.items() if c_.startswith("gain")]
    chk("(b) bass 0.80 with its note: bass PASSes, tagged; gain still FAILs on 60 %", b8 and all(r["status"] == "PASS" and "[ref-derived 0.800]" in r["detail"] and "limit 80.0%" in r["detail"] for r in b8)
        and g8 and all(r["status"] == "FAIL" and "max 60%" in r["detail"] and "ref-derived" not in r["detail"] for r in g8),
        (b8[0]["detail"][b8[0]["detail"].find("in-band shape by half"):][:90] if b8 else "no bass row") + " | gain " + (g8[0]["status"] if g8 else "?"))
    o7 = run(dict(NOTE, quarter_half_max={"bass": 0.70})); b7 = [r for c_, r in o7.items() if c_.startswith("bass")]
    chk("(c) bass 0.70 with its note: FAILs on 70 %, tagged", b7 and all(r["status"] == "FAIL" and "max 70.0% [ref-derived 0.700]" in r["detail"] for r in b7), b7[0]["detail"][:160] if b7 else "no bass row")
    sb = _QMock("bunched", dict(one)).s
    def raises(extra):
        try: quarter_half_max_cfg(dict(sb, **extra)); return False
        except ValueError: return True
    bad = {"no note": {"quarter_half_max": {"bass": 0.8}}, "blank note": {"quarter_half_max": {"bass": 0.8}, "_quarter_half_max_note": " "}, "0.96": dict(NOTE, quarter_half_max={"bass": 0.96}),
           "0.45": dict(NOTE, quarter_half_max={"bass": 0.45}), "NaN": dict(NOTE, quarter_half_max={"bass": float("nan")}), "unknown knob": dict(NOTE, quarter_half_max={"treble": 0.8}),
           "level knob": dict(NOTE, quarter_half_max={"bass": 0.8}, knob_class={"gain": "gain", "bass": "level"}), "empty": dict(NOTE, quarter_half_max={})}
    rz = {n_: raises(e_) for n_, e_ in bad.items()}
    try: tq = run({"quarter_half_max": {"bass": 0.8}}) and False
    except ValueError: tq = True
    ok95 = quarter_half_max_cfg(dict(sb, **NOTE, quarter_half_max={"bass": 0.95})) == {"bass": 0.95}
    chk("(d) refused: no note, past the cap, under 0.5, NaN, unknown or level knob, empty; 0.95 accepted; t_quarters raises", all(rz.values()) and tq and ok95,
        ", ".join(f"{n_} {'raises' if v_ else 'ACCEPTED'}" for n_, v_ in rz.items()) + f"; t_quarters raises {tq}; 0.95 accepted {ok95}")
    td = tempfile.mkdtemp(prefix="qhm_"); fs_ = os.path.join(td, "s.json")
    json.dump({"name": "qhm", "cli": "/nonexistent/cli", "io": "f32", "knobs": ["gain"], "base": {"gain": 5}, "knob_class": {"gain": "gain"}, "quarter_half_max": {"gain": 0.8}}, open(fs_, "w"))
    pr = subprocess.run([sys.executable, os.path.abspath(__file__), fs_, "--only", "quarters"], capture_output=True, text=True, timeout=300)
    chk("(e) main stops before any render on an override without its note", pr.returncode != 0 and "_quarter_half_max_note" in pr.stderr and "binaries" not in pr.stdout,
        f"exit {pr.returncode}: {pr.stderr.strip()[-160:]}")
    return fails

def mono_netlist_selftest(verbose=True, old_suite=None):
    """(2026-12-09, the lead's rulings) the monotone rule's netlist-reference mode, on _QMock's "presence" kinds (bass classed tone,
    one context; the half rule overridden out of the way), the netlist side made from the mock's own plain shapes: (a) no
    declaration: the 5 kHz reversal in 0-2.5 FAILs and the rows are bit-identical to d1826dee's; (b) the netlist equal to the
    engine (plain shape): PASS, the reversal listed as excused, tagged; (c) the netlist's 5 kHz value 0.4 dB off: FAIL; (d) two
    reversals, the netlist off at 4 kHz only: FAIL on 4 kHz, 5 kHz excused; (e) a quarter's reversal IN the main band (6.3 kHz)
    with a matching value: excused, PASS (the main band's rule is on the total 0 -> 10 move); (f) a bass shelf declared "down":
    no band of its core moves down, FAIL; (h) the main band itself (mono_main_band): Hanwell's measured Presence (declared up) gives
    1-8 kHz, not its level-matched bass fall; a band inside it moving the other way FAILs; (g) refused declarations (no provenance, tol 0.6, quantity "masked", wrong bands, a
    gain knob, an unknown knob or context, a knob value missing, a short shape, one context's values reused for another): the
    declaration FAILs and the knob is judged on the generic rule. Returns the number of failures."""
    import io, contextlib, importlib.util, copy
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    PROV = {"netlist_commit": "abc1234", "script": "hardware/tone_ac.py"}; cs = shape_bands(); V = ("0", "2.5", "5", "7.5", "10")
    HO = {"quarter_half_max": {"bass": 0.8}, "_quarter_half_max_note": "selftest: the dip bunches the mock; the half rule is not under test"}
    one = dict(HO, contexts=[{"name": "clean", "role": "clean", "knobs": {"gain": 0}}], quarter_knobs=["bass"])
    two = dict(HO, contexts=[{"name": "clean", "role": "clean", "knobs": {"gain": 0}}, {"name": "crunch", "role": "crunch", "knobs": {"gain": 4}}], quarter_knobs=["bass"])
    def run(kind, decl=None, base=one, fn=None, mk=None):
        Rp = (mk or Report)(); Rp.quarter_plain = {}
        with contextlib.redirect_stdout(io.StringIO()): (fn or t_quarters)(_QMock(kind, dict(base, **({"quarter_monotone_netlist": decl} if decl is not None else {}))), Rp, Pool(), True, guitar_di(seed=2))
        return {r["case"]: r for r in Rp.rows if not r["case"].endswith("halves: measured worst")}, Rp.quarter_plain   # (2026-12-13: the data rows aside)
    def D(sh, ctx="clean", knob="bass", tol=0.25, direction=None, bump=()):   # sh: the 5 plain shapes; bump: [(band Hz, value index, dB)]
        arr = [list(map(float, x)) for x in sh]
        for fc, vi, dd in bump: arr[vi][int(np.argmin(np.abs(cs - fc)))] += dd
        kv = {"contexts": {ctx: {v: {"shape_db": arr[i]} for i, v in enumerate(V)}}}
        if direction: kv["direction"] = direction
        return {"provenance": PROV, "tol_db": tol, "quantity": "shape", "bands_hz": [round(float(c), 2) for c in cs], "knobs": {knob: kv}}
    a, pa = run("presence"); ra = a.get("bass (clean)", {"status": "-", "detail": "no row"}); sh = pa[("bass", "clean")]
    op = old_suite or os.path.join(os.path.dirname(os.path.abspath(__file__)), "work", "suite_versions", "amp_sanity_d1826dee.py")
    if os.path.exists(op):
        sp_ = importlib.util.spec_from_file_location("_as_prev_m", op); om = importlib.util.module_from_spec(sp_); sp_.loader.exec_module(om)
        Ro = om.Report()
        with contextlib.redirect_stdout(io.StringIO()): om.t_quarters(_QMock("presence", one), Ro, Pool(), True, om.guitar_di(seed=2))
        same = [(r["case"], r["status"], r["detail"]) for r in Ro.rows] == [(r["case"], r["status"], r["detail"]) for r in a.values()]
    else: same = False
    chk("(a) no declaration: the 5 kHz reversal FAILs; bit-identical to d1826dee", same and ra["status"] == "FAIL" and "5040 Hz goes" in ra["detail"] and "netlist" not in ra["detail"], f"identical {same}; {ra['detail'][:110]}")
    b, _ = run("presence", D(sh, direction="up")); rb = b.get("bass (clean)", {"status": "-", "detail": "no row"})
    chk("(b) the netlist equal to the engine, direction up: PASS, excused, tagged; the main band is the treble (not the level-matched bass fall)", rb["status"] == "PASS" and "(declared up)" in rb["detail"] and "main band 2520-8000 Hz" in rb["detail"] and "excused (the circuit's own): 5040 Hz" in rb["detail"] and "[monotone netlist reference, plain shape, ±0.25 dB; netlist abc1234, hardware/tone_ac.py]" in rb["detail"]
        and b.get("monotone netlist reference (declaration)", {}).get("status") == "PASS", rb["status"] + ": " + rb["detail"][rb["detail"].find("[monotone"):][:230])
    c, _ = run("presence", D(sh, bump=[(5040, 1, 0.4)])); rc = c.get("bass (clean)", {"status": "-", "detail": ""})
    chk("(c) the 5 kHz value 0.4 dB off: FAIL, no matching value", rc["status"] == "FAIL" and "5040 Hz goes" in rc["detail"] and "no matching netlist value" in rc["detail"], rc["detail"][:200])
    _, p2 = run("presence2"); sh2 = p2[("bass", "clean")]
    d, _ = run("presence2", D(sh2, bump=[(4000, 1, 0.4)])); rd = d.get("bass (clean)", {"status": "-", "detail": ""})
    chk("(d) two reversals, the netlist off at 4 kHz only: FAIL on 4 kHz, 5 kHz excused", rd["status"] == "FAIL" and "4000 Hz goes" in rd["detail"].split("excused")[0] and "excused (the circuit's own): 5040 Hz" in rd["detail"], rd["detail"][:220])
    _, p3 = run("presence_main"); sh3 = p3[("bass", "clean")]
    e, _ = run("presence_main", D(sh3)); re_ = e.get("bass (clean)", {"status": "-", "detail": ""})
    chk("(e) a quarter's reversal in the main band with a matching value: excused (the total 0-10 move is up)", re_["status"] == "PASS" and "excused (the circuit's own): 6350 Hz" in re_["detail"] and "main band" in re_["detail"],
        re_["detail"][re_["detail"].find("main band"):][:200])
    _, pe_ = run("even"); she = pe_[("bass", "clean")]
    f, _ = run("even", D(she, direction="down")); rf = f.get("bass (clean)", {"status": "-", "detail": ""})
    chk("(f) a bass shelf declared down: no core band moves down: FAIL", rf["status"] == "FAIL" and "no band of its core moves down over 0-10" in rf["detail"], rf["detail"][:200])
    cs_ = shape_bands(); n_ = len(cs_); i8 = n_ - 1
    pres = np.array([-3.7, -4.5, -3.9, -3.6, -2.9, -2.2, -1.7, -0.9, -0.4, 0.3, 0.9, 1.2, 1.5, 1.8, 1.9, 2.0, 2.0, 2.1, 2.2, 2.3, 2.6, 2.9])[:n_]   # Hanwell clean M3 (spk4)
    core_p = np.abs(pres) >= np.abs(pres).max() - 3
    mb1, sg1, w1 = mono_main_band(pres, core_p, 1.0); mb0, sg0, _ = mono_main_band(pres, core_p, None)
    jag = pres.copy(); jag[-6:] = [5.5, 6.7, 5.4, -6.0, 6.0, 8.5]; core_j = np.abs(jag) >= np.abs(jag).max() - 3
    mb2, sg2, w2 = mono_main_band(jag, core_j, 1.0)
    chk("(h) main band: Hanwell's Presence (declared up) is 1-8 kHz, not the bass fall; undeclared it is the bass; a -6 dB band between +5.4 and +6.0 in it FAILs (by |change| a neighbour, moving the wrong way)",
        mb1 is not None and cs_[mb1[0]] > 900 and mb1[-1] == i8 and not w1 and sg0 < 0 and cs_[mb0[-1]] < 300 and w2 and cs_[w2[0]] > 4500 and cs_[w2[0]] < 5600,
        f"declared up: {cs_[mb1[0]]:.0f}-{cs_[mb1[-1]]:.0f} Hz, wrong {len(w1)}; undeclared: {cs_[mb0[0]]:.0f}-{cs_[mb0[-1]]:.0f} Hz sign {sg0:+.0f}; jagged: wrong at {', '.join(f'{cs_[b_]:.0f} Hz' for b_ in w2)}")
    g0 = D(sh)
    def mod(fn_): x = copy.deepcopy(g0); fn_(x); return x
    bad = {"no provenance": mod(lambda x: x.update(provenance={})), "tol 0.6": mod(lambda x: x.update(tol_db=0.6)), "quantity masked": mod(lambda x: x.update(quantity="masked")),
           "wrong bands": mod(lambda x: x.update(bands_hz=x["bands_hz"][1:])), "gain knob": mod(lambda x: x.update(knobs={"gain": x["knobs"]["bass"]})), "unknown knob": mod(lambda x: x.update(knobs={"treble": x["knobs"]["bass"]})),
           "unknown context": mod(lambda x: x["knobs"]["bass"].update(contexts={"lead": x["knobs"]["bass"]["contexts"]["clean"]})), "value missing": mod(lambda x: x["knobs"]["bass"]["contexts"]["clean"].pop("7.5")),
           "short shape": mod(lambda x: x["knobs"]["bass"]["contexts"]["clean"]["5"].update(shape_db=x["knobs"]["bass"]["contexts"]["clean"]["5"]["shape_db"][:-1])),
           "reused": mod(lambda x: x["knobs"]["bass"]["contexts"].update(crunch=copy.deepcopy(x["knobs"]["bass"]["contexts"]["clean"])))}
    res = {}
    for n_, dc in bad.items():
        rr, _ = run("presence", dc, base=two if n_ == "reused" else one); dd = rr.get("monotone netlist reference (declaration)", {}); kr = rr.get("bass (clean)", {})
        res[n_] = dd.get("status") == "FAIL" and kr.get("status") == "FAIL" and "[monotone" not in kr.get("detail", "[monotone")
    chk("(g) refused declarations FAIL; the knob falls back to the generic rule", all(res.values()), ", ".join(f"{n_} {'ok' if v_ else 'WRONG'}" for n_, v_ in res.items()))
    return fails

def low_rate_block_selftest(verbose=True):
    """(2026-12-02, Rindu's review) (a) the low host rates are listed (rates_all, the walks, deep convergence) and the HF click
    metric runs at 8 kHz (its high-pass kept under Nyquist); (b) ramp_tracking: a mock whose glide freezes in 1- and 2-sample
    blocks (the knob held through the ramp, then a jump at its end, as Rindu 2.2's setParams reset) FAILs; one that tracks PASSes.
    Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    src = open(os.path.abspath(__file__)).read()
    try: hfc = walk_hf_clicks(walk_chord(8000, 0.1), 8000); ok8 = True
    except Exception as e: hfc, ok8 = str(e), False
    chk("low rates listed; the HF metric at 8 kHz", ok8 and 8000 in WALK_RATES and 16000 in WALK_RATES and 11025 in CONV_RATES["deep"] and "(8000, (1, 6))" in src, f"walks {WALK_RATES}; deep convergence {CONV_RATES['deep']}; HF clicks on a clean chord at 8 kHz: {hfc if not ok8 else len(hfc)}")
    class Mock:
        def __init__(s, frozen): s.frozen = frozen; s.s = {"knobs": ["vol"], "gain_knobs": ["vol"], "level_knobs": ["vol"], "base": {"vol": 5}, "fixed": {}}
        def render(s, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            x = np.asarray(x, float); t = np.arange(len(x)) / sr; mv = sorted((float(k.split("@")[1]), v) for k, v in kn.items() if "@" in k)
            v0 = float(kn.get("vol", 5)); g = np.full(len(x), v0)
            if mv:
                if s.frozen and kn.get("block") in (1, 2): g[t >= mv[-1][0]] = mv[-1][1]   # held through the ramp, then a jump
                else:
                    for tm, v in mv: g[t >= tm] = v
            y = x * 10 ** ((g - 5) * 2 / 20); return np.stack([y, y], 1) if keep_channels else y
    class Pool:
        def map(s, f, it): return iter(list(map(f, it)))   # (2026-12-02) a one-shot iterator, as ThreadPoolExecutor.map
    bad = ramp_tracking(Mock(True), Pool(), {}); good = ramp_tracking(Mock(False), Pool(), {})
    chk("a frozen glide in tiny blocks FAILs; a tracking one PASSes", all(d > LIMITS["walk_track_db"] for _, d in bad) and all(d <= LIMITS["walk_track_db"] for _, d in good),
        f"frozen: {', '.join(f'blocks of {b} {d:.1f} dB' for b, d in bad)}; tracking: {', '.join(f'blocks of {b} {d:.2f} dB' for b, d in good)}")
    return fails

def pluck_rise_selftest(verbose=True):
    """(2026-12-02) the pump check's pluck gate: the plain pluck through a linear amp reads well under 0 dB (it only decays); through
    an amp that ducks after the attack and swells back (a gain 1 -> 0.7 at 10 ms, back to 1.8 by 150 ms) it reads over the 1 dB
    limit; and t_pump reports a "pluck" row per case. Returns the number of failures."""
    import io, contextlib
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    x = pump_pluck(); t = np.arange(len(x)) / SR - 0.1
    g = np.interp(t, [0, 0.01, 0.03, 0.15, 3.0], [1.0, 1.0, 0.7, 1.8, 1.8])
    a, b = pluck_late_rise(x), pluck_late_rise(x * g)
    class Mock:
        s = {"knobs": ["g"], "gain_knobs": ["g"], "base": {"g": 5}, "fixed": {}}
        def render(s, x, kn, cab=True, sr=SR, **k): return np.tanh(np.asarray(x, float))
    class Pool:
        def map(s, f, it): return iter(list(map(f, it)))   # (2026-12-02) a one-shot iterator, as ThreadPoolExecutor.map
    Rp = Report()
    with contextlib.redirect_stdout(io.StringIO()): t_pump(Mock(), Rp, Pool(), True, None)
    rows = [r for r in Rp.rows if r["case"].endswith(": pluck")]
    chk("pluck late rise: a decay passes, a duck-and-swell fails, rows reported", a < 0 and b > LIMITS["pump_db"] and rows and all(r["status"] == "PASS" for r in rows),
        f"linear {a:+.2f} dB, duck-and-swell {b:+.2f} dB; {len(rows)} pluck row(s) on a mock")
    return fails

def detector_rulings_selftest(verbose=True):
    """(2026-12-01, the lead's rulings on Rindu's three detector cases)
    (1) blocking at the amp's output, time-based effects bypassed: a mock whose echo (an fx knob) ends in a 60 ms dip while the
        input holds PASSes; one whose drive at 8+ blocks (a 60 ms bias-shift dip with the echo off) FAILs;
    (2) walk clicks: a 27 ms excursion of the drive (1.7 -> 7.4 -> 1.7, glided), the same at every block size, PASSes; a level
        jump (1 -> 3) applied at the odd block size's next edge while the default glides it FAILs (the differential); the same
        jump applied at once at every block size FAILs (the HF metric on the default walk), and so does it in a quiet passage
        (the chord at -40 dBFS rms);
    (3) speaker modes: a step's decay plus one blip (lobes 81 / 56 / 39 mV, lengths 40 / 10 / 100 ms) PASSes; a periodic
        70 %-damped mode (100 / 70 / 49 / 34 mV, 50 ms each) FAILs. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    # (1) blocking
    x = fuzz_signal(); fx_off = {"echo": 0}
    class BMock:
        s = {"knobs": ["drive", "echo"], "gain_knobs": ["drive"], "fx_knobs": ["echo"], "base": {"drive": 5, "echo": 0}, "fixed": {}}
        def render(s, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            k = dict(s.s["base"], **kn); y = np.tanh(3 * np.asarray(x, float)) / 3
            if float(k["echo"]) > 0 or float(k["drive"]) >= 8: i = int(2.0 * SR); y[i:i + int(0.06 * SR)] *= 1e-3   # a 60 ms dip
            return np.stack([y, y], 1) if keep_channels else y
    b1, _ = fuzz_one(BMock(), {"drive": 5, "echo": 10}, x, fx_off); b2, _ = fuzz_one(BMock(), {"drive": 9, "echo": 0}, x, fx_off)
    chk("blocking: an echo tail ending is not blocking; a bias shift is", not any("blocking" in m for m in b1) and any("blocking" in m for m in b2), f"echo case: {b1 or 'no problem'}; drive 9: {b2}")
    # (2026-12-02, the lead) against the amp's input (the renderer's pedal-output tap, a file): a pedal whose fuzz gates (a 60 ms dip
    # in its own output, as Rindu random 174, with the starved fuzz's DC left on the tap) into a linear amp passes; the amp's own
    # bias shift (its output dips while the pedal's does not) fails, injected or driven there
    class PMock:
        s = {"knobs": ["fuzz", "amp_shift"], "gain_knobs": ["fuzz"], "fx_knobs": [], "base": {"fuzz": 5, "amp_shift": 0}, "fixed": {}, "pedal_tap_arg": "pedal_tap"}
        tmp = __import__("tempfile").mkdtemp(prefix="taptest_")
        def render(s, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            import soundfile as sf
            k = dict(s.s["base"], **kn); p = np.tanh(2 * np.asarray(x, float)) / 2 + 0.0126; i = int(2.0 * SR); n = int(0.06 * SR)   # (with a starved fuzz's DC)
            if float(k["fuzz"]) >= 9: p[i:i + n] = 0.0126                                        # the starved fuzz gates (its DC stays)
            y = 0.8 * (p - 0.0126)                                                                # the amp's input coupling blocks the DC
            if float(k["amp_shift"]) > 0 or 7 <= float(k["fuzz"]) < 9: y[int(2.5 * SR):int(2.5 * SR) + n] *= 1e-3   # the amp's own bias shift
            if k.get("pedal_tap"): sf.write(k["pedal_tap"], np.stack([p, p], 1).astype(np.float32), SR, subtype="FLOAT")
            return np.stack([y, y], 1) if keep_channels else y
    c1, _ = fuzz_one(PMock(), {"fuzz": 10}, x, {}); c2, _ = fuzz_one(PMock(), {"fuzz": 5, "amp_shift": 1}, x, {}); c3, _ = fuzz_one(PMock(), {"fuzz": 8}, x, {})
    chk("blocking against the amp's input: a gating pedal passes; the amp's bias shift fails, injected or pedal-driven",
        not any("blocking" in m for m in c1) and any("blocking" in m for m in c2) and any("blocking" in m for m in c3), f"gating pedal: {c1 or 'no problem'}; amp shift: {c2[:1]}; pedal-driven shift: {c3[:1]}")
    # (2) walk clicks, on a 0.1 chord at 96 kHz
    sr = 96000; xc = walk_chord(sr, 0.1); t = np.arange(len(xc)) / sr
    g = np.where((t >= 1.220) & (t < 1.247), 7.4, 1.7)   # a 27 ms excursion of the gain, as Rindu's walk 2
    def glide(v): from scipy.signal import lfilter; a = np.exp(-1 / (0.0076 * sr)); return lfilter([1 - a], [1, -a], lfilter([1 - a], [1, -a], v - v[0]) ) + v[0]
    amp_out = lambda gg: np.tanh(gg * xc) / np.tanh(gg)
    smooth = amp_out(glide(g))
    v = np.where(t >= 1.5, 3.0, 1.0)                       # a level knob jumping 1 -> 3 at 1.5 s (a walk's jump move)
    lvl_glide = glide(v) * xc; lvl_block = np.where(t >= (int(1.5 * sr) // 61 + 1) * 61 / sr, 3.0, 1.0) * xc   # glided / applied at the next block edge
    p1 = walk_click_problems(smooth, smooth, sr, 61); p2 = walk_click_problems(lvl_block, lvl_glide, sr, 61); p3 = walk_click_problems(lvl_block, lvl_block, sr, 61)
    chk("walk: an excursion the same at every block size PASSes", not p1, "; ".join(p1) or "no click")
    chk("walk: steps at the odd block size's edges FAIL", bool(p2), "; ".join(p2)[:160])
    chk("walk: a knob applied instantly FAILs (the HF metric on the default walk)", any("HF click" in m for m in p3), "; ".join(p3)[:160])
    # (2026-12-02, the lead) the same instant step in a quiet passage: the chord at -40 dBFS rms
    lo = 10 ** (-40 / 20) / np.sqrt(np.mean(xc[int(0.5 * sr):int(1.4 * sr)] ** 2)); p4 = walk_click_problems(lvl_block * lo, lvl_block * lo, sr, 61)
    chk("walk: an instant step at -40 dBFS FAILs too", any("HF click" in m for m in p4), "; ".join(p4)[:160])
    # (2b) merged moves (2026-12-02, ruled): at 8 kHz in blocks of 257 (32 ms) two Master moves 6 ms apart (2 -> 8 -> 2) fall into
    # one block, so the odd-block render plays the first value for a whole block (louder) where the default render goes on to the
    # second: the differential alone flags it; the HF share on the odd render does not (glided), and does where the step is instant
    sr8, b8 = 8000, 257; x8 = walk_chord(sr8, 0.1); t8 = np.arange(len(x8)) / sr8; mv8 = {"master@1.3300": 8.0, "master@1.3360": 2.0}   # both in block 41 (1.317-1.349 s)
    def glide8(v): from scipy.signal import lfilter; a = np.exp(-1 / (0.0076 * sr8)); return lfilter([1 - a], [1, -a], lfilter([1 - a], [1, -a], v - v[0])) + v[0]
    lev = lambda m: m / 8.0
    ref8 = glide8(lev(np.select([t8 < 1.3300, t8 < 1.3360], [2.0, 8.0], 2.0))) * x8
    bs = (int(1.3300 * sr8) // b8 + 1) * b8 / sr8; be = bs + b8 / sr8
    stepv = lev(np.select([t8 < bs, t8 < be], [2.0, 8.0], 2.0)); odd8 = glide8(stepv) * x8; oddc = stepv * x8   # glided / applied at once
    q1 = walk_click_problems(odd8, ref8, sr8, b8, mv8); q2 = walk_click_problems(oddc, ref8, sr8, b8, mv8)
    old_ = [k for k, (a_, r_) in enumerate(zip(walk_click_ratios(odd8, sr8), walk_click_ratios(ref8, sr8))) if a_ > LIMITS["walk_click_ratio"] and a_ > LIMITS["walk_block_margin"] * r_]
    chk("walk: merged moves at 8 kHz / 257 PASS on HF share", not q1, ("; ".join(q1) or "no click") + f" (the differential alone flagged {len(old_)} window(s))")
    chk("walk: a click inside a merged window still FAILs", any("merges moves" in m for m in q2), "; ".join(q2)[:180])
    # (3) speaker modes
    ovl, flo = LIMITS["spk_dc_overshoot"], LIMITS["spk_dc_overshoot_floor_v"]
    blip = lf_mode_pairs([1.4, 0.081, 0.056, 0.039], [40, 10, 10, 100], flo, ovl); mode = lf_mode_pairs([0.1, 0.07, 0.049, 0.034], [50, 50, 50, 50], flo, ovl)
    old = [(i, 1) for i in range(2, 4) if [1.4, 0.081, 0.056, 0.039][i] > ovl * [1.4, 0.081, 0.056, 0.039][i - 1]]
    chk("speaker: a step plus a blip is not a mode; a periodic 70 % mode is", not blip and bool(mode) and bool(old), f"step + blip pairs {blip} (without the period rule {old}); mode pairs {[(i, round(r, 2)) for i, r in mode]}")
    return fails

def spice_os1_selftest(verbose=True):
    """(2026-12-01, the lead's ruling) spice_null compares circuit to circuit. A mock "circuit" (a soft clipper and a 1 kHz shelf,
    run at 384 kHz on the band-limited input) stands for ngspice; the mock engine runs the same circuit, at 384 kHz with OS 1
    directly, and at 48 kHz through converters like the engines' (zero-stuffing and an 8th-order Butterworth at 17 kHz up, the
    same down): (a) against the OS-1 engine the worst judged band reads under -60 dB (PASS at max_band_db -30); (b) the
    converter path, now the row's diagnostic, reads over -30 dB (the old comparison: it would FAIL); (c) a kind with no OS-1
    route (the UH-20 without spec engine.cli) FAILs rather than comparing through converters. Returns the number of failures."""
    import io, contextlib, re
    from scipy.signal import butter, sosfilt, lfilter
    try:
        import spice_null as SN
    except ImportError:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import spice_null as SN
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    hi = SN.UP * SR; sh = butter(1, 1000, "hp", fs=hi, output="sos"); aa = butter(8, 17000, fs=hi, output="sos")
    def circuit(u): u = np.tanh(2 * u) / 2; return u + 0.5 * sosfilt(sh, u)
    def via_converters(x):
        u = np.zeros(len(x) * SN.UP); u[::SN.UP] = x * SN.UP; u = sosfilt(aa, u); return sosfilt(aa, circuit(u))[::SN.UP]
    class Mock:
        def __init__(s): s.s = {"knobs": ["g"], "gain_knobs": ["g"], "base": {"g": 5}, "fixed": {}}
        def render(s, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            x = np.asarray(x, float); y = circuit(x) if sr == hi else via_converters(x); return np.stack([y, y], 1) if keep_channels else y
    def fake_render(kind, repo, knobs, x, fs, dt_us=1.3, timeout=0):   # ngspice's stand-in: the circuit at UP x fs on its own input
        return SN.engine_output(circuit(SN.engine_input(x, fs)), len(x))
    class Pool:
        def map(s, f, it): return iter(list(map(f, it)))   # (2026-12-02) a one-shot iterator, as ThreadPoolExecutor.map
    old = (SN.render, globals()["amp32"]); SN.render = fake_render; globals()["amp32"] = lambda a: None; rows = {}
    try:
        for kind, eng in (("hanwell", {}), ("uh20", {})):
            m = Mock(); m.s["spice_null"] = {"kind": kind, "max_band_db": -30.0, "signals": [{"multitone": True, "seconds": 0.5, "hi_hz": 16000}], "engine": eng}; Rp = Report()
            with contextlib.redirect_stdout(io.StringIO()): t_spice_null(m, Rp, Pool(), False)
            rows[kind] = [r for r in Rp.rows if r["test"] == "spice_null"]
    finally: SN.render, globals()["amp32"] = old
    h = next((r for r in rows["hanwell"] if r["case"].startswith("base")), None)
    wv = re.search(r"worst judged third octave ([-+0-9.]+) dB", h["detail"]) if h else None; dv = re.search(r"through its converters: worst ([-+0-9.]+) dB", h["detail"]) if h else None
    w, d = (float(wv.group(1)) if wv else 0.0), (float(dv.group(1)) if dv else -999.0)
    chk("circuit to circuit: the OS-1 engine against the netlist", h is not None and h["status"] == "PASS" and w < -60, (h["status"] + f": worst {w:+.1f} dB") if h else "no row")
    chk("the converter path (the old comparison) is the diagnostic, and would fail", d > -30, f"through the converters: worst {d:+.1f} dB (limit -30)")
    u = rows["uh20"]
    chk("no OS-1 route: FAIL, never a comparison through converters", len(u) == 1 and u[0]["status"] == "FAIL" and "OS" in u[0]["case"], (u[0]["status"] + ": " + u[0]["detail"][:140]) if u else "no row")
    return fails

def source_digest(globs):
    """(2026-12-02) SHA-256 over the engine's sources: every file the globs match (from the working directory, the repo root),
    sorted by path, each as its path and its bytes. (digest, file count); (None, 0) when nothing matches"""
    import glob
    files = sorted({f for g in globs for f in glob.glob(g, recursive=True) if os.path.isfile(f)})
    if not files: return None, 0
    h = hashlib.sha256()
    for f in files: h.update(f.encode() + b"\0"); h.update(open(f, "rb").read()); h.update(b"\0")
    return h.hexdigest(), len(files)

def write_stamps(spec, clis):
    """(2026-12-02) the build's stamps: <cli>.stamp beside each CLI, holding the engine_sources digest and the commit SHA"""
    dg, n = source_digest(spec.get("engine_sources") or [])
    if dg is None: sys.exit("--stamp: the spec lists no engine_sources, or they match no file")
    try: commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() or "unknown"
    except Exception: commit = "unknown"
    import glob
    srcs = sorted({f for g in spec["engine_sources"] for f in glob.glob(g, recursive=True) if os.path.isfile(f)})
    newest = max(srcs, key=os.path.getmtime)
    for c in clis:
        if not os.path.exists(c): sys.exit(f"--stamp: {c} does not exist (build it first)")
        # (2026-12-03, the lead's ruling, as Rindu's stamp_built.py: a builder once restamped CLIs without rebuilding) a binary
        # older than the newest engine source was not built from it: refuse, so a stamp can only follow a build (compile && stamp)
        if os.path.getmtime(c) < os.path.getmtime(newest):
            sys.exit(f"--stamp: {c} is older than {newest}, edited after it was built: rebuild, then stamp")
        json.dump({"sources_sha256": dg, "files": n, "commit": commit, "engine_sources": spec["engine_sources"]}, open(c + ".stamp", "w"), indent=1)
        print(f"stamped {c}: {n} source files, sha256 {dg[:16]}..., commit {commit[:12]}")

def stale_binaries(amp, extra=None, os1=True):
    """(2026-12-02, the lead's rulings: from the UH-20's stale-binary guard; by content, not mtimes) every CLI the run uses (cli,
    cli32, the spice_null OS-1 engine.cli, any extra) must exist and carry a stamp (<cli>.stamp, written at build time by
    amp_sanity.py --stamp) whose digest of the spec's engine_sources (globs from the repo root) equals the digest of the files
    checked out now. [(path, problem)] for a missing CLI, a missing stamp, a mismatch, or a spec without engine_sources
    (mandatory: no guarded import, no default). Works the same locally and in CI, and catches an edited file with an older mtime"""
    globs = amp.s.get("engine_sources")
    if not globs: return [("engine_sources", "not in the spec: list the engine's source globs (e.g. [\"source/**/*.h\", \"tools/*_cli.cpp\", \"extern/rootstock/include/**/*.h\"])")]
    dg, n = source_digest(globs)
    if dg is None: return [("engine_sources", f"no file matches {globs}")]
    e1 = amp.s.get("spice_null", {}).get("engine", {}).get("cli") if os1 else None   # (the OS-1 engine: amp_sanity's spice_null uses it)
    # (2026-12-10) ~ expanded, as Amp does for cli and cli32 (a "~/..." engine.cli read as missing)
    clis = [amp.cli] + ([amp.cli32] if getattr(amp, "cli32", None) else []) + ([os.path.expanduser(e1)] if e1 else []) + [os.path.expanduser(c) for c in (extra or [])]; out = []
    for c in dict.fromkeys(clis):
        if not os.path.exists(c): out.append((c, "missing")); continue
        if not os.path.exists(c + ".stamp"): out.append((c, "no build stamp (run amp_sanity.py --stamp after building it)")); continue
        try: st = json.load(open(c + ".stamp"))
        except Exception as e: out.append((c, f"unreadable stamp: {e}")); continue
        if st.get("sources_sha256") != dg:
            out.append((c, f"built from other sources (stamp {str(st.get('sources_sha256'))[:12]}..., commit {str(st.get('commit'))[:12]}; the checkout's {dg[:12]}... over {n} files): rebuild it"))
    return out

def attack_align_selftest(verbose=True):
    """(2026-12-02) the attack window starts at the note: a held chord through a soft clip and a gentle low-pass reads the same
    attack and decay at 0, 1 (Rindu's latency), 1.37 and 5 ms of render latency, with its input (render_lag) and without
    (onset_lag), within 0.02 dB; the unaligned window (the old measure) moves by more than 0.05 dB at 1 ms, so the test is
    sensitive to the fix. Returns the number of failures."""
    from scipy.signal import butter, sosfilt
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    x = held_chord(); y0 = sosfilt(butter(2, 5000, "lp", fs=SR, output="sos"), np.tanh(4 * x)) * 0.5
    def delay(y, d):   # a fractional delay by FFT phase (zero-padded, no wrap)
        n = 2 * len(y); Y = np.fft.rfft(y, n); f = np.fft.rfftfreq(n); return np.fft.irfft(Y * np.exp(-2j * np.pi * f * d * SR / 1000), n)[:len(y)]
    ref = attack_db(y0, x); rows = []; worst = 0.0
    for d in (0.0, 1.0, 1.37, 5.0):
        yd = delay(y0, d); a1 = attack_db(yd, x); a2 = attack_db(yd)
        e = max(abs(a1[0] - ref[0]), abs(a1[1] - ref[1]), abs(a2[0] - ref[0]), abs(a2[1] - ref[1])); worst = max(worst, e)
        rows.append(f"{d} ms: {a1[0]:.3f}/{a2[0]:.3f} dB (lag {render_lag(x, yd)} samples)")
    def old(y):
        e = env_db(y); t = np.arange(len(e)) * FL / SR; return float(e[t < 0.03].mean() - e[(t >= 0.1) & (t < 0.4)].mean())
    sens = abs(old(delay(y0, 1.0)) - old(y0))
    chk("attack window aligned to the note", worst <= 0.02 and sens > 0.05,
        f"reference attack {ref[0]:.3f} dB; with input / without: " + "; ".join(rows) + f"; worst {worst:.3f} dB (limit 0.02); the unaligned window moves {sens:.3f} dB at 1 ms (must exceed 0.05)")
    return fails

def collapse_tap_selftest(verbose=True):
    """(2026-12-03) the channel-collapse mask on the amp's own input: a pedal that gates for 300 ms while the guitar plays, its
    echo tails differing by 25 dB between the sides (Rindu random 129: L's shorter echo ended, R's longer one ringing), PASSes
    with the pedal-output tap and FAILs on the guitar mask (an amp without a tap: the old rule kept); one channel dropping 40 dB
    for 300 ms while the pedal plays FAILs. Returns the number of failures."""
    import tempfile, soundfile as sf
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    x = fuzz_signal(); ex = env_db(x); loud = ex > ex.max() - 30; w = int(0.3 * SR) // FL
    i0 = next(i for i in range(int(1.0 * SR) // FL, int(3.5 * SR) // FL) if loud[i:i + w].all()) * FL; n = int(0.3 * SR)
    class CMock:
        def __init__(s, tap=True):
            s.s = {"knobs": ["fuzz", "drop"], "gain_knobs": ["fuzz"], "fx_knobs": [], "base": {"fuzz": 5, "drop": 0}, "fixed": {}}
            if tap: s.s["pedal_tap_arg"] = "pedal_tap"
            s.tmp = tempfile.mkdtemp(prefix="collapse_")
        def render(s, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            k = dict(s.s["base"], **kn); x = np.asarray(x, float); p = np.tanh(2 * x) / 2; L = 0.8 * p; R = 0.8 * p.copy()
            if len(x) > i0 + n and float(k["fuzz"]) >= 9:   # the starved fuzz gates: no dry, the echoes' tails only
                p[i0:i0 + n] = 0.0; tt = np.arange(n) / SR; tone = np.sin(2 * np.pi * 330 * tt) * np.sqrt(2)
                L[i0:i0 + n] = 10 ** (-50 / 20) * tone; R[i0:i0 + n] = 10 ** (-25 / 20) * tone
            if len(x) > i0 + n and float(k["drop"]) > 0: R[i0:i0 + n] *= 1e-2   # the amp loses a side while the pedal plays
            if k.get("pedal_tap"): sf.write(k["pedal_tap"], np.stack([p, p], 1).astype(np.float32), SR, subtype="FLOAT")
            y = np.stack([L, R], 1); return y if keep_channels else y.mean(1)
    col = lambda b: [m_ for m_ in b if "collapses" in m_]
    g_tap = col(fuzz_one(CMock(), {"fuzz": 10}, x, {})[0]); g_gtr = col(fuzz_one(CMock(tap=False), {"fuzz": 10}, x, {})[0])
    d_tap = col(fuzz_one(CMock(), {"fuzz": 5, "drop": 1}, x, {})[0])
    chk("a gated pedal with differing echo tails passes on the tap mask", not g_tap, "; ".join(g_tap) or "no collapse")
    chk("the same without a tap (the guitar mask) still fails: the old rule kept", bool(g_gtr), "; ".join(g_gtr) or "no collapse?")
    chk("one channel dropping 40 dB while the pedal plays fails", bool(d_tap), "; ".join(d_tap) or "no collapse?")
    return fails

def walk_steady_selftest(verbose=True):
    """(2026-12-03, ruling 6B) the steady HF bound for walk HF clicks: an instant level step's HF click (the walk self-test's)
    against a stub bound 2 dB under its frame passes (the circuit's response, within the margin) and 4 dB under FAILs; the
    self-test clicks (an instant level step at 96 kHz, the same at -40 dBFS, a merged 8 kHz step) against their real still
    settings (the chord at the two levels) stay FAILs by a wide gap; walk_steady_bound on a mock whose steady HF peaks
    mid-span (a bump at drive 6.0, between the five even points, which see only its flank) finds the peak by halving. Returns the number of
    failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    mg = LIMITS["walk_hf_steady_margin_db"]; sr = 96000; xc = walk_chord(sr, 0.1); t = np.arange(len(xc)) / sr
    step = np.where(t >= (int(1.5 * sr) // 61 + 1) * 61 / sr, 3.0, 1.0) * xc; c0 = walk_hf_clicks(step, sr)[0]
    n1, n2 = [], []
    p_in = walk_click_problems(step, step, sr, None, None, steady=lambda t_, w: (c0[3] - (mg - 1), "stub"), notes=n1)
    p_out = walk_click_problems(step, step, sr, None, None, steady=lambda t_, w: (c0[3] - (mg + 1), "stub"), notes=n2)
    chk("a burst within the margin of the steady HF passes; past it FAILs", not p_in and len(n1) == 1 and bool(p_out) and "over the steady HF" in p_out[0],
        f"{mg - 1:+g} dB over: {n1[0][1] if n1 else p_in}; {mg + 1:+g} dB over: {p_out[0][:150] if p_out else 'passed?'}")
    gaps = []
    def still_gap(y, lv, srr, any_rate=False):
        cs = walk_hf_clicks(y, srr, any_rate=any_rate)
        if not cs: return None
        k = int(round(cs[0][0] * srr)) // int(0.002 * srr); xs = walk_chord(srr, 0.1)
        bd = max(float(hf_frames(v * xs, srr)[max(0, k - 5):k + 6].max()) for v in lv); return cs[0][3] - bd
    gaps.append(("instant level step, 96 kHz", still_gap(step, (1.0, 3.0), sr)))
    lo = 10 ** (-40 / 20) / np.sqrt(np.mean(xc[int(0.5 * sr):int(1.4 * sr)] ** 2)); gaps.append(("the same at -40 dBFS", still_gap(step * lo, (lo, 3 * lo), sr)))
    sr8 = 8000; x8 = walk_chord(sr8, 0.1); t8 = np.arange(len(x8)) / sr8; i8 = (int(1.3300 * sr8) // 257 + 1) * 257
    odd8 = x8 * np.where(np.arange(len(x8)) >= i8, 1.0, 0.25); gaps.append(("a merged move applied instantly, 8 kHz", still_gap(odd8, (0.25, 1.0), sr8, any_rate=True)))
    chk("the self-test clicks stay far over their still settings' HF", all(g is not None and g > 20 + mg for _, g in gaps),
        "; ".join(f"{n}: {g:+.0f} dB" if g is not None else f"{n}: no click?" for n, g in gaps))
    class Mock:   # steady HF: a bump at drive 6.0 (a resonance passed through), low elsewhere
        s = {"knobs": ["drive"], "base": {"drive": 1}, "fixed": {}}
        def render(s_, x, kn, sr=SR, keep_channels=False, **a):
            d = float(kn.get("drive", 1)); hf = np.random.default_rng(3).normal(0, 1, len(x)) * 10 ** ((-90 + 50 * np.exp(-((d - 6.0) / 0.8) ** 2)) / 20)
            from scipy.signal import butter, sosfilt
            y = np.asarray(x, float) + sosfilt(butter(4, 6000, "hp", fs=sr, output="sos"), hf); return np.stack([y, y], 1) if keep_channels else y
    xs = walk_chord(48000, 0.1); bnd = walk_steady_bound(Mock(), xs, 48000, {}, {"drive@1.0000": 3.0, "drive@1.0100": 7.0, "drive@1.0200": 9.8}, 0)
    bd, desc = bnd(1.025, "default"); five = max(float(hf_frames(Mock().render(xs, {"drive": v}, sr=48000), 48000)[int(1.025 * 48000) // 96 - 5:int(1.025 * 48000) // 96 + 6].max()) for v in np.linspace(1, 9.8, 5))
    class SMock:   # a switch whose on position adds steady HF (as a bright cap), and a mode that clicks at the toggle besides
        def __init__(s_, click): s_.click = click; s_.s = {"knobs": [], "switch_knobs": {"bright": [0, 1]}, "base": {"bright": 0}, "fixed": {}}
        def render(s_, x, kn, sr=SR, keep_channels=False, **a):
            from scipy.signal import butter, sosfilt
            x = np.asarray(x, float); on = np.full(len(x), float(kn.get("bright", 0)))
            for k_, v_ in kn.items():
                if k_.startswith("bright@"): on[int(round(float(k_.split("@")[1]) * sr)):] = float(v_)
            hf = sosfilt(butter(4, 6000, "hp", fs=sr, output="sos"), np.random.default_rng(5).normal(0, 0.03, len(x))) * on
            y = x + hf
            if s_.click:
                i = next((int(round(float(k_.split("@")[1]) * sr)) for k_ in kn if k_.startswith("bright@")), None)
                if i: y[i:i + 3] += 0.5
            return np.stack([y, y], 1) if keep_channels else y
    xs4 = walk_chord(44100, 0.1); m_ = SMock(False); fl4 = int(0.002 * 44100); k4 = int(round(1.0 * 44100)) // fl4
    on_hf = float(hf_frames(m_.render(xs4, {"bright": 1}, sr=44100), 44100)[k4 - 5:k4 + 6].max())
    bd4, desc4 = walk_steady_bound(m_, xs4, 44100, {}, {"bright@1.0": 1}, 0)(0.9997, "default")   # the frame starts 0.3 ms before the move
    chk("a move inside the click's frame counts (the frame starts before the move)", abs(bd4 - on_hf) < 0.01, f"bound {bd4:.1f} dB ({desc4}); bright on, still: {on_hf:.1f} dB")
    # (2026-12-03, the lead's ruling) under the floor: a -50 dB re-note click (a 2 ms 6 kHz burst) where the HF is quiet (a clean
    # chord) is audible over the note's masked threshold and, over the steady bound by more than the margin, FAILs; the same
    # click in a bright chord (sawtooth-like, harmonics to 15 kHz) is masked and passes
    sr5 = 48000; xq = walk_chord(sr5, 0.1); t5 = np.arange(len(xq)) / sr5; tc = 1.6; i5 = int(tc * sr5) // 96 * 96; n5 = 96
    xb5 = sum(np.sin(2 * np.pi * f * h * t5) / h for f in (110, 164.81, 220) for h in range(1, int(15000 / f))) * 0.05 * (np.abs(xq) > 0).astype(float)   # sawtooth-bright
    def with_click(base):
        y5 = base.copy(); note = np.mean(base[int(0.5 * sr5):int(3.05 * sr5)] ** 2); w5 = np.hanning(n5); b5 = w5 * np.sin(2 * np.pi * 6000 * np.arange(n5) / sr5)
        y5[i5:i5 + n5] += b5 * np.sqrt(note * 10 ** (-50 / 10) / np.mean(b5 ** 2)); return y5
    yq, yb5 = with_click(xq), with_click(xb5); nq, nb = click_nmr(yq, sr5, i5 / sr5)[0], click_nmr(yb5, sr5, i5 / sr5)[0]
    cq = walk_hf_clicks(yq, sr5, floor=-300.0); stub = lambda t_, w: (-300.0, "stub: no steady HF")
    pq = walk_click_problems(yq, yq, sr5, None, {}, steady=stub); pb = walk_click_problems(yb5, yb5, sr5, None, {}, steady=stub)
    chk("under the floor: a -50 dB re-note click in quiet HF FAILs; the same in a bright chord is masked and passes",
        bool(cq) and cq[0][2] < LIMITS["hf_click_floor_db"] and nq > 0 and bool(pq) and "under the" in pq[0] and nb <= 0 and not pb,
        f"quiet: {cq[0][2] if cq else float('nan'):.0f} dB re the note, audible by {nq:+.1f} dB: {pq[0][:110] if pq else 'passed?'}; bright: {nb:+.1f} dB re its masked threshold, {pb[0][:80] if pb else 'passes'}")
    # (2026-12-03, the lead) the threshold in quiet: a -100 dB re-note click in the clean chord's quiet HF is inaudible at 96 dB SPL
    # and passes; a strong low note with no click (2 ms windows once leaked it into the bands above) flags nothing
    def with_click_db(base, cdb):
        y5 = base.copy(); note = np.mean(base[int(0.5 * sr5):int(3.05 * sr5)] ** 2); w5 = np.hanning(n5); b5 = w5 * np.sin(2 * np.pi * 6000 * np.arange(n5) / sr5)
        y5[i5:i5 + n5] += b5 * np.sqrt(note * 10 ** (cdb / 10) / np.mean(b5 ** 2)); return y5
    y100 = with_click_db(xq, -100); n100 = click_nmr(y100, sr5, i5 / sr5)[0]; p100 = walk_click_problems(y100, y100, sr5, None, {}, steady=stub)
    xe2 = jump_stimuli(sr5, ("low E2 note",))[0][1]; pe2 = walk_click_problems(xe2, xe2, sr5, None, {}, steady=stub)
    chk("a -100 dB re-note click is under the threshold in quiet and passes; a clean low E2 note flags nothing", n100 <= 0 and not p100 and not pe2,
        f"-100 dB click: {n100:+.1f} dB re its threshold ({p100[0][:60] if p100 else 'passes'}); E2 note: {pe2[0][:90] if pe2 else 'nothing flagged'}")
    chk("adaptive sampling finds a peak the five even points miss", bd > five + 10, f"bound {bd:.1f} dB ({desc}); the five even points alone {five:.1f} dB")
    return fails

def guard_lowrate_selftest(verbose=True):
    """(2026-12-03) engine guard trips and low host rates. Guard: a renderer (a real subprocess, stderr "guard_trips=N") with
    no trips PASSes; 2 trips in a normal check FAIL; the same inside nan_recovery PASS; a render that prints no count FAILs; a
    spec without guard_report FAILs [not covered]; a shard's logged trip FAILs the merge. Low rates (allowance 2 dB over the
    natural spread): a linear mock correct at every rate PASSes rates_all; one whose response is wrong under 20 kHz (+4 dB
    around 0.3 x the rate, as an output pole designed above Nyquist) FAILs, though finite and bounded (the old rule passed it);
    a spec without rate_low_band_allowance_db FAILs [not covered]. Returns the number of failures."""
    import tempfile, stat, contextlib, io
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    d = tempfile.mkdtemp(prefix="guardtest_"); cli = os.path.join(d, "fake_cli")
    open(cli, "w").write("#!/bin/sh\nexec \"" + sys.executable + "\" \"" + cli + ".py\" \"$@\"\n")   # (a shebang can't hold the venv path's space)
    open(cli + ".py", "w").write("""import sys, numpy as np
a = sys.argv; x = np.fromfile(a[1], np.float32); kn = dict(k.split("=", 1) for k in a[4:])
(0.5 * x).astype(np.float32).tofile(a[2])
if kn.get("silent") != "1": sys.stderr.write(f"guard_trips={int(float(kn.get('trip', 0)))}\\n")
""")
    os.chmod(cli, os.stat(cli).st_mode | stat.S_IEXEC)
    spec = {"name": "fake", "io": "f32", "base": {}, "cab_on": {}, "cab_off": {}, "guard_report": {"stderr_regex": r"^guard_trips=(\d+)$"}, "render_args": ["trip", "silent"]}
    keep = dict(GUARD); x = np.zeros(4800)
    def run(renders, spec_=spec, logs=()):
        GUARD.update(log=[], allow=False, renders=0); a_ = Amp(spec_, cli); R_ = _QuietReport()
        for kn, allow in renders:
            a_.render(x, kn, guard_allow=allow)
        guard_rows(a_, R_, logs); return {r["case"]: r for r in R_.rows}
    try:
        r0 = run([({"trip": 0}, False)] * 2); r1 = run([({"trip": 0}, False), ({"trip": 2}, False)]); r2 = run([({"trip": 2}, True)])
        r3 = run([({"silent": 1}, False)]); r4 = run([({"trip": 0}, False)], dict(spec, guard_report=None))
        r5 = run([({"trip": 0}, False)], logs=[[{"kind": "trip", "n": 1, "setting": "gain=5", "sr": 11025, "allowed": False}]])
    finally: GUARD.clear(); GUARD.update(keep)
    T, U = "trips outside nan_recovery", "every render reports its count"
    chk("guard: no trips PASS", r0[T]["status"] == "PASS" and r0[U]["status"] == "PASS", r0[T]["detail"])
    chk("guard: 2 trips in a normal check FAIL", r1[T]["status"] == "FAIL", r1[T]["detail"][:100])
    chk("guard: trips inside nan_recovery PASS", r2[T]["status"] == "PASS", r2[T]["detail"][:100])
    chk("guard: a render without a count FAILs", r3[U]["status"] == "FAIL", r3[U]["detail"][:100])
    chk("guard: no guard_report FAILs [not covered]", r4.get("trips", {}).get("status") == "FAIL", r4.get("trips", {}).get("detail", "")[:80])
    chk("guard: a shard's trip FAILs the merge", r5[T]["status"] == "FAIL", r5[T]["detail"][:100])
    from scipy.signal import butter, sosfilt
    class LMock:   # linear: a 100 Hz high-pass designed at each rate (no warping where judged); broken: +4 dB around 0.3 x the rate under 20 kHz
        def __init__(s_, broken, alw=2.0, deep=False):
            s_.broken = broken; s_.deep = deep; s_.s = {"knobs": ["gain"], "gain_knobs": ["gain"], "base": {"gain": 5}, "fixed": {}, "fx_knobs": [], "mute_knobs": []}
            if alw is not None: s_.s["rate_low_band_allowance_db"] = alw
        def render(s_, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            x = np.asarray(x, float); y = sosfilt(butter(2, 100, "hp", fs=sr, output="sos"), x) * (0.5 + 0.05 * float(kn.get("gain", 5)))
            if s_.broken and sr < 20000: y = y + (10 ** (4 / 20) - 1) * sosfilt(butter(2, [0.25 * sr, 0.35 * sr], "bandpass", fs=sr, output="sos"), y)
            if s_.deep and sr < 20000: y = y + np.sqrt(2e-9 * np.mean(y ** 2)) * np.sin(2 * np.pi * 63 * np.arange(len(y)) / sr)   # a 63 Hz band raised to -87 dB re the total: under the threshold in quiet
            return np.stack([y, y], 1) if keep_channels else y
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    out = {}
    for b in (False, True):
        R_ = _QuietReport()
        with contextlib.redirect_stdout(io.StringIO()): t_rates_all(LMock(b), R_, Pool(), True, guitar_di(seed=2))
        out[b] = R_.rows
    ok0 = all(r["status"] == "PASS" for r in out[False]); bad1 = [r for r in out[True] if r["status"] == "FAIL"]
    chk("low rates: a mock right at every rate passes", ok0, "; ".join(r["detail"][:90] for r in out[False] if r["status"] != "PASS")[:200] or out[False][0]["detail"][-150:])
    R_ = _QuietReport()
    with contextlib.redirect_stdout(io.StringIO()): t_rates_all(LMock(False, alw=None), R_, Pool(), True, guitar_di(seed=2))
    chk("low rates: no rate_low_band_allowance_db FAILs [not covered]", all(r["status"] == "FAIL" and "[not covered]" in r["detail"] for r in R_.rows), R_.rows[0]["detail"][:120] if R_.rows else "no row")
    R_ = _QuietReport()
    with contextlib.redirect_stdout(io.StringIO()): t_rates_all(LMock(False, deep=True), R_, Pool(), True, guitar_di(seed=2))
    cs_ = third_octaves(guitar_di(seed=2)[:SR])[0]
    chk("low rates: a band raised far under the masked threshold (63 Hz, -87 dB re the total) passes", all(r["status"] == "PASS" for r in R_.rows), "; ".join(r["detail"][:80] for r in R_.rows if r["status"] != "PASS")[:200] or R_.rows[0]["detail"][-90:])
    R_ = _QuietReport(); ll = loud_level
    try:   # (2026-12-03, the Hanwell reviewer) a NaN level (both renders silent: -inf - -inf) must FAIL, never pass by comparison
        globals()["loud_level"] = lambda y_: float("nan")
        with contextlib.redirect_stdout(io.StringIO()): t_rates_all(LMock(False), R_, Pool(), True, guitar_di(seed=2))
    finally: globals()["loud_level"] = ll
    chk("rates: a NaN level FAILs (not silently passed)", bool(R_.rows) and all(r["status"] == "FAIL" for r in R_.rows), (R_.rows[0]["detail"][:120] if R_.rows else "no row"))
    chk("low rates: a response wrong under 20 kHz fails (finite and bounded)", bool(bad1) and len(bad1) == len([r for r in out[True] if "muted" not in r["detail"]]), (bad1[0]["detail"][:170] if bad1 else "passed?") + f" [{len(bad1)} of {len(out[True])} rows FAIL: " + ", ".join(r["case"] + " " + r["status"] for r in out[True]) + "]")
    return fails

def mute_selftest(verbose=True):
    """(2026-12-03) muted by measurement, never by knob values alone: a gain knob declared a mute knob, at 0.5 where it still
    plays at -6 dB, is judged (rates_all gives it a real row, and fuzz_one judges it); the same knob at 0 where the output is
    silent is skipped and logged; a spec without mute_knobs FAILs [not covered] and skips nothing (no gain_knobs fallback).
    Returns the number of failures."""
    import contextlib, io
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class MMock:
        def __init__(s_, mk=True):
            s_.s = {"knobs": ["gain"], "gain_knobs": ["gain"], "base": {"gain": 5}, "fixed": {}, "fx_knobs": []}
            if mk: s_.s["mute_knobs"] = ["gain"]
        def render(s_, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            g = float(kn.get("gain", 5)); y = np.asarray(x, float) * (0.0 if g == 0 else 10 ** (-6 / 20) if g < 1 else 1.0)
            return np.stack([y, y], 1) if keep_channels else y
    keep = list(MUTE_SKIPS); MUTE_SKIPS.clear()
    try:
        m = MMock(); playing = muted_probe(m, {"gain": 0.5}, "test"); silent = muted_probe(m, {"gain": 0}, "test"); logged = list(MUTE_SKIPS)
        R1 = _QuietReport(); m2 = MMock(False); none_ = muted_probe(m2, {"gain": 0}, "test"); mute_rows(m2, R1)
        R2 = _QuietReport(); mute_rows(m, R2)
    finally: MUTE_SKIPS.clear(); MUTE_SKIPS.extend(keep)
    chk("a declared mute knob at 0.5 that plays is judged; at 0, silent, it is skipped and logged", not playing and silent and len(logged) == 1,
        f"gain 0.5: {'skipped' if playing else 'judged'}; gain 0: {'skipped' if silent else 'judged'} ({logged[0]['level_db'] if logged else 'not logged'} dB re base)")
    rr = {r["case"]: r for r in R1.rows}
    chk("no mute_knobs: [not covered] FAIL, nothing skipped", rr.get("mute_knobs", {}).get("status") == "FAIL" and not none_, rr.get("mute_knobs", {}).get("detail", "no row")[:90])
    class SMock2:   # a gain knob NOT declared a mute knob: at 0 the output is digital silence (-230 dBFS); else plays
        def __init__(s_): s_.s = {"knobs": ["gain"], "gain_knobs": ["gain"], "base": {"gain": 5}, "fixed": {}, "fx_knobs": [], "mute_knobs": [], "rate_low_band_allowance_db": 1.5}
        def render(s_, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            g = float(kn.get("gain", 5)); x = np.asarray(x, float)
            y = x * 10 ** (-230 / 20) * (1 + 0.3 * np.sin(np.arange(len(x)) * sr / 1e5)) if g == 0 else x * 0.5   # (rounding residue: ratios differ by rate)
            return np.stack([y, y], 1) if keep_channels else y
    class Pool2:
        def map(s_, f, it): return iter(list(map(f, it)))
    import contextlib as _cl, io as _io
    m3 = SMock2(); m3.s["contexts"] = None; keep2 = list(MUTE_SKIPS); MUTE_SKIPS.clear()
    try:
        R3 = _QuietReport(); orig = hot_corners
        globals()["hot_corners"] = lambda amp_: [("gain 0 (silent)", {"gain": 0}), ("gain 7", {"gain": 7})]
        with _cl.redirect_stdout(_io.StringIO()): t_rates_all(m3, R3, Pool2(), True, guitar_di(seed=2))
        sk3 = list(MUTE_SKIPS)
    finally: globals()["hot_corners"] = orig; MUTE_SKIPS.clear(); MUTE_SKIPS.extend(keep2)
    r3 = {r["case"]: r for r in R3.rows}
    chk("rates_all: a -230 dBFS row is skipped as silent (measured, no mute knob) and logged; a playing row is judged", r3.get("gain 0 (silent)", {}).get("status") == "PASS" and "silent" in r3.get("gain 0 (silent)", {}).get("detail", "") and any(e["check"] == "rates_all" for e in sk3) and "silent" not in r3.get("gain 7", {}).get("detail", "silent"),
        f"silent row: {r3.get('gain 0 (silent)', {}).get('detail', 'no row')[:80]}; playing row: {r3.get('gain 7', {}).get('detail', 'no row')[:80]}")
    chk("the skipped rows are reported with a count", any(r["case"] == "rows skipped as muted" for r in R2.rows), [r["detail"] for r in R2.rows if r["case"] == "rows skipped as muted"][0][:90] if R2.rows else "no row")
    return fails

def clip_wide_selftest(verbose=True):
    """(2026-12-03) clip_wide on mock amps (a good Clip grows a small even-order term into the same symmetric drive: H2 up,
    apparent distortion and loudness held): a good Clip passes everywhere; one that also drives harder at Middle 0 (the UH-20 review's crunch case) FAILs
    there on apparent distortion and passes elsewhere; one whose Clip 10 makes the cab output 3 dB louder FAILs loudness; one
    whose Clip removes the asymmetry FAILs the H2 rise. Returns the number of failures."""
    import contextlib, io
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class CMock:
        def __init__(s_, fault=None):
            s_.fault = fault
            s_.s = {"knobs": ["gain", "middle", "master", "clip"], "gain_knobs": ["gain"], "level_knobs": ["master"], "base": {"gain": 5, "middle": 5, "master": 5, "clip": 0}, "fixed": {},
                    "knob_class": {"gain": "gain", "middle": "tone", "master": "level"}, "clip_character": {"knob": "clip", "gain_knob": "gain", "max_lu": 1.0, "symmetric_arg": {"sym": 1}, "exempt_pdl_db": 100.0 if fault != "nokind" else -100.0},
                    "contexts": [{"name": "crunch", "role": "crunch", "knobs": {"gain": 6}}, {"name": "lead", "role": "lead", "knobs": {"gain": 8}}]}
        def render(s_, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            k = dict(s_.s["base"], **kn); x = np.asarray(x, float); G = 10 ** ((float(k["gain"]) - 5) / 10) * 4; c = float(k["clip"]) / 10
            if s_.fault == "middle" and float(k["middle"]) == 0 and c > 0: G *= 1 + 3 * c
            eps = 0.03 if s_.fault not in ("noasym",) and not kn.get("sym") else 0.0   # (a good Clip: the same symmetric drive, a small even-order term grown in: H2 up, pdl and loudness held; sym=1 the strings made symmetric)
            if s_.fault == "nokind": c = 0.0
            ys = np.tanh(G * x); y = (ys + c * eps * (ys ** 2 - np.mean(ys ** 2))) / max(G, 1) * (10 ** (float(k["master"]) / 20 - 0.25))
            if s_.fault == "loud": y = y * 10 ** (3 * c / 20)
            return np.stack([y, y], 1) if keep_channels else y
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    out = {}; t_ = np.arange(int(1.5 * SR)) / SR
    def gnote(f): x = sum(np.sin(2 * np.pi * f * h * t_) / h ** 1.5 for h in range(1, 12)) * np.exp(-1.2 * t_) * np.minimum(1, t_ / 0.003); return 0.3 * x / np.abs(x).max()
    hn = globals()["clip_held_notes"]; globals()["clip_held_notes"] = lambda cc: [("held low note (test)", gnote(82.41), 82.41), ("held mid note (test)", gnote(139.0), 139.0)]
    try:
        for fl in (None, "middle", "loud", "noasym", "nokind"):
            R_ = _QuietReport()
            with contextlib.redirect_stdout(io.StringIO()): t_clip_wide(CMock(fl), R_, Pool(), False, guitar_di(seed=2))
            out[fl] = R_.rows
        class NMock(CMock):   # (2026-12-03, the lead) an amp that models noise: unseeded unless the render carries seed=
            def render(s_, x, kn, **a):
                y = CMock.render(s_, x, kn, **a); rng = np.random.default_rng(int(kn["seed"])) if "seed" in kn else np.random.default_rng()
                return y + rng.normal(0, 1e-4, np.shape(y))
        R1 = _QuietReport(); m1 = NMock(None)
        with contextlib.redirect_stdout(io.StringIO()): t_clip_wide(m1, R1, Pool(), True, guitar_di(seed=2))
        R2 = _QuietReport(); m2 = NMock(None); m2.s["seed_arg"] = {"seed": 1}
        with contextlib.redirect_stdout(io.StringIO()): t_clip_wide(m2, R2, Pool(), True, guitar_di(seed=2))
        out["noise"] = (R1.rows, R2.rows)
    finally: globals()["clip_held_notes"] = hn
    st = lambda fl, sub: [r for r in out[fl] if sub in r["case"] and "(reported)" not in r["case"]]
    chk("a good Clip passes at every context", all(r["status"] in ("PASS", "WARN") for r in out[None]), "; ".join(r["case"] + " " + r["status"] + " " + r["detail"][:60] for r in out[None] if r["status"] == "FAIL")[:300] or f"{len(out[None])} rows")
    m0 = st("middle", "middle 0"); m10 = st("middle", "middle 10")
    chk("harder drive at Middle 0 FAILs there, not at Middle 10", m0 and all(r["status"] == "FAIL" for r in m0) and all(r["status"] == "PASS" for r in m10), m0[0]["detail"][:150] if m0 else "no row")
    V = clip_wide_pdl_verdict
    v1 = V([("a", 0.3, 0.05), ("b", -0.3, 0.05), ("c", 0.3, 0.05), ("d", -0.3, 0.05)]); v2 = V([("a", 0.3, 0.05), ("b", 0.3, 0.05)])
    v3 = V([("a", 0.6, 0.05), ("b", -0.2, 0.05), ("c", -0.2, 0.05), ("d", -0.2, 0.05)]); v4 = V([("a", 1.5, 1.0), ("b", 1.5, 1.0)])
    chk("the pdl rule (ruled): +-0.3 per stimulus with mean 0 passes; a mean of 0.3 FAILs; one stimulus at 0.6 FAILs; a 1.5 dB crunch miss FAILs",
        not v1 and bool(v2) and any("a:" in m_ for m_ in v3) and bool(v4), f"+-0.3: {v1 or 'passes'}; mean 0.3: {v2[0][:60] if v2 else '?'}; 0.6: {[m_[:40] for m_ in v3]}; crunch: {v4[0][:50] if v4 else '?'}")
    r1 = {r["case"]: r for r in out["noise"][0]}; r2 = {r["case"]: r for r in out["noise"][1]}
    chk("a noisy amp: unseeded, the split is not judged (FAIL [not covered]); with seed_arg it repeats and the good Clip passes", r1.get("renders repeat", {}).get("status") == "FAIL" and "renders repeat" not in r2 and all(r["status"] in ("PASS", "WARN") for r in out["noise"][1]),
        f"unseeded: {r1.get('renders repeat', {}).get('detail', 'no row')[:80]}; seeded: {[r['case'] + ' ' + r['status'] for r in out['noise'][1] if r['status'] == 'FAIL'] or 'all pass'}")
    chk("Clip 10 3 dB louder FAILs loudness", any(r["status"] == "FAIL" and "loudness" in r["detail"] for r in out["loud"]), [r["detail"][:120] for r in out["loud"] if r["status"] == "FAIL"][:1])
    def margins(rows): return [float(m_) for r in rows if r["case"].endswith("asymmetry (reported)") for m_ in r["detail"].split(": ")[1].split(" dB")[0].replace("+", "").split(", ")]
    mg, mn = margins(out[None]), margins(out["noasym"])
    chk("the counterfactual asymmetry: a good Clip's even-order share sits far over its symmetric-string copy; strings that cancel sit at 0 (reported while M is unset)",
        bool(mg) and min(mg) > 20 and bool(mn) and max(abs(v_) for v_ in mn) < 0.5, f"good: {min(mg) if mg else float('nan'):+.1f} dB and up; cancelling: {max(mn, key=abs) if mn else float('nan'):+.2f} dB")
    chk("no change of kind (Clip does nothing) FAILs clip_character's halves at the clip_wide contexts", any(r["status"] == "FAIL" and "no audible change of kind" in r["detail"] for r in out["nokind"]), [r["detail"][:100] for r in out["nokind"] if r["status"] == "FAIL"][:1])
    return fails

def ear_delta_selftest(verbose=True, old_suite=None):
    """(2026-12-09) clip_calib.ear_delta: (a) a valid declaration is accepted, every bad one refused (provenance field missing, trials
    0, a 7 dB step, a gain twice, gain 11, not a list); (b) two points interpolate linearly, three by PCHIP without overshoot, nothing
    outside the declared range; (c) the hold set: Clip 10 at Clip 0 + 4 dB FAILs without the delta, PASSes with +4, FAILs with +2.5,
    and Clip 5 is judged against half the delta; (d) clip_wide on a mock whose Clip drives harder at Gain 6 only: FAILs undeclared,
    PASSes with its measured delta (tagged), FAILs 1.5 dB off; the Gain 8 context is outside the range (generic, untagged);
    (e) without the field, clip_wide's rows and the hold set's verdicts are bit-identical to the previous suite; (f) clip_character's
    pdl window on the same mock: FAILs undeclared, holds with the delta (tagged), FAILs 2.5 dB off"""
    import contextlib, io, re, importlib.util
    res = []
    def chk(n, ok, d): res.append(bool(ok)); print(f"  {'PASS' if ok else 'FAIL'}  {n}: {str(d)[:300]}") if verbose else None
    pv = lambda tid: {"date": "2026-12-09", "trials": 8, "di": "puzzle lead DI", "test_id": tid}
    base = {"clip_character": {"gain_knob": "gain", "clip_calib": {"ear_delta": [{"gain": 6, "delta_db": 4.0, "provenance": pv("B1-ear-1")}, {"gain": 9, "delta_db": -1.0, "provenance": pv("B1-ear-2")}]}}, "gain_knobs": ["gain"], "base": {"gain": 5}}
    def with_ed(ed): return {**base, "clip_character": {"gain_knob": "gain", "clip_calib": {"ear_delta": ed}}}
    ok_cfg, e0 = ear_delta_cfg(base)
    bad = {"no di": [{"gain": 6, "delta_db": 4.0, "provenance": {k: v for k, v in pv("x").items() if k != "di"}}],
           "trials 0": [{"gain": 6, "delta_db": 4.0, "provenance": dict(pv("x"), trials=0)}],
           "7 dB step": [{"gain": 6, "delta_db": 4.0, "provenance": pv("a")}, {"gain": 9, "delta_db": -3.0, "provenance": pv("b")}],
           "gain twice": [{"gain": 6, "delta_db": 4.0, "provenance": pv("a")}, {"gain": 6, "delta_db": 3.0, "provenance": pv("b")}],
           "gain 11": [{"gain": 11, "delta_db": 4.0, "provenance": pv("a")}], "not a list": {"gain": 6}}
    ref = {k: bool(ear_delta_cfg(with_ed(v))[1]) for k, v in bad.items()}
    chk("(a) a valid declaration is accepted; every bad one refused", ok_cfg is not None and not e0 and all(ref.values()), ", ".join(f"{k} {'refused' if v else 'ACCEPTED'}" for k, v in ref.items()))
    c3, _ = ear_delta_cfg(with_ed([{"gain": 3, "delta_db": 6.0, "provenance": pv("a")}, {"gain": 6, "delta_db": 4.0, "provenance": pv("b")}, {"gain": 9, "delta_db": -1.0, "provenance": pv("c")}]))
    i2 = [ear_delta_at(ok_cfg, g_) for g_ in (5.9, 6, 7.5, 9, 9.1)]; i3 = [ear_delta_at(c3, g_) for g_ in np.linspace(3, 9, 61)]
    mono3 = all(a >= b - 1e-12 for a, b in zip(i3, i3[1:]))
    sf, _ = ear_delta_cfg({**base, "clip_character": {"gain_knob": "gain", "clip_calib": dict(base["clip_character"]["clip_calib"], ear_delta_scale={"from": 5})}}); f5 = ear_delta_fn({**base, "clip_character": {"gain_knob": "gain", "clip_calib": dict(base["clip_character"]["clip_calib"], ear_delta_scale={"from": 5})}}, {"gain": 6})[0]
    sp_ = {"positions": {"0": 0, "5": 0, "8": 0.7, "10": 1}}; fp = ear_delta_fn({**base, "clip_character": {"gain_knob": "gain", "clip_calib": dict(base["clip_character"]["clip_calib"], ear_delta_scale=sp_)}}, {"gain": 6})[0]
    badsc = [bool(ear_delta_cfg({**base, "clip_character": {"gain_knob": "gain", "clip_calib": dict(base["clip_character"]["clip_calib"], ear_delta_scale=x_)}})[1]) for x_ in ({"from": 10}, {"positions": {"0": 0, "10": 0.9}}, {"positions": {"0": 0, "5": 0.6, "7": 0.4, "10": 1}}, {"by": 2})]
    chk("(b2) ear_delta_scale: from 5 gives 0 at Clip 5, half at 7.5, all at 10; positions interpolate; bad scales refused",
        f5 and abs(f5(5)) < 1e-12 and abs(f5(7.5) - 2.0) < 1e-9 and abs(f5(10) - 4.0) < 1e-9 and fp and abs(fp(9) - 4 * 0.85) < 1e-9 and all(badsc),
        f"from 5 at 5/7.5/10: {[f5(v) for v in (5, 7.5, 10)] if f5 else None}; positions at 9: {fp(9) if fp else None}; refused {badsc}")
    chk("(b) two points linear (7.5: +1.5), three PCHIP monotone with no overshoot, None outside the range",
        i2[0] is None and i2[4] is None and abs(i2[2] - 1.5) < 1e-9 and abs(i2[1] - 4) < 1e-9 and abs(i2[3] + 1) < 1e-9 and mono3 and max(i3) <= 6 + 1e-9 and min(i3) >= -1 - 1e-9,
        f"2 points at 5.9/6/7.5/9/9.1: {i2}; 3 points: {min(i3):+.2f}..{max(i3):+.2f}, monotone {mono3}")
    hs = {"limit_frac": 1.0, "max_lu": 1.0, "pdl_floor_db": 0.4, "pdl_mean_floor_db": 0.2, "pdl_skip": [], "pdl_rule": "both", "pdl_mean_over": ["dis"], "pdl_positions": ["cab"], "clip_steps": [5, 10]}
    st = [("di1", None, "dis"), ("di2", None, "dis")]; pos = [("cab", {}, True)]; r0 = {(0, 0): (-20.0, 10.0), (1, 0): (-20.0, 12.0)}; W = {(0, 0): 0.3, (1, 0): 0.3}
    o = {(si, 0, v): (-20.0, r0[(si, 0)][1] + 4.0 * v / 10) for si in (0, 1) for v in (5, 10)}; ld = lambda a, b: a - b
    e_ = lambda d: (lambda v: d * v / 10, "[ear delta]")
    j0 = hold_set_judge(hs, st, pos, o, r0, W, ld); j4 = hold_set_judge(hs, st, pos, o, r0, W, ld, ear=e_(4.0)); j25 = hold_set_judge(hs, st, pos, o, r0, W, ld, ear=e_(2.5))
    o5 = dict(o); o5[(0, 0, 5)] = (-20.0, r0[(0, 0)][1] + 4.0); j5 = hold_set_judge(hs, st, pos, o5, r0, W, ld, ear=e_(4.0))
    chk("(c) the hold set: +4 dB at Clip 10 FAILs undeclared, PASSes with the +4 delta, FAILs with +2.5; Clip 5 is judged against half of it",
        bool(j0) and not j4 and bool(j25) and any("Clip 5" in m_ for m_ in j5) and not any("Clip 10" in m_ for m_ in j5), f"undeclared {len(j0)} failures; +4: {j4 or 'passes'}; +2.5: {j25[:1]}; Clip 5 at the full delta: {j5[:1]}")
    class EMock:
        def __init__(s_, ed=None):
            s_.s = {"knobs": ["gain", "middle", "master", "clip"], "gain_knobs": ["gain"], "level_knobs": ["master"], "base": {"gain": 5, "middle": 5, "master": 5, "clip": 0}, "fixed": {},
                    "knob_class": {"gain": "gain", "middle": "tone", "master": "level"}, "clip_character": {"knob": "clip", "gain_knob": "gain", "max_lu": 1.0, "symmetric_arg": {"sym": 1}, "exempt_pdl_db": 100.0},
                    "contexts": [{"name": "crunch", "role": "crunch", "knobs": {"gain": 6}}, {"name": "lead", "role": "lead", "knobs": {"gain": 8}}]}
            if ed is not None: s_.s["clip_character"]["clip_calib"] = {"ear_delta": ed}
        def render(s_, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            k = dict(s_.s["base"], **kn); x = np.asarray(x, float); G = 10 ** ((float(k["gain"]) - 5) / 10) * 4; c = float(k["clip"]) / 10
            eps = 0.0 if kn.get("sym") else 0.03; ys = np.tanh(G * x); y = (ys + c * eps * (ys ** 2 - np.mean(ys ** 2)))
            if float(k["gain"]) == 6 and c > 0:   # (Clip adds odd distortion at Gain 6 only, orthogonal to the signal so loudness holds: its pdl rises there,
                d3 = ys ** 3; d3 = d3 - ys * np.sum(d3 * ys) / max(np.sum(ys * ys), 1e-30); y = y - 0.6 * c * d3   # as the ear wants on Hanwell's B1)
            y = y / max(G, 1) * (10 ** (float(k["master"]) / 20 - 0.25))
            return np.stack([y, y], 1) if keep_channels else y
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    t_ = np.arange(int(1.5 * SR)) / SR
    def gnote(f): x = sum(np.sin(2 * np.pi * f * h * t_) / h ** 1.5 for h in range(1, 12)) * np.exp(-1.2 * t_) * np.minimum(1, t_ / 0.003); return 0.3 * x / np.abs(x).max()
    hn = globals()["clip_held_notes"]; globals()["clip_held_notes"] = lambda cc: [("held low note (test)", gnote(82.41), 82.41), ("held mid note (test)", gnote(139.0), 139.0)]
    def wide(m, mod=None):
        R_ = _QuietReport(); f_ = (mod or sys.modules[__name__]).t_clip_wide
        with contextlib.redirect_stdout(io.StringIO()): f_(m, R_, Pool(), False, guitar_di(seed=2))
        return R_.rows
    try:
        r_u = wide(EMock()); cr = [r for r in r_u if r["case"].startswith("crunch") and "(reported)" not in r["case"]]
        mds = [float(m_.group(1)) for r in cr for m_ in [re.search(r"apparent distortion ([+-][0-9.]+) dB at Clip 10 on average", r["detail"])] if m_]
        md = float(np.mean(mds)) if mds else float("nan")
        r_d = wide(EMock([{"gain": 6, "delta_db": round(md, 2), "provenance": pv("mock")}])); r_o = wide(EMock([{"gain": 6, "delta_db": round(md, 2) + 1.5, "provenance": pv("mock")}]))
        crd = [r for r in r_d if r["case"].startswith("crunch") and "(reported)" not in r["case"]]; ld_ = [r for r in r_d if r["case"].startswith("lead") and "(reported)" not in r["case"]]
        cro = [r for r in r_o if r["case"].startswith("crunch") and "(reported)" not in r["case"]]
        chk("(d) clip_wide: Clip harder at Gain 6 FAILs undeclared, PASSes with its measured delta (tagged), FAILs 1.5 dB off; Gain 8 untagged",
            bool(cr) and all(r["status"] == "FAIL" for r in cr) and np.isfinite(md) and bool(crd) and all(r["status"] != "FAIL" and r["detail"].startswith("[ear delta") for r in crd)
            and all(r["status"] == "FAIL" for r in cro) and ld_ and not any("[ear delta" in r["detail"] for r in ld_),
            f"undeclared: {len(cr)} crunch rows {[r['status'] for r in cr]}, mean pdl {md:+.2f} dB; declared {md:+.2f}: {[r['status'] for r in crd]} {crd[0]['detail'][:110] if crd else ''}; +1.5 off: {[r['status'] for r in cro]}; lead: {[r['status'] for r in ld_]}")
        def charc(ed):   # (f) clip_character's own pdl window at the Gain 6 context
            m = EMock(ed); m.s["clip_character"]["contexts"] = [{"name": "gain 6", "knobs": {"gain": 6}}]; R_ = _QuietReport()
            with contextlib.redirect_stdout(io.StringIO()): t_clip_character(m, R_, Pool(), True, guitar_di(seed=2))
            return [r for r in R_.rows if r["case"] == "gain 6"]
        cu = charc(None); cd_ = charc([{"gain": 6, "delta_db": round(md, 2), "provenance": pv("mock")}]); co = charc([{"gain": 6, "delta_db": round(md, 2) + 2.5, "provenance": pv("mock")}])
        pdlbad = lambda rows: any("apparent distortion moves" in r["detail"] for r in rows)
        chk("(f) clip_character's pdl window: FAILs undeclared, holds with the delta (tagged), FAILs 2.5 dB off (its window is one gain unit, at least 1 dB)",
            pdlbad(cu) and cd_ and not pdlbad(cd_) and cd_[0]["detail"].startswith("[ear delta") and pdlbad(co),
            f"undeclared: {[r['detail'][:90] for r in cu]}; declared: {[r['status'] + ' ' + r['detail'][:120] for r in cd_]}; +2.5 off: {pdlbad(co)}")
        old_suite = old_suite or os.path.join(os.path.dirname(os.path.abspath(__file__)), "work", "suite_versions", "amp_sanity_1c8c8767.py")
        if not os.path.exists(old_suite): chk("(e) bit-identical without the field", False, f"[not covered] the previous suite {old_suite} is not here")
        else:
            sp = importlib.util.spec_from_file_location("_ear_old", old_suite); OM = importlib.util.module_from_spec(sp); sp.loader.exec_module(OM)
            hn2 = OM.clip_held_notes; OM.clip_held_notes = globals()["clip_held_notes"]
            try: ro = wide(EMock(), OM)
            finally: OM.clip_held_notes = hn2
            rng = np.random.default_rng(4); same = 0
            for _ in range(50):
                oo = {(si, 0, v): (float(rng.normal(-20, 1)), float(rng.normal(r0[(si, 0)][1], 1))) for si in (0, 1) for v in (5, 10)}
                same += hold_set_judge(hs, st, pos, oo, r0, W, ld) == OM.hold_set_judge(hs, st, pos, oo, r0, W, ld)
            chk("(e) without the field: clip_wide's rows and 50 hold-set verdicts bit-identical to the previous suite", ro == r_u and same == 50, f"clip_wide rows identical {ro == r_u} ({len(r_u)}), hold set {same}/50")
    finally: globals()["clip_held_notes"] = hn
    n = sum(1 for r in res if not r)
    if verbose: print(f"ear_delta self-test: {len(res) - n} of {len(res)} pass")
    return n

def clip_wide_soft_selftest(verbose=True):
    """(2026-12-03, the lead's rule change) clip_wide's soft pick (the first DI 12 dB down) is judged on loudness only, cab on and off:
    on a mock whose Clip is good elsewhere (clip_wide_selftest's), one whose soft picks drop 2 LU at Clip 10 FAILs; one whose
    soft-pick pdl rises 2 dB or more with loudness held PASSes, its pdl change in the information. Returns the number of failures."""
    import contextlib, io
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    di = guitar_di(seed=2); spk = float(np.max(np.abs(di[:int(8 * SR)]))) * 10 ** (-12 / 20)
    class SMock:
        def __init__(s_, fault=None):
            s_.fault = fault
            s_.s = {"knobs": ["gain", "middle", "master", "clip"], "gain_knobs": ["gain"], "level_knobs": ["master"], "base": {"gain": 5, "middle": 5, "master": 5, "clip": 0}, "fixed": {},
                    "knob_class": {"gain": "gain", "middle": "tone", "master": "level"}, "clip_character": {"knob": "clip", "gain_knob": "gain", "max_lu": 1.0, "symmetric_arg": {"sym": 1}, "exempt_pdl_db": 100.0},
                    "contexts": [{"name": "crunch", "role": "crunch", "knobs": {"gain": 6}}, {"name": "lead", "role": "lead", "knobs": {"gain": 8}}]}
        def render(s_, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            k = dict(s_.s["base"], **kn); x = np.asarray(x, float); G = 10 ** ((float(k["gain"]) - 5) / 10) * 4; c = float(k["clip"]) / 10
            eps = 0.0 if kn.get("sym") else 0.03; ys = np.tanh(G * x); y = (ys + c * eps * (ys ** 2 - np.mean(ys ** 2))) / max(G, 1) * (10 ** (float(k["master"]) / 20 - 0.25))
            if s_.fault and c > 0 and abs(float(np.max(np.abs(x))) - spk) < 1e-9 * spk:   # (the soft pick, and its polarity flip; not its linear copy)
                if s_.fault == "softloud": y = y * 10 ** (-2 * c / 20)
                else:   # (a fixed-drive hard clip blended in, its RMS matched: dirtier, loudness held)
                    pk = float(np.max(np.abs(y))); yc = np.clip(y, -0.15 * pk, 0.15 * pk); yc *= np.sqrt(np.mean(y ** 2) / max(np.mean(yc ** 2), 1e-30)); y = (1 - c) * y + c * yc
            return np.stack([y, y], 1) if keep_channels else y
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    t_ = np.arange(int(1.5 * SR)) / SR
    def gnote(f): x = sum(np.sin(2 * np.pi * f * h * t_) / h ** 1.5 for h in range(1, 12)) * np.exp(-1.2 * t_) * np.minimum(1, t_ / 0.003); return 0.3 * x / np.abs(x).max()
    hn = globals()["clip_held_notes"]; globals()["clip_held_notes"] = lambda cc: [("held low note (test)", gnote(82.41), 82.41), ("held mid note (test)", gnote(139.0), 139.0)]
    out = {}
    try:
        for fl in ("softloud", "softpdl"):
            R_ = _QuietReport()
            with contextlib.redirect_stdout(io.StringIO()): t_clip_wide(SMock(fl), R_, Pool(), False, di)
            out[fl] = [r for r in R_.rows if "(reported)" not in r["case"] and r["case"] not in ("real DIs", "clip_margin + hold set")]   # (2026-12-07: the declaration row is clip_decl_selftest's)
    finally: globals()["clip_held_notes"] = hn
    sl = out["softloud"]; spd = out["softpdl"]
    lo_ok = bool(sl) and all(r["status"] == "FAIL" and "soft (-12 dB) (cab): loudness -2.0 LU" in r["detail"] and "soft (-12 dB) (cab off): loudness -2.0 LU" in r["detail"] for r in sl)
    chk("soft picks 2 LU quieter at Clip 10 FAIL (cab on and off)", lo_ok, "; ".join(f"{r['case']} {r['status']}: {r['detail'][:150]}" for r in sl)[:400])
    import re
    pds = [float(m_) for r in spd for m_ in re.findall(r"soft \(-12 dB\): pdl ([+-][0-9.]+) dB", r["detail"])]
    chk("soft-pick pdl up 2 dB or more with loudness held PASSes (pdl information only)", bool(spd) and all(r["status"] == "PASS" for r in spd) and bool(pds) and min(pds) >= 2.0,
        f"soft-pick pdl {', '.join(f'{v_:+.1f}' for v_ in pds)} dB; " + "; ".join(f"{r['case']} {r['status']}: {r['detail'][:120]}" for r in spd if r["status"] != "PASS")[:300])
    return fails

def tap_mask_selftest(verbose=True):
    """(2026-12-03, ruled) the tap's audible activity as the collapse and blocking masks (tap_active). Collapse: gaps where only the
    pedal's 20-60 Hz settling remains (25 Hz at -25 dB re the tap's peak: within 30 dB of the 20 Hz-high-passed tap, so the
    old mask counted it; K-weighted it is not) while one
    echo side rings are not playing: no FAIL; one channel dropping 40 dB while a note sounds FAILs. Blocking: the amp's output
    collapsing for 80 ms right after a loud pick while the note still sounds, quietly but audibly (-25 dB re the peak), FAILs.
    Returns the number of failures."""
    import tempfile, soundfile as sf
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    x = fuzz_signal(); n = len(x); t = np.arange(n) / SR
    notes = np.zeros(n); gaps = []
    for k in range(6):   # 0.5 s notes from 0.3 s, 100 ms gaps between them
        a0 = int((0.3 + 0.6 * k) * SR); a1 = a0 + int(0.5 * SR)
        if a1 > int(4.5 * SR): break
        tt = np.arange(a1 - a0) / SR; notes[a0:a1] = 0.3 * np.sin(2 * np.pi * 196 * tt) * np.exp(-tt * 2) * np.minimum(1, tt / 0.003) * np.minimum(1, (tt[-1] - tt) / 0.02)   # (a 20 ms damped end, as a real stop)
        gaps.append((a1, a1 + int(0.1 * SR)))
    rel_notes = np.zeros(n)
    for k in range(6):
        a0 = int((0.3 + 0.6 * k) * SR); a1 = a0 + int(0.5 * SR); tt = np.arange(a1 - a0) / SR
        rel_notes[a0:a1] = 0.3 * np.sin(2 * np.pi * 196 * tt) * np.exp(-tt * 2) * np.minimum(1, tt / 0.003) * np.clip((tt[-1] - tt) / 0.06, 0, 1) ** 2
    settle = np.zeros(n)
    for g0, g1 in gaps: settle[g0:g1] = 0.3 * 10 ** (-25 / 20) * np.sin(2 * np.pi * 25 * np.arange(g1 - g0) / SR)   # 25 Hz, 25 dB under the peak (the 20 Hz tap reads it within 30 dB; K-weighted it is not, and it is under the threshold of hearing)
    from scipy.signal import butter as _bt, sosfilt as _sf
    old_env = env_db(_sf(_bt(2, 20, "hp", fs=SR, output="sos"), notes + settle)); old_act = old_env > old_env.max() - 30
    old_counts = sum(bool(old_act[(g0 + g1) // 2 // FL]) for g0, g1 in gaps)
    class TMock:
        def __init__(s_, mode): s_.mode = mode; s_.s = {"knobs": ["drive"], "gain_knobs": ["drive"], "fx_knobs": [], "base": {"drive": 5}, "fixed": {}, "pedal_tap_arg": "pedal_tap", "mute_knobs": []}; s_.tmp = tempfile.mkdtemp(prefix="tapmask_")
        def render(s_, xx, kn, cab=True, sr=SR, keep_channels=False, **a):
            m = len(xx); k = dict(kn); tap = (notes + settle)[:m] if m == n else np.asarray(xx, float); L = 0.8 * tap.copy(); Rr = 0.8 * tap.copy()
            if m == n and s_.mode == "echo_gap":   # one echo side rings through the gaps, the other is silent there
                for g0, g1 in gaps: L[g0:g1] = 10 ** (-43 / 20) * np.sin(2 * np.pi * 330 * np.arange(g1 - g0) / sr); Rr[g0:g1] = 10 ** (-92 / 20)
            if m == n and s_.mode == "drop":
                a0 = int(0.3 * SR) + int(0.1 * SR); Rr[a0:a0 + int(0.3 * SR)] *= 1e-2
            if m == n and s_.mode == "block":   # a loud pick, then the note sustains at -25 dB re the peak; the output collapses 80 ms after it
                tap = tap.copy(); a0 = int(2.0 * SR); tt = np.arange(int(0.6 * SR)) / SR
                tap[a0:a0 + len(tt)] = 0.3 * np.sin(2 * np.pi * 196 * tt) * np.where(tt < 0.03, 1.0, 10 ** (-25 / 20)); L = 0.8 * tap.copy(); Rr = L.copy()
                L[a0 + int(0.04 * SR):a0 + int(0.12 * SR)] *= 1e-3; Rr[a0 + int(0.04 * SR):a0 + int(0.12 * SR)] *= 1e-3
            if m == n and s_.mode == "release_echo":   # notes released over 60 ms; the dry releases faster (3:1, as the circuit's), one echo side rings through it
                tap = rel_notes.copy(); env = np.sqrt(np.convolve(tap ** 2, np.ones(480) / 480, "same")) + 1e-9
                L = 0.8 * tap * (env / env.max()) ** 2; Rr = L.copy()
                for k_ in range(6):
                    e0 = int((0.3 + 0.6 * k_ + 0.5) * SR) - int(0.03 * SR); e1 = e0 + int(0.09 * SR); L[e0:e1] += 10 ** (-43 / 20) * np.sin(2 * np.pi * 330 * np.arange(e1 - e0) / sr)
            if m == n and s_.mode == "expand":   # 3:1 downward expansion on notes released over 60 ms (the tap falling fast): the output falls 3x the tap's dB
                tap = rel_notes.copy(); env = np.sqrt(np.convolve(tap ** 2, np.ones(480) / 480, "same")) + 1e-9; L = 0.8 * tap * (env / env.max()) ** 2; Rr = L.copy()
            if k.get("pedal_tap"): sf.write(k["pedal_tap"], np.stack([tap, tap], 1).astype(np.float32), SR, subtype="FLOAT")
            y = np.stack([L, Rr], 1); return y if keep_channels else y.mean(1)
    col = lambda b: [m_ for m_ in b if "collapses" in m_]; blk = lambda b: [m_ for m_ in b if "blocking" in m_]
    g = col(fuzz_one(TMock("echo_gap"), {}, x, {})[0]); d = col(fuzz_one(TMock("drop"), {}, x, {})[0]); bl = blk(fuzz_one(TMock("block"), {}, x, {})[0])
    ex_ = blk(fuzz_one(TMock("expand"), {}, x, {})[0]); re_ = col(fuzz_one(TMock("release_echo"), {}, x, {})[0])
    chk("collapse: gaps with only the 20-60 Hz settling are not playing (no FAIL; the old 20 Hz-tap mask counted them)", not g and old_counts == len(gaps), ("; ".join(g) or "no collapse") + f" ({old_counts} of {len(gaps)} gaps active under the old mask)")
    chk("collapse: one channel dropping 40 dB while a note sounds FAILs", bool(d), "; ".join(d) or "no collapse?")
    chk("blocking: the output collapsing after a loud pick while the note sounds quietly but audibly FAILs", bool(bl), "; ".join(bl) or "no blocking?")
    chk("collapse: one echo side ringing as the notes release (the dry releasing 3:1 on both sides) passes (audible frames alone: 4.1 %, a FAIL)", not re_, "; ".join(re_) or "no collapse")
    chk("blocking: 3:1 expansion at note releases (the tap falling fast) passes: releases are not blocking (all audible frames: 30 ms, a FAIL)", not ex_, "; ".join(ex_) or "no blocking")
    return fails

def knob_names_selftest(verbose=True):
    """(2026-12-03) Amp.render's knob names: a typo raises; cab=0 as a knob (the cab switch, a render keyword) raises; a declared
    knob, its automation move and a declared render_args name pass. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    sp = {"name": "mock", "knobs": ["gain"], "base": {"gain": 5}, "cab_on": {"cab": 1}, "cab_off": {"cab": 0}, "io": "f32", "render_args": ["involts"]}
    def raises(kn):
        try: Amp(sp, "/usr/bin/true").args(kn); return None
        except ValueError as e: return str(e)
    r1, r2, r3 = raises({"gian": 7}), raises({"cab": 0}), raises({"gain": 7, "gain@1.0": 3, "involts": 1.2})
    chk("an unknown knob raises", bool(r1), r1 or "rendered silently")
    chk("cab=0 as a knob raises (the cab switch is a render keyword)", bool(r2), r2 or "rendered silently")
    chk("declared knobs, moves and render_args pass", r3 is None, r3 or "ok")
    h1 = heard_output({"cab_on": {"output": 0}, "cab_off": {"output": 1}}, {"output": 1}); h2 = heard_output({"cab_on": {"cab": 1}, "cab_off": {"cab": 0}}, {"cab": False, "master": 3})
    chk("heard_outputs: an entry equal to cab_off, or saying cab false, renders with cab=False", h1[1:] == ({}, False) and h2[1:] == ({"master": 3}, False), f"{h1}; {h2}")
    return fails

def cab_switch_selftest(verbose=True):
    """(2026-12-04) spec cab_switch, the speaker-out switch (Clay's 4-position cabmode: Line / Cab / Mic (classic) / Mic (SM57); a
    plain key string is the 2-position case). Amp.args: the declared param set as a knob wins over cab_on and moves; another cab
    key, or the param undeclared, raises. switches moves between every ordered pair of positions at every context and clicks
    makes one random position change at every tenth random setting: a mock whose position change steps the gain with a 1 ms
    switching transient FAILs every pair and the clicks' changes; the same with a 30 ms glide PASSes. [not covered]: a switches
    entry on an undeclared cab key, and a malformed cab_switch (its param not a cab_on / cab_off key; cab_on's value not a
    position). Returns the number of failures."""
    import contextlib, io
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    P4 = {"Line": 0, "Cab": 1, "Mic (classic)": 2, "Mic (SM57)": 3}; CS4 = {"param": "cabmode", "positions": P4}
    sp = {"name": "mock", "knobs": ["gain"], "base": {"gain": 5}, "cab_on": {"cabmode": 2, "output": 0}, "cab_off": {"cabmode": 0, "output": 1}, "io": "f32", "cab_switch": CS4}
    def args(spec, kn, cab=True):
        try: return Amp(spec, "/usr/bin/true").args(kn, cab)
        except ValueError as e: return "raised: " + str(e)[:60]
    a1 = args(sp, {"cabmode": 3, "cabmode@1.0": 1}); a2 = args(sp, {"gain": 6}); a3 = args(sp, {"output": 1}); a4 = args(dict(sp, cab_switch=None), {"cabmode": 3})
    b1 = args({"name": "m2", "knobs": [], "base": {}, "cab_on": {"cab": 1}, "cab_off": {"cab": 0}, "io": "f32", "cab_switch": "cab"}, {"cab": 0, "cab@1.0": 1})
    chk("cab_switch: the param set as a knob wins over cab_on, and it moves (4 positions; and the 2-position key)", isinstance(a1, list) and "cabmode=3" in a1 and "cabmode@1.0=1" in a1 and "cabmode=2" not in a1 and "output=0" in a1
        and isinstance(b1, list) and "cab=0" in b1 and "cab=1" not in b1, f"{a1}; {b1}")
    chk("cab_switch: unset, cab_on still applies", isinstance(a2, list) and "cabmode=2" in a2, str(a2))
    chk("another cab key as a knob raises; the param undeclared raises", str(a3).startswith("raised") and str(a4).startswith("raised"), f"{a3}; {a4}")
    G = {0: 1.0, 1: 0.7, 2: 0.5, 3: 0.35}
    class CMock:
        def __init__(s_, glide, cs=CS4, entries=()):
            s_.glide = glide; s_.s = {"knobs": ["gain"], "gain_knobs": ["gain"], "base": {"gain": 5}, "fixed": {}, "automation": True, "cab_on": {"cabmode": 2}, "cab_off": {"cabmode": 0},
                                      "contexts": [{"name": "base", "knobs": {}}, {"name": "ctx2", "knobs": {}}], "switches": list(entries)}
            if cs is not None: s_.s["cab_switch"] = cs
        def render(s_, x, kn, cab=True, keep_channels=False, **a):
            x = np.asarray(x, float); n = len(x); a0 = int(kn.get("cabmode", 2 if cab else 0)); a1_ = int(kn.get("cabmode@1.0", a0)); t0 = int(1.0 * SR) + 37   # (off the chords' zero crossing at 1.0 s)
            gg = np.full(n, G[a0])
            if s_.glide: L = int(0.03 * SR); gg[t0:t0 + L] = np.linspace(G[a0], G[a1_], L); gg[t0 + L:] = G[a1_]
            else: gg[t0:] = G[a1_]
            y = x * gg
            if not s_.glide and a1_ != a0: L = int(0.001 * SR); y[t0:t0 + L] += 0.05 * np.exp(-np.arange(L) / (0.0002 * SR))   # (the step's switching transient: a click whatever the phase)
            return np.stack([y, y], 1) if keep_channels else y
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    def rows(m, fn):
        R_ = _QuietReport()
        with contextlib.redirect_stdout(io.StringIO()): fn(m, R_, Pool(), True)
        return R_.rows
    sw_step, sw_glide = rows(CMock(False), t_switches), rows(CMock(True), t_switches)
    pairs = {r["case"].rsplit(" (", 1)[0] for r in sw_step}
    chk("switches: every ordered pair of the 4 positions at every context; a stepped change FAILs each, a glide PASSes each", len(sw_step) == 24 and len(pairs) == 12 and all(r["status"] == "FAIL" for r in sw_step)
        and len(sw_glide) == 24 and all(r["status"] == "PASS" for r in sw_glide), f"step {sum(r['status'] == 'FAIL' for r in sw_step)}/{len(sw_step)} FAIL over {len(pairs)} pairs (e.g. {sw_step[0]['case'] if sw_step else '-'}); glide {sum(r['status'] == 'PASS' for r in sw_glide)}/{len(sw_glide)} PASS")
    cl_step, cl_glide = rows(CMock(False), t_clicks), rows(CMock(True), t_clicks)
    cs_ = [r for r in cl_step if r["case"].startswith("cabmode ")]
    chk("clicks: one random position change at every tenth setting; the step FAILs them, the glide PASSes", len(cs_) == 4 and all(r["status"] == "FAIL" for r in cs_) and all(r["status"] == "PASS" for r in cl_glide) and "44 knob moves" in [r["case"] for r in cl_glide],
        f"step: {[r['case'] for r in cs_]}; glide: {[r['case'] + ' ' + r['status'] for r in cl_glide]}")
    s2 = rows(CMock(False, cs="cabmode"), t_switches)
    chk("the 2-position key string: both directions at every context", len(s2) == 4 and all(r["status"] == "FAIL" for r in s2), "; ".join(r["case"] for r in s2))
    und = rows(CMock(True, cs=None, entries=[{"knob": "cabmode", "from": 2, "to": 0}]), t_switches)
    bad1 = rows(CMock(True, cs={"param": "speaker", "positions": P4}), t_switches); bad2 = rows(CMock(True, cs={"param": "cabmode", "positions": {"Line": 0, "Cab": 1}}), t_clicks)
    nc = lambda rr: [r for r in rr if "not covered" in r["detail"]]
    chk("[not covered]: a switches entry on an undeclared cab key; cab_switch's param not a cab key; cab_on's value not a position", len(und) == 1 and und[0]["status"] == "FAIL" and "not covered" in und[0]["detail"]
        and len(nc(bad1)) == 1 and nc(bad1)[0]["status"] == "FAIL" and len(nc(bad2)) == 1 and nc(bad2)[0]["status"] == "FAIL", f"{und[0]['detail'][:60] if und else '-'} | {nc(bad1)[0]['detail'][:70] if nc(bad1) else '-'} | {nc(bad2)[0]['detail'][:90] if nc(bad2) else '-'}")
    return fails

def touch_clip_selftest(verbose=True):
    """(2026-12-06, the lead's ruling) touch is gated at Clip 0: on a mock whose Clip > 0 hard-clips soft notes at a fixed level
    (soft-picking distortion over the ceiling) and is clean at Clip 0, a touch row at Clip 10 is information (PASS), with a gated
    "<row> at Clip 0" companion added when no row has those settings, or pointing at the row that has them; with a ceiling the
    Clip 0 settings miss too, the companion FAILs (no lost coverage). A factory preset at Clip 10 is judged on touch at Clip 0
    (its own in the detail). The knob-name check accepts the spec's stereo_input argument and the renderer's own preset
    parameters (extra_names) and still raises on a typo. Returns the number of failures."""
    import contextlib, io, tempfile, stat
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class TMock:
        def __init__(s_, ceil, cli=None):
            s_.cli = cli; s_.s = {"knobs": ["gain", "clip"], "gain_knobs": ["gain"], "base": {"gain": 5, "clip": 0}, "fixed": {}, "soft_thd_max_db": ceil, "presets_cli": bool(cli),
                                  "clip_character": {"knob": "clip"}, "touch_contexts": [{"name": "hot clip", "knobs": {"gain": 10, "clip": 10}}, {"name": "mid clip", "knobs": {"gain": 7, "clip": 10}}]}
        def render(s_, x, kn, cab=True, keep_channels=False, **a):
            k = dict(s_.s["base"], **kn); x = np.asarray(x, float); g = 4 * 10 ** ((float(k["gain"]) - 5) / 20); c = float(k["clip"]) / 10
            y = np.tanh(g * x) / g; y = (1 - c) * y + c * np.clip(x, -0.01, 0.01)
            return np.stack([y, y], 1) if keep_channels else y
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    def rows(m, fn, *a):
        R_ = _QuietReport()
        with contextlib.redirect_stdout(io.StringIO()): fn(m, R_, Pool(), True, *a)
        return {r["case"]: r for r in R_.rows}
    r = rows(TMock(-20.0), t_touch)
    ih, im, cm = r.get("hot clip (information: Clip > 0)"), r.get("mid clip (information: Clip > 0)"), r.get("mid clip at Clip 0")
    chk("touch: Clip 10 rows are information (PASS); a gated Clip 0 companion is added, or the existing row with those settings named", bool(ih and im and cm) and ih["status"] == "PASS" and im["status"] == "PASS" and cm["status"] == "PASS"
        and "'gain=10'" in ih["detail"] and "hot clip at Clip 0" not in r, f"{sorted(r)}; hot clip -> {ih['detail'][-120:] if ih else '-'}")
    r2 = rows(TMock(-60.0), t_touch); c2 = r2.get("mid clip at Clip 0")
    chk("touch: the Clip 0 companion is gated (a ceiling it misses FAILs it)", bool(c2) and c2["status"] == "FAIL" and r2.get("mid clip (information: Clip > 0)", {}).get("status") == "PASS", c2["detail"][:120] if c2 else "no row")
    d = tempfile.mkdtemp(prefix="tclip_"); cli = os.path.join(d, "amp_cli")
    open(cli, "w").write("#!/bin/sh\necho '[{\"name\": \"P clip\", \"knobs\": {\"gain\": 7, \"clip\": 10, \"output\": 0}}]'\n"); os.chmod(cli, os.stat(cli).st_mode | stat.S_IEXEC)
    rp = rows(TMock(-20.0, cli), t_presets, guitar_di(seed=2)).get("P clip")
    chk("presets: a preset at Clip 10 is judged on touch at Clip 0 (its own in the detail)", bool(rp) and rp["status"] == "PASS" and "at its Clip (information)" in rp["detail"], (rp["detail"][:200] if rp else "no row"))
    sp = {"name": "m", "knobs": ["gain"], "base": {"gain": 5}, "cab_on": {}, "cab_off": {}, "io": "f32", "stereo_input": {"arg": "stereo_in=1"}}
    def args(spec, kn, extra=None):
        a_ = Amp(spec, "/usr/bin/true")
        if extra: a_.extra_names = extra
        try: return a_.args(kn)
        except ValueError as e: return "raised: " + str(e)[:50]
    n1, n2, n3, n4 = args(sp, {"stereo_in": "1"}), args(sp, {"output": 0}, {"output"}), args(sp, {"output": 0}), args(sp, {"gian": 3}, {"output"})
    chk("names: stereo_input's argument and the renderer's preset parameters pass; undeclared and typos raise", isinstance(n1, list) and isinstance(n2, list) and str(n3).startswith("raised") and str(n4).startswith("raised"), f"{n1}; {n2}; {n3}; {n4}")
    return fails

def touch_reference_selftest(verbose=True):
    """(2026-12-22) touch with soft_thd_reference: a row over the spec's ceiling but no dirtier than the reference passes; dirtier
    than both FAILs; the reference is interpolated linearly; outside its grid, or with another knob off the base, the ceiling
    judges alone; the clean-up floor is untouched. Returns the number of failures."""
    import contextlib, io
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class RMock:
        def __init__(s_):
            row = lambda n, v, t=5: {"name": n, "knobs": {"volume": v, "tone": t}}
            s_.s = {"knobs": ["volume", "tone"], "gain_knobs": [], "base": {"volume": 5, "tone": 5}, "fixed": {}, "soft_thd_max_db": -10.0,
                    "soft_thd_reference": {"source": "mock", "knobs": ["volume"], "grid": {"volume": [6, 10]}, "soft_db": [-7.0, -3.0]},
                    "touch_contexts": [row("under", 8), row("dirtier", 6), row("outside", 4), row("off base", 8, 9), row("no clean-up", 9)]}
        def render(s_, x, kn, cab=True, keep_channels=False, **a):
            k = dict(s_.s["base"], **kn); x = np.asarray(x, float); A_ = np.abs(x).max()
            # (a second harmonic at this many dB at 0.03, rising with the level, except at volume 9: no clean-up)
            db_ = {(8, 5): -6, (6, 5): -6, (4, 5): -8, (8, 9): -8, (9, 5): -6}.get((k["volume"], k["tone"]), -30)
            r = 10 ** (db_ / 20) * (1.0 if k["volume"] == 9 else A_ / 0.03); ph = x / (A_ + 1e-30)
            y = x + r * A_ * (1 - 2 * ph ** 2)
            return np.stack([y, y], 1) if keep_channels else y
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    m = RMock()
    R_ = _QuietReport()
    with contextlib.redirect_stdout(io.StringIO()): t_touch(m, R_, Pool(), True)
    r = {q["case"]: q for q in R_.rows}; say = lambda n: f"{r[n]['status']}: {r[n]['detail']}"
    chk("over the ceiling, no dirtier than the reference (interpolated: -5 at volume 8): PASS", r["under"]["status"] == "PASS" and "ceiling -5.0: the reference" in r["under"]["detail"], say("under"))
    chk("dirtier than the ceiling and the reference (-7 at volume 6): FAIL", r["dirtier"]["status"] == "FAIL", say("dirtier"))
    chk("outside the grid the ceiling judges: FAIL", r["outside"]["status"] == "FAIL" and "outside the reference's grid" in r["outside"]["detail"], say("outside"))
    chk("another knob off the base: the ceiling judges: FAIL", r["off base"]["status"] == "FAIL" and "off the reference's settings" in r["off base"]["detail"], say("off base"))
    chk("the clean-up floor is untouched: FAIL", r["no clean-up"]["status"] == "FAIL", say("no clean-up"))
    return fails

def clip_ceiling_selftest(verbose=True, which=("wide", "char")):
    """(2026-12-06, the lead's rulings) clip_ceiling and the HOLD-LEGAL ceiling, on mocks whose Clip adds an allpass (phase
    only: audible at the full effect, loudness and pdl held) scaled by Clip x the cap (the renderer's test-only clip_cap; shipped cap 0, so Clip is inert as
    shipped): (a) the hold allows the audible cap (no coupling): FAIL "audible at the hold-legal ceiling but not at the shipped cap";
    (b) the hold breaks before audibility (the level rises 30 dB per unit of the cap's effect): the bisected hold-legal ceiling
    leaves Clip inert, WARN "[inert at the ceiling]" naming that cap, never PASS; (c) inert even at the full ceiling (1e-4): WARN;
    (d) a hold failure at the shipped cap still FAILs; (e) a renderer that ignores the argument, and a clip_ceiling without
    'shipped': [not covered], nothing waived; (f) without clip_ceiling, today's FAIL; the template formats (Rindu's clip_cap=2.0,1.0
    at the ceiling, 1.5,0.5 shipped) and is a known name. Returns the number of failures."""
    import contextlib, io
    from scipy.signal import lfilter, butter, sosfilt
    import re
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    rs = {"clip_ceiling": {"arg": "clip_cap={pedal_out},{pedal_in}", "pedal_out": 2.0, "pedal_in": 1.0, "shipped": {"pedal_out": 1.5, "pedal_in": 0.5}}}
    at, span, err = clip_ceiling_cfg(rs); bad_ = clip_ceiling_cfg({"clip_ceiling": {"arg": "clip_cap={pedal_out}", "pedal_out": 2.0}})
    lf = {"clip_ceiling": {"arg": "clip_cap={pedal_out},{pedal_in}", "lift_arg": "clip_lift={pedal_out},{pedal_in},{t}", "pedal_out": 2.0, "pedal_in": 1.0, "shipped": "taper", "taper_min": {"pedal_out": 1.651, "pedal_in": 0.382}, "_note": "a note"}}
    lat, lspan, lerr = clip_ceiling_cfg(lf); nl = spec_arg_names(lf)
    chk("the taper form (Rindu): lift_arg carries t, the span is the widest ceiling - taper_min, both names known", lat and lat(0.0) == {"clip_lift": "2.0,1.0,0.0"} and lat(0.5) == {"clip_lift": "2.0,1.0,0.5"} and abs(lspan - 0.618) < 1e-9
        and lerr is None and "clip_lift" in nl and "clip_cap" in nl, f"{lat(0.5) if lat else lerr}, span {lspan}")
    chk("the template formats from the caps (ceiling, shipped, between) and is a known name; no 'shipped' is an error", at and at(1.0) == {"clip_cap": "2.0,1.0"} and at(0.0) == {"clip_cap": "1.5,0.5"} and at(0.5) == {"clip_cap": "1.75,0.75"}
        and span == 0.5 and err is None and bad_[2] and "clip_cap" in spec_arg_names(rs), f"{at(1.0) if at else '-'}, {at(0.0) if at else '-'}, span {span}; no shipped: {bad_[2]}")
    class KMock:
        def __init__(s_, ceil, fault=None, shipped=True):
            s_.fault = fault
            s_.s = {"knobs": ["gain", "middle", "master", "clip"], "gain_knobs": ["gain"], "level_knobs": ["master"], "base": {"gain": 5, "middle": 5, "master": 5, "clip": 0}, "fixed": {},
                    "knob_class": {"gain": "gain", "middle": "tone", "master": "level"},
                    "clip_character": {"knob": "clip", "gain_knob": "gain", "max_lu": 1.0, "symmetric_arg": {"sym": 1}, "exempt_pdl_db": -100.0, "contexts": [{"name": "ctx", "knobs": {"gain": 6}}],
                                       "clean_hd_max_db": -200.0, "clean_hd_full_db": -199.0, "clean_hd_max_db_ci": -200.0, "clean_hd_full_db_ci": -199.0, "min_descriptors": 0},
                    "contexts": [{"name": "crunch", "role": "crunch", "knobs": {"gain": 6}}, {"name": "lead", "role": "lead", "knobs": {"gain": 8}}]}
            if ceil is not None: s_.s["clip_ceiling"] = dict({"arg": "clip_cap={cap}", "cap": ceil}, **({"shipped": {"cap": 0.0}} if shipped else {}))
        def render(s_, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            k = dict(s_.s["base"], **kn); x = np.asarray(x, float); G = 10 ** ((float(k["gain"]) - 5) / 10) * 4; c = float(k["clip"]) / 10
            cap = 0.0 if s_.fault == "ignore" else float(k.get("clip_cap", 0.0)); m = min(1.0, c * cap)
            y = np.tanh(G * x) / max(G, 1)
            if m > 0 and s_.fault == "shelf":   # (the first mock, kept as case 1: a treble shelf, RMS matched; audible at m 1 (R 0.978) but by then +1.0 LU and +0.6 dB pdl: clip_wide's pdl hold (0.4 each) breaks first)
                y2 = y + m * 1.5 * sosfilt(butter(2, 3000, "hp", fs=sr, output="sos"), y); y = y2 * np.sqrt(np.mean(y ** 2) / max(np.mean(y2 ** 2), 1e-30))
            elif m > 0:   # (a second-order allpass at 800 Hz, pole radius 0.9 m: audible at m 1 (R 0.957), not at 0.3 (0.990); loudness and pdl unmoved)
                w0 = 2 * np.pi * 800 / sr; r_ = 0.9 * m; a1, a2 = -2 * r_ * np.cos(w0), r_ * r_; y = lfilter([a2, a1, 1.0], [1.0, a1, a2], y)
                if s_.fault == "couple": y = y * 10 ** (30 * m / 20)
            y = y * 10 ** (float(k["master"]) / 20 - 0.25)
            if s_.fault == "loud": y = y * 10 ** (3 * c / 20)
            return np.stack([y, y], 1) if keep_channels else y
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    t_ = np.arange(int(1.5 * SR)) / SR
    def gnote(f): x = sum(np.sin(2 * np.pi * f * h * t_) / h ** 1.5 for h in range(1, 12)) * np.exp(-1.2 * t_) * np.minimum(1, t_ / 0.003); return 0.3 * x / np.abs(x).max()
    hn = globals()["clip_held_notes"]; globals()["clip_held_notes"] = lambda cc: [("held low note (test)", gnote(82.41), 82.41)]
    from concurrent.futures import ThreadPoolExecutor
    def wide(m):
        R_ = _QuietReport()
        with contextlib.redirect_stdout(io.StringIO()): t_clip_wide(m, R_, Pool(), True, guitar_di(seed=2))
        return R_.rows
    def char(m):
        R_ = _QuietReport()
        with ThreadPoolExecutor(2) as pool, contextlib.redirect_stdout(io.StringIO()): t_clip_character(m, R_, pool, True, guitar_di(seed=2))
        return R_.rows
    mocks = {"legal": KMock(1.0), "shelf": KMock(1.0, "shelf"), "couple": KMock(1.0, "couple"), "inert": KMock(1e-4), "loud": KMock(1e-4, "loud"), "ignore": KMock(1.0, "ignore"), "noship": KMock(1.0, shipped=False), "none": KMock(None)}
    out = {}
    try:
        for nm, m in mocks.items():
            out[nm] = (wide(m) if "wide" in which else [], char(m) if ("char" in which and nm in ("legal", "couple", "inert")) else [])
    finally: globals()["clip_held_notes"] = hn
    CTX = ("crunch, middle 0", "crunch, middle 10", "lead, middle 0", "lead, middle 10")
    W = lambda nm: [r for r in out[nm][0] if r["case"] in CTX]
    C = lambda nm: [r for r in out[nm][1] if r["case"] == "ctx"]
    st = lambda rr: [r["status"] for r in rr]
    def caps(r):   # the hold-legal cap the row prints (clip_cap=...)
        return [float(v) for v in re.findall(r"hold-legal ceiling[^0-9]*clip_cap=([0-9.]+)", r["detail"])]
    sw = W("shelf")
    chk("(1) audible only past a hold break (the shelf mock, clip_wide: its pdl hold breaks first): WARN, the bisected cap printed below the ceiling", bool(sw) and all(r["status"] == "WARN" and "[inert at the ceiling]" in r["detail"]
        and "(above it" in r["detail"] and caps(r) and max(caps(r)) < 1.0 for r in sw), f"{st(sw)}; caps {[caps(r) for r in sw]}")
    for nm, want, txt, title in (("legal", "FAIL", "audible at margin x hold-legal ceiling but not at the shipped cap", "(2) audible within the hold (the allpass; no margin declared: 1): FAIL"),
                                 ("couple", "WARN", "[inert at the ceiling]", "(1') audible only past a hold break (the allpass with its level rising 30 dB per unit), both checks: WARN, the bisected cap below the ceiling"),
                                 ("inert", "WARN", "[inert at the ceiling]", "(3) inert everywhere (1e-4 at the full ceiling): WARN")):
        rw, rc = W(nm), C(nm); rows_ = rw + rc
        extra = (all("hold-legal ceiling" in r["detail"] and ("(above it" in r["detail"]) and caps(r) and max(caps(r)) < 1.0 for r in rows_) if nm == "couple" else
                 all("(the full clip_ceiling)" in r["detail"] or "the full clip_ceiling" in r["detail"] for r in rows_) if nm == "inert" else True)
        hl_ = lambda r: r["detail"][r["detail"].rfind("hold-legal ceiling") - 10:][:110]
        chk(title, bool(rows_) and all(r["status"] == want and txt in r["detail"] for r in rows_) and extra and ("wide" not in which or bool(rw)) and ("char" not in which or bool(rc)),
            f"wide {st(rw)}, char {st(rc)}; caps {[caps(r) for r in rows_]}: {hl_(rows_[0]) if rows_ else '-'}")
    if "wide" in which:
        lw = W("loud")
        chk("(d) a hold failure at the shipped cap still FAILs where Clip is inert", bool(lw) and all(r["status"] == "FAIL" and "loudness" in r["detail"] and "[inert at the ceiling]" not in r["detail"] for r in lw), f"{st(lw)}")
        gi = [r for r in out["ignore"][0] if r["case"] == "clip_ceiling"]; gn = [r for r in out["noship"][0] if r["case"] == "clip_ceiling"]
        chk("(e) the argument ignored, or no 'shipped': [not covered] FAIL and nothing waived", bool(gi) and bool(gn) and all(r["status"] == "FAIL" and "not covered" in r["detail"] for r in gi + gn)
            and all(r["status"] == "FAIL" for r in W("ignore") + W("noship")), f"{gi[0]['detail'][:90] if gi else '-'} | {gn[0]['detail'][:90] if gn else '-'}")
        chk("(f) no clip_ceiling: today's FAIL", bool(W("none")) and all(r["status"] == "FAIL" and "inert at the" not in r["detail"] for r in W("none")), f"{st(W('none'))}")
    return fails

def clip_holdset_selftest(verbose=True, which=("wide", "char")):
    """(2026-12-07, the lead's rulings) the hold-legal ceiling under the amp's declared hold set (clip_ceiling.hold_set) and the
    design margin (clip_ceiling.clip_margin), on mocks whose Clip switches a strong allpass in once Clip x the cap reaches 0.5 (so
    audibility is a step: inert below cap 0.5, audible at Clip 10 from there; shipped cap 0):
      (H) the cap procedure's held-note hold binds below the old stimulus set's ceiling: the held note's level rises 0.95 dB x
          min(1, m / 0.3), under the 1 LU each check's own hold allows (so the old ceiling is the full 1.0 and the row FAILs), over
          the procedure's 0.9 of it (limit_frac) from cap 0.284: with the hold set declared the ceiling is bisected to 0.28, Clip is
          inert there and at 0.85 of it: WARN [inert at the ceiling], the binding held note named; without it, FAIL (not caught);
      (M) the margin: every render +3 dB once m passes 0.55 (each check's own loudness hold breaks): the ceiling bisects to 0.53,
          audible there, not at 0.85 x 0.53 = 0.45: WARN [within the design margin], never FAIL; the same mock with no margin
          declared (1, the strictest, its own [not covered] WARN row) or margin 0.95 (0.505) FAILs "audible at margin x hold-legal
          ceiling"; R is printed at the cap, at margin x ceiling and at the ceiling;
      (V) hold_set and clip_margin validation: unknown stimuli or positions, a margin outside (0, 1] are errors; Rindu's form (the
          four cabmode positions, Line's bright band) normalises; the ray formats absolute caps (margin x ceiling is a cap).
    Two clip_character contexts: the second runs after the first's ceiling search and margin step (99209810 shadowed the held chord
    there and crashed the next context on real amps). Returns the number of failures."""
    import contextlib, io, re
    from scipy.signal import lfilter
    from concurrent.futures import ThreadPoolExecutor
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    # (V) validation
    rj = {"cab_switch": {"param": "cabmode", "positions": {"Line": 0, "Cab": 1, "Mic (classic)": 2, "Mic (SM57)": 3}}, "cab_on": {"cabmode": 2}, "cab_off": {"cabmode": 0},
          "clip_character": {"gain_knob": "volume"},
          "clip_ceiling": {"arg": "clip_cap={pedal_out},{pedal_in}", "pedal_out": 4.0, "pedal_in": 4.0, "clip_margin": 0.85,
                           "hold_set": {"stimuli": ["dis", "held_notes", "held_chord", "soft_picks"], "loudness_band": {"Line": {"highpass": [60, 2], "lowpass": [8000, 4]}},
                                        "pdl_positions": ["Cab", "Mic (classic)", "Mic (SM57)"], "limit_frac": 0.9}}}
    hs, he = hold_set_cfg(rj); ray, cm = clip_ceiling_ray(rj); mg = clip_margin_cfg(rj)
    def err(mod):
        import copy; s_ = copy.deepcopy(rj); mod(s_); return hold_set_cfg(s_)[1] or clip_margin_cfg(s_)[1]
    e1 = err(lambda s_: s_["clip_ceiling"]["hold_set"].update(stimuli=["held_note"])); e2 = err(lambda s_: s_["clip_ceiling"]["hold_set"].update(positions=["Mic"]))
    e3 = err(lambda s_: s_["clip_ceiling"].update(clip_margin=1.2)); e4 = err(lambda s_: s_["clip_ceiling"]["hold_set"].update(limit_frac=0))
    chk("(V) Rindu's hold set normalises (four positions, Line's band, pdl at three, 0.9 of each limit); the ray gives absolute caps; margin 0.85",
        he is None and hs["positions"] == ["Line", "Cab", "Mic (classic)", "Mic (SM57)"] and hs["clip_steps"] == [5.0, 10.0] and hs["limit_frac"] == 0.9 and hs["_param"] == "cabmode"
        and ray(1.0) == {"clip_cap": "4.0,4.0"} and ray(0.85 * 0.84) == {"clip_cap": "2.856,2.856"} and cm == 4.0 and mg == (0.85, None, False), f"{he}; {ray(1.0)}; {ray(0.714)}; {mg}")
    chk("(V) unknown stimulus, unknown position, margin 1.2, limit_frac 0: errors", all((e1, e2, e3, e4)), f"{e1} | {e2} | {e3} | {e4}")
    chk("(V) no clip_margin: 1 (the strictest), flagged missing", clip_margin_cfg({"clip_ceiling": {"arg": "c={a}", "a": 1}}) == (1.0, None, True), "")
    import copy
    r2 = copy.deepcopy(rj); h_ = r2["clip_ceiling"].pop("hold_set"); m_ = r2["clip_ceiling"].pop("clip_margin"); h_["t_max"] = h_.pop("limit_frac")
    r2["clip_character"].update(clip_hold_set=h_, clip_margin=m_); hs2, he2 = hold_set_cfg(r2)
    chk("(V) the same set under clip_character (clip_hold_set, clip_margin; t_max for limit_frac) reads the same", he2 is None and hs2 == hs and clip_margin_cfg(r2) == mg, f"{he2}")
    r3 = copy.deepcopy(r2); r3["clip_character"]["clip_hold_set"] = {"stimuli": ["held_notes (clip_character's held notes)"], "positions": [{"cabmode": 0, "name": "line"}], "loudness": {"each_tol_lu": 1.0}, "t_max": 0.9, "at": ["c", "c/2"]}
    he3 = hold_set_cfg(r3)[1]; r4 = copy.deepcopy(r2); r4["clip_character"]["clip_hold_set"]["at"] = ["c", "c/2"]; he4 = hold_set_cfg(r4)[1]
    chk("(V) a prose hold set (Rindu's first draft) and an unread field are errors, never silently dropped", bool(he3) and bool(he4) and "doesn't read" in he4, f"{he3} | {he4}")
    # the mocks
    class KMock:
        def __init__(s_, fault, margin=None, hold_set=None):
            s_.fault = fault
            s_.s = {"knobs": ["gain", "middle", "master", "clip"], "gain_knobs": ["gain"], "level_knobs": ["master"], "base": {"gain": 5, "middle": 5, "master": 5, "clip": 0}, "fixed": {},
                    "knob_class": {"gain": "gain", "middle": "tone", "master": "level"},
                    "clip_character": {"knob": "clip", "gain_knob": "gain", "max_lu": 1.0, "symmetric_arg": {"sym": 1}, "exempt_pdl_db": -100.0, "contexts": [{"name": "ctx", "knobs": {"gain": 6}}, {"name": "ctx2", "knobs": {"gain": 7}}],
                                       "clean_hd_max_db": -200.0, "clean_hd_full_db": -199.0, "clean_hd_max_db_ci": -200.0, "clean_hd_full_db_ci": -199.0, "min_descriptors": 0},
                    "contexts": [{"name": "crunch", "role": "crunch", "knobs": {"gain": 6}}, {"name": "lead", "role": "lead", "knobs": {"gain": 8}}],
                    "clip_ceiling": {"arg": "clip_cap={cap}", "cap": 1.0, "shipped": {"cap": 0.0}}}
            if margin is not None: s_.s["clip_ceiling"]["clip_margin"] = margin
            if hold_set is not None: s_.s["clip_ceiling"]["hold_set"] = hold_set
        def render(s_, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            k = dict(s_.s["base"], **kn); x = np.asarray(x, float); G = 10 ** ((float(k["gain"]) - 5) / 10) * 4; c = float(k["clip"]) / 10
            m = min(1.0, c * float(k.get("clip_cap", 0.0))); y = np.tanh(G * x) / max(G, 1)
            if m >= 0.5 - 1e-9:   # (the step: a second-order allpass at 800 Hz, pole radius 0.9: R 0.95, loudness and pdl unmoved)
                w0 = 2 * np.pi * 800 / sr; a1, a2 = -1.8 * np.cos(w0), 0.81; y = lfilter([a2, a1, 1.0], [1.0, a1, a2], y)
            if s_.fault == "held" and len(x) == int(1.5 * SR): y = y * 10 ** (0.95 * min(1.0, m / 0.3) / 20)   # (the held note only)
            if s_.fault == "margin" and m > 0.55 + 1e-9: y = y * 10 ** (3 / 20)
            if str(s_.fault).startswith("ship") and len(x) == int(1.5 * SR): y = y * 10 ** (float(s_.fault[4:]) * c / 20)   # (the held note r LU up at Clip 10, whatever the cap)
            y = y * 10 ** (float(k["master"]) / 20 - 0.25)
            return np.stack([y, y], 1) if keep_channels else y
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    t_ = np.arange(int(1.5 * SR)) / SR
    def gnote(f): x = sum(np.sin(2 * np.pi * f * h * t_) / h ** 1.5 for h in range(1, 12)) * np.exp(-1.2 * t_) * np.minimum(1, t_ / 0.003); return 0.3 * x / np.abs(x).max()
    hn = globals()["clip_held_notes"]; globals()["clip_held_notes"] = lambda cc: [("held low note (test)", gnote(82.41), 82.41)]
    def wide(m):
        R_ = _QuietReport()
        with contextlib.redirect_stdout(io.StringIO()): t_clip_wide(m, R_, Pool(), True, guitar_di(seed=2))
        return R_.rows
    def char(m):
        R_ = _QuietReport()
        with ThreadPoolExecutor(2) as pool, contextlib.redirect_stdout(io.StringIO()): t_clip_character(m, R_, pool, True, guitar_di(seed=2))
        return R_.rows
    HS = {"stimuli": ["held_notes"], "limit_frac": 0.9}; HC = {"stimuli": ["held_chord"]}
    mocks = {"H0": KMock("held", 0.85), "H1": KMock("held", 0.85, HS), "M1": KMock("margin", 0.85, HC), "M0": KMock("margin", None, HC), "M95": KMock("margin", 0.95, HC),
             "S50": KMock("ship0.5", 0.85, HS), "S95": KMock("ship0.95", 0.85, HS), "S120": KMock("ship1.2", 0.85, HS)}
    out = {}
    try:
        for nm, m in mocks.items(): out[nm] = (wide(m) if "wide" in which else [], char(m) if ("char" in which and not nm.startswith("S")) else [])
    finally: globals()["clip_held_notes"] = hn
    CTX = ("crunch, middle 0", "crunch, middle 10", "lead, middle 0", "lead, middle 10")
    rows = lambda nm: [r for r in out[nm][0] if r["case"] in CTX] + [r for r in out[nm][1] if r["case"] in ("ctx", "ctx2")]   # (2026-12-08: two clip_character contexts: the second's renders after the first's margin step, where 99209810 crashed on real amps)
    st = lambda rr: [r["status"] for r in rr]
    def caps(r, lab="hold-legal ceiling"): return [float(v) for v in re.findall(lab + r" [^0-9]*clip_cap=([0-9.]+)", r["detail"])]
    FT = "audible at margin x hold-legal ceiling but not at the shipped cap"
    h0, h1 = rows("H0"), rows("H1")
    chk("(H) without the hold set: the old stimulus set's ceiling (the full 1.0) and a FAIL (the held-note hold not caught)", bool(h0) and all(r["status"] == "FAIL" and FT in r["detail"] for r in h0), f"{st(h0)}")
    chk("(H) with the hold set: the held note's hold binds, the ceiling bisects to 0.28 (under 0.3), Clip inert there and at the margin: WARN, never FAIL",
        bool(h1) and all(r["status"] == "WARN" and "[inert at the ceiling]" in r["detail"] and caps(r) and max(caps(r)) < 0.3 and "held low note (test)" in r["detail"] and "loudness" in r["detail"] for r in h1),
        f"{st(h1)}; caps {[caps(r) for r in h1]}; {h1[0]['detail'][h1[0]['detail'].find('hold-legal ceiling'):][:200] if h1 else '-'}")
    m1, m0, m95 = rows("M1"), rows("M0"), rows("M95")
    rp = lambda r: all(s_ in r["detail"] for s_ in ("at the shipped cap", "at margin x ceiling", "at the ceiling"))
    chk("(M) audible only between 0.85 x the ceiling (0.45) and the ceiling (0.53): WARN [within the design margin], R at all three printed",
        bool(m1) and all(r["status"] == "WARN" and "[within the design margin]" in r["detail"] and FT not in r["detail"] and rp(r) and caps(r) and 0.5 <= max(caps(r)) < 0.55
                          and caps(r, r"margin x ceiling \(0.85\)") and max(caps(r, r"margin x ceiling \(0.85\)")) < 0.5 for r in m1),
        f"{st(m1)}; ceiling {[caps(r) for r in m1]}, margin {[caps(r, r'margin x ceiling .0.85.') for r in m1]}")
    nc = [r for r in out["M0"][0] + out["M0"][1] if r["case"] == "clip_margin + hold set"]
    chk("(M) no margin declared (1, a [not covered] WARN row) and margin 0.95 (0.505): FAIL at margin x ceiling",
        bool(m0) and bool(m95) and all(r["status"] == "FAIL" and FT in r["detail"] for r in m0 + m95) and bool(nc) and all(r["status"] == "WARN" and "not covered" in r["detail"] for r in nc),
        f"none {st(m0)}, 0.95 {st(m95)}; {nc[0]['detail'][:80] if nc else '-'}")
    if "wide" in which:   # (2026-12-08, the lead's ruling) the declared set at the shipped cap, every context: the three bands
        sh = lambda nm: [r for r in out[nm][0] if r["case"].endswith(": hold set at the shipped cap")]
        s50, s95, s120 = sh("S50"), sh("S95"), sh("S120"); nctx = len([r for r in out["S50"][0] if r["case"] in CTX])
        chk("(S) the held note +0.5 LU at Clip 10 as shipped (t 0.5 <= t_max 0.9): no row", not s50 and nctx > 0, f"{len(s50)} rows over {nctx} contexts")
        chk("(S) +0.95 LU (t in (0.9, 1]): WARN [within t_max margin] at every context", len(s95) >= nctx and all(r["status"] == "WARN" and "[within t_max margin]" in r["detail"] and "0.95" in r["detail"] for r in s95), f"{[r['status'] for r in s95]}: {s95[0]['detail'][:110] if s95 else '-'}")
        chk("(S) +1.2 LU (t > 1): FAIL, the shipped Clip breaks its own hold contract, at every context", len(s120) >= nctx and all(r["status"] == "FAIL" and "breaks the design's own hold contract" in r["detail"] and "held low note (test)" in r["detail"] for r in s120),
            f"{[r['status'] for r in s120]}: {s120[0]['detail'][:110] if s120 else '-'}")
    return fails

def clip_pdlrule_selftest(verbose=True):
    """(2026-12-07, the lead's ruling) hold_set.pdl_rule on hold_set_judge with set values: two DIs (one +0.8 dB pdl over its
    0.5 limit, the other -0.2: their mean +0.3 under 0.5) and a held note at 0: "mean" passes (DI a reported as information),
    "per_stimulus" and "both" fail it; a DI mean over its limit fails "mean"; a NaN DI fails "mean" through the mean (never a pass);
    the default ("both", the mean over every pdl stimulus) gives exactly the pre-pdl_rule output on 300 random sets (a frozen copy
    of the old code); the field validates. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    def v1(hs, st, pos, o, r0, W, loud_delta):   # (frozen: HoldSet.fails' judging as of 91c16822)
        f = hs["limit_frac"]; out = []; fr = f" x {f:g}" if f < 1 else ""
        for (si, pi, v), (lu, pd) in o.items():
            sn, p_ = st[si][0], pos[pi][0]; dl = loud_delta(lu, r0[(si, pi)][0])
            if not abs(dl) <= f * hs["max_lu"]: out.append(f"{sn} @ {p_}, Clip {v:g}: loudness {dl:+.2f} LU (limit {hs['max_lu']:g}{fr})")
            if pd is not None:
                dp = pd - r0[(si, pi)][1]; L = max(W[(si, pi)], hs["pdl_floor_db"])
                if not abs(dp) <= f * L: out.append(f"{sn} @ {p_}, Clip {v:g}: pdl {dp:+.2f} dB (limit {L:.2f}{fr})")
        for pi, (p_, _, _) in enumerate(pos):
            if p_ not in hs["pdl_positions"]: continue
            for v in hs["clip_steps"]:
                pj = [(o[(si, pi, v)][1] - r0[(si, pi)][1], W[(si, pi)]) for si in range(len(st)) if st[si][2] not in hs["pdl_skip"]]
                if not pj: continue
                m_, L = float(np.mean([q for q, _ in pj])), max(float(np.mean([w for _, w in pj])), hs["pdl_mean_floor_db"])
                if not abs(m_) <= f * L: out.append(f"mean pdl @ {p_}, Clip {v:g}: {m_:+.2f} dB (limit {L:.2f}{fr})")
        return out
    base = {"clip_character": {"gain_knob": "volume"}, "clip_ceiling": {"arg": "c={a}", "a": 1.0, "hold_set": {"stimuli": ["dis", "held_notes"], "clip_steps": [10]}}}
    def cfg(**kw):
        import copy; s_ = copy.deepcopy(base); s_["clip_ceiling"]["hold_set"].update(kw); return hold_set_cfg(s_)
    hb, _ = cfg(); hm, _ = cfg(pdl_rule="mean"); hp, _ = cfg(pdl_rule="per_stimulus"); bad = cfg(pdl_rule="mean_only")[1]; bad2 = cfg(pdl_mean_over=["di"])[1]
    chk("the field: default both over every stimulus; mean over the DIs; a bad rule or mean_over is an error", hb["pdl_rule"] == "both" and set(hb["pdl_mean_over"]) == set(HOLD_SET_STIMULI)
        and hm["pdl_mean_over"] == ["dis"] and hp["pdl_rule"] == "per_stimulus" and bool(bad) and bool(bad2), f"{bad} | {bad2}")
    st = [("DI a", None, "dis"), ("DI b", None, "dis"), ("held", None, "held_notes")]; pos = [("cab", {}, True)]
    ld = lambda a, b: a - b; r0 = {(i, 0): (-20.0, 0.0) for i in range(3)}; W = {(i, 0): 0.5 for i in range(3)}
    def o(pa, pb, ph=0.0): return {(0, 0, 10.0): (-20.0, pa), (1, 0, 10.0): (-20.0, pb), (2, 0, 10.0): (-20.0, ph)}
    im = []; m_ = hold_set_judge(hm, st, pos, o(0.8, -0.2), r0, W, ld, im); p_ = hold_set_judge(hp, st, pos, o(0.8, -0.2), r0, W, ld); b_ = hold_set_judge(hb, st, pos, o(0.8, -0.2), r0, W, ld)
    chk("one DI over (+0.8 vs 0.5), the DI mean under (+0.3): mean passes, DI a as information; per_stimulus and both fail on DI a", m_ == [] and len(im) == 1 and "DI a" in im[0] and "information" in im[0]
        and len(p_) == 1 and "DI a" in p_[0] and len(b_) == 1 and "DI a" in b_[0], f"mean {m_} info {im}; per {p_}; both {b_}")
    mo = hold_set_judge(hm, st, pos, o(0.8, 0.4, -2.0), r0, W, ld); mn = hold_set_judge(hm, st, pos, o(float("nan"), 0.0), r0, W, ld)
    chk("mean: the DI mean over (+0.6) fails (the held note's -2.0 not in it); a NaN DI fails through the mean", len(mo) == 1 and "mean pdl" in mo[0] and "+0.60" in mo[0] and any("mean pdl" in x for x in mn), f"{mo} | {mn}")
    rng = np.random.default_rng(8); same = 0; N = 300
    for k in range(N):
        hs_ = dict(hb, limit_frac=float(rng.choice([1.0, 0.9])), pdl_skip=["soft_picks"] if k % 2 else ["held_notes"])
        st_ = [(f"s{i}", None, str(rng.choice(["dis", "held_notes", "held_chord", "soft_picks"]))) for i in range(4)]; pos_ = [("Line", {}, True), ("cab", {}, True)]
        hs_["pdl_positions"] = ["cab"]; hs_["clip_steps"] = [5.0, 10.0]
        r0_ = {(i, j): ((float(rng.normal(-20, 3)), float(rng.normal(-20, 3))), float(rng.normal(0, 1))) for i in range(4) for j in range(2)}
        W_ = {(i, 1): float(abs(rng.normal(0, 0.6))) for i in range(4)}
        o_ = {(i, j, v): ((float(r0_[(i, j)][0][0] + rng.normal(0, 0.8)), 0.0), (float(r0_[(i, j)][1] + rng.normal(0, 0.7)) if (j == 1 and st_[i][2] not in hs_["pdl_skip"]) else None))
              for i in range(4) for j in range(2) for v in (5.0, 10.0)}
        if k % 17 == 0: o_[(0, 1, 10.0)] = ((float("nan"), 0.0), float("nan") if o_[(0, 1, 10.0)][1] is not None else None)
        ldp = lambda a, b: a[0] - b[0]
        same += hold_set_judge(hs_, st_, pos_, o_, r0_, W_, ldp) == v1(hs_, st_, pos_, o_, r0_, W_, ldp)
    chk("the default (both) matches the pre-pdl_rule code exactly (300 random sets, NaNs included)", same == N, f"{same}/{N} identical")
    # (2026-12-08, the lead's ruling) the shipped-cap bands: t from the judge (the worst |value| / unscaled limit), then the verdict
    h9 = dict(hb, limit_frac=0.9); tv = {}
    for nm_, lu_ in (("under", 0.5), ("margin", 0.95), ("over", 1.2), ("nan", float("nan"))):
        to = {}; oo = {(0, 0, 10.0): (-20.0 + lu_, 0.0), (1, 0, 10.0): (-20.0, 0.0), (2, 0, 10.0): (-20.0, 0.0)}
        hold_set_judge(h9, st, pos, oo, r0, W, ld, None, to); tv[nm_] = (to["t"], hold_set_shipped_verdict(to["t"], 0.9), to["row"])
    chk("shipped-cap bands (t_max 0.9): t 0.50 no row, 0.95 WARN [within t_max margin], 1.20 FAIL, NaN FAIL; t_max 1: 0.95 no row, 1.2 FAIL",
        tv["under"][1] is None and abs(tv["under"][0] - 0.5) < 1e-9 and tv["margin"][1] == "WARN" and tv["over"][1] == "FAIL" and abs(tv["over"][0] - 1.2) < 1e-9 and "DI a" in tv["over"][2]
        and tv["nan"][1] == "FAIL" and hold_set_shipped_verdict(0.95, 1.0) is None and hold_set_shipped_verdict(1.2, 1.0) == "FAIL", f"{ {k: (round(v[0], 3), v[1]) for k, v in tv.items()} }")
    to = {}; hold_set_judge(hm, st, pos, o(0.8, -0.2), r0, W, ld, [], to)
    chk("pdl_rule mean: a DI's own pdl (information) doesn't set t; the DI mean does", abs(to["t"] - 0.6) < 1e-9 and "mean pdl" in to["row"], f"t {to['t']:.3f} ({to['row']})")
    return fails

def clip_hs_gainknob_selftest(verbose=True):
    """(2026-12-08, the lead's ruling, from the UH-20) the hold set's pdl window comes from the context's own gain knob: a mock whose
    Drive sets the distortion and whose Volume does nothing. A Drive context (gain_knob drive) gets a Drive window (Drive +/- 0.5,
    several dB); without the declaration it falls back to the set's gain_knob (Volume: no window, the 0.4 / 0.2 floors), so the
    same Clip change reads a larger t; clip_wide's role contexts take a declared gain_knob (lead: drive) over wide_gain_knobs and
    the set's. Returns the number of failures."""
    from concurrent.futures import ThreadPoolExecutor
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    spec = {"knobs": ["volume", "drive", "treble", "clip"], "gain_knobs": ["volume", "drive"], "base": {"volume": 5, "drive": 0, "treble": 5, "clip": 0}, "fixed": {},
            "knob_class": {"volume": "gain", "drive": "gain", "treble": "tone", "clip": "character"},
            "contexts": [{"name": "crunch", "role": "crunch", "knobs": {"volume": 7}}, {"name": "lead", "role": "lead", "knobs": {"drive": 6}, "gain_knob": "drive"}],
            "clip_character": {"knob": "clip", "gain_knob": "volume", "contexts": [{"name": "c", "knobs": {}}]},
            "clip_ceiling": {"arg": "clip_cap={c}", "c": 1.0, "shipped": {"c": 0.0}, "clip_margin": 0.85, "hold_set": {"stimuli": ["held_chord"], "positions": ["cab"]}}}
    class M:
        def __init__(s_): s_.s = spec
        def render(s_, x, kn, cab=True, **a):
            k = dict(spec["base"], **kn); G = 10 ** (float(k["drive"]) / 8) * (1 + 0.15 * float(k["clip"]) / 10)
            return np.tanh(G * np.asarray(x, float)) / G
    hs, he = hold_set_cfg(spec); assert he is None, he
    with ThreadPoolExecutor(2) as pool:
        H = HoldSet(M(), spec["clip_character"], hs, pool); ck = {"drive": 6}
        _, Wd = H._refs(ck, "drive"); _, Wn = H._refs(ck, None); _, Wv = H._refs(ck, "volume")
        td, tn = {}, {}; H.fails(ck, {}, [], td, "drive"); H.fails(ck, {}, [], tn, None)
    wd, wn, wv = max(Wd.values()), max(Wn.values()), max(Wv.values())
    chk("a Drive context's window is Drive +/- 0.5 (dB of pdl); undeclared, the set's Volume (no window, the floor) exactly", wd > 1.0 and wn < 0.05 and Wn == Wv, f"W drive {wd:.2f}, fallback {wn:.3f} (= volume {wv:.3f})")
    chk("the same Clip change: t with the Drive window well under the fallback's", td["t"] * 2 < tn["t"], f"t drive {td['t']:.3f} ({td['row']}), fallback {tn['t']:.3f}")
    ctx, g, _ = clip_wide_contexts(M(), spec["clip_character"]); gks = {n_.split(",")[0]: gc for n_, _, gc in ctx}
    chk("clip_wide: the lead context declares gain_knob drive and gets it; crunch falls back to clip_character's volume", gks.get("lead") == "drive" and gks.get("crunch") == "volume", f"{gks}")
    return fails

def clip_decl_selftest(verbose=True):
    """(2026-12-07, the lead's ruling) an amp with a Clip knob must declare clip_margin and a hold set (clip_ceiling or
    clip_character), or get a [not covered] row: WARN, FAIL under --strict. A knob named clip with no clip_character (t_clip_character
    itself), a clip_character with nothing declared, a margin without a hold set: the row, naming what's missing; declared under
    clip_character or under clip_ceiling, or no Clip knob at all: no row. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    HS = {"stimuli": ["held_chord"]}
    class M:
        def __init__(s_, spec): s_.s = spec
    def run(spec, strict, via_test=False):
        old = STRICT["on"]; STRICT["on"] = strict; R_ = _QuietReport()
        try:
            if via_test:
                import contextlib, io
                with contextlib.redirect_stdout(io.StringIO()): t_clip_character(M(spec), R_, None, True, None)
            else: clip_decl_check(spec, "clip_character", R_)
        finally: STRICT["on"] = old
        return [r for r in R_.rows if r["case"] == "clip_margin + hold set"]
    bare = {"knobs": ["gain", "clip"], "base": {}}
    cc0 = {"knobs": ["gain", "drive"], "base": {}, "clip_character": {"knob": "drive", "gain_knob": "gain"}}
    w, f = run(bare, False, True), run(bare, True, True)
    chk("a knob named clip, no clip_character, nothing declared: WARN, FAIL under --strict (t_clip_character itself)",
        len(w) == 1 and w[0]["status"] == "WARN" and "not covered" in w[0]["detail"] and len(f) == 1 and f[0]["status"] == "FAIL", f"{[r['status'] for r in w]} / {[r['status'] for r in f]}: {w[0]['detail'][:120] if w else '-'}")
    w = run(cc0, False); f = run(cc0, True)
    chk("clip_character (knob drive) with nothing declared: WARN naming both, FAIL under --strict", len(w) == 1 and w[0]["status"] == "WARN" and "clip_margin" in w[0]["detail"] and "hold set" in w[0]["detail"]
        and len(f) == 1 and f[0]["status"] == "FAIL", f"{[r['status'] for r in w]} / {[r['status'] for r in f]}")
    mo = run(dict(cc0, clip_character=dict(cc0["clip_character"], clip_margin=0.85)), False)
    chk("a margin without a hold set: the row names the hold set only", len(mo) == 1 and "hold set" in mo[0]["detail"] and "no clip_margin" not in mo[0]["detail"], mo[0]["detail"][:110] if mo else "-")
    d1 = run(dict(cc0, clip_character=dict(cc0["clip_character"], clip_margin=0.85, clip_hold_set=HS)), True)
    d2 = run(dict(cc0, clip_ceiling={"arg": "clip_cap={c}", "c": 2.0, "shipped": {"c": 1.0}, "clip_margin": 0.85, "hold_set": HS}), True)
    d3 = run({"knobs": ["gain", "treble"], "base": {}}, True, True)
    chk("declared under clip_character, or under clip_ceiling, or no Clip knob: no row (even under --strict)", not d1 and not d2 and not d3, f"{len(d1)} {len(d2)} {len(d3)}")
    return fails

def clip_plain_selftest(verbose=True, old_suite=None):
    """(2026-12-11, the lead) clip_mode plain on mock specs: (a) plain, Clip in quarter_knobs: the declaration PASSes with the note, no
    [not covered] row, even under --strict, and t_clip_character renders nothing; (b) plain without the Clip in quarter_knobs (listed
    without it, or no list): FAIL; (c) character (the default) without clip_margin and a hold set: WARN, FAIL under --strict; (d) plain
    with clip_margin / a hold set / clip_ceiling declared: FAIL; (e) an unknown clip_mode: FAIL, and the character gap still WARNs;
    (f) a plain Clip is an ordinary knob: knob_class is its declared class, t_range_cc keeps its range_knobs entry, touch_clip_rows
    adds no Clip-0 companions; (g) clip_wide: a note, nothing rendered; (h) jubilee at the top level: a plain Clip with its own
    contexts is read; both places refused; clip_character.jubilee still read; a Clip knob with neither is not covered; (i) against
    the previous suite (a017216e, lf_convergence's state; via provenance_module, the release that introduces this): the same TESTS,
    and only the functions this touches changed. Returns the failures."""
    import io, contextlib, inspect, importlib.util
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class M:
        def __init__(s_, spec): s_.s = spec
        def render(s_, *a, **k): raise AssertionError("rendered")
    def rows(spec, strict=False, fn=None):
        old = STRICT["on"]; STRICT["on"] = strict; R_ = _QuietReport()
        try:
            with contextlib.redirect_stdout(io.StringIO()): (fn or (lambda sp, r: t_clip_character(M(sp), r, None, True, None)))(spec, R_)
        except Exception as e_: R_.rows.append({"case": "exception", "status": "FAIL", "detail": f"{type(e_).__name__}: {e_}"})   # (a crash is a failed case)
        finally: STRICT["on"] = old
        return R_.rows
    st = lambda rs: [(r["case"], r["status"]) for r in rs]
    P = {"knobs": ["volume", "clip"], "base": {"clip": 0}, "quarter_knobs": ["volume", "clip"], "clip_mode": "plain"}
    a, af = rows(P), rows(P, True)
    chk("(a) plain, Clip in quarter_knobs: one PASS row with the note, nothing [not covered], also under --strict; nothing rendered",
        st(a) == [("clip_mode plain", "PASS")] and st(af) == st(a) and PLAIN_NOTE in a[0]["detail"], f"{st(a)} / {st(af)}: {a[0]['detail'][:150] if a else '-'}")
    b1 = rows(dict(P, quarter_knobs=["volume"])); b2 = rows({k: v for k, v in P.items() if k != "quarter_knobs"})
    chk("(b) plain without the Clip in quarter_knobs (listed without it; no list): FAIL", st(b1) == [("clip_mode plain", "FAIL")] and st(b2) == [("clip_mode plain", "FAIL")]
        and "quarter_knobs" in b1[0]["detail"], f"{st(b1)} / {st(b2)}: {b1[0]['detail'][:140] if b1 else '-'}")
    C = {"knobs": ["volume", "clip"], "base": {"clip": 0}, "quarter_knobs": ["volume", "clip"]}
    c, cf = rows(C), rows(C, True)
    chk("(c) character (the default) without clip_margin and a hold set: WARN, FAIL under --strict", st(c) == [("clip_margin + hold set", "WARN")] and st(cf) == [("clip_margin + hold set", "FAIL")], f"{st(c)} / {st(cf)}")
    d = [rows(dict(P, **x)) for x in ({"clip_margin": 0.85}, {"hold_set": {"stimuli": ["held_chord"]}}, {"clip_ceiling": {"arg": "clip_cap={c}", "c": 2.0}},
                                      {"clip_character": {"knob": "clip", "clip_margin": 0.85}})]
    chk("(d) plain with clip_margin, a hold set or clip_ceiling declared (top level or under clip_character): FAIL, named", all(st(r) == [("clip_mode plain", "FAIL")] for r in d)
        and "clip_margin" in d[0][0]["detail"] and "hold set" in d[1][0]["detail"] and "clip_ceiling" in d[2][0]["detail"] and "clip_margin" in d[3][0]["detail"], " | ".join(str(st(r)) for r in d))
    e = rows(dict(C, clip_mode="passive"))
    chk("(e) an unknown clip_mode: FAIL, and judged as character (the gap WARNs)", st(e) == [("clip_mode", "FAIL"), ("clip_margin + hold set", "WARN")], str(st(e)))
    PC = dict(P, clip_character={"knob": "clip", "contexts": [{"name": "c", "knobs": {"volume": 6}}]}, knob_class={"volume": "gain", "clip": "gain"}, range_knobs={"clip": {"lo": 0}})
    CC = dict(PC, clip_mode="character")
    cap = {}; tr = tc = (None, None, {"?": 0}); rk_p = rk_c = None
    def fake_rl(a_, R_, *k): cap["rk"] = sorted(a_.s.get("range_knobs", {}))
    g_rl = globals()["t_range_limits"]; globals()["t_range_limits"] = fake_rl
    try:
        tr, tc = touch_clip_rows(M(PC), [("r", {"clip": 5})]), touch_clip_rows(M(CC), [("r", {"clip": 5})])
        R_ = _QuietReport(); t_range_cc(M(PC), R_, None, True, None); rk_p = cap.get("rk"); cap.clear(); t_range_cc(M(CC), R_, None, True, None); rk_c = cap.get("rk")
    except Exception as e_: rk_p = f"{type(e_).__name__}: {e_}"
    finally: globals()["t_range_limits"] = g_rl
    chk("(f) a plain Clip is an ordinary knob: its declared knob_class, its range_knobs entry kept, no touch Clip-0 companion (a character Clip: class clip, entry dropped, companion added)",
        knob_class(M(PC), "clip") == "gain" and knob_class(M(CC), "clip") == "clip" and rk_p == ["clip"] and rk_c == [] and not tr[2] and bool(tc[2]),
        f"class {knob_class(M(PC), 'clip')}/{knob_class(M(CC), 'clip')}, range {rk_p}/{rk_c}, companions {len(tr[2])}/{len(tc[2])}")
    g = rows(PC, fn=lambda sp, r: t_clip_wide(M(sp), r, None, True, None))
    chk("(g) clip_wide for a plain Clip: the note, nothing rendered", st(g) == [("clip_mode plain", "PASS")] and PLAIN_NOTE in g[0]["detail"], str(st(g)))
    J = {"input_v_per_fs": 1.6, "_input_v_per_fs_note": "mock", "contexts": [{"name": "crunch", "knobs": {"volume": 6}}]}
    h1 = jubilee_cfg(dict(P, jubilee=J)); h2 = jubilee_cfg(dict(PC, jubilee=J, clip_character=dict(PC["clip_character"], jubilee={"input_v_per_fs": 1.6, "_input_v_per_fs_note": "m"})))
    h3 = jubilee_cfg(dict(CC, clip_character=dict(CC["clip_character"], jubilee={"input_v_per_fs": 1.6, "_input_v_per_fs_note": "m"}))); h4 = jubilee_cfg(P)
    h5 = jubilee_cfg(dict(P, jubilee={k: v for k, v in J.items() if k != "contexts"})); h6 = jubilee_cfg({"knobs": ["volume"], "base": {}})
    jr = rows(P, fn=lambda sp, r: t_jubilee_ceiling(M(sp), r, None, True))
    chk("(h) jubilee at the top level: a plain Clip with its own contexts read; both places refused; clip_character.jubilee still read (its contexts); a Clip knob with neither: not covered (WARN row); no contexts: refused; no Clip knob: nothing",
        h1[0] and h1[0]["knob"] == "clip" and h1[0]["contexts"] == J["contexts"] and h2[1] and h3[0] and h3[0]["contexts"] == CC["clip_character"]["contexts"]
        and h4 == (None, [], True) and h5[1] and h6 == (None, [], False) and st(jr) == [("declaration", "WARN")],
        f"{bool(h1[0])} {h2[1][:1]} {bool(h3[0])} {h4} {h5[1][:1]} {h6} {st(jr)}")
    old_suite = old_suite or os.path.join(os.path.dirname(os.path.abspath(__file__)), "work", "suite_versions", "amp_sanity_a017216e.py")
    try:
        sp = importlib.util.spec_from_file_location("_plain_old", old_suite); om = importlib.util.module_from_spec(sp); sp.loader.exec_module(om)
        me, ml = provenance_module("def clip_plain_selftest(", "_plain_prov"); fn = lambda m_: {k: v for k, v in vars(m_).items() if inspect.isfunction(v) and v.__module__ == m_.__name__}
        fo, fm = fn(om), fn(me); diff = sorted(n for n in fo if n in fm and inspect.getsource(fo[n]) != inspect.getsource(fm[n])); new = sorted(set(fm) - set(fo))
        exp = {"clip_decl_gap", "clip_decl_check", "touch_clip_rows", "t_presets", "t_switch_dead", "quarter_half_max_cfg", "knob_class", "t_quarters", "t_clip_character",
               "t_range_cc", "t_clip_wide", "jubilee_cfg", "t_jubilee_ceiling", "main"}
        chk("(i) against the previous suite (a017216e): the same TESTS; changed only the functions this touches; new only its helpers and this self-test",
            set(om.TESTS) == set(me.TESTS) and set(diff) <= exp and set(new) <= {"clip_mode", "clip_cc_char", "clip_plain_rows", "clip_plain_selftest"} and set(fo) <= set(fm), f"{ml}: changed {diff}; new {new}")
    except Exception as e_: chk("(i) against the previous suite", False, f"the previous suite can't be loaded: {type(e_).__name__}: {e_}")
    if verbose: print(f"clip_plain self-test: {9 - fails} of 9 pass")
    return fails

def envelope_selftest(verbose=True, old_suite=None):
    """(2026-12-11, the lead) accepted_envelope on mocks: (a) the UH-20's (c0) block validates, and a context inside every band PASSes
    (also when inaudible and allowed); (b) a new inaudible context FAILs; (c) envelope growth FAILs (a limit wider than its rounding
    rule allows from the measured extreme), as does a limit that doesn't contain its own extreme; (d) missing provenance (date,
    decision) or distribution FAILs; (e) an unread clip_character key FAILs, notes pass; (f) the hold set under the envelope: a 2.5 LU
    change (over rule c's 1) passes, 3.2 LU fails, a +4 dB mean pdl passes inside the band and +5 fails; (g) rule c's windows off only
    when a valid envelope is declared; (h) clip_mode plain with an envelope: refused; (i) the end-to-end reader on a mock (measures
    patched): rows per context, a new inaudible one FAILs; (j) against the previous suite (2444b3dd): the TESTS plus clip_envelope, only
    the functions this touches changed. Returns the failures."""
    import copy, io, contextlib, inspect, importlib.util
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    EV = {"label": "regression guard at the envelope the owner accepted (mock)", "provenance": {"date": "2026-12-11", "decision": "Clay chose (c0)", "engine_commit": "x"},
          "pdl_mean_db": [-3.6, 4.5], "each_lu_max": 3.0, "mean_lu_max": 1.9, "soft_lu_max": 1.5, "audibility": {"r_max": 0.99, "inaudible_allowed": ["b"], "_note": "n"},
          "rounding": "extreme +- 0.05 outward to 0.1; R up to 0.01", "distribution": {"quantiles_pct": [0, 50, 100], "pdl_mean_db": [-3.5, 0.66, 4.44], "each_lu": [0.19, 0.43, 2.93],
          "mean_lu": [0.01, 0.24, 1.76], "soft_lu": [0.06, 0.52, 1.43], "R": [0.8238, 0.9731, 0.9883]}, "contexts": {"a": {"volume": 7}, "b": {"volume": 7, "bass": 10}, "c": {"volume": 3}}}
    SP = {"knobs": ["volume", "bass", "clip"], "base": {"volume": 5, "bass": 5, "clip": 0}, "fixed": {}, "clip_character": {"knob": "clip", "accepted_envelope": EV, "loudness_dis": {"dis": ["x.flac"]}}}
    sp_ = lambda **kw: dict(SP, clip_character=dict(SP["clip_character"], accepted_envelope=dict(EV, **kw)))
    cfg, E = envelope_cfg(SP)
    good = {"dpdl": [0.5, 0.7, 0.4, 0.6], "lu": [(0.3, 0.2)] * 4, "soft": (0.5, 0.4), "R": 0.97, "w": 1.0, "aud": 0.985}
    ba, _, _ = envelope_judge(cfg, "a", good) if cfg else (["no cfg"], "", {}); bb, tb, _ = envelope_judge(cfg, "b", dict(good, R=0.987)) if cfg else (["no cfg"], "", {})
    chk("(a) the (c0)-shaped block validates; a context inside every band PASSes, an allowed inaudible one too", cfg is not None and not E and not ba and not bb and "allowed" in tb, f"{E[:2]} {ba} {bb}")
    bn, _, _ = envelope_judge(cfg, "c", dict(good, R=0.987)) if cfg else (["x"], "", {})
    chk("(b) a new inaudible context (not in inaudible_allowed) FAILs", any("inaudible" in x for x in bn), str(bn))
    g = [envelope_cfg(sp_(each_lu_max=3.1))[1], envelope_cfg(sp_(audibility=dict(EV["audibility"], r_max=0.995)))[1], envelope_cfg(sp_(pdl_mean_db=[-3.7, 4.5]))[1], envelope_cfg(sp_(mean_lu_max=1.7))[1]]
    chk("(c) envelope growth FAILs (each_lu_max 3.1, r_max 0.995, pdl lo -3.7), and a limit under its own extreme (mean 1.7 < 1.76)",
        all(g_ and "growth" in g_[0] for g_ in g[:3]) and g[3] and "doesn't contain" in g[3][0], " | ".join(x[0][:70] if x else "-" for x in g))
    pv = [envelope_cfg(sp_(provenance={"decision": "x"}))[1], envelope_cfg(sp_(provenance={"date": "2026-12-11"}))[1], envelope_cfg(sp_(distribution=None))[1],
          envelope_cfg(sp_(provenance={"date": "Dec 11", "decision": "x"}))[1]]
    chk("(d) missing provenance (date, decision, a bad date) or distribution FAILs", all(pv) and all("provenance" in p_[0] or "distribution" in p_[0] for p_ in pv), " | ".join(p_[0][:60] if p_ else "-" for p_ in pv))
    R_ = _QuietReport(); cc_key_rows(dict(SP, clip_character=dict(SP["clip_character"], wide_typo=1, _a="n", b_note="n")), "clip_character", R_)
    kr = [r for r in R_.rows if r["case"] == "clip_character keys"]
    chk("(e) an unread clip_character key FAILs (notes pass)", len(kr) == 1 and kr[0]["status"] == "FAIL" and "wide_typo" in kr[0]["detail"] and "_a" not in kr[0]["detail"] and "b_note" not in kr[0]["detail"], kr[0]["detail"][:120] if kr else "no row")
    hs = {"clip_steps": [10], "limit_frac": 1.0, "pdl_positions": ["REC"], "max_lu": 1.0, "pdl_rule": "mean", "pdl_mean_over": ["dis"], "pdl_skip": ["soft_picks"], "pdl_floor_db": 0.4, "pdl_mean_floor_db": 0.2}
    st = [("d1", None, "dis"), ("d2", None, "dis"), ("soft", None, "soft_picks")]; pos = [("REC", {}, True), ("AMP", {}, False)]; ld = lambda a, b: a - b
    r0 = {(si, pi): (0.0, 0.0 if st[si][2] == "dis" and pi == 0 else None) for si in range(3) for pi in range(2)}
    def hj(dl, dp):
        o = {(si, pi, 10): ((dl if si == 0 else 0.0) if st[si][2] == "dis" else 0.5, dp if st[si][2] == "dis" and pi == 0 else None) for si in range(3) for pi in range(2)}
        return envelope_hold_judge(cfg, hs, st, pos, o, r0, ld) if cfg else ["no cfg"], hold_set_judge(hs, st, pos, o, r0, {k: 0.5 for k in r0}, ld)
    e25, c25 = hj(2.5, 0.0); e32, _ = hj(3.2, 0.0); e4, c4 = hj(0.3, 4.0); e5, _ = hj(0.3, 5.0)
    chk("(f) the hold set under the envelope: one DI 2.5 LU passes (rule c fails it), 3.2 LU fails; mean pdl +4 dB passes (rule c fails it), +5 fails",
        not e25 and c25 and e32 and not e4 and c4 and e5, f"{len(e25)} {len(c25)} {len(e32)} {len(e4)} {len(c4)} {len(e5)}")
    chk("(g) rule c's windows are off only with a valid envelope", envelope_on(SP) and not envelope_on(sp_(each_lu_max=3.1)) and not envelope_on({"clip_character": {"knob": "clip"}}), "")
    pe = envelope_cfg(dict(SP, clip_mode="plain", quarter_knobs=["clip"]))[1]
    chk("(h) clip_mode plain with an envelope: refused", bool(pe) and "plain" in pe[0], pe[0][:100] if pe else "-")
    class M:
        def __init__(s_): s_.s = SP
    fake = {"a": (0.97, 0.3), "b": (0.987, 0.3), "c": (0.987, 0.3)}
    def fm(amp, cc, cfg_, ck, v, st_):
        n_ = next(k for k, kv in cfg_["contexts"].items() if kv is ck); r_, lu_ = fake[n_]
        return {"y": np.full(8, r_), "pdl": [0.5 * v / 10] * 4, "lu": [((-20 + lu_ * v / 10, 0.0), (-20.0, 0.0))] * 4, "soft": ((-30.0, 0.0), (-30.0, 0.0)), "hd": -60.0, "_R": r_}
    class PMm:
        @staticmethod
        def loud_delta(a, b): return a[0] - b[0]
        @staticmethod
        def difference_R(a, b): return float(b[0])
    g_m, g_s, g_p = globals()["envelope_measure"], globals()["envelope_stimuli"], globals()["_perceptual"]
    R_by = [0.0]; rows_i = []
    try:
        globals()["envelope_stimuli"] = lambda cc, cfg_: ([("d", np.zeros(8))], [])
        def fm2(amp, cc, cfg_, ck, v, st_):
            o_ = fm(amp, cc, cfg_, ck, v, st_); R_by[0] = o_["_R"]; return o_
        globals()["envelope_measure"] = fm2; globals()["_perceptual"] = lambda: PMm
        class Pool:
            def map(s_, f, it): return list(map(f, it))
        R2 = _QuietReport()
        with contextlib.redirect_stdout(io.StringIO()): t_clip_envelope(M(), R2, Pool(), False)   # run_checks' call for a test not in NEEDS_DI
        rows_i = R2.rows
    except Exception as e_: rows_i = [{"case": "exception", "status": "FAIL", "detail": f"{type(e_).__name__}: {e_}"}]
    finally: globals()["envelope_measure"], globals()["envelope_stimuli"], globals()["_perceptual"] = g_m, g_s, g_p
    stt = {r["case"]: r["status"] for r in rows_i}
    chk("(i) the reader end to end (measures patched): a and b (inaudible, allowed) PASS, c (inaudible, new) FAILs, a summary row", stt.get("a") == "PASS" and stt.get("b") == "PASS" and stt.get("c") == "FAIL"
        and "summary (data)" in stt, str(stt))
    fake["b"] = (0.97, 0.3); rows_s = []
    try:
        globals()["envelope_stimuli"] = lambda cc, cfg_: ([("d", np.zeros(8))], []); globals()["envelope_measure"] = fm2; globals()["_perceptual"] = lambda: PMm
        R3 = _QuietReport()
        with contextlib.redirect_stdout(io.StringIO()): t_clip_envelope(M(), R3, Pool(), False)
        rows_s = R3.rows
    except Exception as e_: rows_s = [{"case": "exception", "status": "FAIL", "detail": f"{type(e_).__name__}: {e_}"}]
    finally: globals()["envelope_measure"], globals()["envelope_stimuli"], globals()["_perceptual"] = g_m, g_s, g_p
    sr_ = {r["case"]: r["status"] for r in rows_s}
    chk("(i2) an allow-listed context measured audible: a stale-entry WARN (b), its own row PASSes", sr_.get("b: inaudible_allowed entry (stale)") == "WARN" and sr_.get("b") == "PASS", str(sr_))
    old_suite = old_suite or os.path.join(os.path.dirname(os.path.abspath(__file__)), "work", "suite_versions", "amp_sanity_2444b3dd.py")
    try:
        sp = importlib.util.spec_from_file_location("_env_old", old_suite); om = importlib.util.module_from_spec(sp); sys.modules["_env_old"] = om; sp.loader.exec_module(om)
        me, ml = provenance_module("def envelope_selftest(", "_env_prov"); fn = lambda m_: {k: v for k, v in vars(m_).items() if inspect.isfunction(v) and v.__module__ == m_.__name__}
        fo, fm_ = fn(om), fn(me); diff = sorted(n for n in fo if n in fm_ and inspect.getsource(fo[n]) != inspect.getsource(fm_[n])); extra = set(me.TESTS) - set(om.TESTS)
        exp = {"t_clip_character", "main", "t_quarters"}; cls_ok = inspect.getsource(om.HoldSet) != inspect.getsource(me.HoldSet)
        chk("(j) against the previous suite (2444b3dd): the TESTS plus clip_envelope; changed only t_clip_character, t_quarters (the halves guard), main and HoldSet",
            extra == {"clip_envelope"} and set(diff) <= exp and set(fo) <= set(fm_) and cls_ok, f"{ml}: added {sorted(extra)}, changed {diff}, HoldSet changed {cls_ok}")
    except Exception as e_: chk("(j) against the previous suite", False, f"the previous suite can't be loaded: {type(e_).__name__}: {e_}")
    sys.modules.pop("_env_old", None)
    if verbose: print(f"envelope self-test: {11 - fails} of 11 pass")
    return fails

def halves_guard_selftest(verbose=True):
    """(2026-12-11, the lead) clip_character.halves_guard on _QMock "bunched" (its gain knob, the drive, bunched in 0-5, as a plain Clip
    classed gain): (a) no guard: the Clip FAILs the generic 60 % at every context; (b) a guard whose limit is the measured worst + 0.5
    point PASSes every context, each row tagged and naming its context and both halves; (c) a guard 2 points under the measured worst
    FAILs where the share is over it, the row naming 0-5 / 5-10; (d) declaration errors, each FAILing (and the generic rule applying):
    growth (limit over worst + 0.01), under worst + 0.01, no date, a ruling not labelled delegated, an unknown field, character mode,
    a Clip of class level, Clip not in quarter_knobs, also in quarter_half_max; (e) the key validator reads halves_guard (no unread-key
    row) and gives its declaration row. Returns the failures."""
    import io, contextlib, re
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    PL = {"clip_mode": "plain", "quarter_knobs": ["gain", "bass"], "contexts": [{"name": "clean", "role": "clean", "knobs": {"gain": 0}}, {"name": "crunch", "role": "crunch", "knobs": {"bass": 3}}]}
    def run(guard):
        sp_ = dict(PL, clip_character=dict({"knob": "gain"}, **({"halves_guard": guard} if guard is not None else {}))); Rp = Report()
        with contextlib.redirect_stdout(io.StringIO()): t_quarters(_QMock("bunched", sp_), Rp, Pool(), True, guitar_di(seed=2))
        return [r for r in Rp.rows if r["case"].startswith("gain (")], Rp.rows
    G = lambda w, **kw: dict({"limit": round(w + 0.01, 6), "minimax_worst": w, "date": "2026-12-11", "ruling": "delegated ruling (selftest)", "law": "mock"}, **kw)
    base, _ = run(None)
    sh = [max(float(a), float(b)) / 100 for r in base for a, b in re.findall(r"gain composite \(PDL \+ onset\) by half (\d+)%/(\d+)%", r["detail"])]
    chk("(a) no guard: the plain Clip FAILs the generic 60 % half rule", base and sh and all(r["status"] == "FAIL" and "max 60%" in r["detail"] for r in base if "bunched" in r["detail"]) and max(sh) > 0.6,
        f"{len(base)} rows, shares {[f'{x:.2f}' for x in sh]}")
    wmax = max(sh) if sh else 0.9; ok_, _ = run(G(round(wmax - 0.005, 4)))
    chk("(b) the guard at the measured worst + 0.5 point: every context PASSes, tagged, naming the context and both halves",
        ok_ and all(r["status"] == "PASS" and "Clip halves guard 2026-12-11, delegated" in r["detail"] and re.search(r"by half \d+%/\d+%", r["detail"]) and "(" in r["case"] for r in ok_),
        ok_[0]["case"] + ": " + ok_[0]["detail"][ok_[0]["detail"].find("gain composite"):][:150] if ok_ else "no rows")
    bad_, _ = run(G(round(wmax - 0.03, 4)))
    chk("(c) a guard 2 points under the worst: FAILs there, naming the half", bad_ and any(r["status"] == "FAIL" and re.search(r"bunched: (0-5|5-10) carries", r["detail"]) and "Clip halves guard" in r["detail"] for r in bad_),
        next((r["case"] + ": " + r["detail"][:160] for r in bad_ if r["status"] == "FAIL"), "no FAIL row"))
    sb = dict(_QMock("bunched", PL).s, clip_character={"knob": "gain"})
    cases = {"growth": dict(sb, clip_character={"knob": "gain", "halves_guard": G(0.62, limit=0.64)}), "under": dict(sb, clip_character={"knob": "gain", "halves_guard": G(0.62, limit=0.625)}),
             "no date": dict(sb, clip_character={"knob": "gain", "halves_guard": {k_: v_ for k_, v_ in G(0.62).items() if k_ != "date"}}),
             "not delegated": dict(sb, clip_character={"knob": "gain", "halves_guard": G(0.62, ruling="the lead")}), "unknown field": dict(sb, clip_character={"knob": "gain", "halves_guard": G(0.62, at=5)}),
             "character mode": dict(sb, clip_mode="character", clip_character={"knob": "gain", "halves_guard": G(0.62)}),
             "level class": dict(sb, knob_class={"gain": "level", "bass": "tone"}, clip_character={"knob": "gain", "halves_guard": G(0.62)}),
             "not in quarter_knobs": dict(sb, quarter_knobs=["bass"], clip_character={"knob": "gain", "halves_guard": G(0.62)}),
             "also quarter_half_max": dict(sb, quarter_half_max={"gain": 0.8}, _quarter_half_max_note="n", clip_character={"knob": "gain", "halves_guard": G(0.62)})}
    rz = {n_: halves_guard_cfg(sp_) for n_, sp_ in cases.items()}; okc = halves_guard_cfg(dict(sb, clip_character={"knob": "gain", "halves_guard": G(0.62)}))
    chk("(d) refused: growth, under worst + 0.01, no date, not delegated, unknown field, character mode, level class, not in quarter_knobs, both overrides; a good one accepted",
        all(c_ is None and e_ for c_, e_ in rz.values()) and okc[0] is not None and abs(okc[0]["limit"] - 0.63) < 1e-9, ", ".join(f"{n_}: {'refused' if e_ else 'ACCEPTED'}" for n_, (c_, e_) in rz.items()) + f"; good {okc[0] is not None}")
    _, rows_g = run(G(0.62, limit=0.64)); gr = [r for r in run(G(0.62, limit=0.64))[0]]
    chk("(d2) a refused guard FAILs its declaration row in quarters, and the generic 60 % applies", any(r["case"] == "Clip halves guard (declaration)" and r["status"] == "FAIL" for r in rows_g)
        and all("Clip halves guard 2026" not in r["detail"] for r in gr), "")
    R_ = _QuietReport(); cc_key_rows(dict(sb, clip_character={"knob": "gain", "halves_guard": G(0.62)}), "clip_character", R_)
    st_ = {r["case"]: r["status"] for r in R_.rows}
    chk("(e) the key validator reads halves_guard: no unread-key row, a PASS declaration row", st_ == {"Clip halves guard": "PASS"}, str(st_))
    _, rw_ok = run(G(round(wmax, 4))); _, rw_off = run(G(round(wmax - 0.03, 4)))
    mw = lambda rows_: next((r for r in rows_ if r["case"] == "Clip halves guard: measured worst"), None); a_, b_ = mw(rw_ok), mw(rw_off)
    chk("(f) the measured-worst row: declared = measured PASSes (4 places, with the context); 3 points off WARNs", a_ and a_["status"] == "PASS" and f"{wmax:.2f}" in a_["detail"] and "at " in a_["detail"]
        and b_ and b_["status"] == "WARN", (a_["detail"][:110] if a_ else "no row") + " | " + (b_["status"] if b_ else "no row"))
    if verbose: print(f"halves guard self-test: {7 - fails} of 7 pass")
    return fails

def halves_watch_selftest(verbose=True, old_suite=None):
    """(2026-12-12) the halves measured-worst rows and halves_watch, on _QMock "bunched" (gain and bass both judged, bunched): (a) a
    measured-worst row (data) for each halves-judged knob, its value the unrounded max share its PASS / FAIL rows round; (b) the verdict
    rows are bit-identical to ad923ae6's t_quarters on the same mock (only the data rows are new: the 60 % rule stays the gate); (c) a
    recorded value 0.006 under the measured worst FAILs, 0.004 under PASSes, 0.006 over WARNs (stale); (d) refused, each with a FAIL
    declaration row and no watch: an unknown field, no date, recorded out of range, a knob not in quarter_knobs, a level knob, a
    quarter_half_max knob, the Clip under halves_guard, not an object. Returns the failures."""
    import io, contextlib, re, importlib.util
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    one = {"contexts": [{"name": "clean", "role": "clean", "knobs": {"gain": 0}}, {"name": "crunch", "role": "crunch", "knobs": {"bass": 3}}]}
    def run(extra, mod=None):
        m_ = mod or sys.modules[__name__]; Rp = m_.Report()
        with contextlib.redirect_stdout(io.StringIO()): m_.t_quarters(m_._QMock("bunched", dict(one, **extra)), Rp, Pool(), True, m_.guitar_di(seed=2))
        return Rp.rows
    base = run({}); wr = {r["case"]: r for r in base if r["case"].endswith("halves: measured worst")}
    sh = {k: max(max(int(a), int(b)) for r in base if r["case"].startswith(k + " (") for a, b in re.findall(r"by half (\d+)%/(\d+)%", r["detail"])) for k in ("gain", "bass")}
    okA = set(wr) == {"gain halves: measured worst", "bass halves: measured worst"} and all(r["status"] == "PASS" and "[data]" in r["detail"] for r in wr.values()) and \
          all(abs(wr[f"{k} halves: measured worst"]["data"]["worst"] * 100 - sh[k]) <= 0.5 + 1e-9 for k in sh)
    chk("(a) a measured-worst row (data) per halves-judged knob, the unrounded value its rows round", okA, "; ".join(f"{c_}: {r['detail'][7:60]}" for c_, r in wr.items()) + f" | rounded in the rows {sh}")
    op = old_suite or os.path.join(os.path.dirname(os.path.abspath(__file__)), "work", "suite_versions", "amp_sanity_ad923ae6.py")
    try:
        sp_ = importlib.util.spec_from_file_location("_hw_old", op); om = importlib.util.module_from_spec(sp_); sys.modules["_hw_old"] = om; sp_.loader.exec_module(om)
        ro = [(r["case"], r["status"], r["detail"]) for r in run({}, om)]; rn = [(r["case"], r["status"], r["detail"]) for r in base if not r["case"].endswith("halves: measured worst")]
        chk("(b) the verdict rows are bit-identical to ad923ae6's (only the data rows are new)", ro == rn, f"{len(ro)} rows old, {len(rn)} new without the data rows")
    except Exception as e_: chk("(b) against ad923ae6", False, f"{type(e_).__name__}: {e_}")
    finally: sys.modules.pop("_hw_old", None)
    wg = wr["gain halves: measured worst"]["data"]["worst"] if "gain halves: measured worst" in wr else 0.9
    W_ = lambda r_: {"halves_watch": {"gain": {"recorded": round(r_, 6), "date": "2026-12-12", "_note": "selftest"}}}
    st_ = {}
    for nm_, r_ in (("rise 0.006", wg - 0.006), ("rise 0.004", wg - 0.004), ("fall 0.006", wg + 0.006)):
        rw = [r for r in run(W_(r_)) if r["case"] == "gain halves watch"]; st_[nm_] = rw[0]["status"] if rw else "none"
    chk("(c) the watch: a rise of 0.006 FAILs, 0.004 PASSes, a fall of 0.006 WARNs (stale)", st_ == {"rise 0.006": "FAIL", "rise 0.004": "PASS", "fall 0.006": "WARN"}, str(st_))
    sb = _QMock("bunched", dict(one)).s; G0 = {"recorded": 0.6, "date": "2026-12-12"}
    bad = {"unknown field": {"halves_watch": {"gain": dict(G0, at=5)}}, "no date": {"halves_watch": {"gain": {"recorded": 0.6}}}, "recorded 1.2": {"halves_watch": {"gain": dict(G0, recorded=1.2)}},
           "not a quarters knob": {"quarter_knobs": ["bass"], "halves_watch": {"gain": G0}}, "level knob": {"knob_class": {"gain": "level", "bass": "tone"}, "halves_watch": {"gain": G0}},
           "quarter_half_max knob": {"quarter_half_max": {"bass": 0.8}, "_quarter_half_max_note": "n", "halves_watch": {"bass": G0}},
           "the guarded Clip": {"clip_mode": "plain", "quarter_knobs": ["gain", "bass"], "clip_character": {"knob": "gain", "halves_guard": {"limit": 0.63, "minimax_worst": 0.62, "date": "2026-12-12", "ruling": "delegated"}}, "halves_watch": {"gain": G0}},
           "not an object": {"halves_watch": [0.6]}}
    rz = {n_: halves_watch_cfg(dict(sb, **e_)) for n_, e_ in bad.items()}
    dr = [r for r in run({"halves_watch": {"gain": dict(G0, at=5)}}) if r["case"] in ("halves watch (declaration)", "gain halves watch")]
    chk("(d) refused (each): unknown field, no date, out of range, not a quarters knob, level knob, quarter_half_max knob, the guarded Clip, not an object; quarters FAILs the declaration and watches nothing",
        all(not c_ and e_ for c_, e_ in rz.values()) and [r["case"] for r in dr] == ["halves watch (declaration)"] and dr[0]["status"] == "FAIL",
        ", ".join(f"{n_}: {'refused' if e_ else 'ACCEPTED'}" for n_, (c_, e_) in rz.items()) + f"; rows {[(r['case'], r['status']) for r in dr]}")
    if verbose: print(f"halves watch self-test: {4 - fails} of 4 pass")
    return fails

def envelope_aud_selftest(verbose=True, old_suite=None):
    """(2026-12-12, the coordinator's ruling) per-half audibility on an envelope amp: (a) an inaudible half at a context not on the
    allow-list FAILs, tagged, at the shipped cap; (b) an allow-listed context (by name) is exempt, reported; (c) by the same knobs over
    base under another name: exempt; (d) other knobs: FAIL; the Clip knob's own value doesn't matter; (e) no inaudible half: nothing;
    (f) no envelope (or a refused one): no exemption (envelope_aud_exempt None); (g) both clip_character and clip_wide route an envelope
    amp's inaudible halves through envelope_aud_rows ahead of the clip_ceiling search; (h) against the previous suite (ad923ae6): only
    t_clip_character, t_clip_wide and main changed, nothing removed. Returns the failures."""
    import inspect, importlib.util
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    EV = {"label": "mock", "provenance": {"date": "2026-12-11", "decision": "owner chose it"}, "pdl_mean_db": [-3.6, 4.5], "each_lu_max": 3.0, "mean_lu_max": 1.9, "soft_lu_max": 1.5,
          "audibility": {"r_max": 0.99, "inaudible_allowed": ["crunch bass 10"]}, "distribution": {"quantiles_pct": [0, 100], "pdl_mean_db": [-3.5, 4.44], "each_lu": [0.19, 2.93],
          "mean_lu": [0.01, 1.76], "soft_lu": [0.06, 1.43], "R": [0.82, 0.9883]}, "contexts": {"crunch bass 10": {"volume": 7, "master": 7.5, "bass": 10}, "low gain": {"volume": 6.5}}}
    SP = {"knobs": ["volume", "master", "bass", "clip"], "base": {"volume": 5, "master": 5, "bass": 5, "clip": 0}, "fixed": {}, "clip_character": {"knob": "clip", "accepted_envelope": EV}}
    M = ["Clip 0 -> 5 not audible (difference R 0.9948, audible under 0.9858 at weight 0.94)"]
    b, i = envelope_aud_rows(SP, "low gain", {"volume": 6.5}, M)
    chk("(a) an inaudible half off the allow-list FAILs at the shipped cap, tagged", len(b) == 1 and "judged at the shipped cap" in b[0] and not i, b[0][-110:] if b else "no failure")
    b, i = envelope_aud_rows(SP, "crunch bass 10", {"volume": 7, "master": 7.5, "bass": 10}, M)
    chk("(b) an allow-listed context (by name) is exempt and says so", not b and i and "inaudible_allowed: crunch bass 10" in i[0], i[0][:110] if i else "no note")
    b, i = envelope_aud_rows(SP, "crunch, bass 10", {"volume": 7, "master": 7.5, "bass": 10, "clip": 4}, M)
    chk("(c) the same knobs over base under another name (Clip aside): exempt", not b and i and "crunch bass 10" in i[0], i[0][:110] if i else "no note")
    b, i = envelope_aud_rows(SP, "crunch, bass 9", {"volume": 7, "master": 7.5, "bass": 9}, M)
    chk("(d) other knobs: FAIL", len(b) == 1 and not i, b[0][:90] if b else "no failure")
    b, i = envelope_aud_rows(SP, "low gain", {"volume": 6.5}, [])
    chk("(e) no inaudible half: no rows", not b and not i, "")
    ne = envelope_aud_exempt(dict(SP, clip_character={"knob": "clip"}), "crunch bass 10", {"volume": 7, "master": 7.5, "bass": 10})
    nr = envelope_aud_exempt(dict(SP, clip_character={"knob": "clip", "accepted_envelope": dict(EV, each_lu_max=3.2)}), "crunch bass 10", {})
    chk("(f) no envelope, or a refused one: no exemption", ne is None and nr is None, f"{ne} {nr}")
    sc, sw = inspect.getsource(t_clip_character), inspect.getsource(t_clip_wide)
    wired = lambda src_: "envelope_aud_rows(" in src_ and src_.index("envelope_aud_rows(") < src_.index("elif af and CE and not bad:")
    chk("(g) clip_character and clip_wide route an envelope amp's inaudible halves through envelope_aud_rows before the ceiling search", wired(sc) and wired(sw), f"clip_character {wired(sc)}, clip_wide {wired(sw)}")
    old_suite = old_suite or os.path.join(os.path.dirname(os.path.abspath(__file__)), "work", "suite_versions", "amp_sanity_ad923ae6.py")
    try:
        sp = importlib.util.spec_from_file_location("_aud_old", old_suite); om = importlib.util.module_from_spec(sp); sys.modules["_aud_old"] = om; sp.loader.exec_module(om)
        me, ml = provenance_module("def envelope_aud_selftest(", "_aud_prov"); fn = lambda m_: {k: v for k, v in vars(m_).items() if inspect.isfunction(v) and v.__module__ == m_.__name__}
        fo, fm_ = fn(om), fn(me); diff = sorted(n for n in fo if n in fm_ and inspect.getsource(fo[n]) != inspect.getsource(fm_[n]))
        chk("(h) against the previous suite (ad923ae6): changed only t_clip_character, t_clip_wide, t_quarters (the halves watch, this cut) and main; nothing removed; the same TESTS",
            set(diff) <= {"t_clip_character", "t_clip_wide", "t_quarters", "main"} and set(fo) <= set(fm_) and set(me.TESTS) == set(om.TESTS), f"{ml}: changed {diff}")
    except Exception as e_: chk("(h) against the previous suite", False, f"the previous suite can't be loaded: {type(e_).__name__}: {e_}")
    finally: sys.modules.pop("_aud_old", None)
    if verbose: print(f"envelope audibility self-test: {8 - fails} of 8 pass")
    return fails

def rates_quiet_selftest(verbose=True):
    """(2026-12-06, the lead's ruling) rates_all counts a band's rate difference only where the louder render puts it over the
    threshold in quiet (Terhardt, full scale = 96 dB SPL): a linear mock whose 8 kHz render lifts the 99 Hz third octave 2 dB
    FAILs at a normal level and PASSes when the whole amp plays 80 dB down (the band far under the threshold), the band reported
    in an information row; band_spl puts a full-scale 1 kHz sine at 96 dB SPL in its band (the suite's convention). Returns the
    number of failures."""
    import contextlib, io
    from scipy.signal import butter, sosfilt
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    cs, L = band_spl(np.sin(2 * np.pi * 1000 * np.arange(SR) / SR)); b1k = int(np.argmin(np.abs(cs - 1000)))
    chk("band_spl: a full-scale 1 kHz sine reads 96 dB SPL in its band (the suite's convention: a full-scale sine = ALIAS_REF_SPL)", abs(L[b1k] - 96.0) < 0.5, f"{L[b1k]:.2f} dB SPL")
    class QMock:
        def __init__(s_, g): s_.g = g; s_.s = {"knobs": ["gain"], "gain_knobs": ["gain"], "base": {"gain": 5}, "fixed": {}, "mute_knobs": [], "rate_low_band_allowance_db": 1.0}
        def render(s_, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            x = np.asarray(x, float); y = s_.g * x
            if sr == 8000: y = y + s_.g * 0.26 * sosfilt(butter(2, [89, 110], "bandpass", fs=sr, output="sos"), x)   # (the 99 Hz third octave up about 2 dB)
            return np.stack([y, y], 1) if keep_channels else y
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    def rows(m):
        R_ = _QuietReport()
        with contextlib.redirect_stdout(io.StringIO()): t_rates_all(m, R_, Pool(), True, guitar_di(seed=2))
        return R_.rows
    loud, quiet = rows(QMock(0.5)), rows(QMock(0.5e-4))
    lb = [r for r in loud if r["case"] == "base"]; qb = [r for r in quiet if r["case"] == "base"]; qi = [r for r in quiet if r["case"] == "base: bands under the threshold in quiet (information)"]
    chk("a 2 dB 99 Hz band at 8 kHz FAILs at a normal level", bool(lb) and lb[0]["status"] == "FAIL" and "worst band" in lb[0]["detail"], lb[0]["detail"][:140] if lb else "no row")
    chk("the same 80 dB down PASSes, the band in an information row with its level vs the threshold", bool(qb) and qb[0]["status"] == "PASS" and bool(qi) and qi[0]["status"] == "PASS" and "99 Hz" in qi[0]["detail"] and "under the threshold in quiet" in qi[0]["detail"],
        (qb[0]["detail"][:100] if qb else "no row") + " | " + (qi[0]["detail"][:160] if qi else "no info row"))
    return fails

def rates_late_selftest(verbose=True):
    """(2026-12-22) rates_all's low-rate spread includes the 48 kHz render of the same input 10 ms later: a time-invariant mock's
    spread stays 0; a mock whose 99 Hz lift follows where the note falls in time (as a chorus's sweep), its low-rate path 9 ms
    late, passes; the same mock with a static 12 dB fault at 8 kHz, and one unstable at 8 kHz, still FAIL. Returns the number of
    failures."""
    import contextlib, io, re
    from scipy.signal import butter, sosfilt
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class LMock:
        def __init__(s_, mode): s_.mode = mode; s_.s = {"knobs": ["gain"], "gain_knobs": ["gain"], "base": {"gain": 5}, "fixed": {}, "mute_knobs": [], "rate_low_band_allowance_db": 1.5}
        def render(s_, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            x = np.asarray(x, float); y = 0.3 * x
            if s_.mode != "still":   # the lift in dB: 300 per second of the note's place in time (10 ms: 3 dB)
                t0 = np.flatnonzero(np.abs(x) > 1e-9)[0] / sr if np.any(np.abs(x) > 1e-9) else 0.0
                db_ = 3.0 + 300 * (t0 + (0.009 if sr <= 16000 else 0.0))
                if sr == 8000 and s_.mode == "fault": db_ += 12.0
                y = y + 0.3 * (10 ** (db_ / 20) - 1) * sosfilt(butter(2, [89, 110], "bandpass", fs=sr, output="sos"), x)
            if sr == 8000 and s_.mode == "unstable": y = y * np.exp(4 * np.arange(len(x)) / sr)
            return np.stack([y, y], 1) if keep_channels else y
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    out = {}
    for m in ("still", "moving", "fault", "unstable"):
        R_ = _QuietReport()
        with contextlib.redirect_stdout(io.StringIO()): t_rates_all(LMock(m), R_, Pool(), True, guitar_di(seed=2))
        out[m] = [r for r in R_.rows if r["case"] == "base"][0]
    sl_ = re.findall(r"level \S+ dB \(spread ([0-9.]+)", out["still"]["detail"]); sb_ = re.findall(r"bands \S+ dB \(spread ([0-9.]+)", out["still"]["detail"])
    chk("a time-invariant mock: PASS, its spread unchanged (only the resampler's 0.01 dB of level)", out["still"]["status"] == "PASS" and len(sl_) == 3 and all(float(v) <= 0.01 for v in sl_)
        and len(sb_) == 3 and all(float(v) == 0 for v in sb_), out["still"]["detail"][-180:])
    chk("a lift that moves with the note's place, the low rates 9 ms late: PASS", out["moving"]["status"] == "PASS", out["moving"]["detail"][-200:])
    chk("the same with a static 12 dB fault at 8 kHz FAILs", out["fault"]["status"] == "FAIL" and "8 kHz" in out["fault"]["detail"], out["fault"]["detail"][:180])
    chk("unstable at 8 kHz FAILs", out["unstable"]["status"] == "FAIL", out["unstable"]["detail"][:150])
    return fails

def pump_fx_selftest(verbose=True, t_fn=None):
    """(2026-12-06, the lead's ruling) pump_fx with effects in, on a mock amp (Sag 0/5/10; a post echo at 380 ms, 7 repeats, and a
    post reverb of decaying noise, both linear): (1) a dip that swells back on the dry FAILs the dry gate; (2) a monotone slow sag
    (1.5 dB at Sag 10, 250 ms) through the echo and through a 4 s reverb PASSes both rules (the old rule failed the echo case:
    its repeats of the unsagged attack over the sagged sustain, reproduced by a single 380 ms slapback over a 4 dB, 200 ms sag); (3) a wet gain riding the rail (up 6 dB as it sags) FAILs the
    wet-gain rule while the dry gate passes; (4) a 24 s reverb (its attack 20 dB down at about 8 s): the chord is held longer and the
    verdict is right (PASS), and a 90 s reverb is [not covered] (WARN), never a FAIL or a silent PASS. t_fn: the check to run
    (the old one, to show what it got wrong). Returns the number of failures."""
    import contextlib, io
    from scipy.signal import fftconvolve
    fails = 0; t_fn = t_fn or t_pump_fx
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class PMock:
        def __init__(s_, fx, sag_kind="slow", t60=4.0, rail=False, tau=0.25, depth=1.5, fb=0.6, reps=7):
            s_.sag_kind, s_.t60, s_.rail, s_.tau, s_.depth, s_.fb, s_.reps = sag_kind, t60, rail, tau, depth, fb, reps
            s_.s = {"knobs": ["sag", "master", "echo", "reverb"], "gain_knobs": ["master"], "base": {"sag": 0, "master": 5, "echo": 0, "reverb": 0}, "fixed": {}, "fx_knobs": ["echo", "reverb"],
                    "pump_fx": {"grid": {"sag": [0, 5, 10]}, "contexts": [{}], "fx": [fx]}}
        def render(s_, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            k = dict(s_.s["base"], **kn); x = np.asarray(x, float); t = np.arange(len(x)) / sr; sg = float(k["sag"]) / 10
            D = s_.depth * (1 - np.exp(-t / s_.tau)) if s_.sag_kind == "slow" else 4.0 * (np.exp(-t / 0.5) - np.exp(-t / 0.06))   # dB the supply takes off
            y = np.tanh(3 * x) / 3 * 10 ** (-sg * D / 20); wet = np.zeros_like(y)
            if float(k["echo"]) > 0:
                n = int(0.38 * sr)
                for r in range(1, s_.reps + 1):
                    if r * n < len(y): wet[r * n:] += float(k["echo"]) / 10 * (s_.fb ** (r - 1) if s_.reps == 1 else s_.fb ** r) * y[:len(y) - r * n]
            if float(k["reverb"]) > 0:
                L_ = min(len(y), int(min(s_.t60, 30.0) * sr)); ir = np.random.default_rng(5).normal(0, 1, L_) * np.exp(-np.arange(L_) / sr * 6.91 / s_.t60)
                wet += float(k["reverb"]) / 10 * 0.5 * fftconvolve(y, ir / np.sqrt(np.sum(ir ** 2)))[:len(y)]
            if s_.rail: wet = wet * 10 ** (6 * sg * (1 - np.exp(-t / 0.25)) / 20)
            out = y + wet; return np.stack([out, out], 1) if keep_channels else out
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    def rows(m):
        R_ = _QuietReport()
        with contextlib.redirect_stdout(io.StringIO()): t_fn(m, R_, Pool(), True)
        return {r["case"]: r for r in R_.rows}
    E, V = {"echo": 5}, {"reverb": 5}
    out = {nm: rows(m) for nm, m in (("swell", PMock(E, "swell")), ("echo", PMock(E)), ("reverb", PMock(V)), ("slap", PMock({"echo": 10}, tau=0.2, depth=4.0, reps=1, fb=1.0)), ("rail", PMock(E, rail=True)), ("long", PMock(V, t60=24.0)), ("vlong", PMock(V, t60=90.0)))}
    g = lambda nm, c: out[nm].get(c, {"status": "-", "detail": "no row"})
    sw = g("swell", "base + echo 5")
    chk("(1) a dip that swells back on the dry FAILs the dry gate", sw["status"] == "FAIL", sw["detail"][:150])
    C2 = (("echo", "echo 5"), ("reverb", "reverb 5"), ("slap", "echo 10"))
    ok2 = all(g(nm, f"base + {fx_}")["status"] == "PASS" and g(nm, f"base + {fx_}: wet gain")["status"] == "PASS" for nm, fx_ in C2)
    chk("(2) a monotone slow sag through the 380 ms echo (7 repeats), a 4 s reverb and a single 380 ms slapback (4 dB, 200 ms sag: the old rule's false FAIL) PASSes both rules", ok2,
        " | ".join(f"{nm}: dry {g(nm, f'base + {fx_}')['status']}, wet {g(nm, f'base + {fx_}: wet gain')['status']} ({g(nm, f'base + {fx_}: full mix (information)')['detail'][:80]})" for nm, fx_ in C2))
    rd, rw = g("rail", "base + echo 5"), g("rail", "base + echo 5: wet gain")
    chk("(3) a wet gain riding the rail FAILs the wet-gain rule (the dry gate passes)", rd["status"] == "PASS" and rw["status"] == "FAIL", f"dry {rd['status']}; wet {rw['status']}: {rw['detail'][:140]}")
    lw, ln_ = g("long", "base + reverb 5: wet gain"), g("vlong", "base + reverb 5: wet gain [not covered]")
    chk("(4) a 24 s reverb: held longer, the right verdict (PASS); a 90 s reverb: [not covered] WARN, no FAIL", lw["status"] == "PASS" and "held" in lw["detail"] and ln_["status"] == "WARN"
        and not any(r["status"] == "FAIL" for r in out["vlong"].values()), f"24 s: {lw['status']} {lw['detail'][-90:]}; 90 s: {ln_['status']} {ln_['detail'][:100]}")
    return fails

class _PNMock:
    """(pump_netlist_selftest) Sag 0/5/10, a linear dry with a monotone 1.5 dB sag, and a post echo (380 ms, 5 repeats) whose level
    follows the supply oppositely on the two channels (channel 1 down 3 dB, channel 2 up 6 dB at Sag 10, as Hanwell's two power
    sections on one sagging supply see its plate's different L/R): its full / dry ratio on channel 2 rises past pump_db"""
    def __init__(s_, ref=None, ctxs=({},), grid=(0, 5, 10)):
        s_.s = {"knobs": ["sag", "master", "echo"], "gain_knobs": ["master"], "base": {"sag": 0, "master": 5, "echo": 0}, "fixed": {}, "fx_knobs": ["echo"],
                "pump_fx": dict({"grid": {"sag": list(grid)}, "contexts": [dict(c) for c in ctxs], "fx": [{"echo": 5}]}, **({"netlist_ref": ref} if ref is not None else {}))}
    def render(s_, x, kn, cab=True, sr=SR, keep_channels=False, **a):
        k = dict(s_.s["base"], **kn); x = np.asarray(x, float); t = np.arange(len(x)) / sr; sg = float(k["sag"]) / 10
        y = np.tanh(3 * x) / 3 * 10 ** (-sg * 1.5 * (1 - np.exp(-t / 0.25)) / 20) * (1 + 0.02 * float(k["master"])); wet = np.zeros_like(y); n = int(0.38 * sr)
        if float(k["echo"]) > 0:
            for r in range(1, 6):
                if r * n < len(y): wet[r * n:] += float(k["echo"]) / 10 * 0.6 ** r * y[:len(y) - r * n]
        o = np.stack([y + wet * 10 ** (-3 * sg / 20), y + wet * 10 ** (6 * sg / 20)], 1)
        return o if keep_channels else o.mean(1)

def pump_netlist_selftest(verbose=True, old_suite=None):
    """(2026-12-09, the lead's ruling) the netlist-reference mode of pump_fx's wet-gain rows, on _PNMock (channel 2's wet gain
    rises past pump_db at Sag 10, as Hanwell's does on its own netlist): (a) no netlist_ref: the rows are bit-identical to the
    39e9725c suite's and the wet-gain row FAILs on the generic limit; (b) the engine's own values +0.1 dB as the netlist's at
    Sag 10, both levels: PASS, the row tagged with the provenance and tolerance; (c) off by 0.4 dB: FAIL "differs"; (d) a
    reference at medium only: the hard chord over pump_db with no netlist value FAILs; (e) a second wet-gain row (master 10) with
    no references: [not covered] WARN, FAIL under --strict, and that row judged on the generic limit (FAIL); (f) refused
    declarations (no provenance, tol 0.6, a row copied from another, an unknown row, a point off the grid, the reference point,
    a bad level, the wrong number of channels): the declaration FAILs and every row falls back to the generic limit. Returns the
    number of failures."""
    import io, contextlib, importlib.util
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    def rows(m, fn=None, strict=False):
        R_ = _QuietReport(); R_.pump_wet = {}; so = STRICT["on"]; STRICT["on"] = strict
        try:
            with contextlib.redirect_stdout(io.StringIO()): (fn or t_pump_fx)(m, R_, Pool(), True)
        finally: STRICT["on"] = so
        return {r["case"]: r for r in R_.rows}, R_.pump_wet
    W = "base + echo 5"; PROV = {"netlist_commit": "abc1234", "script": "hardware/pumpfx_ref.py"}
    g0, wet = rows(_PNMock())
    op = old_suite or os.path.join(os.path.dirname(os.path.abspath(__file__)), "work", "suite_versions", "amp_sanity_39e9725c.py")
    if os.path.exists(op):
        sp_ = importlib.util.spec_from_file_location("_as_39e9725c_p", op); om = importlib.util.module_from_spec(sp_); sp_.loader.exec_module(om)
        Ro = om._QuietReport()
        with contextlib.redirect_stdout(io.StringIO()): om.t_pump_fx(_PNMock(), Ro, Pool(), True)
        same = [(r["case"], r["status"], r["detail"]) for r in Ro.rows] == [(r["case"], r["status"], r["detail"]) for r in g0.values()]
    else: same = False
    w0 = g0.get(f"{W}: wet gain", {"status": "-", "detail": "no row"})
    chk("(a) no netlist_ref: bit-identical to 39e9725c; the wet gain FAILs on the generic limit", same and w0["status"] == "FAIL" and "netlist" not in w0["detail"], f"identical {same}; {w0['status']}: {w0['detail'][:120]}")
    W_ = wet.get(W, {}); s10 = ((("sag", 10.0),),)
    def ref(off, levels=("hard", "medium")): return [{"at": {"sag": 10}, "level": lv, "db": [round(W_[(s10[0], lv, c)][0] + off, 3) for c in (0, 1)]} for lv in levels]
    have = all((s10[0], lv, c) in W_ for lv in ("hard", "medium") for c in (0, 1))
    over = [kk for kk, v in W_.items() if v[0] > LIMITS["pump_db"]]
    rb, _ = rows(_PNMock({"provenance": PROV, "tol_db": 0.25, "rows": {W: ref(0.1)}})); wb = rb.get(f"{W}: wet gain", {"status": "-", "detail": "no row"})
    chk("(b) the netlist's values within 0.25 dB: PASS, tagged with the provenance", have and over and all(kk[0] == s10[0] for kk in over) and wb["status"] == "PASS" and "[netlist reference ±0.25 dB; netlist abc1234, hardware/pumpfx_ref.py]" in wb["detail"]
        and rb.get("netlist reference (declaration)", {}).get("status") == "PASS", f"over the generic limit at {len(over)} point(s) (all Sag 10: {all(kk[0] == s10[0] for kk in over)}); {wb['status']}: {wb['detail'][:200]}")
    rc, _ = rows(_PNMock({"provenance": PROV, "tol_db": 0.25, "rows": {W: ref(0.4)}})); wc = rc.get(f"{W}: wet gain", {"status": "-", "detail": "no row"})
    chk("(c) off by 0.4 dB: FAIL, differs", wc["status"] == "FAIL" and "differs:" in wc["detail"], wc["detail"][:160])
    rd, _ = rows(_PNMock({"provenance": PROV, "tol_db": 0.25, "rows": {W: ref(0.0, ("medium",))}})); wd = rd.get(f"{W}: wet gain", {"status": "-", "detail": "no row"})
    chk("(d) references at medium only: the hard chord over the limit with no netlist value FAILs", wd["status"] == "FAIL" and "no netlist value here" in wd["detail"] and "hard flat, channel 2" in wd["detail"], wd["detail"][:200])
    two = dict(ctxs=({}, {"master": 10}))
    re_, _ = rows(_PNMock({"provenance": PROV, "tol_db": 0.25, "rows": {W: ref(0.0)}}, **two)); rs_, _ = rows(_PNMock({"provenance": PROV, "tol_db": 0.25, "rows": {W: ref(0.0)}}, **two), strict=True)
    M = "master 10 + echo 5"; nc_, ncs = re_.get(f"{M}: wet gain netlist reference [not covered]", {}), rs_.get(f"{M}: wet gain netlist reference [not covered]", {})
    chk("(e) a row with no references: [not covered] WARN (FAIL under --strict), judged on the generic limit", nc_.get("status") == "WARN" and ncs.get("status") == "FAIL" and re_.get(f"{M}: wet gain", {}).get("status") == "FAIL"
        and "netlist" not in re_.get(f"{M}: wet gain", {}).get("detail", "netlist") and re_.get(f"{W}: wet gain", {}).get("status") == "PASS",
        f"{nc_.get('status')} / strict {ncs.get('status')}; its row {re_.get(f'{M}: wet gain', {}).get('status')}; the referenced row {re_.get(f'{W}: wet gain', {}).get('status')}")
    good = ref(0.0); bad = {"no provenance": {"tol_db": 0.25, "rows": {W: good}}, "tol 0.6": {"provenance": PROV, "tol_db": 0.6, "rows": {W: good}}, "no tol": {"provenance": PROV, "rows": {W: good}},
        "copied row": {"provenance": PROV, "tol_db": 0.25, "rows": {W: good, M: [dict(e) for e in good]}}, "unknown row": {"provenance": PROV, "tol_db": 0.25, "rows": {W: good, "gain 10 + echo 5": good[:1]}},
        "off the grid": {"provenance": PROV, "tol_db": 0.25, "rows": {W: [dict(good[0], at={"sag": 7})]}}, "reference point": {"provenance": PROV, "tol_db": 0.25, "rows": {W: [dict(good[0], at={"sag": 0})]}},
        "bad level": {"provenance": PROV, "tol_db": 0.25, "rows": {W: [dict(good[0], level="soft")]}}, "one channel": {"provenance": PROV, "tol_db": 0.25, "rows": {W: [dict(good[0], db=good[0]["db"][:1])] + good[1:]}}}
    res = {}
    for n_, nr in bad.items():
        r_, _ = rows(_PNMock(nr, **two)); d_ = r_.get("netlist reference (declaration)", {}); w_ = r_.get(f"{W}: wet gain", {})
        res[n_] = (d_.get("status") == "FAIL" and w_.get("status") == "FAIL" and "netlist reference" not in w_.get("detail", "netlist reference")) if n_ != "one channel" else (w_.get("status") == "FAIL" and "1 netlist value(s) for 2 output channel(s)" in w_.get("detail", ""))
    chk("(f) refused declarations FAIL and fall back to the generic limit (one channel short: the row FAILs on it)", all(res.values()), ", ".join(f"{n_} {'ok' if v_ else 'WRONG'}" for n_, v_ in res.items()))
    return fails

def stale_selftest(verbose=True):
    """(2026-12-02) the content guard: a matching stamp PASSes; a source edited after the build FAILs (with its mtime set back
    earlier than the CLI's, which an mtime check would pass); a missing stamp FAILs; a missing CLI FAILs; a spec without
    engine_sources FAILs; (2026-12-10) a "~/..." spice_null.engine.cli is expanded (the stamped CLI PASSes, a missing one names
    the expanded path). Returns the number of failures."""
    import tempfile, contextlib, io
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    d = tempfile.mkdtemp(prefix="stale_"); src = os.path.join(d, "Engine.h"); cli = os.path.join(d, "amp_cli")
    open(src, "w").write("gain = 1;"); os.utime(src, (1000, 1000)); open(cli, "w").write("x"); spec = {"engine_sources": [os.path.join(d, "*.h")]}
    with contextlib.redirect_stdout(io.StringIO()): write_stamps(spec, [cli])
    # (2026-12-03) --stamp refuses an unrebuilt binary: the source edited after the build (newer than the CLI), stamped again
    open(src, "w").write("gain = 3;"); os.utime(src, (os.path.getmtime(cli) + 10,) * 2)
    try:
        with contextlib.redirect_stdout(io.StringIO()): write_stamps(spec, [cli]); refused = None
    except SystemExit as e: refused = str(e)
    chk("--stamp refuses a binary older than a source", bool(refused) and "rebuild, then stamp" in refused, refused or "stamped an unrebuilt binary")
    open(src, "w").write("gain = 1;"); os.utime(src, (1000, 1000))
    class A_: s = spec; cli32 = None
    A_.cli = cli; ok_ = stale_binaries(A_())
    open(src, "w").write("gain = 2;"); os.utime(src, (1000, 1000)); edited = stale_binaries(A_())
    open(src, "w").write("gain = 1;"); os.remove(cli + ".stamp"); nostamp = stale_binaries(A_())
    # (2026-12-10) a "~/..." spice_null.engine.cli: the stamped CLI under HOME, not "missing"
    oh = os.environ.get("HOME"); os.environ["HOME"] = d; A_.s = dict(spec, spice_null={"engine": {"cli": "~/amp_cli"}})
    try:
        os.utime(src, (1000, 1000))
        with contextlib.redirect_stdout(io.StringIO()): write_stamps(spec, [cli])
        tilde = stale_binaries(A_()); tilde_gone = stale_binaries(type("B_", (), {"s": dict(spec, spice_null={"engine": {"cli": "~/gone"}}), "cli": cli, "cli32": None})())
    finally:
        if oh is None: os.environ.pop("HOME", None)
        else: os.environ["HOME"] = oh
    chk("a ~ path in spice_null.engine.cli is expanded", tilde == [] and bool(tilde_gone) and tilde_gone[0][1] == "missing" and tilde_gone[0][0] == os.path.join(d, "gone"),
        f"~/amp_cli (stamped): {tilde or 'PASS'}; ~/gone: {tilde_gone}")
    A_.s = spec
    A_.cli = os.path.join(d, "gone"); gone = stale_binaries(A_()); A_.s = {}; none = stale_binaries(A_())
    chk("the content guard", ok_ == [] and bool(edited) and "other sources" in edited[0][1] and bool(nostamp) and "stamp" in nostamp[0][1] and bool(gone) and bool(none) and none[0][0] == "engine_sources",
        f"matching: {ok_ or 'PASS'}; edited after the build (older mtime): {edited[0][1][:70] if edited else 'PASS?'}; no stamp: {nostamp[0][1][:40] if nostamp else 'PASS?'}; missing CLI: {gone[0][1] if gone else 'PASS?'}; no engine_sources: {none[0][0] if none else 'PASS?'}")
    return fails

_SHARD_TEST_CALLS = {}

def shard_selftest(verbose=True):
    """(2026-12-01) --shard / --merge on a mock check with a lambda mapped over the same values for two knobs (closing over the
    knob: the sweep's pattern, which collided before the closure entered the key), and three pool.map stages: stage 1 (24 settings, numpy results), stage 3
    (7 items, independent) and stage 2 (built from stage 1's results, so no shard reaches it). (a) every stage-1 and stage-3 item
    is computed in exactly one of N = 3 shards; (b) the merge (through shard files on disk) gives the unsharded run's rows exactly,
    computing only stage 2 itself; (c) a missing shard, or a shard from another spec, stops the merge. Returns the failures."""
    import io, contextlib, tempfile
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    calls = _SHARD_TEST_CALLS; calls.update(f1=0, f2=0, f3=0)   # (a module global: a counter in the closure would change the keys)
    def f1(j):
        _SHARD_TEST_CALLS["f1"] += 1; k, v = j; return j, np.sin(np.arange(64) * (k + 1) * 0.01) * v
    def f2(j):
        _SHARD_TEST_CALLS["f2"] += 1; return j, float(np.sum(j[1] ** 2))
    def f3(j):
        _SHARD_TEST_CALLS["f3"] += 1; return j, {"sq": j * j, "arr": np.full(3, j, float)}
    def mock_check(amp, R, pool, quick):
        def bump(j):   # closes over a real Amp, whose render counter moves as a run goes (keyed by what it renders, not its pickle)
            amp.n += 1; return j, j * 2
        r4 = pool.map(bump, list(range(5)))
        res = pool.map(f1, [(k, 0.5 + 0.1 * k) for k in range(24)]); r3 = pool.map(f3, list(range(7)))
        for knob in ("a", "b"):   # the same lambda over the same values, closing over a different knob (the sweep's pattern)
            lv = dict(pool.map(lambda v: (v, v * (3.0 if knob == "a" else 5.0)), [1, 2, 3]))
            R.check("mock", f"knob {knob}", True, " ".join(f"{lv[v]:g}" for v in (1, 2, 3)))
        r3 = dict(r3)
        res = dict(res); jobs2 = [(k, y) for (k, v), y in res.items() if v > 1.5]; r2 = dict((j[0], e) for j, e in pool.map(f2, jobs2))
        for (k, v), y in res.items(): R.check("mock", f"setting {k}", float(np.max(y)) < 1.8, f"peak {float(np.max(y)):.6f}" + (f", energy {r2[k]:.6f}" if k in r2 else ""))
        R.check("mock", "stage 3", sum(d["sq"] for d in r3.values()) == 91, f"{sum(float(d['arr'].sum()) for d in r3.values()):.1f}")
        R.check("mock", "amp closure", True, " ".join(str(v) for _, v in r4))
    def Amp_(): return Amp({"cli": "/usr/bin/true", "io": "f32", "base": {}})
    old = dict(TESTS); TESTS.clear(); TESTS["mock"] = mock_check; n = 3; tmp = tempfile.mkdtemp(prefix="shardtest_")
    meta = {"tier": "quick", "only": None, "skip": None, "ci": False, "spec_sha256": "x", "suite_sha256": "y", "cli_sha256": "z", "cli32_sha256": None}
    try:
        with ThreadPoolExecutor(2) as ex:
            Ru = Report()
            with contextlib.redirect_stdout(io.StringIO()): run_checks(Amp_(), Ru, ex, True, None)
            owned = {}; paths = []
            for i in range(n):
                sp = ShardPool(ex, "shard", i, n)
                with contextlib.redirect_stdout(io.StringIO()): run_checks(Amp_(), _QuietReport(), sp, True, None, shard=True)
                for k in sp.owned: owned[k] = owned.get(k, 0) + 1
                pth = os.path.join(tmp, f"s{i + 1}.json" + (".gz" if i == 0 else "")); write_shard(pth, meta, i, n, sp, 0.0); paths.append(pth)
            want = {_item_key(_site(f1), (k, 0.5 + 0.1 * k)) for k in range(24)} | {_item_key(_site(f3), j) for j in range(7)}
            want_n = len(want) + 3 + 5   # and knob a's lambda (a shard stops at its result; knob b's is the merge's), and bump's 5
            chk("every item in exactly one shard", want <= set(owned) and len(owned) == want_n and all(v == 1 for v in owned.values()), f"{len(owned)} items over {n} shards (want {want_n}), each once: {all(v == 1 for v in owned.values())}")
            shards = read_shards(paths); probs = check_shards(shards, meta); cache = {}
            for s_ in shards: cache.update(s_["items"])
            calls.update(f1=0, f2=0, f3=0); Rm = Report(); rp = ShardPool(ex, "replay", cache=cache)
            with contextlib.redirect_stdout(io.StringIO()): run_checks(Amp_(), Rm, rp, True, None)
            same = [(r["test"], r["case"], r["status"], r["detail"]) for r in Ru.rows] == [(r["test"], r["case"], r["status"], r["detail"]) for r in Rm.rows]
            chk("the merge equals the unsharded run", not probs and same and calls["f1"] == 0 and calls["f3"] == 0 and rp.stats["computed"] == calls["f2"] + 3 and calls["f2"] == len([k for k in range(24) if 0.5 + 0.1 * k > 1.5]),
                f"{len(Rm.rows)} rows identical: {same}; recomputed in the merge: stage 1 {calls['f1']}, stage 3 {calls['f3']}, stage 2 {calls['f2']} (dependent)")
            # (d) a second round: each shard replays round 1 and computes its share of what round 1 did not reach
            prior = dict(cache); r2 = {}; paths2 = []
            for i in range(n):
                sp = ShardPool(ex, "shard", i, n, prior=prior)
                with contextlib.redirect_stdout(io.StringIO()): run_checks(Amp_(), _QuietReport(), sp, True, None, shard=True)
                for k in sp.owned: r2[k] = r2.get(k, 0) + 1
                pth = os.path.join(tmp, f"r2_s{i + 1}.json.gz"); write_shard(pth, dict(meta, round=2), i, n, sp, 0.0); paths2.append(pth)
            both = read_shards(paths + paths2); cache2 = {}
            for s_ in both: cache2.update(s_["items"])
            _SHARD_TEST_CALLS.update(f1=0, f2=0, f3=0); Rm2 = Report(); rp2 = ShardPool(ex, "replay", cache=cache2)
            with contextlib.redirect_stdout(io.StringIO()): run_checks(Amp_(), Rm2, rp2, True, None)
            same2 = [(r["test"], r["case"], r["status"], r["detail"]) for r in Ru.rows] == [(r["test"], r["case"], r["status"], r["detail"]) for r in Rm2.rows]
            chk("a second round: nothing computed twice, the merge computes less, the same rows", not (set(r2) & set(owned)) and all(v == 1 for v in r2.values()) and same2 and rp2.stats["computed"] < rp.stats["computed"] and not check_shards_rounds(both, meta),
                f"round 2 computed {len(r2)} new items; the merge computes {rp2.stats['computed']} (one round: {rp.stats['computed']}); rows identical: {same2}")
            p1 = check_shards(shards[:1] + shards[2:], meta); p2 = check_shards(shards, dict(meta, spec_sha256="other"))
            chk("a missing or foreign shard stops the merge", any("missing shard(s) [2]" in p for p in p1) and any("spec_sha256" in p for p in p2), "; ".join(p1 + p2)[:200])
    finally:
        TESTS.clear(); TESTS.update(old)
    return fails

def switch_in_real_selftest(verbose=True):
    """(2026-12-01, the lead's ruling) switch_in on the real DIs, and switch_dead. Mocks with a Drive switch at 0.1 whose travel
    tilts the top end (a 2 kHz high-pass blended in by drive / 10):
    (a) "jump": past the switch, +2.8 dB of gain where the input's 100 ms level is under -24 dBFS, fading to none at -20 (Clay's
        DIs play there, the synthetic DI's loud envelope mostly above): on the real DIs the switch reads about +2 LU and FAILs,
        while the synthetic DI's top-15-dB envelope moves well under 0.5 dB (the old rule's measure: it passed);
    (b) "clean": no jump: switch_in PASSes and the stretch 0.1 -> 2.6 moves (switch_dead PASS);
    (c) "dead": no jump, the tilt starts only at drive 4: switch_dead FAILs;
    (d) a switches entry fx 0 -> 0.06 joins switch_in automatically. Returns the number of failures."""
    import io, contextlib
    from scipy.signal import lfilter, butter, sosfilt
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    if not switch_in_dis(type("A", (), {"s": {}})(), 6.0)[0]:
        if verbose: print("  SKIP  switch_in on the real DIs: no real DI here")
        return 0
    hp = butter(1, 2000, "hp", fs=SR, output="sos"); al = np.exp(-1 / (0.1 * SR))
    class Mock:
        def __init__(s, kind):
            s.kind = kind; s.s = {"knobs": ["drive", "fx"], "gain_knobs": ["drive"], "base": {"drive": 0, "fx": 0}, "fixed": {}, "contexts": [{"name": "ctx", "knobs": {}}],
                                  "switch_in": {"drive": {"at": 0.1, "min_level_db": -0.5, "max_level_db": 0.5}}, "switches": [{"knob": "fx", "from": 0, "to": 0.06}], "switch_in_seconds": 8}
        def render(s, x, kn, cab=True, sr=SR, **a):
            x = np.asarray(x, float); d = dict(s.s["base"], **kn)["drive"]
            t = (max(d - 4, 0) / 6) if s.kind == "dead" else d / 10
            y = x + t * sosfilt(hp, x)
            if s.kind == "jump" and d >= 0.1:
                e = 10 * np.log10(lfilter([1 - al], [1, -al], x ** 2) + 1e-20); y = y * 10 ** (2.8 * np.clip((-20 - e) / 4, 0, 1) / 20)
            return np.tanh(y)
    class Pool:
        def map(s, f, it): return iter(list(map(f, it)))   # (2026-12-02) a one-shot iterator, as ThreadPoolExecutor.map
    out = {}
    di = guitar_di()
    for kind in ("jump", "clean", "dead"):
        Rp = Report()
        with contextlib.redirect_stdout(io.StringIO()): t_switch_in(Mock(kind), Rp, Pool(), True, di)
        out[kind] = Rp.rows
    def row(kind, test, start): return next((r for r in out[kind] if r["test"] == test and r["case"].startswith(start)), None)
    j = row("jump", "switch_in", "drive 0 -> 0.1"); m = Mock("jump"); c = di[:int(9 * SR)]
    env = loud_level(m.render(c, {"drive": 0.1})) - loud_level(m.render(c, {"drive": 0}))
    chk("a +2 LU jump on music, not on the synthetic envelope: FAIL", j is not None and j["status"] == "FAIL" and "real DIs" in j["detail"] and abs(env) < 0.5,
        f"synthetic top-15-dB envelope {env:+.2f} dB (the old measure, limit 0.5); " + ((j["status"] + ": " + j["detail"][:230]) if j else "no row"))
    c_ = row("clean", "switch_in", "drive 0 -> 0.1"); cd = row("clean", "switch_dead", "drive 0.1 -> 2.6")
    chk("no jump, a moving stretch: PASS", c_ is not None and c_["status"] == "PASS" and cd is not None and cd["status"] == "PASS", ((c_["detail"][:120] + " | " + cd["detail"]) if c_ and cd else "no row"))
    dd = row("dead", "switch_dead", "drive 0.1 -> 2.6")
    chk("a dead stretch after the switch: FAIL", dd is not None and dd["status"] == "FAIL", (dd["status"] + ": " + dd["detail"]) if dd else "no row")
    fx = row("clean", "switch_in", "fx 0 -> 0.06")
    chk("a switched knob named in switches joins switch_in", fx is not None and "[auto" in fx["case"], fx["case"] if fx else "no row")
    return fails

def alias_music_mute_selftest(verbose=True):
    """(2026-12-01, the lead's ruling) alias_music judges near-mute settings (no "muted" skip; the level raise is capped instead),
    judges a 32x render that is silent (no silent pass), and names random settings by the knobs rendered (the effects off). A mock
    whose engine adds noise at -50 dBFS only below gain 1, where its 32x build renders exact silence: the random group FAILs at a
    gain-under-1 setting, and every effect knob in the row's names reads 0. Before: gain under 1 was skipped as muted, a silent
    32x render was dropped ("silent"), and the names showed the effect values drawn, not the 0 rendered. Returns the failures."""
    import io, contextlib, re
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    if alias_music_stimulus(type("A", (), {"s": {}})(), 2.0)[0] is None:
        if verbose: print("  SKIP  alias_music near-mute settings: no real DI here")
        return 0
    seen = []
    class Mock:
        def __init__(s, eng): s.eng = eng; s.s = {"knobs": ["g", "fx"], "gain_knobs": ["g"], "fx_knobs": ["fx"], "base": {"g": 5, "fx": 0}, "fixed": {}}
        def render(s, x, kn, cab=True, sr=SR, **a):
            g = dict(s.s["base"], **kn)["g"]; seen.append(dict(kn)); y = (g / 10) * np.tanh(np.asarray(x, float))
            if s.eng and g < 1: y = y + 10 ** (-50 / 20) * np.random.default_rng(1).normal(0, 1, len(y))
            return y
    class Pool:
        def map(s, f, it): return iter(list(map(f, it)))   # (2026-12-02) a one-shot iterator, as ThreadPoolExecutor.map
    eng, ref = Mock(True), Mock(False); old = (globals()["amp32"], TIER["name"], ALIAS_MUSIC_TIER["quick"]["random"])
    globals()["amp32"] = lambda a: ref; TIER["name"] = "quick"; ALIAS_MUSIC_TIER["quick"]["random"] = 12; Rp = Report()
    try:
        with contextlib.redirect_stdout(io.StringIO()): t_alias_music(eng, Rp, Pool(), True)
    finally: globals()["amp32"], TIER["name"], ALIAS_MUSIC_TIER["quick"]["random"] = old
    rnd = [r for r in Rp.rows if r["test"] == "alias_music" and "random" in r["case"]]
    low = [k for k in seen if k.get("g", 5) < 1]
    chk("near-mute settings judged, silent 32x render judged", bool(rnd) and rnd[0]["status"] == "FAIL" and bool(low) and re.search(r"worst [^,]*? at [0-9]+ Hz, g=0", rnd[0]["detail"]) is not None,
        f"{len(low)} renders under gain 1; " + ((rnd[0]["status"] + ": " + rnd[0]["detail"][:170]) if rnd else "no random row"))
    fx = re.findall(r"fx=([^ ,)]+)", rnd[0]["detail"]) if rnd else []
    chk("random settings named by the knobs rendered (effects off)", bool(fx) and all(v == "0" for v in fx) and all(k.get("fx", 0) == 0 for k in seen), f"fx in the names: {sorted(set(fx))}")
    return fails

def clip_half_rule_selftest(verbose=True):
    """(2026-11-30, ruled) audibility_steps 2 judges each half on R alone and the descriptors over the whole 0-10: a mock Clip (an
    even-order term growing with it) whose crest moves past its JND over 0-10 but not within either half (the JND placed between,
    the other descriptors' JNDs out of reach) PASSes by the default half_rule "R" and FAILs by "R+desc"; with the crest JND also
    out of reach (no descriptor over the whole travel) it FAILs. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    PM = _perceptual(); di = guitar_di(seed=2); clip_ = di[:int(9 * SR)]
    class Mock:
        def __init__(s, cc): s.s = {"knobs": ["clip"], "quarter_knobs": ["clip"], "gain_knobs": ["clip"], "base": {"clip": 0}, "fixed": {}, "contexts": [{"name": "ctx", "knobs": {}}], "clip_character": cc}
        def render(s, x, kn, cab=True, **a):
            x = np.asarray(x, float); m = {**s.s["base"], **kn}.get("clip", 0) / 10; f0 = np.tanh(6 * x) / 6
            return f0 + 3.0 * m * f0 ** 2
    m0 = Mock({}); cr = {v: PM.crest_db(m0.render(clip_, {"clip": v})) for v in (0, 5, 10)}
    h = max(abs(cr[5] - cr[0]), abs(cr[10] - cr[5])); w = abs(cr[10] - cr[0])
    if not (h < w): chk("half_rule (mock)", False, f"the mock's crest does not add up over the travel: halves {h:.3f}, whole {w:.3f}"); return fails
    big = {"min_spread_db": 1e9, "min_rough_rel": 1e9, "min_attack_db": 1e9, "min_sharp_rel": 1e9}
    from concurrent.futures import ThreadPoolExecutor
    import io, contextlib
    def run(extra):
        cc = dict({"knob": "clip", "contexts": [{"name": "ctx", "knobs": {}}], "audibility_steps": 2}, **big, **extra); Rp = Report()
        with ThreadPoolExecutor(2) as pool, contextlib.redirect_stdout(io.StringIO()): t_quarters(Mock(cc), Rp, pool, True, di)
        return {r["case"]: r for r in Rp.rows}.get("clip (ctx)")
    jn = (h + w) / 2
    a, b, c = run({"min_crest_db": jn}), run({"min_crest_db": jn, "half_rule": "R+desc"}), run({"min_crest_db": 1e9})
    chk("half_rule R: halves on R, crest past its JND over 0-10 only", a["status"] == "PASS", f"crest JND {jn:.3f} dB (halves {h:.3f}, whole {w:.3f}): {a['detail'][a['detail'].find('by half'):][:120]}")
    chk("half_rule R+desc: the same fails", b["status"] == "FAIL", b["detail"][:120])
    chk("half_rule R: no descriptor over the whole travel fails", c["status"] == "FAIL" and "whole travel" in c["detail"], c["detail"][:120])
    return fails

def clip_desc_cont_selftest(verbose=True):
    """(2026-11-30, ruled) the whole-travel descriptor's JND fraction, continuous in R over 0-10 (audibility_steps 2, half_rule R),
    on a mock Clip (an even-order term growing with it, strength k) through the quarters check: a large change (R 0-10 under
    0.90) with every descriptor's JND out of reach PASSes; a smaller one (R 0-10 near 0.95) with none reachable FAILs; and in
    between the crest's JND set just under and just over crest / fraction flips the verdict. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    chk("clip_desc_fraction", abs(clip_desc_fraction(0.985) - 1) < 1e-9 and clip_desc_fraction(0.90) == 0 and clip_desc_fraction(0.80) == 0 and abs(clip_desc_fraction(0.9425) - 0.5) < 1e-9,
        f"R 0.985 -> {clip_desc_fraction(0.985):.2f}, 0.9425 -> {clip_desc_fraction(0.9425):.2f}, 0.90 -> {clip_desc_fraction(0.90):.2f}, 0.80 -> {clip_desc_fraction(0.80):.2f}")
    PM = _perceptual(); di = guitar_di(seed=2); clip_ = di[:int(9 * SR)]
    class Mock:
        def __init__(s, k, cc): s.k = k; s.s = {"knobs": ["clip"], "quarter_knobs": ["clip"], "gain_knobs": ["clip"], "base": {"clip": 0}, "fixed": {}, "contexts": [{"name": "ctx", "knobs": {}}], "clip_character": cc}
        def render(s, x, kn, cab=True, **a):
            x = np.asarray(x, float); m = {**s.s["base"], **kn}.get("clip", 0) / 10; f0 = np.tanh(6 * x) / 6
            return f0 + s.k * m * f0 ** 2
    from concurrent.futures import ThreadPoolExecutor
    import io, contextlib
    big = {"min_spread_db": 1e9, "min_rough_rel": 1e9, "min_attack_db": 1e9, "min_sharp_rel": 1e9}
    def run(k, crest_jnd):
        cc = dict({"knob": "clip", "contexts": [{"name": "ctx", "knobs": {}}], "audibility_steps": 2, "min_crest_db": crest_jnd}, **big); Rp = Report()
        with ThreadPoolExecutor(2) as pool, contextlib.redirect_stdout(io.StringIO()): t_quarters(Mock(k, cc), Rp, pool, True, di)
        return {r["case"]: r for r in Rp.rows}.get("clip (ctx)")
    def r010(k):
        m = Mock(k, {}); return PM.difference_R(m.render(clip_, {"clip": 0}), m.render(clip_, {"clip": 10}))
    for k, want, nm in ((12.0, "PASS", "a large change, every descriptor out of reach"), (1.5, "FAIL", "a smaller change, no descriptor reachable")):
        R_ = r010(k); r = run(k, 1e9)
        chk(f"continuous descriptor rule: {nm}", r["status"] == want, f"R 0-10 {R_:.4f} (fraction {clip_desc_fraction(R_):.2f}): {r['status']} (want {want}); {r['detail'][r['detail'].find('0-10 (R'):][:90]}")
    km = 3.0; Rm = r010(km); fr = clip_desc_fraction(Rm); m = Mock(km, {}); cw = abs(PM.crest_db(m.render(clip_, {"clip": 10})) - PM.crest_db(m.render(clip_, {"clip": 0})))
    if 0 < fr < 1:
        a, b = run(km, 0.9 * cw / fr), run(km, 1.1 * cw / fr)
        chk("continuous descriptor rule: it scales with R", a["status"] == "PASS" and b["status"] == "FAIL", f"R 0-10 {Rm:.4f}, fraction {fr:.2f}, crest moves {cw:.3f} dB: JND {0.9 * cw / fr:.3f} -> {a['status']}, {1.1 * cw / fr:.3f} -> {b['status']}")
    else: chk("continuous descriptor rule: it scales with R", False, f"the mid mock's R 0-10 {Rm:.4f} gives fraction {fr:.2f}: not a mid case")
    return fails

def cliff_local_selftest(verbose=True):
    """(2026-11-30, ruled) the cliffs' local relative test (cliff_local: over 2.5x the global median AND 1.8x the larger
    neighbour), on per-unit step sequences: an even ramp into a plateau (the UH-20 Drive at clean M3's shape) PASSes; an isolated
    spike FAILs; a staircase (two isolated jumps) FAILs at both; a change of regime (even steps, then even larger ones) PASSes;
    the UH-20 Volume 1 -> 2's plain shape steps (3.68 between 1.39 and 2.30: 1.6x its larger neighbour) PASS, as they should: the
    step is a 62 Hz band under the masking (the masked shape reads 0.74 / 1.04 / 1.30 / 1.10). Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    cases = (("an even ramp into a plateau", [1.40, 1.63, 1.73, 1.41, 1.01, 0.30, 0.26, 0.48, 0.35, 0.30], []),
             ("an isolated spike", [0.5, 0.5, 0.5, 3.0, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5], [3]),
             ("a staircase", [0.1, 0.1, 3.0, 0.1, 0.1, 0.1, 3.0, 0.1, 0.1, 0.1], [2, 6]),
             ("a change of regime", [1.0, 1.0, 1.0, 1.0, 1.0, 3.0, 3.0, 3.0, 3.0, 3.0], []),
             ("the UH-20 Volume 1 -> 2 (plain shape steps)", [1.39, 3.68, 2.30, 1.8, 1.5, 1.2, 1.0, 0.9, 0.8, 0.8], []))
    for nm, d, want in cases:
        d = np.array(d); ix, med = cliff_local(d, np.ones(len(d), bool), 1, LIMITS["cliff_ratio"], LIMITS["cliff_neighbour_ratio"], 0.5)
        chk(f"cliff_local: {nm}", ix == want, f"flagged {ix} (want {want}); median {med:.2f}")
    return fails

def shape_mask_selftest(verbose=True):
    """(2026-11-30) the masking-aware shape: on tone mixes (1 kHz at full level, 80 Hz 10 dB down), a 63 Hz component 35 dB under
    the 80 Hz one moving 4 dB is ignored (its band floored at the 80 Hz band's masking); a 2 kHz component 15 dB down moving 2 dB
    still counts (at least 1.5 dB, within 0.5 of the plain shape's); and with masked=False the buried move shows, as before. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    t = np.arange(4 * SR) / SR; A = lambda db: 10 ** (db / 20)
    mix = lambda l63, l2k: 0.3 * (np.sin(2 * np.pi * 1000 * t) + A(-10) * np.sin(2 * np.pi * 80 * t) + A(l63) * np.sin(2 * np.pi * 63 * t) + A(l2k) * np.sin(2 * np.pi * 2000 * t))
    d = lambda a, b, **k: float(np.max(np.abs(shape_of(a, **k) - shape_of(b, **k))))
    d_buried = d(mix(-45, -15), mix(-41, -15)); d_aud = d(mix(-45, -15), mix(-45, -13)); d_plain = d(mix(-45, -15), mix(-41, -15), masked=False)
    d_aud_plain = d(mix(-45, -15), mix(-45, -13), masked=False)
    chk("a buried band moving 4 dB", d_buried < 0.3, f"{d_buried:.2f} dB (unmasked {d_plain:.2f})")
    chk("an audible band moving 2 dB", d_aud >= 1.5 and abs(d_aud - d_aud_plain) <= 0.5,
        f"{d_aud:.2f} dB (unmasked {d_aud_plain:.2f}: its masking skirt moves with it, so the normalisation takes a little more)")
    return fails

def cliffs_hs_live_selftest(verbose=True):
    """(2026-11-30) the cliffs' half-step shape rule on the live steps only: a mock knob whose 0 is near mute (-24 dB under the
    rest, with a different spectrum there) and even above PASSes in the full tier; the same spectrum jump between two loud half
    steps (3 -> 3.5) still FAILs. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    from scipy.signal import butter, sosfilt
    lp = butter(2, 400, fs=SR, output="sos")
    class Mock:
        def __init__(s, where): s.where = where; s.s = {"knobs": ["g"], "gain_knobs": [], "base": {"g": 5}, "fixed": {}, "contexts": [{"name": "ctx", "knobs": {}}]}
        def render(s, x, kn, cab=True, **a):
            x = np.asarray(x, float); v = {**s.s["base"], **kn}.get("g", 5)
            if s.where == "mute" and v < 0.25: return 10 ** (-24 / 20) * sosfilt(lp, x)   # near mute, and dark
            if s.where == "loud" and v >= 3.25: return sosfilt(lp, x) * 3.0                # a loud tone jump at 3 -> 3.5
            return x
    class Pool:
        def map(s, f, it): return iter(list(map(f, it)))   # (2026-12-02) a one-shot iterator, as ThreadPoolExecutor.map
    import io, contextlib
    old = TIER["name"]; out = {}
    try:
        TIER["name"] = "full"
        for w in ("mute", "loud"):
            Rp = Report()
            with contextlib.redirect_stdout(io.StringIO()): t_cliffs(Mock(w), Rp, Pool(), False, guitar_di(seed=2))
            out[w] = {r["case"]: r for r in Rp.rows}.get("g (ctx)")
    finally: TIER["name"] = old
    m, l = out["mute"], out["loud"]
    chk("a near-mute 0 to sound: not a half-step shape jump", m is not None and "in one half step" not in m["detail"], m["detail"][:120] if m else "no row")
    chk("a loud half-step tone jump still fails", l is not None and "in one half step" in l["detail"], l["detail"][:140] if l else "no row")
    return fails

def gate_selftest(verbose=True):
    """(2026-11-30) loudness under the -70 LUFS absolute gate: perceptual.loud_delta and reference_check's band-derived ungated
    level. Two near-silent renders (-80 LUFS-ish) that match read 0 (PASS within 0.2); a 3 dB mismatch between them reads 3 (FAIL);
    above the gate the gated difference is used. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    PM = _perceptual(); x = guitar_di(seed=2)[:int(6 * SR)]; q = x * 10 ** (-60 / 20); q3 = q * 10 ** (3 / 20)
    a, b, c = PM.loudness(q), PM.loudness(q.copy()), PM.loudness(q3)
    chk("near-silent, matched", a[0] <= PM.LUFS_GATE and abs(PM.loud_delta(a, b)) < 0.2, f"gated {a[0]:.0f} (under the gate), ungated {a[1]:.1f} dB, delta {PM.loud_delta(a, b):+.3f}")
    chk("near-silent, 3 dB apart", abs(PM.loud_delta(c, a) - 3.0) < 0.05, f"delta {PM.loud_delta(c, a):+.3f} dB (limit 0.2: a FAIL)")
    L1, L2 = PM.loudness(x), PM.loudness(x * 10 ** (1 / 20)); chk("above the gate, gated", abs(PM.loud_delta(L2, L1) - 1.0) < 0.05 and L1[0] > PM.LUFS_GATE, f"delta {PM.loud_delta(L2, L1):+.3f} LU")
    try:
        # (reference_check reads its amp's spec on import: its functions are taken from the source instead)
        import ast as _ast
        src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "reference_check.py")).read(); tree = _ast.parse(src)
        keep = [nd for nd in tree.body if (isinstance(nd, _ast.FunctionDef) and nd.name in ("bands", "ungated_db")) or (isinstance(nd, _ast.Assign) and any(getattr(t, "id", "") in ("BANDS", "_KW") for t in nd.targets))]
        RC = {"np": np, "SR": SR}; exec(compile(_ast.Module(body=keep, type_ignores=[]), "reference_check", "exec"), RC)
        bq = RC["bands"](np.stack([q, q], 1)); bq3 = RC["bands"](np.stack([q3, q3], 1))
        d0, d3 = RC["ungated_db"](bq) - RC["ungated_db"](bq.copy()), RC["ungated_db"](bq3) - RC["ungated_db"](bq)
        chk("reference_check: ungated level from the stored bands", abs(d0) < 0.01 and abs(d3 - 3.0) < 0.05, f"matched {d0:+.3f}, 3 dB apart {d3:+.3f} dB")
    except Exception as e:
        if verbose: print(f"  SKIP  reference_check's ungated level: {type(e).__name__}: {e}")
    return fails

def quarters_extra_selftest(verbose=True):
    """(2026-11-29) the quarters' extra measures on a mock compressor (-40 dBFS, ratio 10, instant attack): a knob that changes only
    its release time (0.3 to 4.8 s) must PASS, with the sustain measure alone moving 0.5 dB/s in every quarter; a knob that does nothing
    must still FAIL with the extra measures on. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class Mock:
        def __init__(s): s.s = {"knobs": ["rel", "dead"], "gain_knobs": [], "base": {"rel": 5, "dead": 5}, "fixed": {}, "contexts": [{"name": "base", "knobs": {}}],
                                "quarters": {"extra_measures": {"rel": ["sustain"], "dead": ["sustain", "comp6"]}}, "knob_class": {"rel": "level", "dead": "level"}}
        def render(s, x, kn, cab=True, **a):
            x = np.asarray(x, float); tau = 300.0 * 2.0 ** ({**s.s["base"], **kn}["rel"] / 2.5)   # ms: 300, 600, 1200, 2400, 4800 (slower than any waveform)
            L = _env_db_1ms(np.r_[np.zeros(int(0.05 * SR)), x], win=0.05)   # (a 50 ms rms detector: steady tones and a held chord's beating give it no ripple)
            L = np.r_[L, np.full(max(0, len(x) // 48 + 2 - len(L)), L[-1] if len(L) else -200)][:len(x) // 48 + 2]
            det = np.empty(len(L)); v = -200.0; rr = np.exp(-1 / tau)
            for i, l in enumerate(L):
                v = l if l > v else rr * v + (1 - rr) * l; det[i] = v
            g = -np.maximum(0.0, det - (-40.0)) * 0.9   # (the gain interpolated between 1 ms frames: no stepping distortion)
            return x * 10 ** (np.interp(np.arange(len(x)) / 48.0, np.arange(len(g)), g) / 20)
    class Pool:
        def map(s, f, it): return iter(list(map(f, it)))   # (2026-12-02) a one-shot iterator, as ThreadPoolExecutor.map
    import io, contextlib
    Rp = Report()
    with contextlib.redirect_stdout(io.StringIO()): t_quarters(Mock(), Rp, Pool(), True, guitar_di(seed=2))
    rows = {r["case"]: r for r in Rp.rows}; rl, dd = rows.get("rel (base)"), rows.get("dead (base)")
    import re as _re_q
    m2 = Mock(); m2.s["quarters"] = {"extra_measures": {}}; R2 = Report()
    with contextlib.redirect_stdout(io.StringIO()): t_quarters(m2, R2, Pool(), True, guitar_di(seed=2))
    r2 = {r["case"]: r for r in R2.rows}.get("rel (base)")
    su = [float(v) for v in _re_q.findall(r"sustain ([0-9.]+) dB/s", rl["detail"])] if rl else []
    chk("the release-only knob's sustain moves in every quarter", len(su) == 4 and min(su) >= QUARTER_SUSTAIN_DBS, f"sustain by quarter {su} dB/s (each at least {QUARTER_SUSTAIN_DBS:g})")
    # (2026-12-02) without the extra measure the row now passes too: the ruled PDL measure (2026-12-01) sees the release change
    # (1.6 dB in 0-2.5 on the real DI); the extra measure's own move is checked above. What still holds: no THD carries it
    chk("... and not on THD residue", r2 is not None and "THD under the floor" not in r2["detail"].split("dead:")[0] if r2 else False, f"without the extra measure the row reads {r2['status'] if r2 else '?'} (on PDL, the 2026-12-01 measure; its THD, -85 to -115 dB, is residue under the floor): {r2['detail'][:120] if r2 else ''}")
    # the THD floor itself: a knob whose only change is THD, as residue (-85 -> -115 dB) must FAIL; a real one (-40 -> -35) must PASS
    class MockT:   # an H2 term set so the medium sine's THD runs from lo at the knob's 0 by step dB per quarter
        def __init__(s, lo, step): s.lo, s.step = lo, step; s.s = {"knobs": ["t"], "gain_knobs": [], "base": {"t": 5}, "fixed": {}, "contexts": [{"name": "base", "knobs": {}}], "knob_class": {"t": "level"}}
        def render(s, x, kn, cab=True, **a):
            x = np.asarray(x, float); v = {**s.s["base"], **kn}["t"]; d = s.lo + s.step * v / 2.5
            return x + 2 * 10 ** (d / 20) / 0.1 * x ** 2   # (x + k x^2: H2 re H1 = k a / 2 for a sine of amplitude a, 0.1 here)
    for lo, step, want in ((-85.0, -7.5, "FAIL"), (-40.0, 5.0, "PASS")):
        hi = lo + 4 * step
        Rt = Report()
        with contextlib.redirect_stdout(io.StringIO()): t_quarters(MockT(lo, step), Rt, Pool(), True, guitar_di(seed=2))
        rt = {r["case"]: r for r in Rt.rows}.get("t (base)")
        chk(f"THD floor: THD alone {lo:g} -> {hi:g} dB ({abs(step):g} dB a quarter)", rt is not None and rt["status"] == want, f"{rt['status'] if rt else '?'} (want {want}): {rt['detail'][:120] if rt else ''}")
    chk("a release-only knob passes on sustain", rl is not None and rl["status"] == "PASS", rl["detail"][:220] if rl else "no row")
    chk("a dead knob still fails", dd is not None and dd["status"] == "FAIL", dd["detail"][:160] if dd else "no row")
    return fails

def t_quarters(amp, R, pool, quick, di):
    """(UH-20 review 4, Hanwell 4) every knob does something in every quarter of its travel at every context: each quarter must
    move the level-matched spectral shape by quarter_shape_db, or medium-picking THD by quarter_thd_db, or a held chord's attack
    (first 30 ms over 100-400 ms) or decay (100-400 ms over 1.8-2.3 s) by quarter_attack_db."""
    print("quarters: every knob, every quarter, every context: an audible effect (shape in its band, PDL, THD soft/medium/hard, attack/decay); no half carries over 60%")
    ks = amp.s.get("quarter_knobs") or amp.s["knobs"]; clip = di[:int(9 * SR)]; st = [0, 2.5, 5, 7.5, 10]; ch = held_chord(); PM = _perceptual()
    quarters_spec_rows(amp, R, ks); qhm = quarter_half_max_cfg(amp.s)   # (2026-12-09) raises on a bad override (main checks first)
    HG, hge = halves_guard_cfg(amp.s)   # (2026-12-11) a plain Clip's halves guard: its uniform limit replaces the 60 % at every context
    if hge: R.check("quarters", "Clip halves guard (declaration)", False, "; ".join(hge) + ": the generic half rule applies to Clip")
    hg_seen = []   # (context, h1, h2) of the guarded Clip where its move passes the gate
    HW, hwe = halves_watch_cfg(amp.s); hw_seen = {}; hw_judged = set()   # (2026-12-12) every halves-judged knob's shares, for its measured-worst row
    if hwe: R.check("quarters", "halves watch (declaration)", False, "; ".join(hwe) + ": no knob is watched")
    # a supply knob (pump_supply_knob, default "sag") is judged only where the supply is pushed: its range_knobs supply contexts
    sk = amp.s.get("pump_supply_knob", "sag"); rk = amp.s.get("range_knobs", {}).get(sk, {})
    supply_ctx = [(", ".join(f"{a} {b}" for a, b in c.items() if a != "_limits"), {a: b for a, b in c.items() if a != "_limits"}) for c in rk.get("contexts", [])] if rk.get("measure") == "supply" else None
    cl = ctx_list(amp); cl_for = {k: (supply_ctx if (k == sk and supply_ctx) else cl) for k in ks}
    allc = []
    for k in ks:
        for c in cl_for[k]:
            if c not in allc: allc.append(c)
    cl = allc; jobs = [(ci, k, v) for k in ks for ci, c in enumerate(cl) if c in cl_for[k] for v in st]
    # (2026-12-09, the lead's ruling) the monotone rule's per-amp netlist-reference mode (spec quarter_monotone_netlist)
    MN = mono_netlist_cfg(amp.s, {k: [c[0] for c in cl_for[k]] for k in ks if knob_class(amp, k) == "tone"})
    if MN is not None:
        R.check("quarters", "monotone netlist reference (declaration)", not MN["errors"], ("; ".join(MN["errors"]) + ": every tone knob is judged on the generic monotone rule" if MN["errors"] else
                f"netlist-reference mode for the monotone rule (the plain level-normalised shape): {MN['prov']}, tolerance {MN['tol']:g} dB; contexts for " + "; ".join(f"{k_} ({', '.join(d_['ctx'])})" for k_, d_ in MN["knobs"].items())))
        if MN["errors"]: MN = None
    # (2026-11-28, the coordinator's ruling for Hanwell, adopted from its vendored copy) spec quarter_overlay {knob: {knob: value}}:
    # that knob's quarters are judged with these settings laid over every context (Hanwell: Presence at Feedback 7, the
    # 2203-equivalent loop: a presence control can only act on the feedback that is there)
    ov = amp.s.get("quarter_overlay", {})
    def ctx_kn(ci, k): return dict(cl[ci][1], **ov.get(k, {}))
    # (2026-12-01, ruled) more measures per point: THD at soft and hard picking (0.03 and 0.3 of a 196 Hz sine) beside medium, the
    # apparent distortion PDL (perceptual.pdl_of: the render against its linear-level copy, -40 dB) on the puzzle lead's real DI
    # and on the synthetic DI, and the held chord's time to within 0.5 dB of its envelope maximum (att_ms, reported)
    rdi = clip_real_di({"real_di": amp.s.get("quarters", {}).get("pdl_di", {})}, 9.0); alin = 10 ** (-40 / 20)
    def run(j):
        ci, k, v = j; kn = dict(ctx_kn(ci, k), **{k: v}); y = amp.render(clip, kn); yc = amp.render(ch, kn, cab=False)
        th = lambda a: harmonic_shares(amp.render(sine(196, a), kn, cab=False), 196)[0]
        pr = PM.pdl_of(amp.render(rdi, kn), amp.render(rdi * alin, kn) / alin) if rdi is not None else float("nan")
        ps = PM.pdl_of(y, amp.render(clip * alin, kn) / alin)
        on = breakup_onset(amp, kn) if knob_class(amp, k) in ("gain", "volume") else (np.nan, np.nan)
        return j, (shape_of(y), medium_thd(amp, kn), attack_db(yc, ch), loud_level(y), th(0.03), th(0.3), pr, ps, att_ms(yc), on[0], on[1], shape_of(y, masked=False))  # (2026-12-09) [11]: the plain shape, for the monotone netlist mode
    res = dict(pool.map(run, jobs))
    # (2026-11-29, ruled) extra quarter measures for knobs that act through sustain and compression (spec
    # quarters.extra_measures {knob: ["sustain", "comp6"]}, or quarter_extra_measures): OR'd with the others
    xm = dict(amp.s.get("quarter_extra_measures", {}), **amp.s.get("quarters", {}).get("extra_measures", {}))
    # (2026-12-02, ruled) a sag knob's composite main measure needs comp6 and sustain in every context, listed in the spec or not
    xj = [j for j in jobs if j[1] in xm or knob_class(amp, j[1]) == "sag"]
    xres = dict(pool.map(lambda j: (j, quarter_extra(amp, dict(ctx_kn(j[0], j[1]), **{j[1]: j[2]}))), xj)) if xj else {}
    # (2026-11-28, approved by the coordinator for the Hanwell builder) the clip_character knob is skipped in any context that
    # clip_character classes as clean (2026-12-03: weight 0, Clip 0's playing distortion at or under clean_hd_max_db), as range_cc skips its range:
    # Clay's character-Clip spec accepts that Clip is subtle at clean settings (little distortion to convert)
    cc = clip_cc_char(amp.s); cck = cc.get("knob", "clip") if cc else None; clean = {}   # (2026-12-11) a plain Clip: judged as any quarter knob
    if cck in ks:
        PM = _perceptual(); alin = 10 ** (cc.get("linear_db", -40.0) / 20)
        def w0(ci):   # (2026-12-03, ruled) clip_character's clean weight: Clip 0's playing distortion (real DIs; CI the synthetic)
            return ci, clip_clean_weight(amp, cc, ctx_kn(ci, cck), clip)
        wres = dict(pool.map(w0, [ci for ci in range(len(cl)) if (ci, cck, st[0]) in res]))
        allp = {ci: v[1] for ci, v in wres.items()}; wq = {ci: v[0] for ci, v in wres.items()}
        clean = {ci: p for ci, p in allp.items() if wq[ci] <= 0.0}
        # (2026-11-28, approved by the coordinator) in the other contexts a character Clip holds apparent distortion constant by
        # design, so level-matched shape and THD are the wrong yardstick: each quarter is judged by clip_character's own
        # measures, the difference R between the quarter's ends (audible under audible_r, 0.985) and at least min_descriptors
        # cab-surviving texture descriptors past their JNDs (spread 1 dB, crest 0.5 dB, roughness 17 %, attack 1 dB, sharpness 10 %)
        lvl = cc.get("level", 0.25); chd = held_chord(); aud = cc.get("audible_r", LIMITS["cc_audible_r"])
        jnd = {"spread": cc.get("min_spread_db", LIMITS["cc_min_spread_db"]), "crest": cc.get("min_crest_db", LIMITS["cc_min_crest_db"]),
               "rough": cc.get("min_rough_rel", LIMITS["cc_min_rough_rel"]), "attack": cc.get("min_attack_db", LIMITS["cc_min_attack_db"]),
               "sharp": cc.get("min_sharp_rel", LIMITS["cc_min_sharp_rel"])}
        PM._calibrate(); PM._calibrate_rough()
        def tex(j):
            ci, v = j; kn = dict(ctx_kn(ci, cck), **{cck: v}); y = amp.render(clip, kn); s_ = amp.render(sine(196, lvl), kn); c_ = amp.render(chd, kn)
            return j, (y, dict(spread=PM.harmonic_spread_db(s_, 196), crest=PM.crest_db(y), rough=PM.roughness(y), attack=PM.note_attack_db(c_), sharp=PM.sharpness(y)))
        tx = dict(pool.map(tex, [(ci, v) for ci in allp if ci not in clean for v in st]))
        # (2026-11-29, Clay's ruling) clip_character.audibility_steps 2: a character Clip is judged by halves (0-5, 5-10), not quarters
        nseg = int(cc.get("audibility_steps", 4)); segs = [(st[0], st[2]), (st[2], st[4])] if nseg == 2 else [(st[i], st[i + 1]) for i in range(4)]
        dR = dict(pool.map(lambda j: (j, PM.difference_R(tx[(j[0], j[1][0])][0], tx[(j[0], j[1][1])][0])), [(ci, sg) for ci in allp if ci not in clean for sg in segs + ([(st[0], st[4])] if nseg == 2 else [])]))
    for ci, (cn, ck) in enumerate(cl):
        for k in ks:
            if (ci, k, st[0]) not in res: continue
            if k == cck and ci in clean:
                R.check("quarters", f"{k} ({cn})", True, f"skipped: clean by clip_character's rule ({k} 0 playing distortion {clean[ci]:.1f} dB, weight 0): a character Clip is subtle "
                        "at clean settings (Clay's spec); clip_character judges it"); continue
            if k == cck and cc:
                bad = []; desc = []; hR = nseg == 2 and cc.get("half_rule", "R") == "R"
                if hR:   # (2026-11-30, ruled) by halves, each on R alone; the descriptors over the whole 0-10 travel (one past its JND)
                    d0, d1 = tx[(ci, st[0])][1], tx[(ci, st[4])][1]
                    dw = {"spread": d1["spread"] - d0["spread"], "crest": d1["crest"] - d0["crest"], "rough": d1["rough"] / max(d0["rough"], 1e-3) - 1,
                          "attack": d1["attack"] - d0["attack"], "sharp": d1["sharp"] / max(d0["sharp"], 1e-9) - 1}
                    fr_ = clip_desc_fraction(dR[(ci, (st[0], st[4]))]); mw = [n_ for n_ in dw if abs(dw[n_]) >= fr_ * wq[ci] * jnd[n_]]
                    if fr_ > 0 and len(mw) < cc.get("min_descriptors", 1): bad.append(f"0-10 (no texture descriptor past {fr_:.2f} of its JND over the whole travel)")
                    desc.append(f"0-10 (R {dR[(ci, (st[0], st[4]))]:.4f}, JND fraction {fr_:.2f}): " + (", ".join(mw) if mw else "no descriptor past it"))
                for a_, b_ in segs:
                    d0, d1 = tx[(ci, a_)][1], tx[(ci, b_)][1]
                    dd = {"spread": d1["spread"] - d0["spread"], "crest": d1["crest"] - d0["crest"], "rough": d1["rough"] / max(d0["rough"], 1e-3) - 1,
                          "attack": d1["attack"] - d0["attack"], "sharp": d1["sharp"] / max(d0["sharp"], 1e-9) - 1}
                    w_ = wq[ci]; moved = [n_ for n_ in dd if abs(dd[n_]) >= w_ * jnd[n_]]; r_ = dR[(ci, (a_, b_))]
                    desc.append(f"R {r_:.4f}, " + (", ".join(moved) if moved else "no descriptor past its JND"))
                    if not (r_ < 1 - w_ * (1 - aud) and (hR or len(moved) >= cc.get("min_descriptors", 1))): bad.append(f"{a_:g}-{b_:g}")
                R.check("quarters", f"{k} ({cn})", not bad, ("not a heard change of texture: " + ", ".join(bad) + "; " if bad else "")
                        + f"by clip_character's measures at weight {wq[ci]:.2f} (Clip 0 playing distortion {allp[ci]:.1f} dB; R under {1 - wq[ci] * (1 - aud):.4f}, a descriptor past {wq[ci]:.2f} of its JND), by {'half (audibility_steps 2)' if nseg == 2 else 'quarter'}: " + "; ".join(desc))
                continue
            r = [res[(ci, k, v)] for v in st]; bad = []; other = []; desc = []; floored = []; kcl = knob_class(amp, k); lvk = kcl in ("level", "volume")
            # (2026-12-01, ruled) the knob's band in this context: the third octaves where its 0 -> 10 level-matched difference is
            # within 6 dB of its peak (and at least half the peak, so a peak under 12 dB does not take in every band: a 4 dB shelf
            # would otherwise be measured over the whole spectrum); a quarter's shape is the largest level-matched band change within
            # it. (An RMS over the band was tried first: on Hanwell e8e51d5 it read Middle and Presence dead in every quarter of every
            # context, 0.4-0.9 dB, where the largest band moves 1 dB or more: a broad tone control's gentle bands dilute the RMS. The
            # floor was not meant to tighten; the half rule and the hot contexts catch bunching.)
            d010 = np.abs(r[4][0] - r[0][0]); bandm = d010 >= min(d010.max() - 6.0, d010.max() / 2)   # (at least half the peak where it is under 12 dB)
            def inband(a_, b_): return float(np.max(np.abs(b_[0][bandm] - a_[0][bandm])))   # the largest level-matched band change within it
            def thd_d(a_, b_, ix):   # (2026-11-29, ruled) THD counts only where the larger end is at least quarter_thd_floor_db (-60 dB)
                return abs(b_[ix] - a_[ix]) if max(b_[ix], a_[ix]) >= LIMITS["quarter_thd_floor_db"] else 0.0
            mainq = []; gainq = []
            for i in range(4):
                s = inband(r[i], r[i + 1]); t = max(thd_d(r[i], r[i + 1], 1), thd_d(r[i], r[i + 1], 4), thd_d(r[i], r[i + 1], 5))
                at = max(abs(r[i + 1][2][0] - r[i][2][0]), abs(r[i + 1][2][1] - r[i][2][1]))
                # (2026-12-02) PDL counts only where the larger end is at least quarter_pdl_floor_db (-30 dB): the THD floor's
                # counterpart (PDL reads about medium THD + 35 dB at low distortion on the puzzle lead, so -30 is THD -65 dB);
                # below it a PDL change is residue (a THD -85 -> -115 dB mock read 7.5 dB of PDL a quarter)
                pd = np.nanmax([abs(r[i + 1][x_] - r[i][x_]) if max(r[i + 1][x_], r[i][x_]) >= LIMITS["quarter_pdl_floor_db"] else 0.0 for x_ in (6, 7)])
                traw = max(abs(r[i + 1][x] - r[i][x]) for x in (1, 4, 5))
                lu = abs(r[i + 1][3] - r[i][3]) if lvk else 0.0   # a pure level knob's own job is loudness: a level change counts
                onq = abs(r[i + 1][9] - r[i][9]) if kcl in ("gain", "volume") else 0.0   # (2026-12-01, ruled) the breakup onset's move, dB
                # (2026-12-02, ruled) the gain class's main measure: PDL + onset, the per-quarter |change| of each summed (PDL on the real
                # DI, floored as above; the synthetic DI's where there is none): more gain is heard as dirtier at a given pick (PDL,
                # which saturates in high-gain amps) and as breaking up at a softer pick (onset, which barely moves in a blend drive)
                pq = (abs(r[i + 1][6] - r[i][6]) if max(r[i + 1][6], r[i][6]) >= LIMITS["quarter_pdl_floor_db"] else 0.0) if np.isfinite(r[i][6]) and np.isfinite(r[i + 1][6]) else \
                     (abs(r[i + 1][7] - r[i][7]) if max(r[i + 1][7], r[i][7]) >= LIMITS["quarter_pdl_floor_db"] else 0.0)
                gainq.append(max(onq, pq))
                sgc = sag_components(r, xres, (ci, k), st, i) if kcl == "sag" else None
                mainq.append({"gain": onq + pq, "tone": s, "sag": sum(sgc.values()) if sgc else np.nan}.get(kcl, np.nan))
                desc.append(f"{s:.1f}/{t:.1f}/{at:.1f}/PDL {pd:.1f}" + (f"/onset {onq:.1f}" if kcl in ("gain", "volume") else "") + (f"/{lu:.1f} LU" if lvk else "")
                            + (" {" + ", ".join(f"{n_} {v_:.1f}" for n_, v_ in sgc.items()) + "}" if sgc else ""))
                # (2026-11-28, UH-20) per-amp floors from the amp's own reference circuit (spec quarter_floors): see quarter_floor
                fs_, ft_, fa_ = quarter_floor(amp, k, cn)
                xok = False
                if k in xm:
                    x0, x1 = xres[(ci, k, st[i])], xres[(ci, k, st[i + 1])]; parts_ = []
                    if "sustain" in xm[k]:
                        dsu = abs(x1["sustain"] - x0["sustain"]); xok |= dsu >= QUARTER_SUSTAIN_DBS; parts_.append(f"sustain {dsu:.2f} dB/s")
                    if "comp6" in xm[k]:
                        dc6 = abs(x1["comp6"] - x0["comp6"]); xok |= dc6 >= QUARTER_COMP6_DB; parts_.append(f"comp6 {dc6:.1f} dB")
                    desc[-1] += " [" + ", ".join(parts_) + "]"
                if sgc and max(sgc.values()) >= LIMITS["quarter_sag_db"]: xok = True   # (2026-12-02, ruled) a sag knob: >= 1 dB on one component
                if s < fs_ and t < ft_ and at < fa_ and lu < LIMITS["quarter_level_db"] and not (pd >= LIMITS["quarter_pdl_db"]) and not (onq >= LIMITS["quarter_onset_db"]) and not xok:
                    bad.append(f"{st[i]:g}-{st[i + 1]:g}")
                    if traw >= ft_: floored.append(f"{st[i]:g}-{st[i + 1]:g} (THD under the floor)")
            # (2026-12-01, ruled) no half of 0-10 carries more than quarter_half_max (60 %) of the knob's main measure, wherever its
            # total move on that measure is at least quarter_half_min_db (2 dB): the breakup onset for gain knobs (PDL saturates once
            # the amp distorts and cannot see a gain knob's top half; ruled), in-band shape for tone knobs,
            # for the supply (2026-12-02, ruled) the composite of soft THD, comp6, squash and sustain (sag_components); pure level
            # knobs and Clip are exempt
            hal = ""; hmax = qhm.get(k, LIMITS["quarter_half_max"])   # (2026-12-09) the spec's per-knob, reference-derived limit, if any
            htag = f" [ref-derived {hmax:.3f}]" if k in qhm else ""
            if HG and k == HG["knob"]: hmax = HG["limit"]; htag = f" [Clip halves guard {HG['date']}, delegated: minimax worst {HG['worst']:.1%} + 1 point]"
            if kcl in ("gain", "tone", "sag"):
                hw_judged.add(k)
                sets_ = [("gain composite (PDL + onset)" if kcl == "gain" else "in-band shape" if kcl == "tone" else "supply composite (soft THD + comp6 + squash + sustain)", mainq)]
                for nm_, q_ in sets_:
                    q_ = [float(x) for x in q_]; tot = float(np.nansum(q_))
                    if not np.all(np.isfinite(q_)): other.append(f"{nm_}: NaN in a quarter"); continue
                    if tot >= LIMITS["quarter_half_min_db"]:
                        h1, h2 = (q_[0] + q_[1]) / tot, (q_[2] + q_[3]) / tot; hal += f"; {nm_} by half {h1:.0%}/{h2:.0%} of {tot:.1f}"
                        if HG and k == HG["knob"]: hg_seen.append((cn, h1, h2))
                        hw_seen.setdefault(k, []).append((cn, h1, h2))
                        if htag: hal += f" (limit {hmax:.1%}{htag})"   # (with no override, the text is as before)
                        if max(h1, h2) > hmax + 1e-9: other.append(f"bunched: {'0-5' if h1 > h2 else '5-10'} carries {max(h1, h2):.1%} of the {nm_} move ({tot:.1f}; max {hmax:.1%}{htag})" if htag else
                                                                   f"bunched: {'0-5' if h1 > h2 else '5-10'} carries {max(h1, h2):.0%} of the {nm_} move ({tot:.1f}; max {LIMITS['quarter_half_max']:.0%})")
                    else: hal += f"; {nm_} moves {tot:.1f} in all (under {LIMITS['quarter_half_min_db']:g}: the quarter floor governs)"
            if kcl == "volume":   # (2026-12-02, ruled) a post-stage preamp volume: no half rule; its onset monotone; its top half must be gain
                ons = [x[9] for x in r]; sg = np.sign(ons[4] - ons[0])
                rev = [(i, ons[i + 1] - ons[i]) for i in range(4) if sg != 0 and (ons[i + 1] - ons[i]) * sg < -LIMITS["tone_reverse_db"]]
                if rev: other.append("onset not monotone: " + "; ".join(f"{d_:+.1f} dB in {st[i_]:g}-{st[i_ + 1]:g} against its 0-10 move" for i_, d_ in rev))
                if not any(gainq[i] >= LIMITS["quarter_onset_db"] for i in (2, 3)):
                    other.append(f"a volume knob whose 5-10 half moves no gain measure 1 dB (onset / PDL by quarter {', '.join(f'{v:.1f}' for v in gainq)}): a level control, class it level")
                hal += "; volume class: no half rule (loudness from silence, then breakup); onset " + "/".join(f"{x:.1f}" for x in ons) + " dBFS"
            if kcl == "tone":   # (2026-12-02, the lead via the UH-20 builder) a tone knob moves its band one way across the travel
                corem = d010 >= d010.max() - 3.0   # (2026-12-02, ruled) the knob's core: within 3 dB of its peak (a level-matched tilt moves every band)
                mono = tone_reversals(r, corem)
                mref = (MN or {}).get("knobs", {}).get(k) if MN else None; mref_c = mref["ctx"].get(cn) if mref else None
                if getattr(R, "quarter_plain", None) is not None: R.quarter_plain[(k, cn)] = [x[11] for x in r]   # (selftests read the engine's plain shapes)
                if mref_c is not None:   # (2026-12-09, the lead's rulings) a quarter's reversal (the masked rule above) passes only where the engine's
                    # plain-shape change of that band over that quarter matches the netlist's within tol; the main band (the core's largest
                    # 0 -> 10 change and its contiguous neighbours within 3 dB of it) must move the intended way over 0 -> 10 (masked shape)
                    cs_ = shape_bands(); tol_ = MN["tol"]; pe = np.array([x[11] for x in r]); de = np.diff(pe, axis=0); dn = np.diff(mref_c, axis=0)
                    bidx = lambda fc: int(np.argmin(np.abs(cs_ - fc)))
                    # the main band (mono_main_band) must move the intended way over 0 -> 10, every band of it; a quarter's reversal is
                    # excused where the engine matches the netlist (plain shape)
                    shp_ = [x[0] for x in r]; ds = shp_[4] - shp_[0]; mb, sg_, wrong = mono_main_band(ds, corem, mref["direction"])
                    if mb is None:
                        mb = [int(np.argmax(np.where(corem, np.abs(ds), -np.inf)))]
                        other.append(f"no band of its core moves {'up' if sg_ > 0 else 'down'} over 0-10, its declared direction (core 0-10: " + ", ".join(f"{cs_[b_]:.0f} Hz {ds[b_]:+.1f}" for b_ in np.flatnonzero(corem)[:6]) + " dB)")
                    if wrong: other.append(f"main band ({cs_[mb[0]]:.0f}-{cs_[mb[-1]]:.0f} Hz) does not move {'up' if sg_ > 0 else 'down'} over 0-10 at " + ", ".join(f"{cs_[b_]:.0f} Hz ({ds[b_]:+.1f} dB)" for b_ in wrong))
                    exc, left = [], []
                    for fc, i_, d_ in mono:
                        b_ = bidx(fc); t_ = f"{fc:.0f} Hz goes {d_:+.1f} dB in {st[i_]:g}-{st[i_ + 1]:g} against its 0-10 move (plain shape: engine {de[i_, b_]:+.2f} vs netlist {dn[i_, b_]:+.2f}, {de[i_, b_] - dn[i_, b_]:+.2f})"
                        (exc if abs(de[i_, b_] - dn[i_, b_]) <= tol_ + 1e-9 else left).append(t_ if abs(de[i_, b_] - dn[i_, b_]) <= tol_ + 1e-9 else t_ + ": no matching netlist value")
                    if left: other.append("not monotone: " + "; ".join(left[:3]) + (f" (+{len(left) - 3} more)" if len(left) > 3 else ""))
                    cm = np.abs(de - dn)[:, corem]
                    hal += (f"; [monotone netlist reference, plain shape, ±{tol_:g} dB; {MN['prov']}] main band {cs_[mb[0]]:.0f}-{cs_[mb[-1]]:.0f} Hz, 0-10 " + "/".join(f"{ds[b_]:+.1f}" for b_ in mb) + " dB"
                            + (f" (declared {'up' if mref['direction'] > 0 else 'down'})" if mref["direction"] is not None else "") + ("; excused (the circuit's own): " + "; ".join(exc) if exc else "")
                            + f"; engine vs netlist over the core, every quarter (information): largest {float(cm.max()) if cm.size else float('nan'):.2f} dB")
                elif mono: other.append("not monotone: " + "; ".join(f"{fc:.0f} Hz goes {d_:+.1f} dB in {st[i_]:g}-{st[i_ + 1]:g} against its 0-10 move" for fc, i_, d_ in mono[:3]) + (f" (+{len(mono) - 3} more)" if len(mono) > 3 else ""))
            elif kcl is None: other.append(f"{k} has no knob_class in the spec (gain, tone, level, sag or clip): the half rule cannot be applied")
            R.check("quarters", f"{k} ({cn})", not bad and not other, ("dead: " + ", ".join(bad) + "; " if bad else "") + "".join(o_ + "; " for o_ in other)
                    + (f"[dead only by the THD floor ({LIMITS['quarter_thd_floor_db']:g} dB): {', '.join(floored)}] " if floored else "") + f"shape in band ({int(bandm.sum())} third octaves)/THD soft-medium-hard/attack-or-decay by quarter (dB): " + ", ".join(desc)
                    + hal + "; att to 0.5 dB of max (ms): " + "/".join(f"{x[8]:.0f}" for x in r)
                    + ("; breakup onset -30 / -20 dB THD (dBFS in): " + ", ".join(f"{x[9]:.1f}/{x[10]:.1f}" for x in r) if kcl in ("gain", "volume") else "")
                    + (f" (extra measures [{', '.join(xm[k])}]: sustain moves {QUARTER_SUSTAIN_DBS:g} dB/s, comp6 {QUARTER_COMP6_DB:g} dB)" if k in xm else ""))
    if HG: halves_guard_worst_row(R, HG, hg_seen)   # (2026-12-11) after every context
    halves_watch_rows(R, HW, hw_seen, hw_judged)   # (2026-12-12) the measured-worst rows (data) and the watch

def ss_response(amp, kn, cab):
    rng = np.random.default_rng(1); x = rng.standard_normal(3 * SR) * 0.002
    y = amp.render(x, kn, cab=cab); X = np.fft.rfft(x[SR:]); Y = np.fft.rfft(y[SR:]); f = np.fft.rfftfreq(2 * SR, 1 / SR); H = np.abs(Y) / (np.abs(X) + 1e-12)
    return lambda c: 20 * np.log10(np.median(H[(f > c / 1.1) & (f < c * 1.1)]) + 1e-12)

def t_small_signal(amp, R, pool, quick):
    """(UH-20 review 5) small-signal ranges (spec small_signal): the transfer of a low-level noise burst at freq (re ref if
    given) across a knob: min_range_db from 0 to 10, every quarter at least min_each_quarter_db, the top quarter at least
    min_top_quarter_db, each_way_db from the middle (from_mid, default 5) to each end, or for a side effect (vs_knob: the
    knob's 0 vs 10 change in tilt) at most max_side_db"""
    ss = amp.s.get("small_signal", {})
    if not ss: return
    print("small signal: each tone control's range where it works")
    st = [0, 2.5, 5, 7.5, 10]
    jobs = [(k, v) for k in ss for v in st]
    # (2026-11-28, Hanwell) an entry may carry "knobs": the context it is measured in (e.g. Presence at full Feedback, where a
    # presence control works), on top of base
    res = dict(pool.map(lambda j: (j, ss_response(amp, dict(ss[j[0]].get("knobs", {}), **{j[0]: j[1]}), ss[j[0]].get("cab", True))), jobs))
    for k, sp in ss.items():
        g = [res[(k, v)](sp["freq"]) - (res[(k, v)](sp["ref"]) if sp.get("ref") else 0) for v in st]
        q = [abs(b - a) for a, b in zip(g, g[1:])]; rng_ = max(g) - min(g); bad = []
        if "max_side_db" in sp:
            if rng_ > sp["max_side_db"]: bad.append(f"changes {rng_:.1f} dB (max {sp['max_side_db']})")
        else:
            if rng_ < sp.get("min_range_db", 0): bad.append(f"range {rng_:.1f} dB (min {sp['min_range_db']})")
            if min(q) < sp.get("min_each_quarter_db", 0): bad.append(f"a quarter of {min(q):.1f} dB (min {sp['min_each_quarter_db']})")
            if q[-1] < sp.get("min_top_quarter_db", 0): bad.append(f"top quarter {q[-1]:.1f} dB (min {sp['min_top_quarter_db']})")
            if "each_way_db" in sp:
                mid = st.index(sp.get("from_mid", 5)); lo, hi = abs(g[mid] - g[0]), abs(g[-1] - g[mid])
                if min(lo, hi) < sp["each_way_db"]: bad.append(f"{lo:.1f} dB down, {hi:.1f} dB up from {st[mid]:g} (min {sp['each_way_db']} each way)")
        R.check("small_signal", f"{k} at {sp['freq']} Hz" + (f" re {sp['ref']} Hz" if sp.get("ref") else "") + (" (" + ", ".join(f"{a} {b}" for a, b in sp["knobs"].items()) + ")" if sp.get("knobs") else ""), not bad,
                ("; ".join(bad) + "; " if bad else "") + "at 0/2.5/5/7.5/10: " + " ".join(f"{x:+.1f}" for x in g) + " dB")

def t_default_shape(amp, R, pool, quick, di):
    """(Hanwell review 5) at the plug-in's own defaults (default_knobs), each knob in default_shape moves the shape 0 vs 10 by
    at least its min_db"""
    dsh = amp.s.get("default_shape", {})
    if not dsh: return
    print("default shape: at the plug-in's defaults the knob still works")
    clip = di[:int(9 * SR)]; dk = amp.s.get("default_knobs", {})
    for k, mn in dsh.items():
        a, b = (shape_of(amp.render(clip, dict(dk, **{k: v}))) for v in (0, 10)); d = float(np.max(np.abs(b - a)))
        R.check("default_shape", k, d >= mn, f"0 vs 10 at the defaults moves the shape {d:.1f} dB (min {mn})")

def t_dynamics(amp, R, pool, quick):
    """(Hanwell review 7) picking dynamics: at every preset and at each dynamics_contexts setting, a 15.6 dB pick difference
    (196 Hz at 0.03 and 0.18) must come out at least dynamics_min_db apart (6 dB), or, where the spec's dynamics_min names the
    context, at least that reference-derived floor (measured from the amp's netlist in ngspice there); dynamics_exempt (lead
    presets) is unchanged"""
    cs = [(c.get("name", str(c["knobs"])), c["knobs"]) for c in amp.s.get("dynamics_contexts", [])] + [(p["name"], p["knobs"]) for p in amp.s.get("presets", [])]
    if not cs: return
    print("dynamics: a harder pick comes out louder")
    C = dict(cs); jobs = [(n, a) for n in C for a in (0.03, 0.18)]
    res = dict(pool.map(lambda j: (j, fund_db(amp.render(sine(196, j[1]), C[j[0]], cab=False), 196)), jobs))
    ex = set(amp.s.get("dynamics_exempt", []))
    if ex:   # exempt (high-gain lead presets): no 6 dB rule, but the clean-up rule (distortion falls touch_db from hard to soft)
        cu = dict(pool.map(lambda n: (n, harmonic_shares(amp.render(sine(196, 0.18), C[n], cab=False), 196)[0] - harmonic_shares(amp.render(sine(196, 0.03), C[n], cab=False), 196)[0]), [n for n in C if n in ex]))
    for n, _ in cs:
        d = res[(n, 0.18)] - res[(n, 0.03)]
        if n in ex:
            R.check("dynamics", n + " (exempt: clean-up)", cu[n] >= LIMITS["touch_db"], f"distortion falls {cu[n]:.1f} dB from hard to soft (min {LIMITS['touch_db']}); {d:.1f} dB out for 15.6 dB in")
            continue
        # (2026-11-29) spec dynamics_min {context or preset name: dB}: a reference-derived floor (the amp's netlist in ngspice at
        # that context, e.g. a Sag brown-out that compresses by design) overriding dynamics_min_db there only; say how in the spec
        mn = float(amp.s.get("dynamics_min", {}).get(n, LIMITS["dynamics_min_db"]))
        R.check("dynamics", n, d >= mn, f"{d:.1f} dB out for 15.6 dB in (min {mn:g}" + (", the netlist-derived floor for this context" if n in amp.s.get("dynamics_min", {}) else "") + ")")

def t_knee(amp, R, pool, quick):
    """(Hanwell review 8) breakup knee: from -30 to -10 dBFS input in 1 dB steps, THD may rise at most knee_db per 1 dB, at each
    knee_contexts setting (default: base and the contexts)"""
    cs = [(c.get("name", str(c["knobs"])), c["knobs"]) for c in amp.s.get("knee_contexts", [])] or ctx_list(amp)
    print("knee: distortion comes on gradually with picking strength")
    lv = np.arange(-30, -9.9, 2.0 if quick else 1.0)
    C = dict(cs); jobs = [(n, float(l)) for n in C for l in lv]
    res = dict(pool.map(lambda j: (j, harmonic_shares(amp.render(sine(196, 10 ** (j[1] / 20)), C[j[0]], cab=False), 196)[0]), jobs))
    for n, _ in cs:
        t = np.array([res[(n, float(l))] for l in lv]); d = np.diff(t) / np.diff(lv); i = int(np.argmax(d))
        R.check("knee", n, d[i] <= LIMITS["knee_db"], f"THD rises at most {d[i]:.1f} dB per dB of input, at {lv[i]:.0f} dBFS (limit {LIMITS['knee_db']})")

# (2026-11-29) CI mode (--ci or AMP_SANITY_CI=1): Clay's private DIs (Red Rocks, the Shape of the Almost: only the puzzle lead may
# be published) are not in the public repos. A missing private DI is WARN [not covered: private DI]; rows are judged on the real
# DIs present; a gate the spec demoted (clip_character's synthetic-DI loudness under loudness_dis) never comes back as the gate.
# Without it, unchanged: local release runs, with every DI present, are the gate.
CI = {"on": os.environ.get("AMP_SANITY_CI", "") not in ("", "0")}
PUBLIC_DI_NAMES = ("the-puzzle-remains-lead", "puzzle_lead_cut")
def di_is_private(path):
    b = os.path.basename(str(path)); return not any(b.startswith(n) for n in PUBLIC_DI_NAMES)
def missing_di_note(miss):
    """the WARN text for missing DIs: [not covered: private DI] for private ones in CI mode, [not covered] otherwise"""
    pv = [m for m in miss if di_is_private(m)]; pb = [m for m in miss if not di_is_private(m)]
    return ((f"[not covered: private DI] {', '.join(os.path.basename(m) for m in pv)} (CI mode: Clay's private DIs are never in the public repos)" if pv and CI["on"] else "")
            + ("; " if pv and CI["on"] and (pb or not CI["on"]) else "") + (f"[not covered] {', '.join(pb + ([] if CI['on'] else pv))}" if (pb or (pv and not CI["on"])) else ""))

def load_real_di(cands, start_s=0.0, seconds=None):
    """(x, path) from the first of cands (a path or a list; relative to the working directory, ~ expanded) that exists, mono at
    SR, from start_s for seconds; (None, None) if none exists"""
    cands = [cands] if isinstance(cands, str) else list(cands)
    path = next((os.path.expanduser(c) for c in cands if os.path.exists(os.path.expanduser(c))), None)
    if path is None: return None, None
    import soundfile as sf
    x, fs = sf.read(path, dtype="float64"); x = x.mean(1) if x.ndim == 2 else x
    if fs != SR:
        from scipy.signal import resample_poly
        g = np.gcd(SR, fs); x = resample_poly(x, SR // g, fs // g)
    st = int(start_s * SR); x = x[st:] if seconds is None else x[st:st + int(seconds * SR)]
    return x, path

def t_level_switches(amp, R, pool, quick, di):
    """(Hanwell review 13) a switch in level_switches (e.g. bright) on vs off within max_db of loudness at every gain step.
    (2026-11-29, Hanwell; approved) level_switches_reference {switch: {"knob" (default the first gain knob), "points": [[value,
    LU], ...] (the reference circuit's own on - off loudness step along the knob, linear between, flat past the ends), "tol_lu"
    (1), "di" (path or [paths], the first that exists; default the puzzle lead), "start_s", "seconds", "context": {knobs} (and
    any top-level key that names a knob, e.g. "master": 4), "reference": text}}: the switch's on - off step (BS.1770 integrated
    loudness of the real DI, on the base with the context) at the knob in half steps (whole steps in quick) may be at most the
    curve + tol_lu. Optional floor: "points_min" [[value, [dB at each of freqs_min] or {"<Hz>": dB}], ...], "freqs_min" ([3000,
    8000]), "tol_min" (1.5), "level_dbfs_min" (-70: -50 is not small-signal on Hanwell at Gain 4, its lift reads 0.9 dB low
    there, and -30 erases it): the switch's lift on - off at those frequencies (sines at that level, cab off), at the knob from
    the first point to the last (linear between; no extrapolation), must be at least the reference's less tol_min (a weak
    switch cannot regress unnoticed). Where a switch has both, the reference wins over its generic level_switches max. A reference that cannot run
    (no DI file) is WARN [not covered] and the generic limit (if any) judges that switch instead."""
    ls = dict(amp.s.get("level_switches", {})); lr = amp.s.get("level_switches_reference", {}) or {}
    for k, ref in lr.items():
        if k.startswith("_"): continue
        x, path = load_real_di(ref.get("di", NOISE_LINE_DI), ref.get("start_s", 0.0), ref.get("seconds"))
        if x is None:
            R.check("level_switches", f"{k} (reference)", False, f"[not covered] no DI for level_switches_reference ({ref.get('di', NOISE_LINE_DI)}): "
                    + (f"the generic max {ls[k]} judges it instead" if k in ls else "no generic limit for it either"), warn_only=True); continue
        ls.pop(k, None)   # (the reference wins over the generic limit)
        PM = _P(); kn = ref.get("knob", amp.s["gain_knobs"][0]); ctx = dict(ref.get("context", {}), **{a: b for a, b in ref.items() if a in amp.s["knobs"] and a != kn})
        pts = sorted((float(a), float(b)) for a, b in ref["points"]); tol = float(ref.get("tol_lu", 1.0))
        vs = list(np.round(np.arange(0, 10.001, 1.0 if quick else 0.5), 6))
        res = dict(pool.map(lambda j: (j, PM.loudness(amp.render(x, dict(ctx, **{kn: j[0], k: j[1]})))), [(v, on) for v in vs for on in (0, 1)]))
        step = [PM.loud_delta(res[(v, 1)], res[(v, 0)]) for v in vs]   # (2026-11-30: ungated where either is under the -70 LUFS gate)
        lim = [float(np.interp(v, [a for a, _ in pts], [b for _, b in pts])) + tol for v in vs]
        bad = [(v, d, l) for v, d, l in zip(vs, step, lim) if d > l + 1e-6];   # (1e-6 LU: rounding, not loudness)
        mg = min(l - d for d, l in zip(step, lim)); im = int(np.argmin([l - d for d, l in zip(step, lim)]))
        R.check("level_switches", f"{k} (reference)", not bad, (f"over the reference curve + {tol:g} LU at {', '.join(f'{kn} {v:g} ({d:+.1f} vs {l:.1f})' for v, d, l in bad[:6])}; " if bad else "")
                + f"on - off step {' '.join(f'{d:+.1f}' for d in step)} LU at {kn} {'/'.join(f'{v:g}' for v in vs)} ({os.path.basename(path)}, "
                + (", ".join(f"{a} {b:g}" for a, b in ctx.items()) or "base") + f"); limit the reference curve + {tol:g}: {' '.join(f'{l:.1f}' for l in lim)}; "
                f"closest {mg:+.1f} LU under at {kn} {vs[im]:g}" + (f" ({ref['reference'][:160]})" if ref.get("reference") else ""))
        if "points_min" in ref:   # (2026-11-29) the floor: a weak switch may not regress unnoticed
            fq = [int(f) for f in ref.get("freqs_min", [3000, 8000])]; lv = 10 ** (ref.get("level_dbfs_min", -70.0) / 20); tm = float(ref.get("tol_min", 1.5))
            pm = sorted((float(a), [float(b[str(f)]) if isinstance(b, dict) else float(b[i]) for i, f in enumerate(fq)]) for a, b in ref["points_min"])
            vm = [v for v in vs if pm[0][0] - 1e-9 <= v <= pm[-1][0] + 1e-9]   # (only between the reference's points: a bright cap's lift has its own fall to 0 at full gain)
            lift = dict(pool.map(lambda j: (j, fund_db(amp.render(sine(j[1], lv), dict(ctx, **{kn: j[0], k: 1}), cab=False), j[1])
                                              - fund_db(amp.render(sine(j[1], lv), dict(ctx, **{kn: j[0], k: 0}), cab=False), j[1])), [(v, f) for v in vm for f in fq]))
            fl = {(v, f): float(np.interp(v, [a for a, _ in pm], [b[i] for _, b in pm])) - tm for v in vm for i, f in enumerate(fq)}
            badm = [(v, f) for v in vm for f in fq if lift[(v, f)] < fl[(v, f)] - 1e-6]
            R.check("level_switches", f"{k} (reference floor)", not badm, (f"under the floor at {', '.join(f'{kn} {v:g} {f} Hz {lift[(v, f)]:+.1f} vs {fl[(v, f)]:.1f}' for v, f in badm[:6])}; " if badm else "")
                    + f"{k}'s small-signal lift on - off ({ref.get('level_dbfs_min', -70.0):g} dBFS sines, cab off) at {'/'.join(str(f) for f in fq)} Hz, {kn} {vm[0]:g}-{vm[-1]:g}: "
                    + " ".join(f"{v:g}: " + "/".join(f"{lift[(v, f)]:+.1f}" for f in fq) for v in vm) + f" dB; floor the reference's less {tm:g} dB (points_min; judged from {kn} {pm[0][0]:g} to {pm[-1][0]:g} only)")
    if not ls: return
    print("level switches: a tone switch does not turn into a volume switch")
    clip = di[:int(9 * SR)]; g = amp.s["gain_knobs"][0]; st = [0, 2.5, 5, 7.5, 10]
    jobs = [(k, gv, on) for k in ls for gv in st for on in (0, 1)]
    res = dict(pool.map(lambda j: (j, loud_level(amp.render(clip, {g: j[1], j[0]: j[2]}))), jobs))
    for k, mx in ls.items():
        d = [res[(k, gv, 1)] - res[(k, gv, 0)] for gv in st]; w = max(d, key=abs)
        R.check("level_switches", k, abs(w) <= mx, f"on vs off {', '.join(f'{x:+.1f}' for x in d)} dB at {g} {'/'.join(f'{v:g}' for v in st)} (max {mx})")

def level_switches_selftest(verbose=True):
    """level_switches_reference on a mock amp whose switch adds a known step (2026-11-29): a step at the curve + tol passes and
    one 0.2 LU over fails at that knob value only; the reference wins over a stricter generic max; with no DI file the row is a
    WARN and the generic max judges instead. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    import tempfile, soundfile as sf
    d = tempfile.mkdtemp(prefix="lsref_"); p = os.path.join(d, "di.wav"); sf.write(p, guitar_di(seed=2)[:int(6 * SR)], SR, subtype="FLOAT")
    curve = [[0, 10.7], [2, 4.2], [5, 0.6], [10, 0.0]]
    class Mock:
        def __init__(s, extra): s.extra = extra; s.s = {"gain_knobs": ["gain"], "knobs": ["gain", "bright", "master"], "base": {}, "fixed": {}}
        def render(s, x, kn, **k):
            g = kn.get("gain", 0); st = np.interp(g, [a for a, _ in curve], [b for _, b in curve]) + 1.0 + s.extra(g)
            return x * 10 ** (st * kn.get("bright", 0) / 20)
    class Pool:
        def map(s, f, it): return iter(list(map(f, it)))   # (2026-12-02) a one-shot iterator, as ThreadPoolExecutor.map
    def run(extra, spec_extra):
        a = Mock(extra); a.s.update(spec_extra); Rp = Report(); Rp.quiet = True
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()): t_level_switches(a, Rp, Pool(), True, guitar_di(seed=2))
        return Rp.rows
    ref = {"bright": {"knob": "gain", "points": curve, "tol_lu": 1.0, "di": p, "master": 4}}
    r1 = run(lambda g: -0.05, {"level_switches": {"bright": 3.0}, "level_switches_reference": ref})
    chk("0.05 LU under the curve + tol", [r["status"] for r in r1] == ["PASS"], f"rows {[(r['case'], r['status']) for r in r1]} (the generic 3.0 max, which a +11.7 LU step would fail, not run)")
    r2 = run(lambda g: 0.2 if abs(g - 3) < 1e-9 else 0.0, {"level_switches_reference": ref})
    over = r2[0]["detail"].split(";")[0] if r2 else ""
    chk("0.2 LU over at one value", r2 and r2[0]["status"] == "FAIL" and over.count(" (+") == 1 and "gain 3 " in over, over[:120] if r2 else "no row")
    ref2 = {"bright": dict(ref["bright"], di="/nonexistent/di.wav")}
    r3 = run(lambda g: 0.0, {"level_switches": {"bright": 20.0}, "level_switches_reference": ref2})
    chk("no DI: WARN and the generic max", [r["status"] for r in r3] == ["WARN", "PASS"] and "generic max 20.0" in r3[0]["detail"], f"rows {[(r['case'], r['status']) for r in r3]}")
    # the floor: the mock's lift at every frequency is its step; a floor 1 dB over it fails, 1 dB under passes
    # (the floor flat from gain 4 at the mock's own lift at gain 8: the lift falls with gain, so 9 and 10 fail, 4-8 pass)
    l8 = float(np.interp(8, [a for a, _ in curve], [b for _, b in curve])) + 1.0
    rf = {"bright": dict(ref["bright"], points_min=[[4, [l8, l8]], [10, [l8, l8]]], tol_min=0.0)}
    r4 = run(lambda g: 0.0, {"level_switches_reference": rf}); fl = [r for r in r4 if "floor" in r["case"]]; fd = fl[0]["detail"].split(";")[0] if fl else ""
    chk("floor (points_min)", fl and fl[0]["status"] == "FAIL" and "gain 9 " in fd and "gain 10 " in fd and "gain 8 " not in fd and "gain 4 " not in fd, fd[:160] if fl else "no floor row")
    return fails

def t_alias_loud(amp, R, pool, quick):
    """(UH-20 review 7) aliasing at hard (0.3) and very hard (0.5) picking at the hot corners and alias_corners: under
    alias_db_03 and alias_db_05; "all gain 10" included (FAIL)"""
    print("aliasing (loud): harder picking at the hot corners and the spec's corners")
    cs = hot_corners(amp) + [(c["name"], c["knobs"]) for c in amp.s.get("alias_corners", [])]
    C = dict(cs); jobs = [(n, f, a) for n in C for f in (880, 1318) for a in (0.3, 0.5)]
    res = dict(pool.map(lambda j: (j, harmonic_shares(amp.render(sine(j[1], j[2]), C[j[0]]), j[1])[1]), jobs))
    for n, _ in cs:
        w3 = max(res[(n, f, 0.3)] for f in (880, 1318)); w5 = max(res[(n, f, 0.5)] for f in (880, 1318))
        R.check("aliasing_loud", n, w3 < LIMITS["alias_db_03"] and w5 < LIMITS["alias_db_05"], f"{w3:.1f} dB at 0.3 (limit {LIMITS['alias_db_03']}), {w5:.1f} dB at 0.5 (limit {LIMITS['alias_db_05']})")

def t_output(amp, R, pool, quick, di):
    """(UH-20 review 8) the output without presets: the hottest settings peak at most hot_max_dbfs, and the plug-in's defaults
    at default_peak_dbfs +/- default_tol_db (on the guitar DI)"""
    o = amp.s.get("output")
    if not o: return
    print("output: the hottest settings stay under full scale and the defaults sit where the manual says")
    pk = lambda kn: 20 * np.log10(np.abs(amp.render(di, kn, keep_channels=True)).max() + 1e-12)
    for kn in o.get("hot", []):
        p = pk(kn); R.check("output", "hot " + " ".join(f"{k}={v}" for k, v in kn.items()), p <= o.get("hot_max_dbfs", -0.3), f"peak {p:.1f} dBFS (max {o.get('hot_max_dbfs', -0.3)})")
    if "default_peak_dbfs" in o:
        p = pk(amp.s.get("default_knobs", {})); t = o.get("default_tol_db", 1.5)
        R.check("output", "defaults", abs(p - o["default_peak_dbfs"]) <= t, f"peak {p:.1f} dBFS ({o['default_peak_dbfs']} +/- {t})")

def t_stereo_input(amp, R, pool, quick, di):
    """(UH-20 review 9) a stereo input with the guitar on L only arrives at full level: within stereo_db of the mono input
    (spec stereo_input: the renderer's argument for an interleaved two-channel input)"""
    si = amp.s.get("stereo_input")
    if not si:
        R.check("stereo_input", "L only", False, "[not covered] the renderer takes no stereo input (spec stereo_input)", warn_only=True); return
    clip = di[:int(6 * SR)]; y1 = amp.render(clip, {})
    x2 = np.stack([clip, np.zeros_like(clip)], 1).ravel(); y2 = amp.render(x2, {si["arg"].split("=")[0]: si["arg"].split("=")[1]})[:len(y1)]
    d = loud_level(y2) - loud_level(y1)
    R.check("stereo_input", "L only", abs(d) <= LIMITS["stereo_db"], f"{d:+.2f} dB against mono (limit {LIMITS['stereo_db']})")

def t_claims(amp, R, pool, quick):
    """(UH-20 review 10) what the README says, measured (spec claims): thd_medium (% at 196 Hz, 0.1) or gain_at (small-signal dB
    at freq against ref_knobs) between min and max"""
    cl = amp.s.get("claims", [])
    if not cl: return
    print("claims: the manual's numbers")
    for c in cl:
        if c["measure"] == "thd_medium":
            v = 100 * 10 ** (medium_thd(amp, c["knobs"]) / 20); unit = "%"
        else:
            v = ss_response(amp, c["knobs"], c.get("cab", False))(c["freq"]) - ss_response(amp, c.get("ref_knobs", {}), c.get("cab", False))(c["freq"]); unit = " dB"
        ok = c.get("min", -1e9) <= v <= c.get("max", 1e9)
        R.check("claims", c["name"], ok, f"{v:.1f}{unit} (claimed {c.get('min', '-')}..{c.get('max', '-')})")

TESTS.update({"switches": t_switches, "ghost": t_ghost, "cliffs": t_cliffs, "switch_in": t_switch_in, "quarters": t_quarters,
              "small_signal": t_small_signal, "default_shape": t_default_shape, "dynamics": t_dynamics, "knee": t_knee,
              "level_switches": t_level_switches, "aliasing_loud": t_alias_loud, "output": t_output, "stereo_input": t_stereo_input,
              "claims": t_claims})
NEEDS_DI |= {"cliffs", "switch_in", "quarters", "default_shape", "level_switches", "output", "stereo_input"}


# ================================================================ clip_character (2026-11-28): Clip as a character knob
# Clay's Clip spec for all three amps: "hold the amount of apparent distortion fixed while changing the mix of how you get it".
# Gain sets how much distortion there is; Clip moves the same apparent amount from the JFET stages' soft squash (Clip 0) to the
# asymmetric LED clipping (Clip 10), the gain around the stages coming down to compensate. "Apparent distortion" is measured
# perceptually (perceptual.py, next to this file): Rnonlin (Tan, Moore, Zacharov & Mattila 2004) of the output against the amp's
# own linear response (the same setting rendered 40 dB down and scaled back up, so the tone stack and cab are in both), as
# pdl_db. THD would not do: at equal THD a hard clipper is heard as more distorted (perceptual.py --selftest).
#
# Everything is measured as heard, on the cab-on output. Calibration (perceptual.py, the soft-to-LED morph at constant pdl through
# a 100 Hz - 4.86 kHz fourth-order cab; numbers 2026-11-28): through a cab, DIN sharpness moves only +2.5..+5 % across the whole
# soft-to-LED shift (its JND is about 10 %), and the waveform's flat tops do not survive the cab's filtering, so neither can carry
# the rule; Rindu's measurements agree (sharpness 0-2 % at matched pdl). What survives, and what the rule rests on:
#   audible     the difference itself: Rnonlin of the Clip-c output against the Clip-0 output (the same input, level-matched by
#               the measure's own normalisation). Under AUDIBLE_R the difference is heard. AUDIBLE_R = 0.985: below the threshold
#               of audibility of 6 of the 8 listener groups in de Santis (2007), Table 5.2 (0.958-0.999 for nonlinear
#               distortion of music), so most listeners hear it. Clip 0 -> 5 and 5 -> 10 must each be audible (both halves of the
#               travel work). In the synthetic morph the difference becomes audible by this measure within the first 10-20 % of
#               the shift (R 0.95-0.99 at a tenth of it) and reaches 0.88-0.95 at the full shift.
#   descriptors what the difference is, each against its own just-noticeable difference; at least min_descriptors (default 1)
#               of them must move by it, so the audible difference is a change of texture, not of something else:
#                 harmonic spread 1-4 kHz of a hard-picked 196 Hz tone (the band a guitar cab passes), 1.0 dB (the JND of a band's
#                   level in a spectral profile, Green 1988)
#                 crest factor of the DI's loud 50 ms frames (flat-topping as heard), 0.5 dB
#                 roughness (Daniel & Weber estimate), 17 % (Zwicker & Fastl: the roughness difference limen)
#                 per-note attack of a held chord (first 30 ms over 100-400 ms), 1.0 dB (the suite's quarter_attack_db)
#                 DIN sharpness, 10 % (reported with the rest; through a cab it rarely reaches this)
#
# Spec field clip_character (replaces the Clip entry in range_knobs and its max_level_change_db gain-tracking rule: a knob named
# here is left out of the range check):
#   knob                 the Clip knob (default "clip")
#   gain_knob            the main gain knob whose one unit calibrates the distortion window (a context may name its own)
#   contexts             [{name, knobs, gain_knob?}] e.g. low / mid / high gain, and low and high Master; each on top of base
#   steps                Clip values (default 0, 2.5, 5, 7.5, 10)
#   max_lu               loudness (BS.1770, the guitar DI, cab on) within this of Clip 0 at every step (default 1.0)
#   window_units         the distortion window: this many units of gain_knob at the context, at Clip 0 (default 1.0) ...
#   pdl_floor_db         ... but never under this (default 1.0 dB of pdl: a gain unit that moves less is itself near-inert there)
#   clean_hd_max_db      (2026-12-03, ruled; required) the clean weight, graded on Clip 0's playing distortion (playing_hd_db, the
#   clean_hd_full_db     mean over Clay's loudness DIs, cab on): 0 at or under clean_hd_max_db (clean: nothing to convert, the
#                        texture rules do not apply), 1 at or over clean_hd_full_db (set at or under the least-distorted crunch
#                        context, so crunch is fully judged), a smoothstep between (C1). Per amp from its data.
#   clean_hd_max_db_ci   the same pair on the synthetic DI, for CI (no real DIs there): chosen so its exempt / judged verdict
#   clean_hd_full_db_ci  matches the real DIs' at every context; clip_character FAILs "CI clean verdicts" where it does not.
#                        A spec missing any of the four is [not covered] (FAIL) and falls back to the retired pdl weight:
#   exempt_pdl_db        (legacy) a context whose Clip 0 pdl is under this has nearly no distortion to convert (default -10.5 dB,
#                        de Santis 2007, Table 5.2); used only by a spec without the clean_hd fields
#   audible_r            AUDIBLE_R above (default 0.985)
#   min_descriptors      how many descriptors must reach their JND (default 1); min_spread_db, min_crest_db, min_rough_rel,
#                        min_attack_db, min_sharp_rel override the JNDs above
#   level                the hard-picked tone's level (default 0.25)
#   linear_db            the level of the linear-reference render (default -40 dB)
#
# Fields of each result: pdl (dB) at every step and the window; LUFS moves; the difference R for 0->5, 5->10 and 0->10; each
# descriptor at Clip 0 and 10; and, reported only, Aures sharpness, the high-harmonic share and THD of the tone, and Rnonlin's
# predicted rating.
LIMITS.update({"cc_audible_r": 0.985, "cc_min_spread_db": 1.0, "cc_min_crest_db": 0.5, "cc_min_rough_rel": 0.17, "cc_min_attack_db": 1.0,
               "cc_min_sharp_rel": 0.10})

def _perceptual():
    try:
        import perceptual as PM
    except ImportError:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import perceptual as PM
    return PM

def clip_real_di(cc, seconds=9.0):
    """the real DI clip_character's loudness window is also read on: clip_character.real_di {path, start_s} or, by default, the
    puzzle lead (Clay's published DI) from the studio's web-recordings or a repo's tests/reference/signals, 9 s from 18 s; None
    if no file is found"""
    import soundfile as sf
    rd = cc.get("real_di", {}); cands = [rd["path"]] if rd.get("path") else ["~/Documents/REAPER Media/studio-tools/web-recordings/the-puzzle-remains-lead.wav",
                                                                          "tests/reference/signals/the-puzzle-remains-lead.flac"]
    for p in cands:
        p = os.path.expanduser(p)
        if os.path.exists(p):
            x, fs = sf.read(p, dtype="float64"); x = x if x.ndim == 1 else x[:, 0]
            if fs != SR: continue
            st = int(rd.get("start_s", 18 if "web-recordings" in p else 0) * SR); return x[st:st + int(seconds * SR)]
    return None

def loudness_dis_spec(cc):
    """the loudness_dis settings, from clip_character.loudness_dis or the Hanwell builder's form clip_character.loudness
    {"real_dis", "seconds", "mean_max_lu", "each_max_lu", "synthetic": "warn" | "fail"}; None without either"""
    ld = cc.get("loudness_dis")
    if ld: return {"dis": ld.get("dis", ALIAS_MUSIC_DIS), "seconds": ld.get("seconds", 20.0), "mean": float(ld.get("mean_tol_lu", 0.3)),
                   "each": float(ld.get("each_tol_lu", 1.0)), "synthetic": ld.get("synthetic", "warn")}
    lo = cc.get("loudness")
    if isinstance(lo, dict) and ("real_dis" in lo or "dis" in lo):
        return {"dis": lo.get("real_dis", lo.get("dis", ALIAS_MUSIC_DIS)), "seconds": lo.get("seconds", 20.0), "mean": float(lo.get("mean_max_lu", lo.get("mean_tol_lu", 0.3))),
                "each": float(lo.get("each_max_lu", lo.get("each_tol_lu", 1.0))), "synthetic": lo.get("synthetic", "warn")}
    return None

def clip_loudness_dis(cc):
    """(2026-11-29, Hanwell; approved) clip_character.loudness_dis {"dis": [path | {"path", "start_s", "seconds"}] (default Clay's
    four web-recordings DIs, ALIAS_MUSIC_DIS), "seconds" (20: each DI's loudest window of that length unless start_s is given),
    "mean_tol_lu" (0.3), "each_tol_lu" (1.0)}: ([(name, x)], [missing paths]), or None without the field"""
    ld = loudness_dis_spec(cc)
    if not ld: return None
    out, miss = [], []
    for e in ld["dis"]:
        e = {"path": e} if isinstance(e, str) else e; secs = float(e.get("seconds", ld["seconds"]))
        x, path = load_real_di(e["path"])
        if x is None: miss.append(e["path"]); continue
        n = min(len(x), int(secs * SR))
        if "start_s" in e: st = int(e["start_s"] * SR)
        else:
            c = np.concatenate([[0], np.cumsum(x ** 2)]); starts = np.arange(0, len(x) - n + 1, SR // 2)
            st = int(starts[np.argmax(c[starts + n] - c[starts])]) if len(starts) else 0
        out.append((f"{os.path.splitext(os.path.basename(path))[0]} {st / SR:.0f}-{(st + n) / SR:.0f} s", x[st:st + n]))
    return out, miss

def clip_desc_fraction(r010):
    """(2026-11-30, ruled) with audibility_steps 2 and half_rule "R", the fraction of a JND the whole-travel descriptor must reach,
    continuous in the difference R over 0-10: clamp((R - 0.90) / (0.985 - 0.90), 0, 1) (a full JND at R 0.985, none at 0.90 and
    under: where R says the change is large the descriptors are blind to it, Hanwell's Gain 9 at R 0.853-0.855)"""
    return float(np.clip((r010 - 0.90) / (0.985 - 0.90), 0.0, 1.0))

def playing_hd_db(y, yl, sr=SR):
    """(2026-12-03) the harmonic distortion of real playing with compression taken out (the UH-20's hd): per 10 ms frame the output
    fitted by a gain times its linear-level copy yl, the residual's energy re the output's, summed over the frames within 40 dB of
    the loudest (dB)"""
    y = np.asarray(y, float); yl = np.asarray(yl, float)[:len(y)]; n = int(0.01 * sr); k = len(y) // n
    Y = y[:k * n].reshape(k, n); L = yl[:k * n].reshape(k, n); e = np.sum(Y ** 2, 1); act = e > e.max() * 1e-4
    g = np.sum(Y * L, 1) / np.maximum(np.sum(L * L, 1), 1e-30); r = np.sum((Y - g[:, None] * L) ** 2, 1)
    return float(10 * np.log10(r[act].sum() / max(e[act].sum(), 1e-30) + 1e-30))

def clip_dis(cc, fallback):
    """(2026-12-03) the stimuli clip_character's clean measures read: Clay's loudness DIs (8 s each) where present, else (CI) the
    fallback synthetic DI: ([(name, x)], real?)"""
    ld = clip_loudness_dis(cc); dis = [(n_, x_[:int(8 * SR)]) for n_, x_ in (ld[0] if ld else [])]
    return (dis, True) if dis else ([("synthetic DI", np.asarray(fallback, float)[:int(8 * SR)])], False)

def clip_pre_pdl(amp, cc, kn, fallback):
    """(2026-12-03, the lead's ruling (b)) Clip 0's pdl at the preamp (preamp_knobs laid over kn) for clip_weight, on Clay's real DIs
    (their mean) where present, else on the fallback synthetic DI (CI)"""
    PM = _perceptual(); alin = 10 ** (cc.get("linear_db", -40.0) / 20); k0 = clip_preamp_kn(cc, dict(kn, **{cc.get("knob", "clip"): 0}))
    dis, _ = clip_dis(cc, fallback)
    return float(np.mean([PM.pdl_of(amp.render(x, k0), amp.render(x * alin, k0) / alin) for _, x in dis]))

CLEAN_HD_FIELDS = ("clean_hd_max_db", "clean_hd_full_db", "clean_hd_max_db_ci", "clean_hd_full_db_ci")

def clip_hd_weight(cc, hd, ci=False):
    """(2026-12-03, the lead's ruling) the clean weight from Clip 0's playing distortion hd (dB): 0 at or under clean_hd_max_db, 1 at
    or over clean_hd_full_db (set at or under the amp's least-distorted crunch context), a smoothstep between (C1: no step and no
    kink at either end). ci: the synthetic-DI pair clean_hd_max_db_ci / clean_hd_full_db_ci (CI). None if the spec lacks the pair"""
    a, b = (cc.get("clean_hd_max_db_ci"), cc.get("clean_hd_full_db_ci")) if ci else (cc.get("clean_hd_max_db"), cc.get("clean_hd_full_db"))
    if a is None or b is None: return None
    t = float(np.clip((hd - a) / max(b - a, 1e-9), 0.0, 1.0)); return t * t * (3 - 2 * t)

def clip_clean_weight(amp, cc, kn, fallback):
    """(2026-12-03, ruled) the clean weight at a context: from Clip 0's playing distortion on Clay's real DIs (their mean; CI: the
    synthetic DI with the _ci pair), cab on: (weight, hd dB, "real" | "synthetic"). A spec without the hd pair (legacy): the old
    preamp-pdl weight, (weight, pdl dB, "pdl (legacy)"); clip_character FAILs that spec [not covered]"""
    dis, real = clip_dis(cc, fallback)
    if clip_hd_weight(cc, -20.0, ci=not real) is None:
        p_ = clip_pre_pdl(amp, cc, kn, fallback); return clip_weight(cc, p_), p_, "pdl (legacy)"
    alin = 10 ** (cc.get("linear_db", -40.0) / 20); k0 = dict(kn, **{cc.get("knob", "clip"): 0})
    hd = float(np.mean([playing_hd_db(amp.render(x, k0), amp.render(x * alin, k0) / alin) for _, x in dis]))
    return clip_hd_weight(cc, hd, ci=not real), hd, "real" if real else "synthetic"

def clip_weight(cc, pdl_pre):
    """(2026-11-29, approved by the coordinator) how much of the character-Clip texture rule applies, continuously, from the
    distortion Clip has to convert: Clip 0's pdl at the preamp (clip_character.preamp_knobs laid over the context: the power
    section kept linear, e.g. Hanwell Master 1; without them the whole amp's, as before). 0 at exempt_pdl_db - exempt_width_db / 2
    and below (clean: nothing to convert), 1 at exempt_pdl_db + exempt_width_db / 2 and above, linear in dB between
    (defaults -10.5 and 6: -13.5 to -7.5 dB). The rules scale with it: the difference R must be under 1 - w (1 - audible_r), and
    each texture descriptor's JND is w times its own, so at w = 0 nothing is asked and at w = 1 the full rule holds."""
    t, wd = cc.get("exempt_pdl_db", -10.5), cc.get("exempt_width_db", 6.0)
    return float(np.clip((pdl_pre - (t - wd / 2)) / wd, 0.0, 1.0))

def clip_preamp_kn(cc, kn):
    return dict(kn, **cc.get("preamp_knobs", {}))

def t_clip_character(amp, R, pool, quick, di):
    """(2026-11-28, Clay's Clip spec) at each clip_character context, Clip 0 -> 10: loudness within max_lu, apparent
    (perceived) distortion within a window of one unit of the gain knob there, and, unless the context is clean, an audible
    change (both halves of the travel) that is a change of texture. See the block comment above for the fields. (2026-12-11) A plain
    Clip (clip_mode plain): its declaration rows and PLAIN_NOTE only"""
    cc_key_rows(amp.s, "clip_character", R)   # (2026-12-11) unread keys FAIL; the envelope's declaration
    if clip_mode(amp.s) == "plain": clip_decl_check(amp.s, "clip_character", R); return
    cc = amp.s.get("clip_character")
    if not cc:
        clip_decl_check(amp.s, "clip_character", R)   # (2026-12-07) a knob named clip without clip_character: the declaration gap still shows
        return
    PM = _perceptual(); PM._calibrate(); PM._calibrate_rough()
    print("clip_character: Clip holds the apparent distortion and the loudness while the texture moves from soft to LED clipping")
    _ecfg, _eerr = ear_delta_cfg(amp.s)   # (2026-12-09) the ear-calibrated delta: a refused declaration FAILs here, the generic hold applies
    if _eerr: R.check("clip_character", "clip_calib.ear_delta", False, "; ".join(_eerr) + ": refused, the generic pdl hold (against Clip 0) applies")
    elif _ecfg: R.check("clip_character", "clip_calib.ear_delta", True, f"declared at {cc.get('gain_knob') or amp.s['gain_knobs'][0]} " + ", ".join(f"{g_:g} {d_:+.2f} dB" for g_, d_ in zip(_ecfg["g"], _ecfg["d"])) + "; provenance: " + "; ".join(_ecfg["prov"]))
    knob = cc.get("knob", "clip"); steps = cc.get("steps", [0, 2.5, 5, 7.5, 10]); lvl = cc.get("level", 0.25)
    if 5 not in steps: steps = sorted(set(steps) | {5})
    alin = 10 ** (cc.get("linear_db", -40.0) / 20); clip = di[:int(9 * SR)]; ch = held_chord()
    aud = cc.get("audible_r", LIMITS["cc_audible_r"])
    mins = {"spread": cc.get("min_spread_db", LIMITS["cc_min_spread_db"]), "crest": cc.get("min_crest_db", LIMITS["cc_min_crest_db"]),
            "rough": cc.get("min_rough_rel", LIMITS["cc_min_rough_rel"]), "attack": cc.get("min_attack_db", LIMITS["cc_min_attack_db"]),
            "sharp": cc.get("min_sharp_rel", LIMITS["cc_min_sharp_rel"])}
    ctxs = [(c.get("name", ", ".join(f"{a} {b}" for a, b in c["knobs"].items())), c["knobs"], c.get("gain_knob", cc.get("gain_knob", amp.s["gain_knobs"][0]))) for c in cc["contexts"]]
    def gain_pair(ck, g):
        base = amp.s["base"].get(g, 0); g0 = float(ck.get(g, base)); lo, hi = g0 - 0.5, g0 + 0.5
        if lo < 0: lo, hi = 0.0, 1.0
        if hi > 10: lo, hi = 9.0, 10.0
        return lo, hi
    jobs = [("c", ci, v) for ci in range(len(ctxs)) for v in steps] + [("g", ci, w) for ci in range(len(ctxs)) for w in (0, 1)]
    # (2026-11-29) the loudness window also on a real DI (the puzzle phrase): a synthetic DI's dynamics can compress a Clip
    # loudness change away (Hanwell Clip 10 at Gain 9 / Master 4: -1.0 LU on the synthetic DI, -2.3 on the puzzle); the worse counts
    real = clip_real_di(cc)
    if real is not None: jobs += [("d", ci, v) for ci in range(len(ctxs)) for v in steps]
    # (2026-11-29) loudness_dis: the loudness rule on Clay's real DIs (the mean change within mean_tol_lu, each within each_tol_lu);
    # the synthetic DI's and the puzzle phrase's loudness then report as WARN for that rule
    ldl = clip_loudness_dis(cc); lds = None
    if ldl is not None:
        lds, miss = ldl
        if miss: R.check("clip_character", "loudness_dis", False, missing_di_note(miss) + (f"; judged on the {len(lds)} present" if lds else
                         ("; no real DI here: the loudness rule is not judged (CI mode: the synthetic DI stays a diagnostic, as the spec demoted it)" if CI["on"] else "; the synthetic-DI loudness rule judges instead")), warn_only=True)
        if not lds: lds = [] if CI["on"] else None
        else: jobs += [("L", ci, (di_i, v)) for ci in range(len(ctxs)) for di_i in range(len(lds)) for v in steps]
    # (2026-11-29, ruled) clip_character.pdl_window "real": the pdl window judged on the real DIs (loudness_dis's, else the puzzle
    # phrase): the hold is calibrated on them, and the synthetic DI reads 1.5-2 dB less pdl at Clip 10; the synthetic's is then a diagnostic
    pdis = None
    if cc.get("pdl_window") == "real":
        pdis = [(nm_, x_[:int(12 * SR)]) for nm_, x_ in (lds or [])] or ([("the puzzle phrase", real)] if real is not None else [])
        if pdis: jobs += [("P", ci, (k_, v)) for ci in range(len(ctxs)) for k_ in range(len(pdis)) for v in steps]
        else: R.check("clip_character", "pdl window on the real DIs", False, ("[not covered: private DI] no real DI here: the pdl window is not judged (CI mode)" if CI["on"] else "[not covered] no real DI here: the synthetic DI's pdl window judges instead"), warn_only=True)
    def rend(j):
        kind, ci, v = j; nm, ck, g = ctxs[ci]
        if kind == "d": return j, (PM.loudness(amp.render(real, dict(ck, **{knob: v}))),)
        if kind == "L": return j, (PM.loudness(amp.render(lds[v[0]][1], dict(ck, **{knob: v[1]}))),)
        if kind == "P":   # (2026-11-29) the pdl window on a real DI: the output and its linear-level copy
            xp = pdis[v[0]][1]; kp = dict(ck, **{knob: v[1]}); return j, (amp.render(xp, kp), amp.render(xp * alin, kp) / alin)
        kn = dict(ck, **{knob: v}) if kind == "c" else clip_preamp_kn(cc, dict(ck, **{knob: steps[0]})) if kind == "p" else dict(ck, **{knob: steps[0], g: gain_pair(ck, g)[v]})
        y = amp.render(clip, kn); yl = amp.render(clip * alin, kn) / alin
        if kind != "c": return j, (y, yl)
        return j, (y, yl, amp.render(sine(196, lvl), kn), amp.render(ch, kn))
    rendered = dict(pool.map(rend, jobs))
    if cc.get("clean_thd_max") is not None:   # (2026-12-03, ruled) the sine THD misranked real playing: replaced by clean_hd_max_db
        R.check("clip_character", "clean_thd_max", False, "clip_character.clean_thd_max is retired (a sine's THD misranks real playing): set clean_hd_max_db, Clip 0's playing distortion on the DIs (playing_hd_db), from your clean defaults")

    # the measures in worker processes (numpy-heavy Python would serialise on one interpreter's lock)
    from concurrent.futures import ProcessPoolExecutor
    i5 = steps.index(5)
    with ProcessPoolExecutor(max(1, getattr(pool, "_max_workers", os.cpu_count()))) as pp:
        fut = {j: (pp.submit(PM.clip_metrics, *rendered[j]) if j[0] == "c" else pp.submit(PM.pdl_of, rendered[j][0], rendered[j][1])) for j in jobs if j[0] not in ("d", "L")}   # ("P": pdl_of too)
        dif = {(ci, a, b): pp.submit(PM.difference_R, rendered[("c", ci, steps[a])][0], rendered[("c", ci, steps[b])][0])
               for ci in range(len(ctxs)) for a, b in ((0, i5), (i5, len(steps) - 1), (0, len(steps) - 1))}
        res = {j: f.result() for j, f in fut.items()}; dres = {k: f.result() for k, f in dif.items()}
    # (2026-12-03, the lead's ruling) the clean weight from Clip 0's playing distortion (real DIs; CI the synthetic with its own pair);
    # where the real DIs are here, the synthetic verdict (CI's) must agree at every context, else CI is wrong: a FAIL row
    cw = dict(pool.map(lambda ci: (ci, clip_clean_weight(amp, cc, ctxs[ci][1], clip)), range(len(ctxs))))
    miss_ = [f for f in CLEAN_HD_FIELDS if cc.get(f) is None]
    if miss_:
        R.check("clip_character", "clean weight", False, f"[not covered] clip_character lacks {', '.join(miss_)}: the clean weight is graded on Clip 0's playing distortion (real DIs, and the synthetic DI with the _ci pair in CI)"
                + ("; it fell back to the retired preamp-pdl rule here" if any(v[2] == "pdl (legacy)" for v in cw.values()) else ""))
    if not miss_ and clip_dis(cc, clip)[1]:
        # every context the weight is read at: clip_character's, and the spec's (ctx_list, with the Clip knob's quarter_overlay, as
        # the quarters, switch_dead and clip_wide read it)
        ccs = {k_: v_ for k_, v_ in cc.items() if k_ not in ("loudness_dis", "loudness")}; dis_ = []; agree_ = []; ov_ = amp.s.get("quarter_overlay", {}).get(cc.get("knob", "clip"), {})
        allc_ = [(f"cc: {n_}", k_, cw[ci]) for ci, (n_, k_, _) in enumerate(ctxs)]
        for n_, k_ in ctx_list(amp):
            k_ = dict(k_, **ov_)
            if not any(k_ == a_[1] for a_ in allc_): allc_.append((f"ctx: {n_}", k_, clip_clean_weight(amp, cc, k_, clip)))
        for (n_, k_, wr), ws in zip(allc_, pool.map(lambda a_: clip_clean_weight(amp, ccs, a_[1], clip), allc_)):
            agree_.append(f"{n_} {wr[1]:.1f}/{ws[1]:.1f} dB w {wr[0]:.2f}/{ws[0]:.2f}")
            if (wr[0] <= 0.0) != (ws[0] <= 0.0): dis_.append(f"{n_}: real {'exempt' if wr[0] <= 0 else 'judged'} ({wr[1]:.1f} dB), CI {'exempt' if ws[0] <= 0 else 'judged'} ({ws[1]:.1f} dB)")
        R.check("clip_character", "CI clean verdicts", not dis_, (("; ".join(dis_) + ": set clean_hd_max_db_ci so the synthetic DI agrees") if dis_ else f"the synthetic DI (CI) gives the real DIs' exempt / judged verdict at all {len(allc_)} contexts")
                + " | real/CI hd, weight: " + "; ".join(agree_))
    # (2026-12-06, the lead's rulings) clip_ceiling: where Clip is not audible at the shipped cap and the hold passes there, the
    # audibility is judged again at the context's HOLD-LEGAL ceiling (the largest cap up to clip_ceiling at which this context's
    # hold still passes, by the same hold rules; bisected between the shipped caps and the ceiling to 0.05): inert there = WARN
    # "[inert at the ceiling]", audible there = FAIL (the cap leaves audibility on the table at a hold-legal setting)
    # (2026-12-07, the lead's rulings) the ceiling is bisected in absolute caps up the ray under this check's hold AND the amp's declared
    # hold set (its cap procedure's: held note and chord at every Speaker out position, each loudness definition, pdl), and Clip must be
    # audible at the declared clip_margin x that ceiling (the design point), not at the ceiling itself
    CE = clip_ceiling_setup(amp, cc, "clip_character", R, [c_[1] for c_ in ctxs], clip, pool)
    def measure(ci, extra):   # the renders and measures of one context, every cap argument in extra laid over them
        nm, ck, g = ctxs[ci]; J = [("c", v) for v in steps] + ([("d", v) for v in steps] if real is not None else []) + \
            ([("L", (k_, v)) for k_ in range(len(lds)) for v in steps] if lds else []) + ([("P", (k_, v)) for k_ in range(len(pdis)) for v in steps] if pdis else [])
        def rj(j):
            kind, v = j
            if kind == "d": return j, PM.loudness(amp.render(real, dict(ck, **{knob: v}, **extra)))
            if kind == "L": return j, PM.loudness(amp.render(lds[v[0]][1], dict(ck, **{knob: v[1]}, **extra)))
            if kind == "P": xp = pdis[v[0]][1]; kp = dict(ck, **{knob: v[1]}, **extra); return j, PM.pdl_of(amp.render(xp, kp), amp.render(xp * alin, kp) / alin)
            kn = dict(ck, **{knob: v}, **extra); y = amp.render(clip, kn)
            return j, (y, PM.clip_metrics(y, amp.render(clip * alin, kn) / alin, amp.render(sine(196, lvl), kn), amp.render(ch, kn)))
        o = dict(pool.map(rj, J)); M = {"r": [o[("c", v)][1] for v in steps]}
        y_ = {v: o[("c", v)][0] for v in steps}; M["R"] = (PM.difference_R(y_[steps[0]], y_[5]), PM.difference_R(y_[5], y_[steps[-1]]), PM.difference_R(y_[steps[0]], y_[steps[-1]]))
        M["d"] = [o[("d", v)] for v in steps] if real is not None else None
        M["L"] = [[o[("L", (k_, v))] for v in steps] for k_ in range(len(lds))] if lds else None
        M["P"] = [[o[("P", (k_, v))] for v in steps] for k_ in range(len(pdis))] if pdis else None
        return M
    def shipped(ci):
        return {"r": [res[("c", ci, v)] for v in steps], "R": (dres[(ci, 0, i5)], dres[(ci, i5, len(steps) - 1)], dres[(ci, 0, len(steps) - 1)]),
                "d": [rendered[("d", ci, v)][0] for v in steps] if real is not None else None,
                "L": [[rendered[("L", ci, (k_, v))][0] for v in steps] for k_ in range(len(lds))] if lds else None,
                "P": [[res[("P", ci, (k_, v))] for v in steps] for k_ in range(len(pdis))] if pdis else None}
    env_on = envelope_on(amp.s)   # (2026-12-11, the lead) a declared accepted_envelope replaces these windows (rule c) for this amp
    def hold(ci, M, emit):   # the hold rules (loudness, the pdl window): (bad, ltxt, ptxt, dl, dlr, win, unit, lo, hi); emit: the diagnostic rows (shipped only)
        if env_on:
            b_ = hold_rule_c(ci, M, False); return [], "the loudness / pdl hold windows: replaced by clip_character.accepted_envelope (clip_envelope, deep tier); ", "", *b_[3:]
        return hold_rule_c(ci, M, emit)
    def hold_rule_c(ci, M, emit):
        nm, ck, g = ctxs[ci]; r = M["r"]; r0 = r[0]
        lo, hi = gain_pair(ck, g); unit = abs(res[("g", ci, 1)] - res[("g", ci, 0)]) / (hi - lo)
        win = max(cc.get("window_units", 1.0) * unit, cc.get("pdl_floor_db", 1.0))
        dp = [x["pdl"] - r0["pdl"] for x in r]; ear_ = ear_delta_fn(amp.s, ck)   # (2026-12-09) the ear-calibrated delta, if declared here
        if ear_[0]: dp = [x["pdl"] - r0["pdl"] - ear_[0](v_) for x, v_ in zip(r, steps)]
        wd = max(dp, key=abs)
        dl = [PM.loud_delta((x["lufs"], x["level"]), (r0["lufs"], r0["level"])) for x in r]; wl = max(dl, key=abs)
        dlr = [PM.loud_delta(x, M["d"][0]) for x in M["d"]] if M["d"] is not None else None
        if dlr is not None and abs(max(dlr, key=abs)) > abs(wl): wl = max(dlr, key=abs)
        bad = []; ltxt = ""
        if lds is not None and not lds:   # (CI mode, no real DI present) the demoted synthetic rule stays a diagnostic
            if abs(wl) > cc.get("max_lu", 1.0) and emit:
                R.check("clip_character", f"{nm}: synthetic-DI loudness (diagnostic)", False, f"loudness moves {wl:+.1f} LU on the synthetic DI or the puzzle phrase (max {cc.get('max_lu', 1.0)}) [diagnostic: loudness_dis is the gate; no real DI here (CI mode)]", warn_only=True)
        elif lds is not None:
            ld = loudness_dis_spec(cc); mt, et = ld["mean"], ld["each"]
            per = [[PM.loud_delta(M["L"][k][i], M["L"][k][0]) for i in range(len(steps))] for k in range(len(lds))]
            mean = [float(np.mean([p_[i] for p_ in per])) for i in range(len(steps))]; wm = max(mean, key=abs); we = max((x for p_ in per for x in p_), key=abs)
            if abs(wm) > mt + 1e-9: bad.append(f"loudness on the real DIs moves {wm:+.2f} LU on average (max {mt:g})")
            if abs(we) > et + 1e-9: bad.append(f"loudness on one real DI moves {we:+.2f} LU (max {et:g} each)")
            ltxt = (f"loudness on {len(lds)} real DIs (loudness_dis: mean within {mt:g}, each within {et:g} LU): mean {' / '.join(f'{x:+.2f}' for x in mean)}; "
                    + "; ".join(f"{lds[k][0]} {' / '.join(f'{x:+.1f}' for x in per[k])}" for k in range(len(lds))) + "; ")
            if abs(wl) > cc.get("max_lu", 1.0) and ld["synthetic"] == "fail": bad.append(f"loudness moves {wl:+.1f} LU on the synthetic DI or the puzzle phrase (max {cc.get('max_lu', 1.0)}; synthetic: fail)")
            elif abs(wl) > cc.get("max_lu", 1.0) and emit:
                R.check("clip_character", f"{nm}: synthetic-DI loudness (diagnostic)", False, f"loudness moves {wl:+.1f} LU on the synthetic DI or the puzzle phrase (max {cc.get('max_lu', 1.0)}) [diagnostic: loudness_dis is the gate]", warn_only=True)
        elif abs(wl) > cc.get("max_lu", 1.0): bad.append(f"loudness moves {wl:+.1f} LU (max {cc.get('max_lu', 1.0)})")
        ptxt = ""
        if pdis:
            per_ = [[M["P"][k_][i_] - M["P"][k_][0] - (ear_[0](steps[i_]) if ear_[0] else 0.0) for i_ in range(len(steps))] for k_ in range(len(pdis))] if ear_[0] else \
                   [[M["P"][k_][i_] - M["P"][k_][0] for i_ in range(len(steps))] for k_ in range(len(pdis))]
            mp = [float(np.mean([p_[i_] for p_ in per_])) for i_ in range(len(steps))]; wr = max(mp, key=abs)
            if abs(wr) > win: bad.append(f"apparent distortion moves {wr:+.1f} dB pdl on the real DIs (mean{', re the ear delta' if ear_[0] else ''}), more than one {g} unit here ({win:.1f} dB)")
            if abs(wd) > win and emit: R.check("clip_character", f"{nm}: synthetic-DI pdl (diagnostic)", False, f"apparent distortion moves {wd:+.1f} dB pdl on the synthetic DI (window {win:.1f} dB) [diagnostic: pdl_window real]", warn_only=True)
            ptxt = f"pdl on {len(pdis)} real DIs (pdl_window real; mean{', re the ear delta' if ear_[0] else ''}) {' / '.join(f'{x:+.1f}' for x in mp)} dB; "
        elif abs(wd) > win and not (cc.get("pdl_window") == "real" and CI["on"]): bad.append(f"apparent distortion moves {wd:+.1f} dB pdl{' re the ear delta' if ear_[0] else ''}, more than one {g} unit here ({win:.1f} dB)")
        if ear_[0]: ptxt = ear_[1] + " " + ptxt
        return bad, ltxt, ptxt, dl, dlr, win, unit, lo, hi
    def aud_fail(M, wgt):   # the audibility rules as (key, message) pairs, at one cap
        aud_w = 1 - wgt * (1 - aud); r0_, rm_, r10_ = M["r"][0], M["r"][i5], M["r"][-1]; a05, a510, a010 = M["R"]; out = []
        dd_ = {"spread": r10_["spread"] - r0_["spread"], "crest": r10_["crest"] - r0_["crest"], "rough": r10_["rough"] / max(r0_["rough"], 1e-3) - 1,
               "attack": r10_["attack"] - r0_["attack"], "sharp": r10_["sharp"] / max(r0_["sharp"], 1e-9) - 1}
        if a05 > aud_w: out.append(("0-5", f"Clip 0 -> 5 not audible (difference R {a05:.4f}, audible under {aud_w:.4f} at weight {wgt:.2f})"))
        if a510 > aud_w: out.append(("5-10", f"Clip 5 -> 10 not audible (difference R {a510:.4f}, audible under {aud_w:.4f} at weight {wgt:.2f})"))
        if int(cc.get("audibility_steps", 0)) == 2 and cc.get("half_rule", "R") != "R":
            # (2026-11-29, Clay's ruling; half_rule "R+desc") by halves: each of 0-5 and 5-10 a change of texture too
            for (ra, rb, nm_) in ((r0_, rm_, "0 -> 5"), (rm_, r10_, "5 -> 10")):
                dh = {"spread": rb["spread"] - ra["spread"], "crest": rb["crest"] - ra["crest"], "rough": rb["rough"] / max(ra["rough"], 1e-3) - 1,
                      "attack": rb["attack"] - ra["attack"], "sharp": rb["sharp"] / max(ra["sharp"], 1e-9) - 1}
                if len([k_ for k_ in dh if abs(dh[k_]) >= wgt * mins[k_]]) < cc.get("min_descriptors", 1): out.append((f"desc {nm_}", f"Clip {nm_}: no texture descriptor reaches {wgt:.2f} of its JND (audibility_steps 2)"))
        elif int(cc.get("audibility_steps", 0)) == 2:   # (half_rule "R") the whole-travel descriptor, its JND fraction continuous in R 0-10
            fr_ = clip_desc_fraction(a010); mv2 = [k_ for k_ in dd_ if abs(dd_[k_]) >= fr_ * wgt * mins[k_]]
            if fr_ > 0 and len(mv2) < cc.get("min_descriptors", 1): out.append(("desc", f"no texture descriptor reaches {fr_ * wgt:.2f} of its JND over 0-10 (audibility_steps 2: halves on R; the fraction {fr_:.2f} from R 0-10 {a010:.4f})"))
        elif len([k_ for k_ in dd_ if abs(dd_[k_]) >= wgt * mins[k_]]) < cc.get("min_descriptors", 1): out.append(("desc", f"no texture descriptor reaches {wgt:.2f} of its JND"))
        return out
    def hold_legal(ci):   # (s, M at s, the binding failure): the largest s on the ray whose caps keep this context's hold and the hold set, to 0.05 of a cap
        ck_ = ctxs[ci][1]
        def legal(s_):
            M_ = measure(ci, CE["ray"](s_)); hb = hold(ci, M_, False)[0]
            if hb: return False, M_, "this check's hold: " + "; ".join(hb[:2])
            hf = CE["hs"].fails(ck_, CE["ray"](s_), gk=ctxs[ci][2]) if CE["hs"] else []
            return not hf, M_, ("the hold set: " + "; ".join(hf[:3]) + (f" (+{len(hf) - 3} more)" if len(hf) > 3 else "")) if hf else ""
        return clip_ceiling_search(legal, CE["cmax"])
    for ci, (nm, ck, g) in enumerate(ctxs):
        if CE and CE["hs"]: hold_set_shipped_row(R, "clip_character", nm, CE["hs"], ck, g)   # (2026-12-08, the lead's ruling: every context, a gate past the full limit)
        M0 = shipped(ci); r = M0["r"]; r0, r10 = r[0], r[-1]; d05, d510, d010 = M0["R"]
        bad, ltxt, ptxt, dl, dlr, win, unit, lo, hi = hold(ci, M0, True)
        wgt, chd, csrc = cw[ci]; exempt = wgt <= 0.0
        dd = {"spread": r10["spread"] - r0["spread"], "crest": r10["crest"] - r0["crest"], "rough": r10["rough"] / max(r0["rough"], 1e-3) - 1,
              "attack": r10["attack"] - r0["attack"], "sharp": r10["sharp"] / r0["sharp"] - 1}
        moved = [k for k in dd if abs(dd[k]) >= wgt * mins[k]]
        inert = []; within = []; ctxt = ""; env_note = ""
        af = [] if exempt else aud_fail(M0, wgt)
        if af and env_on:   # (2026-12-12, the coordinator's ruling) the envelope is the ceiling: judged at the shipped cap, the allow-list exempt
            b_, i_ = envelope_aud_rows(amp.s, nm, ck, [m_ for _, m_ in af]); bad += b_; env_note = "; ".join(i_)
        elif af and CE and not bad:
            s_h, Mh, bind = hold_legal(ci)
            rtx = lambda M_: "{:.4f}, {:.4f}, {:.4f}".format(*M_["R"])
            if Mh is None:   # (the hold breaks within 0.05 of a cap above zero: no hold-legal cap to judge at)
                inert = [m_ for _, m_ in af]; ctxt = f"hold-legal ceiling under 0.05 of a cap ({bind}); R 0->5, 5->10, 0->10 at the shipped cap {d05:.4f}, {d510:.4f}, {d010:.4f}"
            else:
                s_m = CE["margin"] * s_h; Mm = Mh if s_m >= s_h else measure(ci, CE["ray"](s_m))
                cm = {k_ for k_, _ in aud_fail(Mm, wgt)}; chh = {k_ for k_, _ in aud_fail(Mh, wgt)}   # (2026-12-08: "ch" was the held chord measure() renders: shadowing it crashed the next context)
                ctxt = (f"hold-legal ceiling {clip_cap_txt(CE, s_h)}" + (" (the full clip_ceiling)" if s_h >= 1.0 else f" (above it {bind})")
                        + f"; margin x ceiling ({CE['margin']:g}) {clip_cap_txt(CE, s_m)}; R 0->5, 5->10, 0->10 at the shipped cap {d05:.4f}, {d510:.4f}, {d010:.4f}; at margin x ceiling {rtx(Mm)}; at the ceiling {rtx(Mh)}")
                for k_, m_ in af:
                    if k_ not in cm: bad.append(m_ + ": audible at margin x hold-legal ceiling but not at the shipped cap (the cap leaves audibility on the table inside its own design margin: justify it with a hold failure, or fix it)")
                    elif k_ not in chh: within.append(m_)
                    else: inert.append(m_)
        else: bad += [m_ for _, m_ in af]
        fmt = {"spread": "{:+.1f} dB", "crest": "{:+.2f} dB", "rough": "{:+.0%}", "attack": "{:+.1f} dB", "sharp": "{:+.0%}"}
        detail = (ptxt.split("] ")[0] + "] " if ptxt.startswith("[ear delta") else "") + (f"pdl {' / '.join('%.1f' % x['pdl'] for x in r)} dB at {knob} {'/'.join(f'{v:g}' for v in steps)} (window +/-{win:.1f}: one {g} unit "
                  f"{lo:g}->{hi:g} moves {unit:.1f}); LUFS {' / '.join(f'{x:+.1f}' for x in dl)}; "
                  + (f"LUFS on the puzzle DI {' / '.join(f'{x:+.1f}' for x in dlr)}; " if dlr is not None else "real-DI loudness not measured (no clip_character.real_di file); ") + ltxt + ptxt
                  + f"Clip 0 {'playing distortion' if csrc != 'pdl (legacy)' else 'preamp pdl'} {chd:.1f} dB ({csrc}) -> texture-rule weight {wgt:.2f}" + (" (clean: exempt); " if exempt else "; ")
                  + f"difference R 0->5 {d05:.4f}, 5->10 {d510:.4f}, 0->10 {d010:.4f} (audible under {aud}); "
                  + "texture 0 -> 10: " + ", ".join(f"{k} " + fmt[k].format(dd[k]) + (" *" if k in moved else "") for k in dd)
                  + f" (* = past its JND: spread {mins['spread']} dB, crest {mins['crest']} dB, roughness {mins['rough']:.0%}, attack {mins['attack']} dB, sharpness {mins['sharp']:.0%}); "
                  f"reported: Aures {r0['aures']:.2f} -> {r10['aures']:.2f}, high harmonics {r0['hh']:.1f} -> {r10['hh']:.1f} dB, THD {r0['thd']:.1f} -> {r10['thd']:.1f} dB, "
                  f"Rnonlin {r0['R']:.3f} -> {r10['R']:.3f}, rating {r0['rating']:.1f} -> {r10['rating']:.1f}")
        wtx = ("[within the design margin] audible only between margin x the hold-legal ceiling and the ceiling (reported, not gating): " + "; ".join(within)) if within else ""
        itx = ("[inert at the ceiling] not audible at the shipped cap and still not at the hold-legal ceiling, so no hold-legal cap makes it audible (reported, not gating): " + "; ".join(inert)) if inert else ""
        if bad: R.check("clip_character", nm, False, "; ".join(bad) + (" | " + wtx if wtx else "") + (" | inert at the hold-legal ceiling too: " + "; ".join(inert) if inert else "") + (" | " + ctxt if ctxt else "") + " | " + detail)
        elif inert or within: R.check("clip_character", nm, False, " | ".join(t_ for t_ in (itx, wtx) if t_) + " | " + ctxt + " | " + detail, warn_only=True)
        else: R.check("clip_character", nm, True, (env_note + " | " if env_note else "") + detail)

def t_range_cc(amp, R, pool, quick, di):
    """the range check without the clip_character knob (its old saturation-range and gain-tracking rules are replaced; 2026-12-11: a
    character Clip only, a plain Clip keeps its range_knobs entry)"""
    cc = clip_cc_char(amp.s)
    if cc and cc.get("knob", "clip") in amp.s.get("range_knobs", {}):
        import copy
        a2 = copy.copy(amp); a2.s = dict(amp.s, range_knobs={k: v for k, v in amp.s["range_knobs"].items() if k != cc.get("knob", "clip")})
        R.check("range", cc.get("knob", "clip"), True, "judged by clip_character instead (its range_knobs entry is ignored)")
        return t_range_limits(a2, R, pool, quick, di)
    return t_range_limits(amp, R, pool, quick, di)

TESTS.update({"range": t_range_cc, "clip_character": t_clip_character})
NEEDS_DI |= {"clip_character"}


# ================================================================ round 3 (2026-11-28, the suite's owner): the audit
# The audit of the suite itself found what the checks above could not see: aliasing judged by a raw dB share through the cab at
# 48 kHz with +/-250 Hz masks (which hid 57 % of the spectrum at 880 Hz, and the decimator's aliasing with the cab off: -35 to
# -43 dB); "known exceptions" excusing single settings (Clay: "if you turn down any knob by an infinitesimal amount, you're no
# longer in that exception territory"); no check of the shipping engine against a converged one (Rindu Glass 10: +2.9 dB at
# 18 kHz against 32x, Hanwell Feedback 10 +0.65 dB); knob automation only as single jumps at 48 kHz in 64-sample blocks; no
# NaN recovery (the UH-20 once went silent until reloaded); none of the standard measurements. The checks below close those.
# Every criterion is continuous, evaluated over a region of settings, and perceptual where a perceptual model exists.
#
# Tiers (main's --tier; --quick is --tier quick): quick (CI), full (before any demo or release), deep (adds ngspice and the
# largest grids; see t_spice_null). What each tier runs is said at each check.
#
# Spec fields read here (all optional):
#   loop_knobs         feedback-type knobs (a loop the oversampling factor converges on worst): their extremes, alone, combined
#                      and at the hot corners, join the convergence check and every reference set (coverage_settings)
#   cli_32x            the same engine built at 32x oversampling (Hanwell -DHW_OS=32, UH-20 -DUH20_OS=32, Rindu -DRND_OS=32; the
#                      same as --cli32): the ground truth for the convergence and standard checks
#   block_arg          true when the renderer takes block=N: render in N-sample blocks, calling setParams before every block as
#                      the plug-in's processBlock does (knob moves at the first block at or after their time)
#   alias_corners      (as before) extra corners for the masked-aliasing region
#   walk_knobs         knobs the automation walks move (default: every knob and switch, effects left out)
#   std_contexts       [{name, knobs}] for the standard measurements (default: ctx_list)
#   std_limits         per-amp overrides of the std_* limits below, from the amp's reference (say how in the spec)
#   spice_null         {cmd, ...} the repo's netlist runner for the deep tier (see t_spice_null)
TIER = {"name": "full"}
LIMITS.update({
    "alias_audible_db": 0.0,      # alias_masked: no aliased line over its masked threshold, in any band under 20 kHz
    "touch_region_db": 3.0,       # touch_region: soft picking may not distort more than hard by more than this, anywhere hot
    "touch_maxed_db": -3.0,       # (was 0.0, with a "known exception") the all-gain-10 corner is part of that region
    "converge_db": 0.5,           # convergence: the shipping engine against 32x, every third octave 50 Hz - 20 kHz
    "nan_recover_ms": 100.0,      # nan_recovery: finite and back to the clean render this soon after a NaN/Inf sample
    "nan_level_db": 1.0,          # ... every 10 ms frame within this of the clean render
    "walk_click_ratio": 3.0,      # automation: a 20 ms window's largest sample step over its neighbours' (300 ms each side)
    "walk_settle_db": -30.0,      # automation: 0.6-1.4 s after the walk ends, the residual against the final setting rendered still
    "walk_peak_dbfs": 6.0,        # automation: the output stays bounded
    "block_equal_dbfs": -100.0,   # automation: plug-in-style blocks of any size give the same output as the default renderer
    "std_rise_db": 1.0,           # standard: an IMD or THD+N figure at most this above the 32x engine's ...
    "std_floor_db": -90.0,        # ... unless both are under this
    "std_offdiag_rise_db": 3.0,   # standard: the sweep's off-diagonal (alias) energy at most this above the 32x engine's
})

def _P():
    return _perceptual()

def tone_train(sr, notes, amps, settle=1.0, ana=1.0):
    """steady integer-Hz tones one after another: each note at each level for settle + ana seconds (the analysis window is
    the last ana = 1 s, a whole number of cycles), a 10 ms fade and 40 ms of silence between; returns x and the windows
    [(f, a, start, stop)]"""
    parts, wins, pos = [], [], 0
    for f in notes:
        for a in amps:
            n = int(round((settle + ana) * sr)); t = np.arange(n + int(0.01 * sr)) / sr
            s = a * np.sin(2 * np.pi * f * t) * np.minimum(1, t / 0.02); s[n:] *= np.linspace(1, 0, len(s) - n)
            parts += [s, np.zeros(int(0.04 * sr))]; wins.append((f, a, pos + n - int(round(ana * sr)), pos + n)); pos += len(s) + int(0.04 * sr)
    return np.concatenate(parts), wins

def hot_region(amp, tier):
    """[(corner name, [(point name, knobs)])]: every hot corner (hot_corners and the spec's alias_corners) and the region
    around it: each knob the corner sets to 10 at 8, 9 and 10, every combination (quick: the corner, all at 9 and all at 8).
    A corner with no knob at 10 (base, a preset) is its own region. Switch knobs keep the corner's value."""
    import itertools
    sw = amp.s.get("switch_knobs", {}); out = []; seen = set()
    for name, kn in hot_corners(amp) + [(c["name"], c["knobs"]) for c in amp.s.get("alias_corners", [])]:
        key = tuple(sorted(kn.items()))
        if key in seen: continue
        seen.add(key)
        hot = [k for k, v in kn.items() if k not in sw and isinstance(v, (int, float)) and v >= 10 - 1e-9]
        if not hot: pts = [(name, dict(kn))]
        elif tier == "quick": pts = [(name, dict(kn))] + [(f"{'/'.join(hot)} {v}", dict(kn, **{k: v for k in hot})) for v in (9, 8)]
        else: pts = [(", ".join(f"{k} {v}" for k, v in zip(hot, vs)), dict(kn, **dict(zip(hot, vs)))) for vs in itertools.product((8, 9, 10), repeat=len(hot))]
        out.append((name, pts))
    return out

def _channels(y):
    """the output channels that differ (a mono amp's identical L and R measured once)"""
    if y.ndim == 1: return [y]
    return [y[:, 0]] if y.shape[1] == 1 or np.max(np.abs(y[:, 0] - y[:, 1])) < 1e-7 else [y[:, c] for c in range(y.shape[1])]

# ---------------------------------------------------------------- alias_masked
# Aliasing judged by whether it is heard: perceptual.alias_audibility (the masking model of Valimaki, Pekonen & Nam 2012, as in
# Lehtonen, Pekonen & Valimaki 2012; calibrated against their Table VIII by perceptual.py --selftest, see its block comment).
# Each steady integer-Hz tone (880, 1318, 1760, 2637 Hz, the top of a guitar's range, at 0.1, 0.3 and 0.5: medium to very hard
# picking) is rendered and its last second taken with a rectangular window: every harmonic and every alias is on a bin. The
# harmonics are the maskers; each aliased line's level over the masked threshold (the largest of the harmonics' spreading
# functions, 10 dB down, and the ISO 389-7 threshold in quiet for young listeners), with the output's harmonics played as a
# full-scale sine at 96 dB SPL, is its margin. 96 dB SPL for full scale is Clay's decision (2026-11-28): the design playback
# level, the audio-coding convention. Each row also reports, as a diagnostic, the playback level up to which it would be
# inaudible (the margin falls about 1 dB per dB of level). Reported per band: below the fundamental (only the steep
# lower slopes mask there: the most audible aliases), the fundamental to 5 kHz, 5-20 kHz, and above 20 kHz (counted for
# nothing). FAIL: any line's margin over alias_audible_db (0 dB) below 20 kHz, anywhere in the region: each hot corner with its
# knobs at 8, 9 and 10, the presets, and the fuzz check's random settings (effects off), with the cab on and off (the cab off is
# what an IR loader or a real cabinet gets, and the decimator's aliasing hides under a cab), at 44.1 and 48 kHz.
# Reported too: the aliasing within +/-0.5 Bark of the worst line (lines a critical band apart add up), each band's
# alias-to-mask ratio (Esqueda, Bilbao & Valimaki's ANMR, per band), and the raw exact share (the old measure, as a diagnostic).
# The guitar's own hiss masks too, as it always does: each setting is rendered twice, the clean tones (whose lines are judged)
# and the same tones with the pickup's hiss (HISS_DBFS, white) added; their difference is the hiss as it leaves the amp at that
# setting (compressed or amplified as the tone makes it), and in each line's critical band its power less NOISE_MASK_DB (5.5 dB,
# Johnston 1988's noise-masking-tone offset) is a third masker. The margin without it (a noiseless input) is reported.
# Tiers: quick = corners, all at 9, all at 8; 880/1760/2637 Hz at 0.1 and 0.5; 12 random settings. full = the whole grid, every
# note and level, 100 random settings (alternating 44.1 / 48 kHz). deep = 300 random settings at both rates.
ALIAS_NOTES = {"quick": ((880, 1760, 2637), (0.1, 0.5)), "full": ((880, 1318, 1760, 2637), (0.1, 0.3, 0.5)), "deep": ((880, 1318, 1760, 2637), (0.1, 0.3, 0.5))}
ALIAS_RANDOM = {"quick": 12, "full": 100, "deep": 300}
HISS_DBFS = -78.0   # the pickup's hiss, white, rms: guitar_di's floor (Clay's own DIs measure -73 to -77 dBFS in their quietest 50 ms frames, hum included)

def t_alias_masked(amp, R, pool, quick):
    PM = _P(); tier = TIER["name"]; notes, amps_ = ALIAS_NOTES[tier]
    print(f"alias_masked: aliasing above its masked threshold (cab on and off, 44.1 and 48 kHz, {len(notes)} notes x {len(amps_)} levels, tier {tier})")
    groups = hot_region(amp, tier)
    fx_off = {f: 0 for f in amp.s.get("fx_knobs", [])}
    rs = [kn for kn in random_settings(amp, 6 * ALIAS_RANDOM[tier]) if not muted_probe(amp, dict(kn, **fx_off), "alias_masked")][:ALIAS_RANDOM[tier]]   # (the same stream as fuzz's; measured-muted settings skipped)
    groups.append((f"{len(rs)} random settings", [(" ".join(f"{k}={v}" for k, v in kn.items()), dict(kn, **fx_off)) for kn in rs]))
    trains = {sr: tone_train(sr, notes, amps_) for sr in (44100, 48000)}
    hiss = {sr: np.random.default_rng(sr).normal(0, 10 ** (HISS_DBFS / 20), len(trains[sr][0])) for sr in trains}
    jobs = []
    for gi, (gn, pts) in enumerate(groups):
        for pi, (pn, kn) in enumerate(pts):
            rates = (44100, 48000) if (gi < len(groups) - 1 or tier == "deep") else ((44100, 48000)[pi % 2],)
            for sr in rates:
                for cab in (True, False): jobs.append((gi, pi, sr, cab))
    def run(j):
        gi, pi, sr, cab = j; x, wins = trains[sr]; kn = groups[gi][1][pi][1]
        y = amp.render(x, kn, cab=cab, sr=sr, keep_channels=True); yh = amp.render(x + hiss[sr], kn, cab=cab, sr=sr, keep_channels=True)
        res = []
        for c, yc in enumerate(_channels(y)):
            if not np.all(np.isfinite(yc)) or not np.all(np.isfinite(yh)): res.append(None); continue
            yhc = yh[:, c] if yh.ndim == 2 else yh
            for f, a, s0, s1 in wins:
                P = PM.line_spectrum(yc[s0:s1], sr); Pn = PM.line_spectrum(yhc[s0:s1], sr) - P
                m = PM.alias_audibility(None, f, sr, P=P, noise=PM.noise_density(Pn, f, sr)); m0 = PM.alias_audibility(None, f, sr, P=P)
                m["quiet"] = max(m0[b]["line"] for b in ("below f0", "f0-5 kHz", "5-20 kHz")); res.append((f, a, m))
        return j, res
    bands = [b for b, _, _ in PM.ALIAS_BANDS]
    agg = {gi: {"worst": {b: (-300.0, None) for b in bands}, "cb": {b: -300.0 for b in bands}, "nmr": {b: -300.0 for b in bands},
                "share": {True: -300.0, False: -300.0}, "aud": set(), "n": set(), "nan": 0, "quiet": -300.0} for gi in range(len(groups))}
    for (gi, pi, sr, cab), res in pool.map(run, jobs):
        A = agg[gi]; A["n"].add(pi)
        for r in res:
            if r is None: A["nan"] += 1; continue
            f, a, m = r; A["share"][cab] = max(A["share"][cab], m["share"]); A["quiet"] = max(A["quiet"], m["quiet"])
            for b in bands:
                v = m[b]["line"]
                if v > A["worst"][b][0]: A["worst"][b] = (v, (groups[gi][1][pi][0], f, a, "cab on" if cab else "cab off", sr, m[b]["f"]))
                A["cb"][b] = max(A["cb"][b], m[b]["cb"]); A["nmr"][b] = max(A["nmr"][b], m[b]["nmr"])
                if b != "above 20 kHz" and v > LIMITS["alias_audible_db"]: A["aud"].add(pi)
    for gi, (gn, pts) in enumerate(groups):
        A = agg[gi]; counted = [b for b in bands if b != "above 20 kHz"]
        worst = max(A["worst"][b][0] for b in counted)
        def where(b):
            v, w = A["worst"][b]
            return "none" if w is None else f"{v:+.1f} dB at {w[5]:.0f} Hz ({w[1]} Hz at {w[2]}, {w[3]}, {w[4] / 1000:g} kHz, {w[0]})"
        detail = "; ".join(f"{b}: {where(b)}" + (f", +/-0.5 Bark {A['cb'][b]:+.1f}, ANMR {A['nmr'][b]:+.1f} dB" if A['worst'][b][1] else "") for b in bands)
        ok = worst <= LIMITS["alias_audible_db"] and not A["nan"]
        lvl = f"diagnostic: inaudible up to about {PM.ALIAS_REF_SPL - worst:.0f} dB SPL playback (gate: {PM.ALIAS_REF_SPL:.0f} dB SPL for full scale, Clay's design level; the margin falls about 1 dB per dB); " if worst > -100 else ""
        # (2026-11-29) a diagnostic now: alias_music, on real playing, is the gate (Clay heard nothing where this read +12 to +38 dB)
        R.check("alias_masked", gn, ok, "[diagnostic: alias_music is the gate] " + (f"audible aliasing at {len(A['aud'])} of {len(A['n'])} settings in the region; " if A["aud"] else f"inaudible at all {len(A['n'])} settings; ") + lvl
                + ("NaN/Inf in the output; " if A["nan"] else "") + f"worst margin over the masked threshold (limit {LIMITS['alias_audible_db']:+.0f} dB, above 20 kHz not counted): " + detail
                + f"; diagnostics: without the hiss as a masker (a noiseless input) the worst line is {A['quiet']:+.1f} dB; raw exact share cab on {A['share'][True]:.1f} dB, cab off {A['share'][False]:.1f} dB", warn_only=True)

def t_alias_raw_diag(amp, R, pool, quick):
    """the old raw-share aliasing checks (aliasing, aliasing_loud) as diagnostics: their numbers stay in the report as WARN
    when over the old limits, PASS otherwise; alias_masked is the gate"""
    class _Quiet(Report):
        def check(self, test, name, ok, detail, warn_only=False): self.rows.append({"test": test, "case": name, "status": "PASS" if ok else "FAIL", "detail": detail})
    LOCAL = _Quiet(); t_alias(amp, LOCAL, pool, quick); t_alias_loud(amp, LOCAL, pool, quick)
    for r in LOCAL.rows:
        R.check(r["test"] + " (raw, diagnostic)", r["case"], r["status"] == "PASS", r["detail"] + " [diagnostic: alias_music is the gate]", warn_only=True)

# ---------------------------------------------------------------- touch_region
def t_touch_region(amp, R, pool, quick):
    """(2026-11-28, Clay: no point exceptions) soft picking (0.03) may not distort more than hard picking (0.2) by more than
    touch_region_db (3 dB) anywhere in the hot region: every hot corner with its knobs at 8, 9 and 10 (quick: the corner, all at
    9, all at 8), the all-gain-10 corner included; distortion as in the touch check (110 and 196 Hz, cab on, harmonics re
    the fundamental). The corners' own clean-up rule (touch) is unchanged."""
    tier = TIER["name"]; print(f"touch_region: soft picking never distorts more than hard by over {LIMITS['touch_region_db']} dB in the hot region (tier {tier})")
    groups = [(g, p) for g, p in hot_region(amp, tier) if len(p) > 1 or any(v >= 10 for v in p[0][1].values() if isinstance(v, (int, float)))]
    pts = {}
    for g, p in groups:
        for pn, kn in p: pts[tuple(sorted(kn.items()))] = kn
    jobs = [(k, f, a) for k in pts for f in (110, 196) for a in (0.03, 0.2)]
    res = dict(pool.map(lambda j: (j, harmonic_shares(amp.render(sine(j[1], j[2]), pts[j[0]]), j[1])[0]), jobs))
    for g, p in groups:
        worst = (-1e9, None)
        for pn, kn in p:
            k = tuple(sorted(kn.items()))
            for f in (110, 196):
                d = res[(k, f, 0.03)] - res[(k, f, 0.2)]
                if d > worst[0]: worst = (d, (pn, f, res[(k, f, 0.03)], res[(k, f, 0.2)]))
        d, w = worst
        R.check("touch_region", g, d <= LIMITS["touch_region_db"], f"over {len(p)} settings, soft picking at most {d:+.1f} dB more distorted than hard "
                f"(limit +{LIMITS['touch_region_db']:.0f}), at {w[0]}, {w[1]} Hz: soft {w[2]:.1f} dB, hard {w[3]:.1f} dB re fundamental")

# ---------------------------------------------------------------- automation, block sizes, NaN recovery
WALK_RATES = (8000, 16000, 44100, 48000, 96000, 192000)   # (2026-12-02) 8 and 16 kHz added (Rindu's low-rate blow-ups)
WALK_BLOCKS = (1, 7, 31, 61, 97, 127, 257, 509, 1021)
WALK_N = {"quick": 2, "full": 8, "deep": 25}

def walk_chord(sr, a=0.1, dur=4.5, tail=1.5):
    t = np.arange(int(dur * sr)) / sr
    x = a * (np.sin(2 * np.pi * 110 * t) + np.sin(2 * np.pi * 164.81 * t) + 0.5 * np.sin(2 * np.pi * 220 * t)) * np.minimum(1, t / 0.05)
    return np.concatenate([x, np.zeros(int(tail * sr))])

def knob_walk(amp, rng, ks, t0=0.5, t1=3.0):
    """a random walk of 1-3 knobs: moves every 5-40 ms, mostly glides (steps of 0.05-0.6 of a unit), sometimes a jump to
    anywhere in the knob's range; switch knobs only jump between their values. Returns the moves {key@t: v} and the final values"""
    sw = amp.s.get("switch_knobs", {}); pick = list(rng.choice(ks, size=min(len(ks), int(rng.integers(1, 4))), replace=False))
    base = dict(amp.s.get("fixed", {}), **amp.s["base"]); cur = {k: float(base.get(k, 0)) for k in pick}; moves = {}; t = t0
    while t < t1:
        k = pick[int(rng.integers(len(pick)))]
        if k in sw: v = float(sw[k][int(rng.integers(len(sw[k])))])
        else:
            lo, hi = amp.s.get("knob_ranges", {}).get(k, [0, 10]); u = (hi - lo) / 10
            v = float(rng.uniform(lo, hi)) if rng.uniform() < 0.12 else float(np.clip(cur[k] + rng.choice([-1, 1]) * rng.uniform(0.05, 0.6) * u, lo, hi))
        cur[k] = round(v, 3); moves[f"{k}@{t:.4f}"] = cur[k]; t += float(rng.uniform(0.005, 0.04))
    return moves, cur

LIMITS.update({"walk_block_margin": 1.25, "spk_mode_period_tol": 0.30})   # (2026-12-01, ruled)

def walk_click_ratios(y, sr):
    """per 20 ms window from 0.5 to 3.05 s: its largest sample step over the largest in the 300 ms either side (0 where the
    window's step is under 1e-3: no playing)"""
    st = window_steps(y, sr); n = len(st); w0, w1 = int(0.5 / 0.02), int(3.05 / 0.02); out = np.zeros(n)
    for k in range(w0, min(w1, n - 16)):
        if st[k] < 1e-3: continue
        out[k] = st[k] / max(st[k - 15:k - 1].max(), st[k + 2:k + 16].max(), 1e-9)
    return out

def walk_hf_clicks(y, sr, any_rate=False, floor=None):
    """(2026-12-01, ruled) the HF click metric on a knob walk, as the switches check's: the energy above 4 kHz in 2 ms frames; a
    frame is a click where its HF share (its HF less its own broadband level) is over hf_click_db (6 dB) above the largest share
    10-30 ms before it AND 10-30 ms after it (a burst, not a level-and-distortion excursion, which lasts longer than 20 ms; the
    share, so a level step, such as the UH-20 walk's Master 0 -> 6.6 glided in 7.6 ms, which raises the HF and the rest together,
    is not one), and its HF is over hf_click_floor_db (-45 dB) re the note (the playing's rms, 0.5-3.05 s). Not applicable under a
    16 kHz host rate (no band above 4 kHz). [(time s, dB over the sides, dB re the note, the frame's HF dB)], worst first"""
    if sr < 16000 and not any_rate: return []   # no band above 4 kHz under 16 kHz (the merged-move fallback uses the band over 0.35 sr)
    fr = hf_frames(y, sr); fl = int(0.002 * sr); note = 10 * np.log10(np.mean(y[int(0.5 * sr):int(3.05 * sr)] ** 2) + 1e-30); out = []
    k_ = len(y) // fl; fb = 10 * np.log10(np.mean(y[:k_ * fl].reshape(k_, fl) ** 2, 1) + 1e-30)[:len(fr)]
    rel = fr - fb   # (2026-12-02) the HF share of each frame: a level step (Master from 0, glided) raises both, a click raises the HF share
    for k in range(int(0.5 * sr) // fl, min(int(3.05 * sr) // fl, len(fr) - 15)):
        side = max(rel[k - 15:k - 5].max(), rel[k + 6:k + 16].max()); up = rel[k] - side
        if up > LIMITS["hf_click_db"] and fr[k] - note > (LIMITS["hf_click_floor_db"] if floor is None else floor): out.append((k * fl / sr, up, fr[k] - note, fr[k]))
    return sorted(out, key=lambda t: -t[1])

LIMITS.update({"walk_track_db": 1.0})   # (2026-12-02)

def ramp_knob(amp):
    """the knob the block-size ramp test moves: spec ramp_knob, else the first level knob, else the first gain knob"""
    return amp.s.get("ramp_knob") or (amp.s.get("level_knobs") or amp.s.get("cliff_lu_exempt") or amp.s["gain_knobs"])[0]

def ramp_tracking(amp, pool, fx_off, sr=48000):
    """(2026-12-02) the ramp knob from 30 % to 70 % of its range over 1 s (0.8-1.8 s), as 501 moves 2 ms apart, on a held chord at
    48 kHz, rendered at the default block size and in blocks of 1 and 2: [(block, the largest |10 ms level difference| from the
    default's, 0.6-2.6 s, where the default is over -60 dBFS)]"""
    k = ramp_knob(amp); lo, hi = amp.s.get("knob_ranges", {}).get(k, [0, 10]); a0, a1 = lo + 0.3 * (hi - lo), lo + 0.7 * (hi - lo)
    x = walk_chord(sr, 0.1, dur=3.0, tail=0.3)
    mv = {f"{k}@{t:.4f}": round(a0 + (a1 - a0) * (t - 0.8), 4) for t in np.arange(0.8, 1.8001, 0.002)}
    kn = dict(fx_off, **{k: a0}, **mv)
    outs = dict(pool.map(lambda b: (b, amp.render(x, dict(kn, **({"block": b} if b else {})), sr=sr, keep_channels=True)), [None, 1, 2]))
    fl = int(0.01 * sr); i0, i1 = int(0.6 * sr) // fl, int(2.6 * sr) // fl
    def env(y): k_ = len(y) // fl; return 10 * np.log10(np.mean(y[:k_ * fl].reshape(k_, fl) ** 2, 1) + 1e-30)
    res = []
    for b in (1, 2):
        d = 0.0
        for c in range(outs[None].shape[1]):
            e0, e1 = env(outs[None][:, c])[i0:i1], env(outs[b][:, c])[i0:i1]; m = e0 > -60
            if not np.all(np.isfinite(outs[b])): d = float("inf")
            elif m.any(): d = max(d, float(np.max(np.abs(e1[m] - e0[m]))))
        res.append((b, d))
    return res

def merged_windows(moves, sr, b, n_win, w=0.02):
    """(2026-12-02, ruled) the 20 ms windows within one block of an odd-size block that holds two or more of the walk's moves (the
    host delivers them merged, so that render's automation differs from the default block size's): a boolean mask"""
    m = np.zeros(n_win, bool)
    if not moves or not b: return m
    blocks = {}
    for k in moves:
        if "@" in k: i = int(float(k.split("@")[1]) * sr) // b; blocks[i] = blocks.get(i, 0) + 1
    for i, c in blocks.items():
        if c < 2: continue
        t0, t1 = (i - 1) * b / sr, (i + 2) * b / sr
        m[max(0, int(t0 / w)):min(n_win, int(np.ceil(t1 / w)) + 1)] = True
    return m

def walk_click_problems(y, yr, sr, b, moves=None, steady=None, notes=None):
    """(2026-12-01, ruled) a walk's clicks: at an odd block size b, a window whose step ratio is over walk_click_ratio and over
    walk_block_margin x the same window's in yr, the same walk at the default block size; and the HF click metric on yr.
    (2026-12-02, ruled) where the odd block size merges two or more moves into one block (merged_windows), the two renders got
    different automation: there the differential gives way to the HF-share metric on the odd-block render itself (a merged
    fade-in raises every band together; a discontinuity still reads), at every rate (its band kept under Nyquist).
    (2026-12-03, the lead's ruling 6B) steady: a callable (time s, "odd" | "default") -> (the steady HF bound in dB, a
    description): an HF click whose frame's HF is within walk_hf_steady_margin_db of the loudest steady HF of the settings the
    move passed through (walk_steady_bound) is the circuit's own response to a fast move, not a click; it is listed in notes"""
    out = []; mg = LIMITS["walk_hf_steady_margin_db"]
    def keep(cs, which):
        if steady is None: return [c + (None,) for c in cs]
        kept = []
        for c in cs:
            bd, desc = steady(c[0], which); ex = c[3] - bd
            if ex <= mg:
                if notes is not None: notes.append((ex, f"{c[2]:.0f} dB re the note at {c[0]:.3f} s, {ex:+.1f} dB over {desc}"))
            else: kept.append(c + ((ex, desc),))
        return kept
    def over_txt(c): return f"; {c[4][0]:+.1f} dB over the steady HF of the settings passed through ({c[4][1]}; margin {mg:g})" if c[4] else ""
    if b:
        rb, rr = walk_click_ratios(y, sr), walk_click_ratios(yr, sr); mw = merged_windows(moves, sr, b, len(rb))
        over = [(k, rb[k], rr[k]) for k in range(len(rb)) if not mw[k] and rb[k] > LIMITS["walk_click_ratio"] and rb[k] > LIMITS["walk_block_margin"] * rr[k]]
        if over:
            k, v, vr = max(over, key=lambda t: t[1]); out.append(f"click at blocks of {b}: a step {v:.1f}x its neighbours' at {k * 0.02:.2f} s (the default block size: {vr:.1f}x)")
        if mw.any():
            fb = keep([c for c in walk_hf_clicks(y, sr, any_rate=True) if mw[min(len(mw) - 1, int(c[0] / 0.02))]], "odd")
            if fb: out.append(f"HF click at blocks of {b} in a window where the block merges moves ({int(mw.sum())} such windows judged by HF share): {fb[0][1]:+.0f} dB over the sides at {fb[0][0]:.3f} s" + over_txt(fb[0]))
    hfc = keep(walk_hf_clicks(yr, sr), "default")
    if hfc: out.append(f"HF click{' (the default block size)' if b else ''}: {hfc[0][1]:+.0f} dB over the HF either side, {hfc[0][2]:.0f} dB re the note, at {hfc[0][0]:.3f} s" + over_txt(hfc[0]) + (f" (+{len(hfc) - 1} more)" if len(hfc) > 1 else ""))
    # (2026-12-03, the lead's ruling) under the fixed hf_click_floor_db: a frame FAILs when it is audible over the note's masked
    # threshold (click_nmr, the music gate's masking model at 96 dB SPL) AND over the steady HF of the settings passed through
    # by more than the margin; judged only with a steady bound (in the walks)
    if steady is not None:
        sub = []; mwk = merged_windows(moves, sr, b, len(window_steps(y, sr))) if b else None
        cand = [("default", yr, walk_hf_clicks(yr, sr, floor=-300.0))]
        if b and mwk.any(): cand.append(("odd", y, [c for c in walk_hf_clicks(y, sr, any_rate=True, floor=-300.0) if mwk[min(len(mwk) - 1, int(c[0] / 0.02))]]))
        for which, yy, cs in cand:
            for c in cs:
                if c[2] > LIMITS["hf_click_floor_db"]: continue   # judged above
                nmr, fb_ = click_nmr(yy, sr, c[0])
                if nmr <= 0: continue
                bd, desc = steady(c[0], which); ex = c[3] - bd
                if ex > mg: sub.append((nmr, c, ex, desc, fb_, which))
                elif notes is not None: notes.append((ex, f"(under the floor, audible by {nmr:+.1f} dB) {c[2]:.0f} dB re the note at {c[0]:.3f} s, {ex:+.1f} dB over {desc}"))
        if sub:
            nmr, c, ex, desc, fb_, which = max(sub, key=lambda t: t[0])
            out.append(f"HF click under the {LIMITS['hf_click_floor_db']:g} dB floor{' (blocks of ' + str(b) + ')' if which == 'odd' else ''}: {c[2]:.0f} dB re the note at {c[0]:.3f} s, "
                       f"audible by {nmr:+.1f} dB over the note's masked threshold ({fb_ / 1000:.1f} kHz band), {ex:+.1f} dB over the steady HF of the settings passed through ({desc}; margin {mg:g})" + (f" (+{len(sub) - 1} more)" if len(sub) > 1 else ""))
    return out

def click_nmr(y, sr, t, spl=None):
    """(2026-12-03) a 2 ms frame's click against the note's masked threshold, with the music gate's model (perceptual: critical
    bands at MUSIC_ZC, the eq.-22 spreading with a 10 dB downshift, the ISO 389-7 threshold in quiet), the playing set to the
    design level (its mean power over 0.5-3.05 s a full-scale sine's at ALIAS_REF_SPL, 96 dB SPL, raised at most
    MUSIC_LIFT_MAX_DB). The click: the frame's band powers less the mean of 2 ms frames 10-30 ms either side (a 2 ms Hann each),
    its energy taken over the model's own analysis frame (MUSIC_N samples at 48 kHz, about 43 ms: -13 dB for a 2 ms click);
    the masker: the playing 2-22 ms before and 4-24 ms after (20 ms Hann). The click is taken from the signal high-passed at 4 kHz
    (min 0.35 x the rate) and judged in bands from there up: unfiltered, a strong low note leaks through the 2 ms window into the
    bands above it, differently frame to frame, and reads as a click. Returns (the largest click-to-threshold ratio in dB, that
    band's centre Hz)"""
    PM = _perceptual(); spl = PM.ALIAS_REF_SPL if spl is None else spl; y = np.asarray(y, float); n = int(0.002 * sr); i = int(round(t * sr))
    p = float(np.mean(y[int(0.5 * sr):int(3.05 * sr)] ** 2)); sc = min(PM.MUSIC_FS_SINE_POWER / max(p, 1e-300), 10 ** (PM.MUSIC_LIFT_MAX_DB / 10))
    # (the click from the 4 kHz high-passed signal, judged in bands from 4 kHz up, where the HF metric found it: a 2 ms window lets a
    # strong low note leak into the bands above it, differently frame to frame, and that read as clicks; the masker stays full-band)
    from scipy.signal import butter, sosfilt
    yh = sosfilt(butter(4, min(4000.0, 0.35 * sr), "hp", fs=sr, output="sos"), y)
    def bands(seg):
        w = np.hanning(len(seg)); X = np.fft.rfft(seg * w); P = 2 * np.abs(X) ** 2 / (len(seg) * np.sum(w ** 2))
        return PM._cb_powers(P[None, :], np.fft.rfftfreq(len(seg), 1 / sr))[0]
    def seg(a, m, v=None): v = y if v is None else v; a = max(0, min(len(v) - m, a)); return v[a:a + m]
    side = np.mean([bands(seg(i + k * n, n, yh)) for k in list(range(-15, -4)) + list(range(5, 16))], 0)
    Pc = np.maximum(bands(seg(i, n, yh)) - side, 0.0); m20 = int(0.02 * sr)
    Pm = 0.5 * (bands(seg(i - n - m20, m20)) + bands(seg(i + 2 * n, m20)))
    # (the click's energy taken over the music gate's own analysis frame, MUSIC_N samples at 48 kHz: the model's thresholds are for
    # sounds that last a frame; a 2 ms click carries 2 ms / frame of that energy)
    E = 10 * np.log10(Pc * sc * (n / sr) / (PM.MUSIC_N / 48000.0) + 1e-300) + spl; L = 10 * np.log10(Pm * sc + 1e-300) + spl
    z = PM.MUSIC_ZC; fg = np.linspace(0, sr / 2, 8192); fc = np.interp(z, PM.bark_zt(fg), fg); dz = z[None, :] - z[:, None]
    up = -27.0 + 0.37 * np.maximum(L[:, None] - 40.0, 0.0)
    M = np.max(L[:, None] - 10.0 + np.where(dz >= 0, up, -27.0) * np.abs(dz), 0); M = np.maximum(M, PM.tq_iso389_7(fc))
    ok = (fc >= min(4000.0, 0.35 * sr)) & (fc < 0.5 * sr); r = np.where(ok, E - M, -300.0); j = int(np.argmax(r))
    return float(r[j]), float(fc[j])

LIMITS.update({"walk_hf_steady_margin_db": 4.0,   # (2026-12-03, ruling 6B) derived: the largest legitimate excess on the three amps, +3.78 dB (the UH-20's ngspice-confirmed 96 kHz Drive burst), rounded up to 0.5 dB
               "walk_steady_window_s": 0.03,      # the knobs that moved in this long before the frame
               "walk_steady_hf_step_db": 1.0,     # adaptive sampling: halve an interval whose ends' HF differ by more than this
               "walk_steady_min_step": 0.1})      # ... down to this many knob units (five points at least)

def walk_steady_bound(amp, x, sr, extra, moves, c, block=None):
    """(2026-12-03, the lead's ruling 6B) for an HF click at time t in a knob walk: the knobs that moved in the
    walk_steady_window_s before it (through the 10 ms after the frame's start, so a move inside the frame counts); each rendered still (the walk's input, the other knobs at their values at t) across the span
    it covered in that window: a switch at the values it visited, a continuous knob at five even points, then halving every
    interval whose ends' HF differ by more than walk_steady_hf_step_db, down to walk_steady_min_step units; the bound is the
    loudest HF (hf_frames, the same 2 ms frames) within 10 ms of t over those renders. No knob moved: the setting at t, still.
    Returns a callable (t, "odd" | "default") -> (bound dB, description); renders are cached"""
    sw = amp.s.get("switch_knobs", {}); base = dict(amp.s.get("fixed", {}), **amp.s["base"])
    mv = sorted(((k.split("@")[0], float(k.split("@")[1]), v) for k, v in moves.items() if "@" in k), key=lambda m: m[1])
    def val(k, t):
        v = base.get(k, 0)
        for k_, t_, v_ in mv:
            if k_ == k and t_ <= t: v = v_
        return v
    cache = {}; fl = int(0.002 * sr)
    def hf_at(setting, t, odd):
        key = (tuple(sorted(setting.items())), odd)
        if key not in cache:
            kn = dict(extra, **setting, **({"block": block} if odd and block else {}))
            cache[key] = hf_frames(amp.render(x, kn, sr=sr, keep_channels=True)[:, c], sr)
        fr = cache[key]; k = int(round(t * sr)) // fl; return float(fr[max(0, k - 5):k + 6].max())
    def bound(t, which):
        odd = which == "odd"; w = LIMITS["walk_steady_window_s"]; ks = {k for k, _, _ in mv}
        t2 = t + 0.01   # (the frame and the 10 ms the bound looks past it: a move inside the frame starts after the frame's start)
        at_t = {k: val(k, t) for k in ks}; moved = sorted({k for k, t_, _ in mv if t - w < t_ <= t2})
        best = (hf_at(at_t, t, odd), "the setting at the frame, still"); n = 1
        for k in moved:
            vis = [val(k, t - w)] + [v_ for k_, t_, v_ in mv if k_ == k and t - w < t_ <= t2]
            if k in sw: pts = sorted(set(vis)); hs = {p: hf_at(dict(at_t, **{k: p}), t, odd) for p in pts}
            else:
                lo, hi = min(vis), max(vis); pts = list(np.linspace(lo, hi, 5)) if hi > lo else [lo]
                hs = {p: hf_at(dict(at_t, **{k: round(float(p), 4)}), t, odd) for p in pts}
                while True:
                    ps = sorted(hs); add = [(a_ + b_) / 2 for a_, b_ in zip(ps, ps[1:]) if abs(hs[a_] - hs[b_]) > LIMITS["walk_steady_hf_step_db"] and b_ - a_ > 2 * LIMITS["walk_steady_min_step"] - 1e-9]
                    if not add: break
                    for p in add: hs[p] = hf_at(dict(at_t, **{k: round(float(p), 4)}), t, odd)
            n += len(hs); p_ = max(hs, key=hs.get)
            if hs[p_] > best[0]: best = (hs[p_], f"{k} {p_:.2f} still, of {k} {min(hs):.2f}-{max(hs):.2f}")
        return best[0], f"the steady HF bound {best[1]} ({n} still renders)"
    return bound

def window_steps(y, sr, w=0.02):
    n = int(w * sr); k = len(y) // n; return np.abs(np.diff(y[:k * n].reshape(k, n), axis=1)).max(1)

def t_automation(amp, R, pool, quick):
    """random knob walks while a chord plays (renderer key@t=v moves: spec automation), at 44.1, 48, 96 and 192 kHz, in
    plug-in-style blocks of odd sizes (spec block_arg): finite; bounded (walk_peak_dbfs); no clicks (a 20 ms window whose
    largest sample step is over walk_click_ratio times the largest in the 300 ms either side of it, the playing above -60
    dBFS); no divergence (0.6-1.4 s after the last move the output nulls against the final setting rendered without moves to
    walk_settle_db); the tail dies (effects are left out of the walks). Plus: the same setting in blocks of 1..1021 samples
    against the default renderer (block_equal_dbfs). Tiers: quick 2 walks per rate, full 8, deep 25."""
    if not amp.s.get("automation"):
        R.check("automation", "knob walks", False, "[not covered] the renderer takes no knob moves (spec automation)", warn_only=True); return
    tier = TIER["name"]; blk = amp.s.get("block_arg", False); nw = WALK_N[tier]
    print(f"automation: {nw} random knob walks at each of {', '.join(f'{r / 1000:g}' for r in WALK_RATES)} kHz" + (", odd block sizes" if blk else " (64-sample blocks: spec block_arg not set)"))
    if not blk: R.check("automation", "block sizes", False, "[not covered] the renderer takes no block=N (spec block_arg): host block sizes other than 64 are untested", warn_only=True)
    fx = set(amp.s.get("fx_knobs", [])) | set(amp.s.get("stability_knobs", []))
    ks = amp.s.get("walk_knobs") or [k for k in all_knobs(amp) if k not in fx] + [k for k in amp.s.get("switch_knobs", {}) if k not in fx]
    rng = np.random.default_rng(77); fx_off = {f: 0 for f in amp.s.get("fx_knobs", [])}
    jobs = []
    for sr in WALK_RATES:
        for i in range(nw):
            mv, fin = knob_walk(amp, rng, ks); a = float(rng.choice([0.05, 0.1, 0.25]))
            jobs.append((sr, i, mv, fin, a, int(rng.choice(WALK_BLOCKS)) if blk else None))
    def run(j):
        sr, i, mv, fin, a, b = j; x = walk_chord(sr, a); extra = dict(fx_off, **({"block": b} if b else {}))
        y = amp.render(x, dict(extra, **mv), sr=sr, keep_channels=True); ys = amp.render(x, dict(extra, **fin), sr=sr, keep_channels=True)
        yr = amp.render(x, dict(fx_off, **mv), sr=sr, keep_channels=True) if b else y   # (2026-12-01) the same walk at the default block size
        return j, y, ys, yr
    bad_all = []; n_fb = 0; steady_notes = []   # (2026-12-03, ruling 6B) HF bursts within the steady HF of the settings passed through
    for (sr, i, mv, fin, a, b), y, ys, yr in pool.map(run, jobs):
        if b and np.all(np.isfinite(y)): n_fb += int(merged_windows(mv, sr, b, len(window_steps(y[:, 0], sr))).sum())
        bad = []; nm = f"{sr / 1000:g} kHz walk {i + 1}" + (f", blocks of {b}" if b else "")
        if not np.all(np.isfinite(y)) or not np.all(np.isfinite(yr)): bad.append("NaN/Inf")
        else:
            pk = 20 * np.log10(np.abs(y).max() + 1e-12)
            if pk > LIMITS["walk_peak_dbfs"]: bad.append(f"peak {pk:.1f} dBFS")
            for c in range(y.shape[1]):
                # (2026-12-01, ruled) clicks: (a) at an odd block size, a window's step ratio counts only where it is over
                # walk_click_ratio AND over walk_block_margin x the same window's ratio in the same walk at the default block size
                # (a level-and-distortion excursion is the same at every block size; a block-boundary click is not); (b) the
                # default-block walk itself must pass the HF click metric (walk_hf_clicks), which catches a click that does not
                # depend on the block size (a knob applied instantly)
                bad += [f"ch{c + 1} " + m_ for m_ in walk_click_problems(y[:, c], yr[:, c], sr, b, mv, steady=walk_steady_bound(amp, walk_chord(sr, a), sr, fx_off, mv, c, b), notes=steady_notes)]
                s0, s1 = int(3.6 * sr), int(4.4 * sr); e = ys[s0:s1, c]; d = y[s0:s1, c] - e
                res = 10 * np.log10(np.sum(d ** 2) / (np.sum(e ** 2) + 1e-30) + 1e-30) if np.sum(e ** 2) > 1e-12 else -300.0
                if res > LIMITS["walk_settle_db"]: bad.append(f"ch{c + 1} has not settled to the final setting 0.6-1.4 s after the walk (residual {res:.0f} dB)")
                tl = db(np.mean(y[-int(0.5 * sr):, c] ** 2))
                if tl > -70: bad.append(f"ch{c + 1} tail {tl:.0f} dBFS 1 s after the playing")
        if bad: bad_all.append((nm, bad, mv))
    for nm, bad, mv in bad_all[:12]:
        R.check("automation", nm, False, "; ".join(bad) + f"  [{len(mv)} moves of {', '.join(sorted({k.split('@')[0] for k in mv}))}]")
    R.check("automation", f"{len(jobs)} knob walks", not bad_all, (f"{len(bad_all)} of {len(jobs)} walks with a problem" if bad_all else
            f"all finite, bounded, click-free and settled to the final setting (limits: {LIMITS['walk_click_ratio']}x, {LIMITS['walk_settle_db']:.0f} dB)")
            + f"; {n_fb} window(s) where an odd block size merged moves were judged by HF share instead of the block-size differential"
            + (f"; {len(steady_notes)} HF burst(s) within {LIMITS['walk_hf_steady_margin_db']:g} dB of the steady HF of the settings their move passed through (ruling 6B; closest: {max(steady_notes)[1]})" if steady_notes else ""))
    if blk:
        # (2026-12-02, the lead via Rindu's review: with 1- or 2-sample blocks Rindu 2.2's glides froze, so Volume held through a
        # ramp and jumped at its end) a knob ramp delivered as per-block updates must be tracked at blocks of 1 and 2
        for b, d in ramp_tracking(amp, pool, fx_off):
            R.check("automation", f"a ramp of {ramp_knob(amp)} in blocks of {b}", d <= LIMITS["walk_track_db"],
                    f"10 ms level within {d:.2f} dB of the default block size through the ramp (limit {LIMITS['walk_track_db']:g})")
        cases = [(sr, kn) for sr in (44100, 48000, 96000) for kn in random_settings(amp, 1, seed=sr)]
        def eq(c):
            sr, kn = c; kn = dict(kn, **fx_off); x = walk_chord(sr, 0.1, dur=1.5, tail=0.2); y0 = amp.render(x, kn, sr=sr, keep_channels=True)
            return c, max(20 * np.log10(np.abs(amp.render(x, dict(kn, block=b), sr=sr, keep_channels=True) - y0).max() + 1e-15) for b in (1, 61, 509))
        for (sr, kn), d in pool.map(eq, cases):
            R.check("automation", f"blocks of 1 / 61 / 509 vs the default renderer, {sr / 1000:g} kHz", d <= LIMITS["block_equal_dbfs"],
                    f"largest difference {d:.0f} dBFS (limit {LIMITS['block_equal_dbfs']:.0f})  [" + " ".join(f"{k}={v}" for k, v in kn.items()) + "]")

def t_nan_recovery(amp, R, pool, quick):
    """(the UH-20 once went silent until reloaded) one NaN, or one +Inf, in the input at 1.0 s while a chord plays: from
    nan_recover_ms (100 ms) after it the output is finite and every 10 ms frame is within nan_level_db (1 dB) of the clean
    render, each channel, at base, the hottest corner and two random settings, 44.1 and 48 kHz"""
    print(f"nan_recovery: one NaN or Inf sample in, back to normal within {LIMITS['nan_recover_ms']:.0f} ms")
    _nan_recovery_body(amp, R, pool, quick)   # (its renders pass guard_allow=True: here a trip is the point; per render, not a process-wide flag)

def _nan_recovery_body(amp, R, pool, quick):
    fx_off = {f: 0 for f in amp.s.get("fx_knobs", [])}
    sets = [("base", {}), ("all gain 10", {g: 10 for g in amp.s["gain_knobs"]})] + [(f"random {i}", dict(kn, **fx_off)) for i, kn in enumerate(rs for rs in random_settings(amp, 2, seed=91))]
    jobs = [(n, kn, sr, bad) for n, kn in sets for sr in (44100, 48000) for bad in ("NaN", "Inf")]
    def run(j):
        n, kn, sr, bad = j; x = walk_chord(sr, 0.1, dur=3.0, tail=0.3); xb = x.copy(); i0 = int(1.0 * sr); xb[i0] = np.nan if bad == "NaN" else np.inf
        return j, amp.render(x, kn, sr=sr, keep_channels=True, guard_allow=True), amp.render(xb, kn, sr=sr, keep_channels=True, guard_allow=True)
    for (n, kn, sr, bad), y0, y1 in pool.map(run, jobs):
        i0 = int(1.0 * sr); fl = int(0.01 * sr); msgs = []; rec_ms = 0.0
        for c in range(y1.shape[1]):
            a, b = y0[:, c], y1[:, c]; nf = int(3.0 * sr) // fl
            fa = 10 * np.log10(np.mean(a[:nf * fl].reshape(nf, fl) ** 2, 1) + 1e-30)
            with np.errstate(invalid="ignore", over="ignore"):
                fb = 10 * np.log10(np.mean(np.nan_to_num(b[:nf * fl], nan=1e6, posinf=1e6, neginf=1e6).reshape(nf, fl) ** 2, 1) + 1e-30)
            okf = np.abs(fb - fa) <= LIMITS["nan_level_db"]; k0 = i0 // fl
            badk = np.flatnonzero(~okf[k0:]); last = (badk.max() + 1) * 10.0 if len(badk) else 0.0
            rec_ms = max(rec_ms, last)
            if last > LIMITS["nan_recover_ms"]: msgs.append(f"ch{c + 1} not back to the clean render until {last:.0f} ms after" if last < (nf - k0) * 10 else f"ch{c + 1} never recovers (silent, NaN or off by over {LIMITS['nan_level_db']} dB to the end)")
        R.check("nan_recovery", f"{bad} at {n}, {sr / 1000:g} kHz", not msgs, "; ".join(msgs) if msgs else f"back within {rec_ms:.0f} ms (limit {LIMITS['nan_recover_ms']:.0f})")

# ---------------------------------------------------------------- convergence: the shipping engine against 32x
CONV_RATES = {"quick": (48000,), "full": (44100, 48000, 96000), "deep": (11025, 44100, 48000, 96000, 192000)}   # (2026-12-02) 11.025 kHz in deep

def amp32(amp):
    """the 32x build as an Amp, or None"""
    p = amp.cli32 if getattr(amp, "cli32", None) else amp.s.get("cli_32x")
    if not p: return None
    a = Amp(amp.s, p); return a if os.path.exists(a.cli) else None

def coverage_settings(amp):
    """the settings a reference set and the convergence check must cover, from the knob list, not hand-picked: every knob of
    the spec's knobs (and switch_knobs) at each end of its range, with the rest at base; every combination of the ends of the
    loop_knobs (feedback-type knobs whose loop a fixed oversampling factor converges on worst: spec loop_knobs, e.g. Hanwell
    feedback and presence, Rindu glass, UH-20 presence), each also at the hot corners; and the hot corners and alias corners.
    Returns [(name, knobs)], names stable (a committed reference set is keyed by them)."""
    import itertools
    out = [("base", {})]
    sw = amp.s.get("switch_knobs", {})
    for k in amp.s["knobs"] + [k for k in sw if k not in amp.s["knobs"]]:
        lo, hi = (sw[k][0], sw[k][-1]) if k in sw else tuple(amp.s.get("knob_ranges", {}).get(k, [0, 10]))
        out += [(f"{k} {lo:g}", {k: lo}), (f"{k} {hi:g}", {k: hi})]
    lk = amp.s.get("loop_knobs", [])
    corners = hot_corners(amp) + [(c["name"], c["knobs"]) for c in amp.s.get("alias_corners", [])]
    if lk:
        for vs in itertools.product(*[(0, 10)] * len(lk)):
            lab = ", ".join(f"{k} {v}" for k, v in zip(lk, vs)); kn = dict(zip(lk, vs))
            if len(lk) > 1: out.append((lab, kn))
            out += [(f"{cn} + {lab}", dict(ck, **kn)) for cn, ck in corners if cn != "base"]
    out += [(f"corner {cn}", dict(ck)) for cn, ck in corners if cn != "base"]
    seen, res = set(), []
    for n, k in out:
        key = tuple(sorted(k.items()))
        if key not in seen: seen.add(key); res.append((n, k))
    return res

def conv_settings(amp, tier):
    """quick: base, every knob at 10 and the loop knobs' extremes; full: coverage_settings (every knob at both ends, the loop
    knobs' extremes alone and at the hot corners, the corners), the contexts and the presets"""
    if tier == "quick":
        s = [("base", {})] + [(f"{k} 10", {k: 10}) for k in amp.s["knobs"]]
        import itertools
        lk = amp.s.get("loop_knobs", [])
        if len(lk) > 1: s += [(", ".join(f"{k} {v}" for k, v in zip(lk, vs)), dict(zip(lk, vs))) for vs in itertools.product(*[(0, 10)] * len(lk))]
        return s
    s = coverage_settings(amp); names = {n for n, _ in s}
    return s + [(n, k) for n, k in ctx_list(amp) if n not in names] + [(p["name"], p["knobs"]) for p in amp.s.get("presets", []) if p["name"] not in names]

def bands_to_20k(y, sr):
    """third-octave band levels, dB, 50 Hz - 20 kHz (absolute: a band's power over the signal's length)"""
    Y = np.abs(np.fft.rfft(y * np.hanning(len(y)))) ** 2; fr = np.fft.rfftfreq(len(y), 1 / sr); cs = 1000 * 2.0 ** (np.arange(-13, 14) / 3)
    return cs, np.array([10 * np.log10(Y[(fr >= c / 2 ** (1 / 6)) & (fr < c * 2 ** (1 / 6))].sum() / len(y) ** 2 + 1e-30) for c in cs])

def t_convergence(amp, R, pool, quick, di):
    """the shipping engine against the same engine at 32x oversampling (spec cli_32x or --cli32), the ground truth: small-signal
    (white noise at -60 dBFS rms) and moderate-drive (the guitar DI) responses, cab on and off, every third octave 50 Hz - 20 kHz
    within converge_db (0.5 dB) at base, every knob at 10 (full: and at 0, the contexts and presets), at 48 kHz (full: 44.1, 48 and
    96; deep: and 192). Catches what a factor of 8 has not converged on: a one-sample feedback delay, a pre-warp missing, a filter
    cramped near the oversampled Nyquist (Rindu Glass 10: +2.9 dB at 18 kHz; Hanwell Feedback 10 +0.65 dB)."""
    a32 = amp32(amp); tier = TIER["name"]
    if not a32:
        R.check("convergence", "32x engine", False, "[not covered] no 32x build (spec cli_32x or --cli32): the engine's convergence is untested", warn_only=True); return
    print(f"convergence: the shipping engine against its 32x build ({a32.cli}), third octaves to 20 kHz (tier {tier})")
    from scipy.signal import resample_poly
    rng = np.random.default_rng(13); noise48 = rng.normal(0, 10 ** (-60 / 20), int(1.5 * SR)); clip48 = di[:int((4 if tier == "quick" else 8) * SR)]
    def at(x, sr):
        if sr == SR: return x
        from fractions import Fraction
        fr = Fraction(sr, SR); return resample_poly(x, fr.numerator, fr.denominator)
    sets = conv_settings(amp, tier)
    jobs = [(n, kn, sr, sig, cab) for n, kn in sets for sr in CONV_RATES[tier] for sig in ("small", "DI") for cab in (True, False)]
    def run(j):
        n, kn, sr, sig, cab = j; x = at(noise48 if sig == "small" else clip48, sr)
        y, y32 = amp.render(x, kn, cab=cab, sr=sr, keep_channels=True), a32.render(x, kn, cab=cab, sr=sr, keep_channels=True)
        out = []
        for c in range(y.shape[1]):
            if not (np.all(np.isfinite(y[:, c])) and np.all(np.isfinite(y32[:, c]))): out.append(None); continue
            cs, b = bands_to_20k(y[:, c], sr); _, b32 = bands_to_20k(y32[:, c], sr)
            live = (b32 > b32.max() - 100) & (b32 > -150)    # bands with something in them (float32 output: -150 dB is rounding)
            d = np.where(live, b - b32, 0.0); out.append((cs, d))
        return j, out
    per = {}
    for (n, kn, sr, sig, cab), out in pool.map(run, jobs):
        for o in out:
            w = per.setdefault(n, [0.0, None])
            if o is None: w[0] = 1e9; w[1] = (sr, sig, cab, 0, float("nan")); continue
            cs, d = o; i = int(np.argmax(np.abs(d)))
            if abs(d[i]) > w[0]: w[0] = abs(d[i]); w[1] = (sr, sig, cab, cs[i], d[i])
    for n, _ in sets:
        v, w = per[n]
        R.check("convergence", n, v <= LIMITS["converge_db"], "NaN/Inf in one of the engines" if v >= 1e9 else
                f"worst band {w[4]:+.2f} dB at {w[3]:.0f} Hz ({'small-signal' if w[1] == 'small' else 'guitar DI'}, {'cab on' if w[2] else 'cab off'}, {w[0] / 1000:g} kHz; limit +/-{LIMITS['converge_db']})")

# ---------------------------------------------------------------- standard measurements
def _lines(y, sr):
    return _P().line_spectrum(y, sr)

def smpte_imd(y, sr, f1=60, f2=7000, n=4):
    """SMPTE / DIN IMD (AES17 / IEC 60268-3 modulation method): the sidebands f2 +/- k f1 (k = 1..n), rms, over f2, dB"""
    P = _lines(y, sr); s = sum(P[f2 + k * f1] + P[f2 - k * f1] for k in range(1, n + 1)); return float(10 * np.log10(s / P[f2] + 1e-300))

def ccif_imd(y, sr, f1=19000, f2=20000):
    """CCIF twin-tone IMD (AES17 / IEC 60268-3 difference-frequency method): the second-order difference tone f2 - f1 and the
    third-order 2 f1 - f2 (and 2 f2 - f1 when under the host's Nyquist), each over the sum of the two tones, dB"""
    P = _lines(y, sr); ref = P[f1] + P[f2]; d2 = P[f2 - f1]; d3 = P[2 * f1 - f2] + (P[2 * f2 - f1] if 2 * f2 - f1 < sr / 2 else 0)
    return float(10 * np.log10(d2 / ref + 1e-300)), float(10 * np.log10(d3 / ref + 1e-300))

def pair_imd(y, sr, f1=1000, f2=1200):
    """a musical pair (1000 + 1200 Hz, a minor third): everything 20 Hz - 20 kHz that is neither a harmonic of f1 nor of f2
    (the products m f1 +/- n f2, and any aliasing), over the total, dB"""
    P = _lines(y, sr); k = np.arange(len(P)); use = (k >= 20) & (k <= 20000); harm = (k % f1 == 0) | (k % f2 == 0)
    return float(10 * np.log10(P[use & ~harm].sum() / P[use].sum() + 1e-300))

def thd_n(y, sr, f=997):
    """THD+N (AES17): everything 20 Hz - 20 kHz but the fundamental, over the total, dB; and THD (the harmonics alone)"""
    P = _lines(y, sr); k = np.arange(len(P)); use = (k >= 20) & (k <= 20000); tot = P[use].sum()
    h = sum(P[m * f] for m in range(2, 20000 // f + 1))
    return float(10 * np.log10((tot - P[f]) / tot + 1e-300)), float(10 * np.log10(h / P[f] + 1e-300))

def ess_signal(sr, f1=20.0, f2=20000.0, T=3.0, a=0.1):
    L = T / np.log(f2 / f1); t = np.arange(int(T * sr)) / sr
    x = a * np.sin(2 * np.pi * f1 * L * (np.exp(t / L) - 1)); fade = int(0.01 * sr); x[-fade:] *= np.linspace(1, 0, fade); x[:fade] *= np.linspace(0, 1, fade)
    return x, L

def ess_analysis(y, x, L, sr, f1=20.0, orders=(1, 2, 3, 4, 5)):
    """Farina's exponential sine sweep: deconvolution by the time-reversed, amplitude-compensated sweep gives each harmonic
    order's impulse response, L ln(k) ahead of the linear one; their spectra are the per-order responses (H_k at output
    frequency g: the k-th harmonic of an input at g/k, re the input). Returns {k: (freqs, |H_k| dB)} and the off-diagonal
    share: in the output's spectrogram, the energy away from every harmonic track k f(t) (aliasing and anything else that is
    not a harmonic of the sweep), over the total, dB (20 Hz - 20 kHz)."""
    from scipy.signal import fftconvolve, stft
    n = len(x); t = np.arange(n) / sr; inv = x[::-1] * np.exp(-t / L)
    ref = fftconvolve(x, inv); Nf = 1 << int(np.ceil(np.log2(len(ref)))); fr = np.fft.rfftfreq(Nf, 1 / sr)
    g = np.abs(np.fft.rfft(ref, Nf)); norm = np.median(g[(fr > 200) & (fr < 5000)])
    ir = fftconvolve(y[:n + int(sr * 0.5)] if len(y) >= n else y, inv) / norm; c0 = n - 1; out = {}
    for k in orders:
        dk = int(round(L * np.log(k) * sr)); span = int(0.8 * L * np.log((k + 1) / k) * sr) if k > 1 else int(0.05 * sr)
        from scipy.signal.windows import tukey
        s0 = c0 - dk - span // 4; seg = ir[max(0, s0):s0 + span]; seg = seg * tukey(span, 0.3)[:len(seg)]
        H = np.abs(np.fft.rfft(seg, 1 << 14)); out[k] = (np.fft.rfftfreq(1 << 14, 1 / sr), 20 * np.log10(H + 1e-15))
    f, tt, Z = stft(y[:n], sr, nperseg=2048, noverlap=1536); E = np.abs(Z) ** 2
    finst = f1 * np.exp(np.clip(tt, 0, n / sr) / L)[None, :]; kk = np.maximum(np.round(f[:, None] / finst), 1)
    harm = np.abs(f[:, None] - kk * finst) <= 0.06 * kk * finst + 3 * sr / 2048
    band = (f >= 20) & (f <= 20000); off = E[band][~harm[band]].sum() / max(E[band].sum(), 1e-300)
    return out, float(10 * np.log10(off + 1e-300))

def standard_set(amp, kn, cab=False, sr=SR):
    """every standard measurement at one setting: SMPTE (60 + 7000 Hz, 4:1, peak 0.1), CCIF (19 + 20 kHz, 0.05 each), the musical
    pair (1000 + 1200 Hz, 0.05 each), THD+N and THD at 997 Hz (0.03 and 0.1), the sweep's H2/H3 re H1 (at 100 Hz, 1 kHz and
    3 kHz in) and off-diagonal share"""
    t = np.arange(2 * sr) / sr; ramp = np.minimum(1, t / 0.02); r = {}
    y = amp.render(ramp * (0.08 * np.sin(2 * np.pi * 60 * t) + 0.02 * np.sin(2 * np.pi * 7000 * t)), kn, cab=cab, sr=sr)
    r["SMPTE"] = smpte_imd(y, sr)
    y = amp.render(ramp * 0.05 * (np.sin(2 * np.pi * 19000 * t) + np.sin(2 * np.pi * 20000 * t)), kn, cab=cab, sr=sr)
    r["CCIF d2"], r["CCIF d3"] = ccif_imd(y, sr)
    y = amp.render(ramp * 0.05 * (np.sin(2 * np.pi * 1000 * t) + np.sin(2 * np.pi * 1200 * t)), kn, cab=cab, sr=sr)
    r["pair IMD"] = pair_imd(y, sr)
    for a in (0.03, 0.1):
        y = amp.render(ramp * a * np.sin(2 * np.pi * 997 * t), kn, cab=cab, sr=sr); r[f"THD+N {a}"], r[f"THD {a}"] = thd_n(y, sr)
    x, L = ess_signal(sr); y = amp.render(np.concatenate([x, np.zeros(sr // 2)]), kn, cab=cab, sr=sr)
    H, r["sweep off-diagonal"] = ess_analysis(y, x, L, sr)
    f, h1 = H[1]
    for fi in (100, 1000, 3000):
        i1 = int(np.argmin(np.abs(f - fi)))
        for k in (2, 3):
            ik = int(np.argmin(np.abs(f - k * fi)))
            if k * fi < sr / 2: r[f"H{k} at {fi}"] = float(H[k][1][ik] - h1[i1])
    return r

_STD_MUSIC = {}
def _std_music_G(amp, a32, kn, sr):
    """alias_music's worst masked G (dB) for the engine against its 32x build at kn, cab on, on the real DIs at the quick tier's
    length, at sr; None if it cannot run (cached per setting)"""
    key = (id(amp), json.dumps(kn, sort_keys=True), sr)
    if key in _STD_MUSIC: return _STD_MUSIC[key]
    G = None
    try:
        x, segs = alias_music_stimulus(amp, ALIAS_MUSIC_TIER["quick"]["secs"], sr)
        if x is not None and a32 is not None:
            y = amp.render(x, kn, cab=True, sr=sr); r = a32.render(x, kn, cab=True, sr=sr)
            if np.all(np.isfinite(y)) and np.all(np.isfinite(r)): G = float(_P().music_alias_nmr(y, r, sr, segments=segs)["G"])
    except Exception: G = None
    _STD_MUSIC[key] = G; return G

def t_standard(amp, R, pool, quick):
    """the standard measurements (AES17 / IEC 60268-3 IMD, THD+N, Farina sweep: see standard_set) at each std_contexts setting
    (default the contexts), cab off (the speaker signal), at 48 kHz and (CCIF, whose 21 kHz product is the closest to Nyquist)
    44.1 kHz. Limits from the reference: with a 32x build, an IMD, THD+N or THD figure may be at most std_rise_db over the 32x
    engine's (both under std_floor_db pass), the sweep's off-diagonal share at most std_offdiag_rise_db over it; the spec's
    std_limits overrides any of these per amp. Without one, the figures are reported (WARN [not covered] for the limits)."""
    print("standard: SMPTE, CCIF and musical-pair IMD, THD+N, and the exponential sweep's harmonic orders and off-diagonal energy")
    ctxs = [(c["name"], c["knobs"]) for c in amp.s["std_contexts"]] if amp.s.get("std_contexts") else ctx_list(amp)
    if quick: ctxs = ctxs[:3]
    a32 = amp32(amp); lim = dict(LIMITS, **amp.s.get("std_limits", {}))
    jobs = [(ci, sr, w) for ci in range(len(ctxs)) for sr in (48000,) + (() if quick else (44100,)) for w in (("ship", "ref") if a32 else ("ship",))]
    res = dict(pool.map(lambda j: (j, standard_set(amp if j[2] == "ship" else a32, ctxs[j[0]][1], sr=j[1])), jobs))
    if not a32: R.check("standard", "limits", False, "[not covered] no 32x build (spec cli_32x or --cli32): the figures below are reported, not judged", warn_only=True)
    for ci, (n, kn) in enumerate(ctxs):
        for sr in (48000,) + (() if quick else (44100,)):
            s = res[(ci, sr, "ship")]; r = res.get((ci, sr, "ref")); bad = []
            if r:
                for k, v in s.items():
                    if k.startswith("H"): continue
                    if k == "sweep off-diagonal":
                        if v > r[k] + lim["std_offdiag_rise_db"] and v > lim["std_floor_db"]: bad.append(f"{k} {v:.1f} dB vs 32x {r[k]:.1f}")
                    elif v > r[k] + lim["std_rise_db"] and max(v, r[k]) > lim["std_floor_db"]: bad.append(f"{k} {v:.1f} dB vs 32x {r[k]:.1f}")
            fmt = ", ".join(f"{k} {v:.1f}" + (f" ({r[k]:.1f})" if r else "") for k, v in s.items())
            # (2026-11-30, ruled, as the aliasing decision: Clay trusted the masked-music gate over synthetic tones) a tone row's
            # engine-vs-32x excess is a WARN diagnostic where alias_music, the masked engine-vs-32x check on Clay's real DIs,
            # PASSES at this row's setting (or the covering setting spec std_alias_cover {context name: knobs} names), cab on, at
            # this rate; where it fails or cannot run, the row stays a FAIL
            demote = ""
            if bad and r:
                cov = amp.s.get("std_alias_cover", {}).get(n, kn); G = _std_music_G(amp, a32, cov, sr)
                if G is not None and G <= LIMITS["alias_music_db"]: demote = f" [diagnostic: alias_music passes at {', '.join(f'{a} {b:g}' for a, b in cov.items()) or 'this setting'} ({G:+.1f} dB re the masked threshold, limit {LIMITS['alias_music_db']:+.0f})]"
                else: demote = "" if G is None else f" (alias_music at this setting {G:+.1f} dB: over its threshold, so the tone row stays the gate)"
                if G is None: demote = " (alias_music cannot run here: no DI or no 32x build; the tone row stays the gate)"
            R.check("standard", f"{n}, {sr / 1000:g} kHz", not bad, ("; ".join(bad) + " | " if bad else "") + fmt + " dB" + (" (32x in brackets)" if r else "") + demote,
                    warn_only=(not r) or demote.startswith(" [diagnostic"))

def selftest_round3(verbose=True):
    """known cases for round 3's detectors (amp_sanity.py --selftest; perceptual.py --selftest holds the masking model's
    calibration). Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    sr = 48000; x = walk_chord(sr, 0.1)
    # 1. the walk's click detector: a steady chord passes; a one-sample spike 4x the largest step is a click; a 20 dB level
    # change glided over 5 ms is not; the same change in one sample is (an unsmoothed gain jump clicks)
    def worst_ratio(y):
        st = window_steps(y, sr); w = 0.0
        for k in range(int(0.5 / 0.02), min(int(3.05 / 0.02), len(st) - 16)):
            if st[k] < 1e-3: continue
            w = max(w, st[k] / max(st[k - 15:k - 1].max(), st[k + 2:k + 16].max(), 1e-9))
        return w
    i0 = int(2.0013 * sr); ms = np.abs(np.diff(x[:i0])).max()   # (not at a zero crossing of the chord)
    spike = x.copy(); spike[i0] += 4 * ms
    g = np.ones(len(x)); g[i0:] = 10.0; glide = g.copy(); glide[i0:i0 + int(0.005 * sr)] = np.linspace(1, 10, int(0.005 * sr))
    r0, r1, r2, r3 = worst_ratio(x), worst_ratio(spike), worst_ratio(x * glide * 0.1), worst_ratio(x * g * 0.1)
    chk("walk click detector", r0 < 1.5 and r1 > LIMITS["walk_click_ratio"] and r2 < LIMITS["walk_click_ratio"] and r3 > LIMITS["walk_click_ratio"],
        f"steady {r0:.2f}, spike {r1:.1f}, 20 dB over 5 ms {r2:.2f}, 20 dB in one sample {r3:.1f} (limit {LIMITS['walk_click_ratio']})")
    # 2. the settle residual: a 1 % gain error reads -40 dB (settled), 10 % -20 dB (not)
    e = x[int(3.6 * sr):int(4.4 * sr)]; res = lambda d: 10 * np.log10(np.sum(d ** 2) / np.sum(e ** 2))
    chk("walk settle residual", abs(res(0.01 * e) + 40) < 0.1 and res(0.1 * e) > LIMITS["walk_settle_db"], f"1 % {res(0.01 * e):.1f} dB, 10 % {res(0.1 * e):.1f} dB (limit {LIMITS['walk_settle_db']})")
    # 3. IMD and THD+N on a memoryless y = x + a2 x^2 + a3 x^3 (closed forms)
    a2, a3 = 0.01, 0.5; poly = lambda v: v + a2 * v ** 2 + a3 * v ** 3; t = np.arange(2 * sr) / sr
    A1, A2 = 0.08, 0.02; y = poly(A1 * np.sin(2 * np.pi * 60 * t) + A2 * np.sin(2 * np.pi * 7000 * t))
    # first-order sidebands: a2 A1 A2 each (from 2 a2 x1 x2); second-order: 3 a3 A1^2 A2 / 4 each; the carrier A2 (1 + 3 a3 (A1^2 / 2 + A2^2 / 4) ... )
    car = A2 * (1 + 3 * a3 * (A1 ** 2 / 2 + A2 ** 2 / 4)); want = 10 * np.log10(2 * (a2 * A1 * A2) ** 2 + 2 * (3 * a3 * A1 ** 2 * A2 / 4) ** 2) - 20 * np.log10(car)
    got = smpte_imd(y, sr)
    chk("SMPTE IMD closed form", abs(got - want) < 0.2, f"{got:.2f} dB (closed form {want:.2f})")
    A = 0.3; y = poly(A * np.sin(2 * np.pi * 997 * t)); h3 = a3 * A ** 3 / 4; h2 = a2 * A ** 2 / 2; f1 = A + 3 * a3 * A ** 3 / 4
    _, thd = thd_n(y, sr); want = 10 * np.log10((h2 ** 2 + h3 ** 2) / f1 ** 2)
    chk("THD closed form", abs(thd - want) < 0.05, f"{thd:.2f} dB (closed form {want:.2f})")
    # 4. the sweep: H3 of the cubic at 1 kHz in (amplitude 0.1: a3 A^2 / 4 re the fundamental), within 0.5 dB, oversampled 8x so the
    # cubic's products do not alias; and a trivially sampled hard clipper's off-diagonal share far above the oversampled one's
    from scipy.signal import resample_poly
    xs, L = ess_signal(sr); up = lambda v, fn: resample_poly(fn(resample_poly(v, 8, 1)), 1, 8)
    ys = up(np.concatenate([xs, np.zeros(sr // 2)]), poly); H, off_poly = ess_analysis(ys, xs, L, sr)
    f, h1 = H[1]; i1 = int(np.argmin(np.abs(f - 1000))); i3 = int(np.argmin(np.abs(f - 3000))); got = H[3][1][i3] - h1[i1]
    want = 20 * np.log10(a3 * 0.1 ** 2 / 4 / (1 + 3 * a3 * 0.01 / 4))
    chk("sweep H3 closed form", abs(got - want) < 0.5, f"H3 at 1 kHz in {got:.2f} dB (closed form {want:.2f})")
    clipr = lambda v: np.clip(v * 30, -1, 1)
    _, off_triv = ess_analysis(clipr(np.concatenate([xs, np.zeros(sr // 2)])), xs, L, sr)
    _, off_os = ess_analysis(up(np.concatenate([xs, np.zeros(sr // 2)]), clipr), xs, L, sr)
    # 5. (2026-11-29) the reference speaker's cone excursion: a 1 V DC step settles at the static BL Cms / (zout + Re) (0.226 mm at
    # voltage drive), and the excursion peaks near Fs for a sine sweep's band
    st_ = np.concatenate([np.zeros(sr // 2), np.ones(2 * sr)]); xe = cone_excursion(st_, sr, 0.0); want = SPK_TS["bl"] * SPK_TS["cms"] / SPK_TS["re"]
    xs = {f: float(np.max(np.abs(cone_excursion(np.sin(2 * np.pi * f * np.arange(2 * sr) / sr), sr, 0.0)[sr:]))) for f in (40, 86, 200, 1000)}
    chk("cone excursion model", abs(xe[-1] - want) / want < 0.01 and xs[40] > xs[200] > xs[1000],
        f"1 V DC settles at {xe[-1] * 1000:.3f} mm (static BL Cms / Re {want * 1000:.3f}); 1 V peak sine: " + ", ".join(f"{f} Hz {v * 1000:.3f} mm" for f, v in xs.items()))
    chk("sweep off-diagonal ranks aliasing", off_triv > off_os + 10, f"hard clipper sampled at 48 kHz {off_triv:.1f} dB, 8x oversampled {off_os:.1f} dB, cubic {off_poly:.1f} dB")
    return fails

TESTS.update({"alias_masked": t_alias_masked, "touch_region": t_touch_region, "automation": t_automation, "nan_recovery": t_nan_recovery,
              "convergence": t_convergence, "standard": t_standard})
NEEDS_DI |= {"convergence"}
# the raw aliasing checks become diagnostics (alias_masked is the gate)
TESTS["aliasing"] = t_alias_raw_diag; TESTS.pop("aliasing_loud", None)
# ---------------------------------------------------------------- knob lag (2026-12-02)
# (2026-12-02, the lead, from Rindu's review: Glass got an 80 ms one-pole ramp against a silence pop; the step and HF-burst checks
# passed, but while playing the knob trailed by up to 4.3 dB in level and 2-8 kHz, and stayed more than 0.5 dB off for 200-250
# ms) every knob and switch jumps mid-chord. The render is judged against the ideal moves, rendered with the engine's own
# parameter smoothing bypassed (spec knob_snap): the instant jump, and the knob on a 20 ms one-pole delivered per 64-sample
# block. A level or band may be at most knob_lag_db outside the span of those two, from knob_lag_ms after the jump. The span,
# not the 20 ms move alone: the circuit's own memory (a supply, a compressor) keeps any difference in the path for its time
# constant, so on a mock with a 300 ms compressor an unsmoothed knob reads 0.54 dB against the 20 ms move alone, and a 20 ms
# smoother 0.54 dB against the jump alone; anything from instant to the ideal 20 ms passes, a slower smoother does not.
#   knob_snap   {"arg": {key: value}}: the renderer argument that bypasses the engine's parameter smoothers (only those: the
#               static sound must not change), or {"none": "<why the engine has no parameter smoothing>"}. Required.
LIMITS.update({"knob_lag_db": 0.5,          # the trail allowed in level or any band, from knob_lag_ms after the jump
               "knob_lag_ms": 150.0,
               "knob_lag_pole_ms": 20.0,    # the ideal move's one-pole
               "knob_lag_floor_db": 40.0,   # frames and bands more than this below the playing before the jump are not judged
               "knob_lag_static_db": 0.1})  # before the jump the snapped and default renders agree to this (the snap is smoothing only)
LAG_BANDS = [("level", 0.0, 1e9)] + [(f"{c:g} Hz octave" if c < 1000 else f"{c / 1000:g} kHz octave", c / 2 ** 0.5, c * 2 ** 0.5)
                                      for c in (125, 250, 500, 1000, 2000, 4000, 8000)] + [("2-8 kHz", 2000.0, 8000.0)]

def lag_frames(y, sr=SR, win=0.02, hop=0.005):
    """(frame start times, {measure: dB per frame}): level and band energies in 20 ms Hann frames every 5 ms"""
    y = np.asarray(y, float); n = int(win * sr); h = int(hop * sr); k = max(0, (len(y) - n) // h + 1)
    F = np.abs(np.fft.rfft(y[np.arange(n)[None, :] + h * np.arange(k)[:, None]] * np.hanning(n), axis=1)) ** 2; f = np.fft.rfftfreq(n, 1 / sr)
    return np.arange(k) * h / sr, {nm: db(F[:, (f >= lo) & (f < min(hi, sr / 2))].sum(1)) for nm, lo, hi in LAG_BANDS if lo < sr / 2}

def knob_lag_measure(yj, ylo, t0, yhi=None, sr=SR, span=0.6):
    """the jumped render yj against the ideal moves (ylo: the instant jump, snapped; yhi: the 20 ms move, snapped; None = ylo),
    the jump at t0 s. Per frame and measure the distance outside the span between ylo and yhi (0 inside it). Returns the
    largest from knob_lag_ms on, the largest at all, the last time past knob_lag_db, and the largest |yj - ylo| before the jump
    (the snap's static change)"""
    t, J = lag_frames(yj, sr); _, L = lag_frames(ylo, sr); H = L if yhi is None else lag_frames(yhi, sr)[1]; w = 0.02
    pre = (t >= t0 - 0.25) & (t + w <= t0); post = (t >= t0) & (t + w <= t0 + span)
    lpre = db(np.mean(10 ** (L["level"][pre] / 10))); fl = lpre - LIMITS["knob_lag_floor_db"]
    out = {"after": (0.0, "", 0.0), "peak": (0.0, "", 0.0), "last_ms": 0.0, "static": (0.0, ""), "pre_db": lpre}
    for m in J:
        lo_, hi_ = np.minimum(L[m], H[m]), np.maximum(L[m], H[m]); ok = np.maximum(J[m], hi_) >= fl
        d = np.maximum(0.0, np.maximum(J[m] - hi_, lo_ - J[m]))
        ds = np.where(pre & ok, np.abs(J[m] - L[m]), 0.0); i = int(np.argmax(ds))
        if ds[i] > out["static"][0]: out["static"] = (float(ds[i]), m)
        dp = np.where(post & ok, d, 0.0); i = int(np.argmax(dp))
        if dp[i] > out["peak"][0]: out["peak"] = (float(dp[i]), m, float((t[i] - t0) * 1000))
        da = dp * (t >= t0 + LIMITS["knob_lag_ms"] / 1000); i = int(np.argmax(da))
        if da[i] > out["after"][0]: out["after"] = (float(da[i]), m, float((t[i] - t0) * 1000))
        ov = np.nonzero(dp > LIMITS["knob_lag_db"])[0]
        if len(ov): out["last_ms"] = max(out["last_ms"], float((t[ov[-1]] + w - t0) * 1000))
    return out

def knob_lag_moves(k, a, b, s0, sr=SR, ideal=True, blk=64):
    """a knob at a, then moved to b at sample s0: in one jump, or (ideal) along a knob_lag_pole_ms one-pole, one value per
    blk-sample block (the value at the block's middle) for 0.4 s, then b exactly"""
    if not ideal: return {k: a, f"{k}@{s0 / sr!r}": b}
    tau = LIMITS["knob_lag_pole_ms"] / 1000; mv = {k: a}; nb = int(0.4 * sr / blk)
    for i in range(nb): mv[f"{k}@{(s0 + i * blk) / sr!r}"] = float(b + (a - b) * np.exp(-(i + 0.5) * blk / sr / tau))
    mv[f"{k}@{(s0 + nb * blk) / sr!r}"] = b; return mv

def t_knob_lag(amp, R, pool, quick):
    """every knob and switch jumps mid-chord (the held chord, 0.5 s in), up and down across its range, in every context (quick:
    the first and the last); from knob_lag_ms after the jump, the render's level and octave-band energies may lie at most
    knob_lag_db outside the span of the ideal moves (the instant jump and a 20 ms one-pole, both with the engine's parameter
    smoothing bypassed by spec knob_snap). Switches: the instant jump only (no in-between values). Needs spec automation and
    knob_snap; with knob_snap.none nothing can be measured (a WARN row per knob)."""
    if not amp.s.get("automation"):
        R.check("knob_lag", "knob moves", False, "[not covered] the renderer takes no knob moves (spec automation)"); return
    ks_ = amp.s.get("knob_snap")
    if not isinstance(ks_, dict) or set(ks_) not in ({"arg"}, {"none"}) or ("arg" in ks_ and not (isinstance(ks_["arg"], dict) and ks_["arg"])) \
            or ("none" in ks_ and not str(ks_["none"]).strip()):
        R.check("knob_lag", "knob_snap", False, "[not covered] the spec needs knob_snap: {\"arg\": {<key>: <value>}} (the renderer argument that bypasses the engine's parameter smoothing, and nothing else), or {\"none\": \"<why the engine has no parameter smoothing>\"}" + (f"; got {ks_!r}" if ks_ is not None else "")); return
    snap = ks_.get("arg", {})
    fx = set(amp.s.get("fx_knobs", [])) | set(amp.s.get("stability_knobs", [])); sw = amp.s.get("switch_knobs", {})
    ks = amp.s.get("walk_knobs") or [k for k in all_knobs(amp) if k not in fx] + [k for k in sw if k not in fx and k not in amp.s["knobs"]]
    fx_off = {f: 0 for f in amp.s.get("fx_knobs", [])}; cl = ctx_list(amp); cl = [cl[0], cl[-1]] if quick and len(cl) > 1 else cl
    x = held_chord(); s0 = int(0.5 * SR) // 64 * 64; t0 = s0 / SR
    def ends(k): return (sw[k][0], sw[k][-1]) if k in sw else tuple(amp.s.get("knob_ranges", {}).get(k, [0, 10]))
    jobs = [(ci, k, d) for k in ks for ci in range(len(cl)) for d in (0, 1)]
    print(f"knob_lag: {len(ks)} knobs and switches jumped mid-chord, both ways, in {len(cl)} context(s), against the ideal moves (instant to a 20 ms one-pole, engine smoothing bypassed)")
    if not snap:
        for k in ks: R.check("knob_lag", f"{k} ({'switch' if k in sw else 'knob'})", False, f"[not measured] the spec declares the engine has no parameter smoothing (knob_snap.none: {ks_['none']}), so there is no smoothing to bypass and no trail to measure", warn_only=True)
        return
    def run(j):
        ci, k, d = j; lo, hi = ends(k); a, b = (lo, hi) if d == 0 else (hi, lo); base = dict(cl[ci][1], **fx_off)
        yj = amp.render(x, dict(base, **knob_lag_moves(k, a, b, s0, ideal=False)), cab=False)
        yi = amp.render(x, dict(base, **snap, **knob_lag_moves(k, a, b, s0, ideal=False)), cab=False)
        yh = amp.render(x, dict(base, **snap, **knob_lag_moves(k, a, b, s0)), cab=False) if k not in sw else None
        return j, knob_lag_measure(yj, yi, t0, yh), float(np.abs(yj - yi).max())
    res = list(pool.map(run, jobs)); changed = []   # (a real pool's map is a one-shot iterator; res is read once per knob)
    for k in ks:
        rs = [(cl[ci][0], d, m) for (ci, k_, d), m, _ in res if k_ == k]; lo, hi = ends(k)
        worst = max(rs, key=lambda r: r[2]["after"][0]); st = max(rs, key=lambda r: r[2]["static"][0])
        cn, d, m = worst; a_, s_ = m["after"], st[2]["static"]; dr = f"{lo:g} -> {hi:g}" if d == 0 else f"{hi:g} -> {lo:g}"
        ok = a_[0] <= LIMITS["knob_lag_db"] and s_[0] <= LIMITS["knob_lag_static_db"]
        det = (f"{'trails' if a_[0] > LIMITS['knob_lag_db'] else 'within'} {a_[0]:.2f} dB of the ideal moves from {LIMITS['knob_lag_ms']:g} ms on (limit {LIMITS['knob_lag_db']:g}; worst: {dr} in {cn}, {a_[1]} at {a_[2]:.0f} ms); "
               f"largest trail {m['peak'][0]:.2f} dB ({m['peak'][1]} at {m['peak'][2]:.0f} ms), past {LIMITS['knob_lag_db']:g} dB until {m['last_ms']:.0f} ms")
        if s_[0] > LIMITS["knob_lag_static_db"]: det += f"; before the jump the snapped render differs by {s_[0]:.2f} dB ({s_[1]}, {st[0]}): the snap argument may bypass smoothing only, not change the sound"
        R.check("knob_lag", f"{k} ({'switch' if k in sw else 'knob'})", ok, det)
        changed += [k for (ci, k_, d), _, dn in res if k_ == k and dn > 1e-6]
    if snap:
        R.check("knob_lag", "the snap argument", bool(changed), (f"bypasses smoothing on {', '.join(sorted(set(changed)))} (the jump rendered with and without it differs)" if changed else
                f"{snap} changed no render: the renderer ignores it, or the engine has no parameter smoothing (then declare knob_snap.none with the reason)"))

def knob_lag_selftest(verbose=True):
    """(2026-12-02) knob_lag on a mock amp whose Glass-like knob moves the level 3 dB and 2-8 kHz 6 dB across its travel, into
    a compressor with a 300 ms release (the circuit's own memory): an 80 ms one-pole on it FAILs; a pair of 30 ms poles PASSes;
    no smoothing PASSes; a 20 ms one-pole on a 10 dB drive knob into the compressor PASSes (the span: against the 20 ms move
    alone an unsmoothed drive reads 0.54 dB, against the jump alone the 20 ms smoother does); against the target rendered
    still the compressor reads as lag (why the reference is a move); a binary switch with an 80 ms crossfade FAILs; a spec
    without knob_snap FAILs; knob_snap.none WARNs; a snap that changes the static sound FAILs; a snap the renderer ignores
    FAILs. Returns the number of failures."""
    from scipy.signal import butter, sosfilt, lfilter
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    def pole(v, ms):
        a = 1 - np.exp(-1 / (ms * 1e-3 * SR)); return lfilter([a], [1, -(1 - a)], v - v[0]) + v[0]
    class Mock:
        def __init__(s, mode="none", sw_mode="none", d_mode="none", snap=True, static_off=0.0, ignore=False):
            s.mode, s.sw_mode, s.d_mode, s.static_off, s.ignore = mode, sw_mode, d_mode, static_off, ignore
            s.s = {"knobs": ["glass", "drive"], "switch_knobs": {"bright": [0, 1]}, "base": {"glass": 5, "drive": 0, "bright": 0}, "automation": True,
                   "gain_knobs": ["drive"], "contexts": [{"name": "clean", "knobs": {}}]}
            if snap is True: s.s["knob_snap"] = {"arg": {"smooth": 0}}
            elif snap: s.s["knob_snap"] = snap
        def traj(s, kn, k, n):
            v = np.full(n, float(kn.get(k, s.s["base"][k])))
            for key, val in sorted(((kk, vv) for kk, vv in kn.items() if kk.startswith(k + "@")), key=lambda p: float(p[0].split("@")[1])):
                v[int(round(float(key.split("@")[1]) * SR)) // 64 * 64:] = float(val)
            return v
        def render(s, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            x = np.asarray(x, float); n = len(x); snapped = kn.get("smooth") == 0 and not s.ignore
            g, dr, br = s.traj(kn, "glass", n), s.traj(kn, "drive", n), s.traj(kn, "bright", n)
            if not snapped:
                g = {"none": g, "pole80": pole(g, 80), "pair30": pole(pole(g, 30), 30)}[s.mode]; br = {"none": br, "xf80": pole(br, 80)}[s.sw_mode]
                dr = {"none": dr, "pole20": pole(dr, 20)}[s.d_mode]
            xb = sosfilt(butter(2, [2000, 8000], "bandpass", fs=SR, output="sos"), x)
            y = 10 ** (0.3 * g / 20) * (x + (10 ** ((0.6 * g + 6 * br) / 20) - 1) * xb) * 10 ** (dr / 20)
            env = lfilter([1 - np.exp(-1 / (0.3 * SR))], [1, -np.exp(-1 / (0.3 * SR))], y ** 2)   # the circuit's memory: 300 ms
            y = y / np.sqrt(1 + env / 0.01)
            return y * (10 ** (s.static_off / 20) if kn.get("smooth") == 0 else 1.0)
    class Pool:   # (as ThreadPoolExecutor.map: a one-shot iterator, not a list; the Rindu builder's crash)
        def map(s, f, it): return iter(list(map(f, it)))
    def rows(m):
        import contextlib, io
        R_ = _QuietReport()
        with contextlib.redirect_stdout(io.StringIO()): t_knob_lag(m, R_, Pool(), False)
        return {r["case"]: r for r in R_.rows}
    g_ = lambda r: r["glass (knob)"]
    r = rows(Mock("pole80")); chk("an 80 ms one-pole fails", g_(r)["status"] == "FAIL", g_(r)["detail"][:160])
    r = rows(Mock("pair30")); chk("a pair of 30 ms poles passes", g_(r)["status"] == "PASS", g_(r)["detail"][:160])
    r = rows(Mock("none")); chk("no smoothing passes (glass, drive, bright)", all(r[c]["status"] == "PASS" for c in ("glass (knob)", "drive (knob)", "bright (switch)")),
                                " | ".join(r[c]["detail"][:40] for c in ("glass (knob)", "drive (knob)", "bright (switch)")))
    r = rows(Mock("none", d_mode="pole20")); chk("a 20 ms smoother on a drive into the 300 ms compressor passes", r["drive (knob)"]["status"] == "PASS", r["drive (knob)"]["detail"][:160])
    m = Mock("none", d_mode="pole20"); x = held_chord(); s0 = int(0.5 * SR) // 64 * 64; t0 = s0 / SR; jmp = knob_lag_moves("drive", 0, 10, s0, ideal=False)
    yj = m.render(x, jmp); yi = m.render(x, dict(jmp, smooth=0)); yh = m.render(x, dict(knob_lag_moves("drive", 0, 10, s0), smooth=0))
    m0 = Mock("none"); yj0 = m0.render(x, jmp)
    only_j, only_h = knob_lag_measure(yj, yi, t0)["after"][0], knob_lag_measure(yj0, yh, t0)["after"][0]
    still = knob_lag_measure(yj0, m0.render(x, {"drive": 10}), t0)["after"][0]
    chk("the span is needed, and the reference must be a move", only_j > LIMITS["knob_lag_db"] and only_h > LIMITS["knob_lag_db"] and still > LIMITS["knob_lag_db"],
        f"a 20 ms smoother against the jump alone reads {only_j:.2f} dB, no smoothing against the 20 ms move alone {only_h:.2f} dB, no smoothing against the target rendered still {still:.2f} dB (each over {LIMITS['knob_lag_db']:g})")
    r = rows(Mock("none", sw_mode="xf80")); chk("a switch with an 80 ms crossfade fails", r["bright (switch)"]["status"] == "FAIL", r["bright (switch)"]["detail"][:120])
    r = rows(Mock("none", snap=False)); chk("no knob_snap fails", r.get("knob_snap", {}).get("status") == "FAIL", r.get("knob_snap", {}).get("detail", "no row")[:90])
    r = rows(Mock("none", snap={"none": "the mock sets its parameters per block"})); chk("knob_snap.none warns (nothing to measure)", g_(r)["status"] == "WARN", g_(r)["detail"][:90])
    r = rows(Mock("none", static_off=0.5)); chk("a snap that changes the static sound fails", g_(r)["status"] == "FAIL" and "before the jump" in g_(r)["detail"], g_(r)["detail"][-140:])
    r = rows(Mock("pole80", ignore=True)); chk("a snap the renderer ignores fails", r["the snap argument"]["status"] == "FAIL", r["the snap argument"]["detail"][:120])
    return fails

TESTS["knob_lag"] = t_knob_lag

# ---------------------------------------------------------------- silence moves (2026-12-02)
# (2026-12-02, the lead, from Rindu's review: a real thump at -21 to -24 dBFS, 600-650 ms after Glass moved 10 -> 0 in silence: a
# smoother's final snap switched the engine's subtracted rest voltage; the switch and silence-pop checks judge only the first 50 ms)
# every knob and switch moves in silence, both ways, in every context (ci and quick: the first and the last), as a jump and as
# automation ramps over 50 and 500 ms (per 64-sample block); the peak from the move until 3 s after the ramp ends may not pass
# silence_move_dbfs (or the louder of the two settings' own still renders by 6 dB: an amp's modelled hiss is not a pop), and the
# last second (2-3 s after the ramp) must match the target setting's still render (the smoother has settled: else a FAIL, the
# window not being long enough to judge it)
LIMITS.update({"silence_move_dbfs": -60.0,   # a knob or switch moved in silence: the peak until 3 s after the move ends
               "silence_move_after_s": 3.0,  # judged to this long after the ramp ends; its last second proves the smoother settled
               "silence_settle_db": 1.0})    # that second's level within this of the target's still render (or both under -100 dBFS)
SILENCE_RAMPS_MS = (0, 50, 500)

def silence_ramp_moves(amp, k, a, b, s0, ramp_ms, sr=SR, blk=64):
    """knob k from a to b in silence from sample s0: one jump (ramp_ms 0), or one value per blk-sample block along a straight
    line over ramp_ms (a switch steps through its listed values in order)"""
    sw = amp.s.get("switch_knobs", {}); mv = {k: a}; nb = max(1, int(round(ramp_ms / 1000 * sr / blk)))
    if ramp_ms == 0: mv[f"{k}@{s0 / sr!r}"] = b; return mv
    if k in sw:
        vals = list(sw[k]); i0, i1 = vals.index(a), vals.index(b); path = vals[i0:i1 + 1] if i1 >= i0 else vals[i1:i0 + 1][::-1]
        for j, v in enumerate(path[1:]): mv[f"{k}@{(s0 + int(round((j + 1) / (len(path) - 1) * (nb - 1))) * blk) / sr!r}"] = v
        return mv
    for i in range(nb): mv[f"{k}@{(s0 + i * blk) / sr!r}"] = float(a + (b - a) * (i + 1) / nb)
    return mv

def t_silence_moves(amp, R, pool, quick):
    """every knob and switch moved in silence (a jump, and ramps over 50 and 500 ms), both ways across its range, in every
    context (ci and quick: the first and the last): no pop until 3 s after the move ends (silence_move_dbfs, over the settings'
    own still noise by 6 dB), and settled by then (the last second matches the target's still render within silence_settle_db).
    Needs spec automation."""
    if not amp.s.get("automation"):
        R.check("silence_moves", "knob moves", False, "[not covered] the renderer takes no knob moves (spec automation)"); return
    sw = amp.s.get("switch_knobs", {}); ks = all_knobs(amp) + [k for k in sw if k not in all_knobs(amp)]
    cl = ctx_list(amp); cl = [cl[0], cl[-1]] if (quick or TIER["name"] == "ci") and len(cl) > 1 else cl
    def ends(k): return (sw[k][0], sw[k][-1]) if k in sw else tuple(amp.s.get("knob_ranges", {}).get(k, [0, 10]))
    s0 = int(0.5 * SR) // 64 * 64; aft = LIMITS["silence_move_after_s"]
    print(f"silence_moves: {len(ks)} knobs and switches moved in silence (jump, {', '.join(f'{r} ms' for r in SILENCE_RAMPS_MS if r)} ramps), both ways, in {len(cl)} context(s), judged to {aft:g} s after each move")
    still = [(ci, k, v) for ci in range(len(cl)) for k in ks for v in ends(k)]
    n_still = s0 + int((max(SILENCE_RAMPS_MS) / 1000 + aft) * SR)
    def run_still(j):
        ci, k, v = j; y = amp.render(np.zeros(n_still), dict(cl[ci][1], **{k: v}), keep_channels=True)
        return j, float(np.abs(y[s0:]).max()), y
    st = {j: (pk, y) for j, pk, y in pool.map(run_still, still)}
    jobs = [(ci, k, d, r) for ci in range(len(cl)) for k in ks for d in (0, 1) for r in SILENCE_RAMPS_MS]
    def run(j):
        ci, k, d, r = j; lo, hi = ends(k); a, b = (lo, hi) if d == 0 else (hi, lo); n = s0 + int((r / 1000 + aft) * SR)
        y = amp.render(np.zeros(n), dict(cl[ci][1], **silence_ramp_moves(amp, k, a, b, s0, r)), keep_channels=True)
        a_ = np.abs(y[s0:]).max(1); i = int(np.argmax(a_)); pk = float(a_[i]); p50 = float(a_[:int(0.05 * SR)].max())
        ys = st[(ci, k, b)][1]; last = y[n - SR:n]; ref = ys[n - SR:n]
        lv, lr = db(np.mean(last ** 2)), db(np.mean(ref ** 2))
        return j, pk, i / SR * 1000, p50, lv, lr
    res = list(pool.map(run, jobs))
    for k in ks:
        lo, hi = ends(k); rows = [x for x in res if x[0][1] == k]; bad = []; worst = None
        for (ci, k_, d, r), pk, tms, p50, lv, lr in rows:
            base = max(st[(ci, k, lo)][0], st[(ci, k, hi)][0]); lim = max(10 ** (LIMITS["silence_move_dbfs"] / 20), base * 10 ** (6 / 20))
            mv = f"{lo:g} -> {hi:g}" if d == 0 else f"{hi:g} -> {lo:g}"; how = "jump" if r == 0 else f"{r} ms ramp"
            if pk > lim: bad.append((pk, f"pops to {db(pk ** 2):.1f} dBFS {tms:.0f} ms after the move starts ({mv}, {how}, {cl[ci][0]}; first 50 ms {db(p50 ** 2):.0f} dBFS; limit {db(lim ** 2):.0f})"))
            if not (max(lv, lr) <= -100 or abs(lv - lr) <= LIMITS["silence_settle_db"]):
                bad.append((1e9, f"not settled {aft - 1:g}-{aft:g} s after the move ends ({mv}, {how}, {cl[ci][0]}): {lv:.0f} dBFS against the target's still {lr:.0f}"))
            if worst is None or pk > worst[0]: worst = (pk, f"{db(pk ** 2):.0f} dBFS ({mv}, {how}, {cl[ci][0]}, at {tms:.0f} ms)")
        bad.sort(key=lambda b_: -b_[0])
        R.check("silence_moves", f"{k} ({'switch' if k in sw else 'knob'})", not bad, ("; ".join(b_[1] for b_ in bad[:3]) + (f" (+{len(bad) - 3} more)" if len(bad) > 3 else "")) if bad else
                f"{len(rows)} moves silent and settled to {aft:g} s; loudest {worst[1]} (limit {LIMITS['silence_move_dbfs']:g} dBFS)")

def silence_moves_selftest(verbose=True):
    """(2026-12-02) silence_moves on mock amps whose knob has an 80 ms smoother: a thump at its final snap (about 600 ms after
    the move, as Rindu's Glass) FAILs, though its first 50 ms are silent (the old window); a thump only on a ramped path FAILs
    with the ramps and passes with the jump alone (the ramps are needed); a thump 20 ms after FAILs; a clean knob PASSes; a
    modelled hiss over the limit, the same at every setting, PASSes; an output still drifting 3 s after the move FAILs as not
    settled; no automation FAILs. Returns the number of failures."""
    from scipy.signal import lfilter
    global SILENCE_RAMPS_MS
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class Mock:
        def __init__(s, mode, auto=True):
            s.mode = mode; s.s = {"knobs": ["glass"], "switch_knobs": {"bright": [0, 1]}, "base": {"glass": 5, "bright": 0}, "automation": auto,
                                  "gain_knobs": ["glass"], "contexts": [{"name": "clean", "knobs": {}}]}
        def render(s, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            n = len(x); v = np.full(n, float(kn.get("glass", 5))); mv = sorted(((float(kk.split("@")[1]), float(vv)) for kk, vv in kn.items() if kk.startswith("glass@")))
            for t_, val in mv: v[int(round(t_ * sr)) // 64 * 64:] = val
            al = 1 - np.exp(-1 / (0.08 * sr)); vs = lfilter([al], [1, -(1 - al)], v - v[0]) + v[0]; y = np.zeros(n)
            if mv and s.mode in ("late", "ramp_only"):
                tgt = mv[-1][1]; i0 = int(round(mv[0][0] * sr)) // 64 * 64
                ramped = any(min(v[0], tgt) < val < max(v[0], tgt) for _, val in mv)
                if s.mode == "late" or ramped:
                    k_ = i0 + int(np.argmax(np.abs(vs[i0:] - tgt) < 1e-3 * 10)); m_ = min(n - k_, int(0.1 * sr))
                    y[k_:k_ + m_] += 0.07 * np.sin(2 * np.pi * 40 * np.arange(m_) / sr) * np.exp(-np.arange(m_) / (0.02 * sr))
            if mv and s.mode == "early":
                i0 = int(round(mv[0][0] * sr)) // 64 * 64 + int(0.02 * sr); y[i0:i0 + 480] += 0.05 * np.hanning(480)
            if s.mode == "hiss": y += np.random.default_rng(len(kn)).normal(0, 10 ** (-55 / 20), n)
            if mv and s.mode == "drift": i0 = int(round(mv[0][0] * sr)); y[i0:] += 1e-5 * np.arange(n - i0) / sr
            return np.stack([y, y], 1) if keep_channels else y
    class Pool:
        def map(s, f, it): return iter(list(map(f, it)))
    def rows(m):
        import contextlib, io
        R_ = _QuietReport()
        with contextlib.redirect_stdout(io.StringIO()): t_silence_moves(m, R_, Pool(), False)
        return {r["case"]: r for r in R_.rows}
    g = lambda r: r.get("glass (knob)", {"status": "none", "detail": str(r)[:100]})
    r = rows(Mock("late")); chk("a thump at the smoother's final snap (~600 ms) fails", g(r)["status"] == "FAIL" and "first 50 ms -" in g(r)["detail"], g(r)["detail"][:170])
    keep = SILENCE_RAMPS_MS
    try:
        SILENCE_RAMPS_MS = (0,); r0 = rows(Mock("ramp_only")); SILENCE_RAMPS_MS = keep; r1 = rows(Mock("ramp_only"))
    finally: SILENCE_RAMPS_MS = keep
    chk("a thump only on a ramped path: the jump alone misses it, the ramps catch it", g(r0)["status"] == "PASS" and g(r1)["status"] == "FAIL", f"jump only: {g(r0)['status']}; with ramps: {g(r1)['detail'][:110]}")
    r = rows(Mock("early")); chk("a thump 20 ms after fails", g(r)["status"] == "FAIL", g(r)["detail"][:110])
    r = rows(Mock("clean")); chk("a clean knob and switch pass", g(r)["status"] == "PASS" and r["bright (switch)"]["status"] == "PASS", g(r)["detail"][:110])
    r = rows(Mock("hiss")); chk("a modelled hiss at -55 dBFS, the same at every setting, passes", g(r)["status"] == "PASS", g(r)["detail"][:110])
    r = rows(Mock("drift")); chk("an output still drifting 3 s after the move fails as not settled", g(r)["status"] == "FAIL" and "not settled" in g(r)["detail"], g(r)["detail"][:130])
    r = rows(Mock("clean", auto=False)); chk("no automation fails", r.get("knob moves", {}).get("status") == "FAIL", r.get("knob moves", {}).get("detail", "no row")[:80])
    return fails

TESTS["silence_moves"] = t_silence_moves

# ---------------------------------------------------------------- knob jumps (2026-12-03)
def jump_stimuli(sr, which=None):
    """(2026-12-03, the lead: a check that depends on which chord is playing misses the next click) the knob_jumps stimuli, each
    4.5 s plus 1.5 s of silence, a 50 ms fade-in, peak 0.25 (the walk chord's): [(name, x)]. Notes carry harmonics 1-6 at 1/h^2.
    the walk chord (110, 164.8, 220 Hz sines); a low open E chord (E2 B2 E3 G#3 B3 E4); a higher voicing (A3 E4 A4 C#5 E5); a
    low E2 note; a high E5 note; the UH-20 review's chord (110, 164.8, 220, 329.6 Hz at 1, .7, .5, .3, decaying 0.35/s, 3 ms
    attack)"""
    n = int(4.5 * sr); t = np.arange(n) / sr; fade = np.minimum(1, t / 0.05)
    def notes(fs, decay=0.0, w=None):
        x = sum((w[i] if w else 1.0) * sum(np.sin(2 * np.pi * f * h * t) / h ** 2 for h in range(1, 7) if f * h < 0.45 * sr) for i, f in enumerate(fs))
        return x * np.exp(-decay * t)
    out = [("walk chord", walk_chord(sr, 0.1)[:n] / 0.25),
           ("low open E chord", notes((82.41, 123.47, 164.81, 207.65, 246.94, 329.63)) * fade),
           ("higher voicing", notes((220.0, 329.63, 440.0, 554.37, 659.26)) * fade),
           ("low E2 note", notes((82.41,)) * fade), ("high E5 note", notes((659.26,)) * fade),
           ("review chord", sum(a * np.exp(-t * 0.35) * np.sin(2 * np.pi * f * t) for f, a in ((110, 1), (164.8, .7), (220, .5), (329.6, .3))) * np.minimum(1, t / 0.003))]
    out = [(nm, np.concatenate([0.25 * x / np.abs(x).max(), np.zeros(int(1.5 * sr))])) for nm, x in out]
    return [o for o in out if which is None or o[0] in which]

# ---------------------------------------------------------------- knob_jumps netlist reference (2026-12-09)
# (2026-12-09, the lead's ruling, from Hanwell's Feedback 10 -> 0 at clean M9.5 on the low E2: +11 dB over the masked threshold, the
# circuit's own transient: a 22 dB level jump while the supply settles makes the LM3886 graze its rail clamp; ngspice bursts the same
# with the input 0.6 % hotter) knob_jumps.netlist_ref: {"provenance": {"netlist_commit", "script"}, "tol_db" (0, 3] (default 2),
# "tol_ms" (0, 5] (default 3), "jumps": {"<knob> <from> -> <to> / <context> / <stimulus>": {"<input offset dB>": {"nmr_db": x or
# null, "t_s": s, "level_db": information}}}}. A declared jump is judged only on the netlist: at every declared offset (the stimulus
# scaled by 10^(dB/20); "0" and at least one offset either side required) its burst (kj_burst: the frame with the largest click_nmr
# among the HF-click frames over the steady bound) matches the netlist's within tol_db (nmr) and tol_ms (time); a null offset must be
# burst-free in the engine too (nmr <= tol_db). tol_db: matching within 2-3 dB at three offsets shows the engine tracks the circuit across
# the knife edge (the burst's audibility moves steeply with input); tol_ms: the graze rides the E2 peaks ~12 ms apart, a burst on another
# cycle (6+ ms) is other dynamics. Undeclared jumps: the generic rules; without the field rows are bit-identical
KJ_TOL_DB = (2.0, 3.0); KJ_TOL_MS = (3.0, 5.0)   # (default, cap)
KJ_FIELDS = ("provenance", "tol_db", "tol_ms", "jumps")
KJ_OFF_FIELDS = ("nmr_db", "t_s", "level_db", "input_factor", "over_steady_db", "verdict", "top")   # (the last four are read only as diagnostics; input_factor is checked against the dB key)

def kj_netlist_cfg(spec, ends=None, ctx_names=None, stim_names=None):
    """(2026-12-09) (cfg or None, errors, not-covered texts): cfg {"tol_db", "tol_ms", "prov", "jumps": {key: {offset dB: value or None}}};
    a refused declaration (errors) leaves every jump generic; a jump without "0" or an offset either side is [not covered] and generic"""
    kj = spec.get("knob_jumps") or {}; nr = kj.get("netlist_ref") if isinstance(kj, dict) else None
    if nr is None: return None, [], []
    E = []; NC = []; AN = []
    if not isinstance(nr, dict): return None, ["knob_jumps.netlist_ref must be an object"], []
    xf = sorted(set(nr) - set(KJ_FIELDS))
    if xf: E.append(f"knob_jumps.netlist_ref has fields the suite doesn't read: {xf} (it reads {', '.join(KJ_FIELDS)})")
    pv = nr.get("provenance")
    if not (isinstance(pv, dict) and all(isinstance(pv.get(f), str) and pv.get(f).strip() for f in ("netlist_commit", "script"))): E.append("provenance needs netlist_commit and script")
    def tol(f, dc):
        v = nr.get(f, dc[0])
        try: v = float(v)
        except (TypeError, ValueError): v = float("nan")
        if not (np.isfinite(v) and 0 < v <= dc[1]): E.append(f"{f} {nr.get(f)!r} must be over 0 and at most {dc[1]:g}")
        return v
    tdb, tms = tol("tol_db", KJ_TOL_DB), tol("tol_ms", KJ_TOL_MS)
    jumps = nr.get("jumps"); out = {}
    if not (isinstance(jumps, dict) and jumps): E.append("jumps must be a non-empty object"); jumps = {}
    for key, offs in jumps.items():
        parts = [q.strip() for q in str(key).split(" / ")]
        mv = parts[0].split() if parts else []
        if len(parts) != 3 or len(mv) != 4 or mv[2] != "->": E.append(f"jump {key!r}: not '<knob> <from> -> <to> / <context> / <stimulus>'"); continue
        try: a_, b_ = float(mv[1]), float(mv[3])
        except ValueError: E.append(f"jump {key!r}: from/to are not numbers"); continue
        if ends is not None and (mv[0] not in ends or {a_, b_} != {float(ends[mv[0]][0]), float(ends[mv[0]][1])}): E.append(f"jump {key!r}: {mv[0]} is not a jumped knob or {a_:g}/{b_:g} are not its ends"); continue
        if ctx_names is not None and parts[1] not in ctx_names: E.append(f"jump {key!r}: unknown context {parts[1]!r}"); continue
        if stim_names is not None and parts[2] not in stim_names: E.append(f"jump {key!r}: unknown stimulus {parts[2]!r}"); continue
        if not (isinstance(offs, dict) and offs): E.append(f"jump {key!r}: needs {{input offset dB: {{nmr_db, t_s}}}}"); continue
        o2 = {}
        for ok_, v in offs.items():
            try: od = float(ok_)
            except ValueError: E.append(f"jump {key!r}: offset {ok_!r} is not a number (dB)"); continue
            if not (isinstance(v, dict) and "nmr_db" in v): E.append(f"jump {key!r} @ {ok_}: needs nmr_db (a number, or null for no audible burst)"); continue
            xo_ = sorted(set(v) - set(KJ_OFF_FIELDS))
            if xo_: E.append(f"jump {key!r} @ {ok_}: fields the suite doesn't read: {xo_} (it reads {', '.join(KJ_OFF_FIELDS)})"); continue
            if "input_factor" in v:   # (offsets are keyed in dB; a factor key such as "0.99" or "1" would be read as dB)
                try: fx_ = float(v["input_factor"])
                except (TypeError, ValueError): fx_ = float("nan")
                if not (np.isfinite(fx_) and fx_ > 0 and abs(10 ** (od / 20) / fx_ - 1) <= 5e-4):
                    E.append(f"jump {key!r} @ {ok_}: input_factor {v['input_factor']!r} is not 10^({od:g}/20) = {10 ** (od / 20):.5f} (offset keys are input dB, not factors)"); continue
            if v["nmr_db"] is None: o2[od] = None; continue
            try: n_, t_ = float(v["nmr_db"]), float(v.get("t_s"))
            except (TypeError, ValueError): E.append(f"jump {key!r} @ {ok_}: nmr_db and t_s must be numbers"); continue
            if not (np.isfinite(n_) and np.isfinite(t_)): E.append(f"jump {key!r} @ {ok_}: not finite"); continue
            o2[od] = (n_, t_) if n_ > 0 else None   # (a frame under its masked threshold is no audible burst, as kj_burst reads the engine)
        if 0.0 not in o2 or not any(o_ < 0 for o_ in o2) or not any(o_ > 0 for o_ in o2):
            NC.append(f"{key}: needs the nominal offset \"0\" and at least one offset either side (has {', '.join(f'{o_:+g}' for o_ in sorted(o2))}): judged by the generic rules"); continue
        if all(v_ is None for v_ in o2.values()):   # (the circuit has no audible burst here: the generic rules, which allow none, are the stricter test)
            AN.append(f"{key}: the netlist has no audible burst at any offset ({', '.join(f'{o_:+g}' for o_ in sorted(o2))} dB), so the jump is judged by the generic rules"); continue
        out[(mv[0], a_, b_, parts[1], parts[2])] = o2
    seen = {}
    for (k_, a_, b_, cn, sn), o2 in out.items():   # (no reuse: one jump's values copied to another context)
        sig = (k_, a_, b_, sn, json.dumps(sorted((o_, v) for o_, v in o2.items()), default=str))
        if sig in seen and seen[sig] != cn: E.append(f"{k_} {a_:g} -> {b_:g} / {sn}: identical netlist values at {seen[sig]!r} and {cn!r} (each context needs its own run)")
        seen[sig] = cn
    if E: return None, E, NC
    return {"tol_db": tdb, "tol_ms": tms, "prov": f"netlist {pv['netlist_commit']}, {pv['script']}", "jumps": out, "all_null": AN}, [], NC

def kj_burst(y, sr, steady):
    """(2026-12-09) a jump render's burst, as knob_jumps reads it: among walk_hf_clicks' frames (no floor) over the steady bound by
    more than walk_hf_steady_margin_db, the one with the largest click_nmr; (nmr dB, time s, dB re the note), or None (none audible)"""
    mg = LIMITS["walk_hf_steady_margin_db"]; best = None
    for c in walk_hf_clicks(y, sr, floor=-300.0):
        bd, _ = steady(c[0], "default")
        if c[3] - bd <= mg: continue
        nmr, _ = click_nmr(y, sr, c[0])
        if nmr > 0 and (best is None or nmr > best[0]): best = (float(nmr), float(c[0]), float(c[2]))
    return best

def t_knob_jumps(amp, R, pool, quick):
    """(2026-12-03, the lead, from the UH-20's independent review: tone-knob jumps at clean clicked at -34, -46.6 and -50.6 dB
    re the note, Presence, Bass and Middle, and the random clicks and walks never hit them) every knob and switch jumps across
    its whole range, both ways, while each jump_stimuli stimulus plays (48 kHz, 1.5 s in; ci and quick: the review chord and the
    low E2 note), in every context (ci and quick: the first and the last); any stimulus clicking FAILs; judged as a walk's clicks: the HF click metric, the steady bound of the settings passed through (ruling 6B), and
    under the fixed floor the masked-audibility rule. Needs spec automation."""
    if not amp.s.get("automation"):
        R.check("knob_jumps", "knob moves", False, "[not covered] the renderer takes no knob moves (spec automation)"); return
    sw = amp.s.get("switch_knobs", {}); fx = set(amp.s.get("fx_knobs", [])) | set(amp.s.get("stability_knobs", []))
    ks = [k for k in all_knobs(amp) if k not in fx] + [k for k in sw if k not in fx and k not in all_knobs(amp)]
    cl = ctx_list(amp); cl = [cl[0], cl[-1]] if (quick or TIER["name"] == "ci") and len(cl) > 1 else cl
    fx_off = {f: 0 for f in amp.s.get("fx_knobs", [])}; sr = 48000; t0 = 1.5
    stims = jump_stimuli(sr, ("review chord", "low E2 note") if (quick or TIER["name"] == "ci") else None)
    def ends(k): return (sw[k][0], sw[k][-1]) if k in sw else tuple(amp.s.get("knob_ranges", {}).get(k, [0, 10]))
    print(f"knob_jumps: {len(ks)} knobs and switches jumped end to end, both ways, in {len(cl)} context(s), on {len(stims)} stimuli ({', '.join(n_ for n_, _ in stims)})")
    jobs = [(ci, k, d, si) for ci in range(len(cl)) for k in ks for d in (0, 1) for si in range(len(stims))]
    # (2026-12-09) knob_jumps.netlist_ref: the declared jumps judged on the amp's own netlist (kj_netlist_cfg), at their input offsets
    kjr, kjE, kjNC = kj_netlist_cfg(amp.s, {k: ends(k) for k in ks}, [n_ for n_, _ in ctx_list(amp)], [n_ for n_, _ in jump_stimuli(sr)])
    if kjE: R.check("knob_jumps", "netlist_ref", False, "; ".join(kjE[:4]) + (f" (+{len(kjE) - 4} more)" if len(kjE) > 4 else "") + ": refused, every jump judged by the generic rules")
    for t_ in (kjr or {}).get("all_null", []): R.check("knob_jumps", "netlist_ref", True, f"[netlist reference; {kjr['prov']}] " + t_)
    for t_ in kjNC: R.check("knob_jumps", "netlist_ref (not covered)", False, "[not covered] " + t_ + " (WARN; FAIL under --strict)", warn_only=not STRICT["on"])
    def kjkey(j):
        ci, k, d, si = j; lo, hi = ends(k); a, b = (lo, hi) if d == 0 else (hi, lo)
        return (k, float(a), float(b), cl[ci][0], stims[si][0]) if kjr else None
    kjd = {j: kjr["jumps"][kjkey(j)] for j in jobs if kjr and kjkey(j) in kjr["jumps"]}
    def run(j):
        ci, k, d, si = j; x = stims[si][1]; lo, hi = ends(k); a, b = (lo, hi) if d == 0 else (hi, lo); mv = {k: a, f"{k}@{t0}": b}; base = dict(cl[ci][1], **fx_off)
        if j in kjd:   # (declared: the burst at every declared offset, per channel, against the netlist's)
            pr = []; notes = []; got = []
            for od in sorted(kjd[j]):
                xo = x * 10 ** (od / 20); y = amp.render(xo, dict(base, **mv), sr=sr, keep_channels=True); nv = kjd[j][od]
                for c in range(y.shape[1]):
                    if c and np.allclose(y[:, c], y[:, 0]): break
                    e_ = kj_burst(y[:, c], sr, walk_steady_bound(amp, xo, sr, base, {k: a, f"{k}@0.0": a, f"{k}@{t0}": b}, c))
                    etx = f"{e_[0]:+.1f} dB at {e_[1]:.4f} s" if e_ else "none"; ntx = f"{nv[0]:+.1f} dB at {nv[1]:.4f} s" if nv else "none"
                    if nv is None: ok_ = e_ is None or e_[0] <= kjr["tol_db"]
                    else: ok_ = e_ is not None and abs(e_[0] - nv[0]) <= kjr["tol_db"] + 1e-9 and abs(e_[1] - nv[1]) * 1000 <= kjr["tol_ms"] + 1e-9
                    (got if ok_ else pr).append(f"ch{c + 1} input {od:+g} dB: engine {etx}, netlist {ntx}" + ("" if ok_ else " (no match)"))
            if pr: pr = [f"[netlist reference, ±{kjr['tol_db']:g} dB / ±{kjr['tol_ms']:g} ms; {kjr['prov']}] burst does not track the netlist: " + "; ".join(pr[:3]) + (f" (+{len(pr) - 3} more)" if len(pr) > 3 else "")]
            else: notes.append((0.0, f"[netlist reference, ±{kjr['tol_db']:g} dB / ±{kjr['tol_ms']:g} ms; {kjr['prov']}] the circuit's own burst, matched: " + "; ".join(got)))
            return j, pr, notes
        y = amp.render(x, dict(base, **mv), sr=sr, keep_channels=True); pr = []; notes = []
        for c in range(y.shape[1]):
            if c and np.allclose(y[:, c], y[:, 0]): break
            pr += [f"ch{c + 1} " + m_ for m_ in walk_click_problems(y[:, c], y[:, c], sr, None, {f"{k}@{t0}": b}, steady=walk_steady_bound(amp, x, sr, base, {k: a, f"{k}@0.0": a, f"{k}@{t0}": b}, c), notes=notes)]
        return j, pr, notes
    res = list(pool.map(run, jobs))
    for k in ks:
        lo, hi = ends(k); bad = [(cl[ci][0], d, stims[si][0], p_) for (ci, k_, d, si), pr, _ in res if k_ == k for p_ in pr]
        nn = sum(len(n_) for (ci, k_, d, si), _, n_ in res if k_ == k and (ci, k_, d, si) not in kjd)
        kjm = [f"{(f'{lo:g} -> {hi:g}' if d == 0 else f'{hi:g} -> {lo:g}')} ({cl[ci][0]}, {stims[si][0]}): {n_[0][1]}" for (ci, k_, d, si), pr_, n_ in res if k_ == k and (ci, k_, d, si) in kjd and not pr_ and n_]
        R.check("knob_jumps", f"{k} ({'switch' if k in sw else 'knob'})", not bad, ("; ".join(f"{(f'{lo:g} -> {hi:g}' if d == 0 else f'{hi:g} -> {lo:g}')} ({cn}, {sn}): {p_}" for cn, d, sn, p_ in bad[:2]) + (f" (+{len(bad) - 2} more)" if len(bad) > 2 else "")) if bad else
                f"{2 * len(cl) * len(stims)} jumps click-free on {len(stims)} stimuli" + (f" ({nn} HF burst(s) within the steady HF of the settings passed through)" if nn else "") + ("; " + "; ".join(kjm) if kjm else ""))

def knob_jumps_selftest(verbose=True):
    """(2026-12-03) the UH-20 review's tone-knob jump clicks at clean, as mock clicks on a clean chord at the jump: -34 dB re the
    note (over the fixed floor), -46.6 and -50.6 (under it, audible in the clean chord's quiet HF) all FAIL; the same knob
    jumping with no click passes. Returns the number of failures."""
    import contextlib, io
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class JMock:
        def __init__(s_, click_db): s_.click_db = click_db; s_.s = {"knobs": ["presence"], "gain_knobs": ["presence"], "base": {"presence": 5}, "fixed": {}, "automation": True, "contexts": [{"name": "clean", "knobs": {}}]}
        def render(s_, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            x = np.asarray(x, float); y = x * (0.9 + 0.02 * float(kn.get("presence", 5)))
            mv = [float(k_.split("@")[1]) for k_ in kn if k_.startswith("presence@") and float(k_.split("@")[1]) > 0]
            if mv and s_.click_db is not None:
                i = int(round(mv[0] * sr)); n = int(0.002 * sr); note = np.mean(x[int(0.5 * sr):int(3.05 * sr)] ** 2)
                b = np.hanning(n) * np.sin(2 * np.pi * 7000 * np.arange(n) / sr); y[i:i + n] += b * np.sqrt(note * 10 ** (self_db(s_.click_db) / 10) / np.mean(b ** 2))
            return np.stack([y, y], 1) if keep_channels else y
    self_db = lambda v: v
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    out = {}
    for cd in (-34.0, -46.6, -50.6, None):
        R_ = _QuietReport()
        with contextlib.redirect_stdout(io.StringIO()): t_knob_jumps(JMock(cd), R_, Pool(), False)
        out[cd] = {r["case"]: r for r in R_.rows}["presence (knob)"]
    chk("the review's jump clicks at clean FAIL (-34 over the floor; -46.6 and -50.6 under it, audible)", all(out[c]["status"] == "FAIL" for c in (-34.0, -46.6, -50.6)),
        " | ".join(f"{c}: {out[c]['status']} {out[c]['detail'][:70]}" for c in (-34.0, -46.6, -50.6)))
    chk("the same jump without a click passes", out[None]["status"] == "PASS", out[None]["detail"][:100])
    return fails

def kj_netlist_selftest(verbose=True, old_suite=None):
    """(2026-12-09) knob_jumps.netlist_ref on a mock whose Feedback 10 -> 0 bursts at a clamp knife edge (a 2 ms 7 kHz burst 12 ms
    after the move, its size growing with the input's peak over the edge: none 1 % under it): (a) undeclared, the burst FAILs (generic);
    (b) declared with the netlist's own values (measured on the same circuit) at -1 %, 0, +1 %: PASS, tagged; (c) an engine whose
    edge sits 2 % lower bursts at -1 % where the netlist has none: FAIL; (d) the netlist's burst 6 ms later: FAIL (another cycle);
    (e) 3 dB off: FAIL; (f) a jump without offsets either side: [not covered] (WARN, FAIL under --strict), judged generically;
    (g) refusals (no provenance, tol over its cap, an unknown context, a bad jump key, reuse across contexts); (h) without the field, the
    rows are bit-identical to the previous suite"""
    import contextlib, io, importlib.util
    res = []
    def chk(n, ok, d): res.append(bool(ok)); print(f"  {'PASS' if ok else 'FAIL'}  {n}: {str(d)[:300]}") if verbose else None
    class KMock:
        def __init__(s_, edge=0.25 * 0.995, kj=None):
            s_.edge = edge; s_.s = {"knobs": ["feedback", "master"], "gain_knobs": ["feedback"], "base": {"feedback": 5, "master": 5}, "fixed": {}, "automation": True,
                                    "contexts": [{"name": "clean M9.5", "knobs": {"master": 9.5}}, {"name": "lead", "knobs": {"master": 4}}]}
            if kj is not None: s_.s["knob_jumps"] = kj
        def render(s_, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            x = np.asarray(x, float); y = x * 0.8
            fb0 = float(kn.get("feedback", 5)); mv = [(float(k_.split("@")[1]), float(v)) for k_, v in kn.items() if k_.startswith("feedback@") and float(k_.split("@")[1]) > 0]
            if mv and fb0 == 10 and mv[0][1] == 0 and float(kn.get("master", 5)) >= 9:   # (the clean M9.5 context only)
                pk = float(np.abs(x).max()); over = (pk - s_.edge) / s_.edge
                if over > 0:
                    i = int(round((mv[0][0] + 0.012) * sr)); n = int(0.002 * sr); note = np.mean(y[int(0.5 * sr):int(3.05 * sr)] ** 2)
                    b = np.hanning(n) * np.sin(2 * np.pi * 7000 * np.arange(n) / sr); lv = -52.0 + 20 * np.log10(min(1.0, over / 0.01))
                    y[i:i + n] += b * np.sqrt(note * 10 ** (lv / 10) / np.mean(b ** 2))
            return np.stack([y, y], 1) if keep_channels else y
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    def run(m, strict=False, mod=None):
        R_ = _QuietReport(); st0 = STRICT["on"]; STRICT["on"] = strict
        try:
            with contextlib.redirect_stdout(io.StringIO()): (mod or sys.modules[__name__]).t_knob_jumps(m, R_, Pool(), True)
        finally: STRICT["on"] = st0
        return R_.rows
    row = lambda rows, c: next((r for r in rows if r["case"] == c), None)
    key = "feedback 10 -> 0 / clean M9.5 / low E2 note"; offs = (-0.086, 0.0, 0.086)
    keyc = "feedback 10 -> 0 / clean M9.5 / review chord"
    def netlist_vals(m, stim="low E2 note"):   # the "netlist": the same circuit, measured as kj_burst does
        x = dict(jump_stimuli(48000, (stim,)))[stim]; out = {}
        for od in offs:
            xo = x * 10 ** (od / 20); kn = {"master": 9.5, "feedback": 10, "feedback@1.5": 0}; y = m.render(xo, kn, sr=48000)
            e_ = kj_burst(y, 48000, walk_steady_bound(m, xo, 48000, {"master": 9.5}, {"feedback": 10, "feedback@0.0": 10, "feedback@1.5": 0}, 0))
            out[f"{od:g}"] = {"nmr_db": None} if e_ is None else {"nmr_db": round(e_[0], 2), "t_s": round(e_[1], 4), "level_db": round(e_[2], 1)}
        return out
    prov = {"netlist_commit": "abc1234", "script": "hardware/verify/jump_burst.py"}
    nv = netlist_vals(KMock()); nvc = netlist_vals(KMock(), "review chord")   # (the review chord bursts too: declared alongside, unchanged in every case)
    decl = lambda vals, **kw: dict({"netlist_ref": dict({"provenance": prov, "jumps": {key: vals, keyc: nvc}}, **kw)})
    r_u = run(KMock()); fu = row(r_u, "feedback (knob)")
    chk("(a) undeclared: the clamp burst FAILs (generic)", fu and fu["status"] == "FAIL", (fu or {}).get("detail", "no row")[:160] + f" | netlist values {nv}")
    r_d = run(KMock(kj=decl(nv))); fd = row(r_d, "feedback (knob)")
    chk("(b) declared with the netlist's own values at -1 %, 0, +1 %: PASS, tagged", nv["-0.086"]["nmr_db"] is None and nv["0"]["nmr_db"] is not None and fd and fd["status"] == "PASS" and "[netlist reference" in fd["detail"], (fd or {}).get("detail", "no row")[:240])
    r_c = run(KMock(edge=0.25 * 0.975, kj=decl(nv))); fc = row(r_c, "feedback (knob)")
    chk("(c) an engine whose edge is 2 % lower bursts at -1 % where the netlist has none: FAIL", fc and fc["status"] == "FAIL" and "input -0.086 dB" in fc["detail"], (fc or {}).get("detail", "no row")[:240])
    late = {k_: (dict(v, t_s=v["t_s"] + 0.006) if v.get("nmr_db") is not None else v) for k_, v in nv.items()}; fl_ = row(run(KMock(kj=decl(late))), "feedback (knob)")
    chk("(d) the netlist's burst 6 ms later: FAIL (another cycle)", fl_ and fl_["status"] == "FAIL", (fl_ or {}).get("detail", "no row")[:200])
    off3 = {k_: (dict(v, nmr_db=v["nmr_db"] + 3.0) if v.get("nmr_db") is not None else v) for k_, v in nv.items()}; f3 = row(run(KMock(kj=decl(off3))), "feedback (knob)")
    chk("(e) 3 dB off (tol 2): FAIL", f3 and f3["status"] == "FAIL", (f3 or {}).get("detail", "no row")[:200])
    one = {"0": nv["0"], "0.086": nv["0.086"]}; rw = run(KMock(kj=decl(one))); rs = run(KMock(kj=decl(one)), strict=True)
    nc = row(rw, "netlist_ref (not covered)"); ncs = row(rs, "netlist_ref (not covered)"); fg = row(rw, "feedback (knob)")
    chk("(f) a jump without an offset below nominal: [not covered] (WARN; FAIL under --strict), judged generically (FAIL)", nc and nc["status"] == "WARN" and ncs and ncs["status"] == "FAIL" and fg and fg["status"] == "FAIL", (nc or {}).get("detail", "no row")[:160])
    bad = {"no provenance": {"netlist_ref": {"jumps": {key: nv}}}, "tol_db 4": decl(nv, tol_db=4.0), "tol_ms 6": decl(nv, tol_ms=6.0),
           "unknown context": {"netlist_ref": {"provenance": prov, "jumps": {"feedback 10 -> 0 / nowhere / low E2 note": nv}}},
           "bad key": {"netlist_ref": {"provenance": prov, "jumps": {"feedback 10 to 0 / clean M9.5 / low E2 note": nv}}},
           "not the ends": {"netlist_ref": {"provenance": prov, "jumps": {"feedback 7 -> 0 / clean M9.5 / low E2 note": nv}}},
           "reused": {"netlist_ref": {"provenance": prov, "jumps": {key: nv, "feedback 10 -> 0 / lead / low E2 note": nv}}},
           "factor keys": {"netlist_ref": {"provenance": prov, "jumps": {key: {("%g" % 10 ** (float(k_) / 20)): dict(v, input_factor=10 ** (float(k_) / 20)) for k_, v in nv.items()}}}},
           "unread field": {"netlist_ref": {"provenance": prov, "jumps": {key: {k_: dict(v, nmr=1.0) for k_, v in nv.items()}}}},
           "unread top field": decl(nv, offsets_unit="dB")}
    bad["reused"]["netlist_ref"]["jumps"] = {key: nv, "feedback 10 -> 0 / lead / low E2 note": nv}
    rf = {w: kj_netlist_cfg(KMock(kj=v).s, {"feedback": (0, 10), "master": (0, 10)}, ["clean M9.5", "lead"], [n_ for n_, _ in jump_stimuli(48000)])[1] for w, v in bad.items()}
    rr = row(run(KMock(kj=bad["tol_db 4"])), "netlist_ref")
    diag = decl({k_: dict(v, input_factor=10 ** (float(k_) / 20), over_steady_db=1.0, verdict="ok", top=[]) for k_, v in nv.items()})
    cfg_d, err_d, _ = kj_netlist_cfg(KMock(kj=diag).s, {"feedback": (0, 10), "master": (0, 10)}, ["clean M9.5", "lead"], [n_ for n_, _ in jump_stimuli(48000)])
    sub = {"-0.086": {"nmr_db": -16.4, "t_s": 1.5}, "0": {"nmr_db": -16.5, "t_s": 1.5}, "0.086": {"nmr_db": None}}
    mix = dict(nv, **{"-0.086": {"nmr_db": -13.0, "t_s": 1.5}})
    ca_, ea_, _ = kj_netlist_cfg(KMock(kj=decl(sub)).s, {"feedback": (0, 10), "master": (0, 10)}, ["clean M9.5", "lead"], [n_ for n_, _ in jump_stimuli(48000)])
    cm_, em_, _ = kj_netlist_cfg(KMock(kj=decl(mix)).s, {"feedback": (0, 10), "master": (0, 10)}, ["clean M9.5", "lead"], [n_ for n_, _ in jump_stimuli(48000)])
    jk_ = ("feedback", 10.0, 0.0, "clean M9.5", "low E2 note")
    ra_ = run(KMock(kj=decl(sub))); fa_ = row(ra_, "feedback (knob)"); na_ = [r_ for r_ in ra_ if r_.get("case") == "netlist_ref" and "no audible burst" in r_.get("detail", "")]
    chk("(j) nmr <= 0 is no burst: a sub-threshold offset reads as null; an all-sub-threshold jump is judged generically (FAIL here) with a note", not ea_ and not em_ and ca_ and jk_ not in ca_["jumps"] and ca_["all_null"]
        and cm_ and cm_["jumps"][jk_][-0.086] is None and fa_ and fa_["status"] == "FAIL" and "[netlist reference" not in fa_["detail"] and na_ and na_[0]["status"] == "PASS",
        f"all_null {(ca_ or {}).get('all_null')}; generic row {(fa_ or {}).get('status')}")
    chk("(i) the diagnostic fields (input_factor matching the dB key, over_steady_db, verdict, top) are accepted", cfg_d is not None and not err_d, "; ".join(err_d)[:200] or "accepted")
    chk("(g) refusals: each bad declaration refused (declaration row FAILs, the jumps generic)", all(rf.values()) and rr and rr["status"] == "FAIL", ", ".join(f"{w} {'refused' if v else 'ACCEPTED'}" for w, v in rf.items()))
    old_suite = old_suite or os.path.join(os.path.dirname(os.path.abspath(__file__)), "work", "suite_versions", "amp_sanity_d0a15b5a.py")
    if not os.path.exists(old_suite): chk("(h) bit-identical without the field", False, f"[not covered] the previous suite {old_suite} is not here")
    else:
        sp = importlib.util.spec_from_file_location("_kj_old", old_suite); OM = importlib.util.module_from_spec(sp); sp.loader.exec_module(OM)
        ro = run(KMock(), mod=OM); chk("(h) without the field: knob_jumps rows bit-identical to the previous suite", ro == r_u, f"identical {ro == r_u} ({len(r_u)} rows)")
    n = sum(1 for r in res if not r)
    if verbose: print(f"knob_jumps netlist_ref self-test: {len(res) - n} of {len(res)} pass")
    return n

TESTS["knob_jumps"] = t_knob_jumps

# ---------------------------------------------------------------- clip_wide (2026-12-03)
# (2026-12-03, the lead, from the UH-20's independent review: clip_character passed while Clip broke Clay's spec off its own
# contexts: at crunch Middle 0 went ~10 dB dirtier at Clip 10 (-1.85 LU) and Treble/Presence/Bass 10 the reverse way; at
# Master 3 the lead was +3.1 LU; a sustained 196 Hz note's THD -19 -> -10; through the speaker path -9 to -13 dB (the makeup
# only in the jacks); the asymmetry step missing or reversed in some contexts) Clay's Clip spec, everywhere it applies:
#   contexts   the crunch and lead contexts (contexts[].role) with each tone knob (knob_class tone) at 0 and at 10; the same
#              with the level knob (clip_character.wide_low_knob, else the first knob_class level, else level_knobs[0]) at
#              clip_character.wide_low_master (3);
#              the lead context with its gain knob at 5 (mid gain); the hot context (contexts[].role "hot"; its level knob at
#              clip_character.wide_hot_master when set, e.g. Rindu's 10, the power section driven); a role's gain knob is clip_character.wide_gain_knobs[role]
#              (e.g. the UH-20's {"crunch": "volume", "lead": "drive"}), else clip_character.gain_knob
#   stimuli    Clay's loudness DIs (clip_character.loudness_dis, 8 s each; the synthetic DI where there are none, a WARN), the
#              first of them 12 dB down (soft picking: a makeup ahead of the power section must not push soft notes into breakup;
#              judged on loudness only, cab on and off: its pdl change is information, 2026-12-03 rule change),
#              sustained 110 and 196 Hz notes, the held chord
#   outputs    what the user hears: the cab output (cab on), and each overlay in clip_character.heard_outputs (e.g.
#              [{"output": 1}] for the speaker jack); loudness is judged on every one
#   rules      Clip 0 -> 10: (1) loudness within clip_character.max_lu (BS.1770) on the DIs and the chord, every output;
#              (2) apparent distortion held (clip_wide_pdl_verdict): the mean pdl change over the judged stimuli within max(their
#              mean one-gain-unit window, 0.2 dB, Clay's JND), and each stimulus within max(its window, 0.4 dB, just under his
#              "clearly different"); the window is the change from gain - 0.5 to gain + 0.5 at Clip 0, as clip_character's;
#              the notes' THD is reported, since the asymmetry step itself adds H2; (3) the kind shifts: each note's H2
#              share (H2 over H2-H10) rises by at least clip_wide_h2_rise_db
LIMITS.update({"clip_wide_asym_margin_db": None})   # (2026-12-03, ruled) the counterfactual asymmetry margin M: the even-order share at Clip 10 over the same
                                                     # amp with its LED strings symmetric (clip_character.symmetric_arg); None until set from the must-catch
                                                     # cases (the UH-20's old cancelling orientation, each amp made symmetric): reported, a WARN, not judged

# (2026-12-03) the held guitar notes clip_wide judges by default: single picks, steady pitch, natural decay, cut by the UH-20
# builder from Clay's published puzzle lead DI (YIN pitch within 60 cents, no new attack after 80 ms; their finder is
# handoffs/uh20-helpers/round13/heldnotes.py). clip_character.held_notes overrides: [{"path", "start_s", "seconds", "f0", "name"}]
HELD_NOTES_DEFAULT = [{"path": "~/Documents/REAPER Media/studio-tools/web-recordings/the-puzzle-remains-lead.wav", "start_s": 37.40, "seconds": 1.3, "f0": 82.6, "name": "held low note E2"},
                      {"path": "~/Documents/REAPER Media/studio-tools/web-recordings/the-puzzle-remains-lead.wav", "start_s": 77.46, "seconds": 1.5, "f0": 139.0, "name": "held mid note C#3"}]

def clip_held_notes(cc):
    """[(name, x, f0)] for clip_character.held_notes (default HELD_NOTES_DEFAULT), each with a 5 ms fade in and a 50 ms fade out;
    [] when a DI is missing (CI: Clay's DIs are private, so the H2 rule is a WARN there)"""
    out = []
    for e in cc.get("held_notes", HELD_NOTES_DEFAULT):
        x, path = load_real_di(e["path"], start_s=float(e["start_s"]), seconds=float(e["seconds"]))
        if x is None: return []
        x = np.array(x, float); n1, n2 = int(0.005 * SR), int(0.05 * SR); x[:n1] *= np.linspace(0, 1, n1); x[-n2:] *= np.linspace(1, 0, n2)
        out.append((f"{e.get('name', 'held note')} {float(e['f0']):g} Hz", x, float(e["f0"])))
    return out

def even_share_db(yp, yn, yl, sr=SR):
    """(2026-12-03) the even-order share of the distortion an amp adds to any signal: render it (yp) and its polarity-flipped input
    (yn, the raw render of -x); even-order products don't flip, odd ones do: even = (yp + yn) / 2, odd distortion = (yp - yn) / 2 - yl (yl the linear-
    level copy). 10 log10(even / (even + odd)) in dB. On a real note, odd-order intermodulation between its own harmonics lands
    on 2 f0 too, so the H2 bin is no measure of asymmetry there; polarity separates the orders exactly for any input"""
    yp, yn, yl = (np.asarray(v, float) for v in (yp, yn, yl)); n = min(len(yp), len(yn), len(yl))
    from scipy.signal import butter, sosfilt
    hp = butter(4, 20, "hp", fs=sr, output="sos")   # (2026-12-03, the lead) DC and sub-audio out of both parts: a bias offset is not even-order distortion
    e = sosfilt(hp, (yp[:n] + yn[:n]) / 2); o = sosfilt(hp, (yp[:n] - yn[:n]) / 2 - yl[:n]); E, O = float(np.sum(e ** 2)), float(np.sum(o ** 2))
    return float(10 * np.log10(E / max(E + O, 1e-300) + 1e-30))

def note_h2_share(y, f0, sr=SR, yl=None):
    """H2 over H2-H10 (dB) of a held note, harmonic bins within 2 % of h x f0 over its first second after 100 ms, and the THD (dB).
    With yl (the same setting fed the input 40 dB down, scaled back up): of the distortion the amp adds, y - yl, not of the output
    (a real note brings its own strong H2, which would hide the step)"""
    v = np.asarray(y, float) if yl is None else np.asarray(y, float) - np.asarray(yl, float)[:len(y)]
    seg = v[int(0.1 * sr):int(1.1 * sr)]; F = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))) ** 2; fr = np.fft.rfftfreq(len(seg), 1 / sr)
    H = [F[np.abs(fr - h * f0) < 0.02 * h * f0].sum() for h in range(1, 11)]
    return float(10 * np.log10(H[1] / max(sum(H[1:10]), 1e-30) + 1e-30)), float(10 * np.log10(sum(H[1:10]) / max(H[0], 1e-30) + 1e-30))

def clip_wide_contexts(amp, cc):
    rl = {c.get("role"): c for c in amp.s.get("contexts", []) if c.get("role")}
    g = cc.get("gain_knob", amp.s["gain_knobs"][0]); ks = amp.s.get("quarter_knobs") or amp.s["knobs"]
    # (2026-12-03, the UH-20 builder) the low-master knob: clip_character.wide_low_knob, else the first knob_class "level" knob, else
    # level_knobs[0] (on the UH-20 that list is the cliff-LU exemption list, volume first: not the master)
    tones = [k for k in ks if knob_class(amp, k) == "tone"]
    lv = cc.get("wide_low_knob") or ([k for k in ks if knob_class(amp, k) == "level"] + list(amp.s.get("level_knobs") or []) + [None])[0]
    out = []; gk = lambda role: (rl.get(role) or {}).get("gain_knob") or cc.get("wide_gain_knobs", {}).get(role, g)   # (2026-12-03, the UH-20 builder: its lead's gain is Drive; 2026-12-08: a role context may declare its own gain_knob, as clip_character's contexts do)
    for role in ("crunch", "lead"):
        c = rl.get(role)
        if not c: continue
        for tk in tones:
            for v in (0, 10): out.append((f"{c['name']}, {tk} {v}", dict(c["knobs"], **{tk: v}), gk(role)))
        if lv: out.append((f"{c['name']}, {lv} {cc.get('wide_low_master', 3):g}", dict(c["knobs"], **{lv: cc.get("wide_low_master", 3)}), gk(role)))
    if rl.get("lead"): out.append((f"{rl['lead']['name']}, {gk('lead')} 5", dict(rl["lead"]["knobs"], **{gk("lead"): 5}), gk("lead")))
    # (2026-12-03, the lead via the Rindu builder: a pre-power makeup lifted Clip's compressed soft notes into a breaking-up power
    # stage, 3.4 dB dirtier at Clip 5 at Volume 10 / Master 10) the hot context too, where the power section is in the loop
    if rl.get("hot"):
        hk = dict(rl["hot"]["knobs"]); hn = rl["hot"]["name"]
        if cc.get("wide_hot_master") is not None and lv:   # (2026-12-03, the Rindu builder) the hot context at this Master (the power section driven)
            hk[lv] = cc["wide_hot_master"]; hn += f", {lv} {cc['wide_hot_master']:g}"
        out.append((hn, hk, gk("hot") if ("hot" in cc.get("wide_gain_knobs", {}) or rl["hot"].get("gain_knob")) else gk("lead")))
    return out, g, [r for r in ("crunch", "lead") if r not in rl]

LIMITS.update({"clip_wide_pdl_jnd_db": 0.2,     # (2026-12-03, ruled) the mean's floor: Clay separated 0.18 dB of pdl, 2 of 2 (Hanwell B1, Gain 6)
               "clip_wide_pdl_clear_db": 0.4})  # ... each stimulus's floor: just under the 0.47 dB he called "by far / significantly" different

def clip_wide_pdl_verdict(pd, gk="gain"):
    """(2026-12-03, the lead's ruling) Clay's spec holds the AMOUNT of distortion while the KIND changes, and some stimulus-to-
    stimulus difference between the clipping kinds is the character change itself: (1) the mean pdl change over the judged
    stimuli within max(their mean one-gain-unit window, clip_wide_pdl_jnd_db); (2) each stimulus within max(its window,
    clip_wide_pdl_clear_db). pd: [(stimulus, dpdl, window)]. Returns the problems"""
    if not pd: return []
    out = []; md = float(np.mean([d for _, d, _ in pd])); mw = float(np.mean([w for _, _, w in pd])); lim = max(mw, LIMITS["clip_wide_pdl_jnd_db"])
    if not abs(md) <= lim: out.append(f"apparent distortion {md:+.2f} dB at Clip 10 on average over {len(pd)} stimuli (limit {lim:.2f}: one unit of {gk} moves it {mw:.2f} on average, the JND floor {LIMITS['clip_wide_pdl_jnd_db']:g})")
    for sn, d, w in pd:
        l1 = max(w, LIMITS["clip_wide_pdl_clear_db"])
        if not abs(d) <= l1: out.append(f"{sn}: apparent distortion {d:+.2f} dB at Clip 10 (limit {l1:.2f}: one unit of {gk} moves it {w:.2f}, a clear difference {LIMITS['clip_wide_pdl_clear_db']:g})")
    return out

def heard_output(spec, o):
    """(2026-12-03) a clip_character.heard_outputs entry as (label, knob overlay, cab): {"cab": false} renders with cab=False (its
    other keys are knobs); an entry equal to the spec's cab_off (the UH-20's {"output": 1}) means the same. Amp.args lays cab_on
    over the knobs, so an overlay that sets the cab switch itself was overwritten (the "speaker" row re-measured the cab output)"""
    o = dict(o); cabf = o.pop("cab", None)
    if cabf is None and o and o == dict(spec.get("cab_off") or {}): o, cabf = {}, False
    lab = ", ".join(f"{a}={b}" for a, b in o.items()) + ("" if cabf is None else (", " if o else "") + f"cab={'on' if cabf else 'off'}")
    return (lab, o, True if cabf is None else bool(cabf))

def t_clip_wide(amp, R, pool, quick, di):
    if clip_mode(amp.s) == "plain" and clip_knob_names(amp.s):   # (2026-12-11) no hold-legal ceiling to judge Clip at
        R.check("clip_wide", "clip_mode plain", True, f"{PLAIN_NOTE}: clip_wide (Clip at the hold-legal ceiling, across the tone stack) does not apply"); return
    cc = amp.s.get("clip_character")
    if not cc: return
    PM = _perceptual(); knob = cc.get("knob", "clip"); maxlu = cc.get("max_lu", 1.0); alin = 10 ** (cc.get("linear_db", -40.0) / 20)
    ctxs, g, miss = clip_wide_contexts(amp, cc)
    if miss: R.check("clip_wide", "contexts", False, f"[not covered] no context with the role(s) {', '.join(miss)}: Clip is judged at crunch and lead with each tone knob at its ends")
    if not ctxs: return   # (nothing to judge: the [not covered] row above is the verdict)
    if quick: ctxs = ctxs[:: max(1, len(ctxs) // 6)]
    ld = clip_loudness_dis(cc); dis = [(n_, x_[:int(8 * SR)]) for n_, x_ in (ld[0] if ld else [])]
    if not dis:
        R.check("clip_wide", "real DIs", False, "[not covered: private DI] Clay's loudness DIs are not here: the synthetic DI stands in", warn_only=True); dis = [("synthetic DI", di[:int(8 * SR)])]
    if quick: dis = dis[:1]
    # (2026-12-03, the lead's ruling) the H2 rule and the held-note rows on real held guitar notes (clip_held_notes: a low E2 and a
    # mid C#3 from the puzzle lead DI by default); the pure 110 / 196 Hz sines over-weight the LEDs' knee on a constant tone and
    # stay as information rows
    lvl = cc.get("level", 0.25); held = clip_held_notes(cc)
    if not held: R.check("clip_wide", "held notes", False, "[not covered: private DI] the held guitar notes (clip_character.held_notes, default from the puzzle lead DI) are not here: the H2 rule is not judged (the sines are information only)", warn_only=True)
    sines = [(f"{f} Hz sine (information)", f, sine(f, lvl, dur=2.5)) for f in (110, 196)]
    # (2026-12-03, the lead via the Rindu builder) a soft-picked stimulus: the first DI 12 dB down. (2026-12-03, the lead's rule change,
    # all amps) judged on LOUDNESS only (max_lu, cab on and cab off, and every heard output): Clip's change of kind keeps a hard
    # clipper at a fixed drive dirtying soft notes where the JFET squash fades with level, so its pdl change is an information row,
    # out of the hold's mean and per-stimulus limits; soft-pick loudness is Clay's "compression about constant" and stays a gate
    soft = [(f"{dis[0][0]} soft (-12 dB)", None, dis[0][1] * 10 ** (-12 / 20))]; soft_names = {n_ for n_, _, _ in soft}
    stims = [(n_, None, x_) for n_, x_ in dis] + soft + [(n_, f_, x_) for n_, x_, f_ in held] + sines + [("held chord", None, held_chord())]
    info_only = {n_ for n_, _, _ in sines}
    # (2026-12-03, the UH-20 builder: Amp.args lays cab_on over the knobs, so an overlay that sets the cab switch, e.g. the UH-20's
    # {"output": 1} against cab_on {"output": 0}, was overwritten and the "speaker" row re-measured the cab output) a heard_outputs entry
    # renders with cab=False when it says {"cab": false}, or when it equals cab_off; its other keys are knobs
    outs = [("cab", {}, True)] + [heard_output(amp.s, o) for o in cc.get("heard_outputs", [])]
    outs_soft = outs + ([("cab off", {}, False)] if not any(o_[2] is False and not o_[1] for o_ in outs) else [])   # (the soft pick: cab on and off)
    def gp(ck, g):
        g0 = float(ck.get(g, amp.s["base"].get(g, 5))); a, b = g0 - 0.5, g0 + 0.5
        return (0.0, 1.0) if a < 0 else (9.0, 10.0) if b > 10 else (a, b)
    # (2026-12-03, the lead) the polarity split needs both renders in identical state: spec seed_arg ({key: value}) is passed to every
    # render here (an amp that models noise or anything random); the renders must then repeat exactly, or the even-order rule is not judged
    seed = amp.s.get("seed_arg") or {}
    if held:
        k0 = dict(ctxs[0][1], **seed, **{knob: 10}); r1 = amp.render(held[0][1], k0); r2 = amp.render(held[0][1], k0)
        det = float(np.max(np.abs(np.asarray(r1) - np.asarray(r2)))) == 0.0
        if not det:
            R.check("clip_wide", "renders repeat", False, "[not covered] the same render differs run to run" + (" even with the spec's seed_arg" if seed else "; name the renderer's seed argument (spec seed_arg)") + ": the polarity split would leak noise into both orders, so the even-order rule is not judged")
            held = []
    stims = [s_ for s_ in stims if s_[1] is None or s_[0] in info_only] + [(n_, f_, x_) for n_, x_, f_ in held] if not held else stims
    sym = cc.get("symmetric_arg") or {}
    # (2026-12-03, ruled (b)) symmetric_arg = the clipper made point-symmetric: symmetric strings AND every asymmetry-producing bias at
    # the clipper zeroed, mapped by each builder to its own circuit (test-only renderer arguments)
    if held and not sym: R.check("clip_wide", "symmetric clipper", False, "[not covered] the spec names no clip_character.symmetric_arg (the renderer's test-only arguments that make the clipper point-symmetric: symmetric strings and its bias zeroed): the counterfactual asymmetry check can't run")
    print(f"clip_wide: Clip 0 -> 10 at {len(ctxs)} contexts (crunch and lead with each tone knob at its ends, low master, mid gain), {len(stims)} stimuli, {len(outs)} output(s)")
    jobs = [(ci, si, oi, v) for ci in range(len(ctxs)) for si in range(len(stims)) for oi in range(len(outs_soft if stims[si][0] in soft_names else outs)) for v in ("c0", "c10")] + \
           [(ci, si, 0, v) for ci in range(len(ctxs)) for si in range(len(stims)) for v in ("g-", "g+")]
    def run(j):
        ci, si, oi, v = j; ck, gc = ctxs[ci][1], ctxs[ci][2]; x = stims[si][2]; f = stims[si][1]
        kn = dict(ck, **seed, **outs_soft[oi][1], **({knob: 0} if v != "c10" else {knob: 10}))
        if v in ("g-", "g+"): kn[gc] = gp(ck, gc)[0 if v == "g-" else 1]
        y = amp.render(x, kn, cab=outs_soft[oi][2]); r = {"lu": PM.loudness(y) if f is None else None}
        if f is not None and r["lu"] is None and stims[si][0] not in info_only: r["lu"] = PM.loudness(y)   # (held notes: real playing, loudness judged too)
        if oi == 0:
            yl = amp.render(x * alin, kn) / alin; r["pdl"] = PM.pdl_of(y, yl)   # (the apparent distortion, Clay's "held fixed", on every stimulus)
            if f is not None:   # (the asymmetry: the even-order share of the added distortion, by polarity; H2 and THD reported)
                r["ev"] = even_share_db(y, amp.render(-x, kn), yl); r["h2"] = note_h2_share(y, f)[0]; r["thd"] = note_h2_share(y, f)[1]
                if v == "c10" and sym:   # (2026-12-03, ruled) the counterfactual: the same amp with its LED strings symmetric
                    ks_ = dict(kn, **sym); ysl = amp.render(x * alin, ks_) / alin; r["ev_sym"] = even_share_db(amp.render(x, ks_), amp.render(-x, ks_), ysl)
            if f is None and si == 0 and v == "c0":   # (2026-12-03, ruled) the kind change: clip_character's halves on the first DI here too
                r["y0"] = y; r["y5"] = amp.render(x, dict(kn, **{knob: 5})); r["y10"] = amp.render(x, dict(kn, **{knob: 10}))
                r["w_clean"] = clip_clean_weight(amp, cc, ck, x)[0]   # (2026-12-03, ruled: the clean weight from Clip 0's playing distortion)
        return j, r
    res = dict(pool.map(run, jobs))
    # (2026-12-06, the lead's rulings) clip_ceiling, as in clip_character: a half not audible at the shipped cap (hold passing there) is
    # judged again at the context's HOLD-LEGAL ceiling (the largest cap up to clip_ceiling keeping this context's loudness and pdl
    # hold, the same rules, bisected to 0.05): inert there = WARN "[inert at the ceiling]", audible there = FAIL
    # (2026-12-07, the lead's rulings) bisected in absolute caps under this check's hold AND the declared hold set; judged at clip_margin x the ceiling
    CE = clip_ceiling_setup(amp, cc, "clip_wide", R, [dict(c_[1], **seed) for c_ in ctxs], stims[0][2], pool)
    def wide_hold(ci, get):   # the hold rules at one cap (get(si, oi): its Clip 10 result; Clip 0 and the windows are the shipped renders')
        cn, ck, gc = ctxs[ci]; hb = []; pd = []; e10 = ear_delta_fn(amp.s, ck)[0]   # (2026-12-09) the ear-calibrated delta at Clip 10, if declared here
        for si, (sn, f, _) in enumerate(stims):
            io_ = sn in info_only; sp_ = sn in soft_names
            if io_: continue
            for oi, (on, _, _) in enumerate(outs_soft if sp_ else outs):
                if res[(ci, si, oi, "c0")]["lu"] is not None:
                    dl = PM.loud_delta(get(si, oi)["lu"], res[(ci, si, oi, "c0")]["lu"])
                    if not abs(dl) <= maxlu: hb.append(f"{sn} ({on}): loudness {dl:+.1f} LU (max {maxlu:g})")
            if not sp_: pd.append((sn, get(si, 0)["pdl"] - res[(ci, si, 0, "c0")]["pdl"] - (e10(10) if e10 else 0.0), abs(res[(ci, si, 0, "g+")]["pdl"] - res[(ci, si, 0, "g-")]["pdl"])) if e10 else
                              (sn, get(si, 0)["pdl"] - res[(ci, si, 0, "c0")]["pdl"], abs(res[(ci, si, 0, "g+")]["pdl"] - res[(ci, si, 0, "g-")]["pdl"])))
        return hb + clip_wide_pdl_verdict(pd, gc)
    def wide_measure(ci, extra):   # Clip 10 (every judged stimulus and output) and the first DI's Clip 5 and 10, the caps in extra
        cn, ck, gc = ctxs[ci]; J = [(si, oi) for si, (sn, f, _) in enumerate(stims) if sn not in info_only for oi in range(len(outs_soft if sn in soft_names else outs))]
        def rj(j):
            si, oi = j; x = stims[si][2]; kn = dict(ck, **seed, **outs_soft[oi][1], **{knob: 10}, **extra); y = amp.render(x, kn, cab=outs_soft[oi][2])
            r = {"lu": PM.loudness(y)}
            if oi == 0: r["pdl"] = PM.pdl_of(y, amp.render(x * alin, kn) / alin)
            return j, r
        o = dict(pool.map(rj, J)); x0 = stims[0][2]; kn0 = dict(ck, **seed, **outs_soft[0][1], **extra)
        return (lambda si, oi: o[(si, oi)]), (amp.render(x0, dict(kn0, **{knob: 5})), amp.render(x0, dict(kn0, **{knob: 10})))
    for ci, (cn, ck, gc) in enumerate(ctxs):
        if CE and CE["hs"]: hold_set_shipped_row(R, "clip_wide", cn, CE["hs"], dict(ck, **seed), gc)   # (2026-12-08, the lead's ruling: every context, a gate past the full limit)
        info = []; asym = []; inert = []; within = []; ctxt = ""; etag_ = ear_delta_fn(amp.s, ck)[1]; etag_ = etag_ + " (the pdl rows below are against Clip 0's; the hold is judged against the delta) " if etag_ else ""
        bad = wide_hold(ci, lambda si, oi: res[(ci, si, oi, "c10")])
        # (2026-12-03, ruled) the kind change, as clip_character's halves: each half's difference R under 1 - w (1 - audible_r), w the
        # clean weight (2026-12-03: from Clip 0's playing distortion), on the first DI
        r0 = res[(ci, 0, 0, "c0")]; af = []
        if "y5" in r0:
            w_ = r0["w_clean"]; lim_r = 1 - w_ * (1 - cc.get("audible_r", LIMITS["cc_audible_r"]))
            for a_, b_, nm_ in (("y0", "y5", "0-5"), ("y5", "y10", "5-10")):
                rr = float(PM.difference_R(r0[a_], r0[b_]))
                if rr < lim_r: info.append(f"Clip {nm_} R {rr:.3f}")
                else: af.append((nm_, rr, f"Clip {nm_}: no audible change of kind (difference R {rr:.3f}, needs under {lim_r:.3f})"))
        if af and envelope_on(amp.s):   # (2026-12-12, the coordinator's ruling) the envelope is the ceiling: the shipped cap, the allow-list exempt
            b_, i_ = envelope_aud_rows(amp.s, cn, dict(ck, **seed), [m_ for _, _, m_ in af]); bad += b_; info += i_
        elif af and CE and not bad:
            ckS = dict(ck, **seed)
            def legal(s_):
                g_, h_ = wide_measure(ci, CE["ray"](s_)); hb = wide_hold(ci, g_)
                if hb: return False, h_, "this check's hold: " + "; ".join(hb[:2])
                hf = CE["hs"].fails(ckS, CE["ray"](s_), gk=gc) if CE["hs"] else []
                return not hf, h_, ("the hold set: " + "; ".join(hf[:3]) + (f" (+{len(hf) - 3} more)" if len(hf) > 3 else "")) if hf else ""
            s_h, hl, bind = clip_ceiling_search(legal, CE["cmax"])
            if hl is None:
                inert = [m_ for _, _, m_ in af]; ctxt = f"hold-legal ceiling under 0.05 of a cap ({bind})"
            else:
                s_m = CE["margin"] * s_h; hm = hl if s_m >= s_h else wide_measure(ci, CE["ray"](s_m))[1]
                rq = lambda h_: {"0-5": float(PM.difference_R(r0["y0"], h_[0])), "5-10": float(PM.difference_R(h_[0], h_[1]))}
                rc, rm = rq(hl), rq(hm)
                ctxt = (f"hold-legal ceiling {clip_cap_txt(CE, s_h)}" + (" (the full clip_ceiling)" if s_h >= 1.0 else f" (above it {bind})")
                        + f"; margin x ceiling ({CE['margin']:g}) {clip_cap_txt(CE, s_m)}")
                for nm_, rr, m_ in af:
                    rtx = f"R at the shipped cap {rr:.3f}, at margin x ceiling {rm[nm_]:.3f}, at the ceiling {rc[nm_]:.3f}"
                    if rm[nm_] < lim_r: bad.append(m_ + f"; {rtx} ({ctxt}): audible at margin x hold-legal ceiling but not at the shipped cap (the cap leaves audibility on the table inside its own design margin: justify it with a hold failure, or fix it)")
                    elif rc[nm_] < lim_r: within.append(m_ + f"; {rtx}")
                    else: inert.append(m_ + f"; {rtx}")
        else: bad += [m_ for _, _, m_ in af]
        for si, (sn, f, _) in enumerate(stims):
            io_ = sn in info_only; sp_ = sn in soft_names
            d = res[(ci, si, 0, "c10")]["pdl"] - res[(ci, si, 0, "c0")]["pdl"]; w = abs(res[(ci, si, 0, "g+")]["pdl"] - res[(ci, si, 0, "g-")]["pdl"])
            if io_: info.append(f"{sn}: pdl {d:+.1f} dB (window {w:.1f})")
            elif sp_: info.append(f"{sn}: pdl {d:+.1f} dB (window {w:.1f}; information: a soft pick is judged on loudness only)")
            if f is not None:
                hr = res[(ci, si, 0, "c10")]["ev"] - res[(ci, si, 0, "c0")]["ev"]; dt = res[(ci, si, 0, "c10")]["thd"] - res[(ci, si, 0, "c0")]["thd"]; h2 = res[(ci, si, 0, "c10")]["h2"] - res[(ci, si, 0, "c0")]["h2"]
                cf = res[(ci, si, 0, "c10")].get("ev_sym"); marg = None if cf is None else res[(ci, si, 0, "c10")]["ev"] - cf
                info.append(f"{sn} even-order share {hr:+.1f} dB Clip 0 -> 10" + (f", {marg:+.1f} dB over symmetric strings" if marg is not None else "") + f" (H2 share {h2:+.1f}, THD {dt:+.1f})")
                if not io_ and marg is not None:
                    asym.append(marg); M = LIMITS["clip_wide_asym_margin_db"]
                    if M is not None and not marg >= M: bad.append(f"{sn}: even-order share at Clip 10 only {marg:+.1f} dB over the same amp with symmetric strings (needs {M:g}): the strings' asymmetry doesn't reach the output")
        if asym and LIMITS["clip_wide_asym_margin_db"] is None: R.check("clip_wide", f"{cn}: asymmetry (reported)", False, f"even-order share over symmetric strings: {', '.join(f'{m_:+.1f}' for m_ in asym)} dB (the margin M is not set yet: reported, not judged)", warn_only=True)
        wtx = ("[within the design margin] audible only between margin x the hold-legal ceiling and the ceiling (reported, not gating): " + "; ".join(within)) if within else ""
        itx = ("[inert at the ceiling] not audible at the shipped cap and still not at the hold-legal ceiling, so no hold-legal cap makes it audible (reported, not gating): " + "; ".join(inert)) if inert else ""
        if bad: R.check("clip_wide", cn, False, etag_ + "; ".join(bad[:4]) + (f" (+{len(bad) - 4} more)" if len(bad) > 4 else "") + (" | " + wtx if wtx else "") + (" | inert at the hold-legal ceiling too: " + "; ".join(inert) if inert else ""))
        elif inert or within: R.check("clip_wide", cn, False, etag_ + " | ".join(t_ for t_ in (itx, wtx) if t_) + " | " + ctxt + " | loudness and apparent distortion held; " + ", ".join(info), warn_only=True)
        else: R.check("clip_wide", cn, True, etag_ + "loudness and apparent distortion held; " + ", ".join(info))

TESTS["clip_wide"] = t_clip_wide
NEEDS_DI.add("clip_wide")

# ---------------------------------------------------------------- end steps (2026-12-03)
# (2026-12-03, the lead, from the UH-20: Drive's first step off 0 at LAUT 7 and up jumped the crunch bass trim's digital pot (a
# dB-fade solve landing on a second root): the Red Rocks riff's bass bands moved +1.9 .. -0.7 dB at Drive 0.001; the cliffs,
# switch_in and knob_jumps rows all saw a legitimate big change in the same move, so the tiny-step continuity was never judged)
# every knob, at every context (quick and ci: the first and the last), steps off each end of its range by eps1 and eps2 (0.001 and
# 0.01 of the range): the level-matched third-octave shape (shape_of, masked) and the level may move no more than end_step_floor_db
# at eps1, unless they move less than half as much as at eps2 (a continuous response moves about a tenth as much; a step moves
# the same). A switch's own crossfade is proportional and passes; a step at an infinitesimal move FAILs. An end that measures silent
# (mute_level_db under the base: a Volume or Master at 0) has no level to be continuous from: skipped and logged
LIMITS.update({"end_step_floor_db": 0.05})

def t_end_steps(amp, R, pool, quick, di):
    sw = amp.s.get("switch_knobs", {}); fx = set(amp.s.get("fx_knobs", []))
    ks = [k for k in (amp.s.get("quarter_knobs") or amp.s["knobs"]) if k not in sw and k not in fx]
    cl = ctx_list(amp); cl = [cl[0], cl[-1]] if (quick or TIER["name"] == "ci") and len(cl) > 1 else cl
    fx_off = {f: 0 for f in amp.s.get("fx_knobs", [])}; x = di[:int(6 * SR)]
    def rng_(k): return tuple(amp.s.get("knob_ranges", {}).get(k, [0, 10]))
    print(f"end_steps: {len(ks)} knobs stepped off each end by 0.001 and 0.01 of their range, in {len(cl)} context(s)")
    jobs = [(ci, k, e, j) for ci in range(len(cl)) for k in ks for e in (0, 1) for j in (0, 1, 2)]
    def run(jb):
        ci, k, e, j = jb; lo, hi = rng_(k); end = lo if e == 0 else hi; sgn = 1 if e == 0 else -1; v = end + sgn * (0.0, 0.001, 0.01)[j] * (hi - lo)
        y = amp.render(x, dict(cl[ci][1], **fx_off, **{k: round(v, 6)}), cab=False); return jb, (shape_of(y), env_db(y))
    res = dict(pool.map(run, jobs)); base_l = loud_level(amp.render(x, dict(fx_off), cab=False)); silent = []
    for k in ks:
        bad = []; worst = (0.0, "")
        for ci, (cn, _) in enumerate(cl):
            for e in (0, 1):
                s0, e0 = res[(ci, k, e, 0)]
                # (2026-12-22, the coordinator's ruling) one set of frames for all three renders, the END render's own frames within
                # 15 dB of its peak (loud_level's set): with each render choosing its own, one frame crossing that line moved the
                # mean 0.09 dB where the audio differs by -80 dB (Rindu Body 0 -> 0.001, Volume 1.24)
                loud = e0 > e0.max() - 15; lv = lambda env: float(np.mean(env[loud])); l0 = lv(e0)
                if l0 - base_l <= -LIMITS["mute_level_db"]:   # (an end that measures silent: a level from silence has no continuity to judge; logged)
                    silent.append(f"{k} {'0' if e == 0 else '10'} ({cn}, {l0 - base_l:.0f} dB re base)"); MUTE_SKIPS.append({"check": "end_steps", "setting": f"{k}={'lo' if e == 0 else 'hi'} in {cn}", "level_db": round(float(l0 - base_l), 1)}); continue
                d = [max(float(np.max(np.abs(res[(ci, k, e, j)][0] - s0))), abs(lv(res[(ci, k, e, j)][1]) - l0)) for j in (1, 2)]
                lab = f"{k} {'0' if e == 0 else '10'} -> +-0.001 ({cn})"
                if d[0] > worst[0]: worst = (d[0], f"{d[0]:.2f} dB at the first step ({lab}; {d[1]:.2f} at 0.01)")
                if not (d[0] <= LIMITS["end_step_floor_db"] or d[0] < 0.5 * d[1]):
                    bad.append(f"{lab}: shape or level moves {d[0]:.2f} dB at 0.001 of the range and {d[1]:.2f} at 0.01: a step at an infinitesimal move")
        sk = [s_ for s_ in silent if s_.startswith(k + " ")]
        R.check("end_steps", k, not bad, ("; ".join(bad[:3]) + (f" (+{len(bad) - 3} more)" if len(bad) > 3 else "")) if bad else f"continuous off both ends; largest first step {worst[1] or '0.00 dB'}" + (f"; silent ends not judged: {', '.join(sk)}" if sk else ""))

def end_steps_selftest(verbose=True):
    """(2026-12-03) end_steps on mocks: a knob whose bass band jumps 1.5 dB the moment it leaves 0 (the UH-20's trim) FAILs; a knob
    that is continuous (its effect linear in the knob, 3 dB across the range) passes; a proportional crossfade passes. Returns the
    number of failures."""
    import contextlib, io
    from scipy.signal import butter, sosfilt
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class EMock:
        def __init__(s_, mode): s_.mode = mode; s_.s = {"knobs": ["drive"], "gain_knobs": ["drive"], "base": {"drive": 0}, "fixed": {}, "contexts": [{"name": "c", "knobs": {}}]}
        def render(s_, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            d = float(kn.get("drive", 0)); x = np.asarray(x, float); lowb = sosfilt(butter(2, [60, 200], "bandpass", fs=sr, output="sos"), x)
            g = {"jump": 1.5 if d > 0 else 0.0, "linear": 0.3 * d, "fade": 3.0 * min(d, 1.0)}[s_.mode]
            y = x + (10 ** (g / 20) - 1) * lowb; return np.stack([y, y], 1) if keep_channels else y
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    out = {}
    for m in ("jump", "linear", "fade"):
        R_ = _QuietReport()
        with contextlib.redirect_stdout(io.StringIO()): t_end_steps(EMock(m), R_, Pool(), False, guitar_di(seed=2))
        out[m] = R_.rows[0]
    chk("a 1.5 dB bass step the moment the knob leaves 0 FAILs", out["jump"]["status"] == "FAIL", out["jump"]["detail"][:130])
    chk("a continuous knob passes; a proportional crossfade passes", out["linear"]["status"] == "PASS" and out["fade"]["status"] == "PASS", out["linear"]["detail"][:80] + " | " + out["fade"]["detail"][:80])
    # (2026-12-22) the level on one set of frames: a real 0.1 dB step at the end still FAILs; a frame sitting on the 15 dB line,
    # which an inaudible move carries across, passes (each render choosing its own frames reads that as a 0.15 dB step)
    class LMock(EMock):
        def render(s_, x, kn, cab=True, sr=SR, keep_channels=False, **a):
            d = float(kn.get("drive", 0)); n = len(x); moved = 0 < d < 10
            y = np.sin(2 * np.pi * 1000 * np.arange(n) / sr)
            if s_.mode == "step": y = y * 10 ** ((0.1 if moved else 0.0) / 20)
            else:
                g = np.full(n, 10 ** (-40 / 20)); g[:100 * FL] = 1.0
                g[200 * FL - FL // 2:200 * FL + FL // 2 + 1] = 10 ** ((-15 + (0.001 if moved else -0.001)) / 20)
                y = y * g
            return np.stack([y, y], 1) if keep_channels else y
    for m in ("step", "line"):
        R_ = _QuietReport()
        with contextlib.redirect_stdout(io.StringIO()): t_end_steps(LMock(m), R_, Pool(), False, guitar_di(seed=2))
        out[m] = R_.rows[0]
    chk("end level: a real 0.1 dB step off the end still FAILs", out["step"]["status"] == "FAIL", out["step"]["detail"][:130])
    chk("end level: a frame on the 15 dB line passes (the END render's frames in all three)", out["line"]["status"] == "PASS", out["line"]["detail"][:130])
    return fails

TESTS["end_steps"] = t_end_steps
NEEDS_DI.add("end_steps")

DEEP_ONLY = set()   # checks only the deep tier runs (t_spice_null)


# ---------------------------------------------------------------- alias_music (2026-11-29: the aliasing gate)
# Aliasing judged on real playing: Clay's DIs (studio-tools/web-recordings: the puzzle lead, the Red Rocks riff, the Shape of the
# Almost rhythm and chorus lead; spec alias_music.dis overrides) through the engine and through its 32x build at each setting,
# and the engine's error (its output less the 32x output, gain, fractional delay and, since 2026-12-01, the best-fit linear
# time-invariant map taken out: aliasing and distortion differences only, perceptual.lti_fit) against the masking threshold of
# the 32x output itself, at 96 dB SPL for the loud frames: perceptual.music_alias_nmr (its block comment has the model and the
# calibration). FAIL: any setting whose worst 200 ms NMR in any critical band is over alias_music_db (0 dB: the masked
# threshold), or NaN/Inf. Why: Clay listened blind (2026-11-29, headphones) to the UH-20 b7ed1cc 8x engine against its 32x build
# at Volume 10 + Master 10, Drive 10 and Volume 10 on the puzzle lead's highest passage and heard nothing; the pure-tone check
# (alias_masked: a sustained 2637 Hz at -6 dBFS) put those corners 12-38 dB over. Here they read -26 to -27 dB with gain and
# delay removed, -41 to -43 dB with the linear map removed too (2026-12-01). The pure-tone check stays as a diagnostic (WARN).
# Excerpts: from each DI the window with the most energy above 2 kHz (where aliasing starts), joined with 0.3 s gaps; the level
# is set on the whole (the loudest playing at 96 dB SPL, the quieter DIs below it, as one amp setting plays them).
# Settings and tiers: quick = the hot corners (hot_corners and the spec's alias_corners) and 4 random settings, 6 s per DI,
# 48 kHz; full = the corners and 24 random settings, 15 s per DI, the corners at 44.1 kHz too, and the corners with the cab off
# reported (WARN: a raw amp output is heard only through a cabinet or IR, which filters the error and its masker alike);
# deep = every point of the hot region (each corner's hot knobs at 8, 9, 10) and 100 random settings, 30 s per DI, both rates.
# Random settings have the effects off (since 2026-12-01 none is skipped as muted: the level raise is capped at 30 dB,
# perceptual.MUSIC_LIFT_MAX_DB). Without a 32x build: WARN [not covered].
ALIAS_MUSIC_DIS = ["~/Documents/REAPER Media/studio-tools/web-recordings/the-puzzle-remains-lead.wav",
                   "~/Documents/REAPER Media/studio-tools/web-recordings/red-rocks-riff.wav",
                   "~/Documents/REAPER Media/studio-tools/web-recordings/shape-of-the-almost-rhythm.wav",
                   "~/Documents/REAPER Media/studio-tools/web-recordings/shape-of-the-almost-chorus-lead.wav"]
ALIAS_MUSIC_TIER = {"quick": dict(secs=6.0, random=4, rates=(48000,), grid=False, cab_off=False),
                    "full": dict(secs=15.0, random=24, rates=(48000, 44100), grid=False, cab_off=True),
                    "deep": dict(secs=30.0, random=100, rates=(48000, 44100), grid=True, cab_off=True)}
LIMITS["alias_music_db"] = 0.0

def alias_music_stimulus(amp, secs, sr=SR):
    """(x, [(name, s0, s1)]) at sr: each DI's window of secs with the most energy above 2 kHz, 0.3 s gaps; None if no DI is here"""
    import soundfile as sf
    from scipy.signal import butter, sosfilt, resample_poly
    paths = amp.s.get("alias_music", {}).get("dis", ALIAS_MUSIC_DIS); parts, segs, pos = [], [], 0; gap = np.zeros(int(0.3 * SR))
    for p in paths:
        p = os.path.expanduser(p)
        if not os.path.exists(p): continue
        x, fs = sf.read(p, dtype="float64"); x = x.mean(1) if x.ndim == 2 else x
        if fs != SR: x = resample_poly(x, SR, fs)
        n = min(len(x), int(secs * SR)); hp = sosfilt(butter(4, 2000, "hp", fs=SR, output="sos"), x)
        c = np.concatenate([[0], np.cumsum(hp ** 2)]); hop = SR // 2; starts = np.arange(0, len(x) - n + 1, hop)
        st = int(starts[np.argmax(c[starts + n] - c[starts])]) if len(starts) else 0
        seg = x[st:st + n].copy(); f = int(0.01 * SR); seg[:f] *= np.linspace(0, 1, f); seg[-f:] *= np.linspace(1, 0, f)
        nm = f"{os.path.splitext(os.path.basename(p))[0]} {st / SR:.1f}-{(st + n) / SR:.1f} s"
        parts += [seg, gap]; segs.append((nm, pos, pos + n)); pos += n + len(gap)
    if not parts: return None, []
    x = np.concatenate(parts)
    if sr != SR:
        g = np.gcd(sr, SR); x = resample_poly(x, sr // g, SR // g); segs = [(nm, int(a * sr / SR), int(b * sr / SR)) for nm, a, b in segs]
    return x, segs

def t_alias_music(amp, R, pool, quick):
    PM = _P(); tier = TIER["name"]; cfg = ALIAS_MUSIC_TIER[tier]; a32 = amp32(amp)
    if a32 is None:
        R.check("alias_music", "aliasing on real playing", False, "[not covered] no 32x build (spec cli_32x or --cli32): the aliasing gate cannot run", warn_only=True); return
    stim = {sr: alias_music_stimulus(amp, cfg["secs"], sr) for sr in cfg["rates"]}
    am_miss = [os.path.expanduser(p) for p in amp.s.get("alias_music", {}).get("dis", ALIAS_MUSIC_DIS) if not os.path.exists(os.path.expanduser(p))]
    if am_miss: R.check("alias_music", "real DIs", False, missing_di_note(am_miss) + "; judged on the DIs present", warn_only=True)
    if stim[cfg["rates"][0]][0] is None:
        R.check("alias_music", "aliasing on real playing", False, "[not covered] none of the DIs is on this machine (spec alias_music.dis)", warn_only=True); return
    print(f"alias_music: the engine against its 32x build on real playing ({', '.join(s[0] for s in stim[cfg['rates'][0]][1])}), masked threshold at {PM.ALIAS_REF_SPL:.0f} dB SPL, tier {tier}")
    corners = [(n, kn) for g, pts in hot_region(amp, "full" if cfg["grid"] else "quick") for n, kn in (pts if cfg["grid"] else pts[:1])]
    fx_off = {f: 0 for f in amp.s.get("fx_knobs", [])}
    # (2026-12-01, the lead's ruling) no "muted" skip: a near-mute setting is judged like any other, its level raise capped at
    # perceptual.MUSIC_LIFT_MAX_DB (one rule with reference_check). The names show the knobs rendered (the effects off).
    rs = [dict(kn, **fx_off) for kn in random_settings(amp, cfg["random"])]
    groups = [("hot corners" + (" and their regions" if cfg["grid"] else ""), corners, True),
              (f"{len(rs)} random settings", [(" ".join(f"{k}={v}" for k, v in kn.items()), kn) for kn in rs], True)]
    if cfg["cab_off"]: groups.append(("hot corners, cab off (diagnostic)", corners, False))
    jobs = [(gi, pi, sr) for gi, (_, pts, _) in enumerate(groups) for pi in range(len(pts)) for sr in (cfg["rates"] if gi != 1 or tier == "deep" else cfg["rates"][:1])]
    def run(j):
        gi, pi, sr = j; kn = groups[gi][1][pi][1]; cab = groups[gi][2]; x, segs = stim[sr]
        y = amp.render(x, kn, cab=cab, sr=sr); r = a32.render(x, kn, cab=cab, sr=sr)
        if not (np.all(np.isfinite(y)) and np.all(np.isfinite(r))): return j, None
        return j, PM.music_alias_nmr(y, r, sr, segments=segs)   # (a silent 32x render is judged too: the raise is capped)
    res = dict(pool.map(run, jobs))
    for gi, (gn, pts, cab) in enumerate(groups):
        rows = [(pts[pi][0], sr, m) for (g, pi, sr), m in res.items() if g == gi]
        nan = [f"{n} ({sr / 1000:g} kHz)" for n, sr, m in rows if m is None]; good = [(n, sr, m) for n, sr, m in rows if isinstance(m, dict)]
        if not good and not nan: continue
        good.sort(key=lambda t: -t[2]["G"]); w = good[0] if good else None
        lim = LIMITS["alias_music_db"]; over = [t for t in good if t[2]["G"] > lim]
        ok = not over and not nan
        detail = (f"NaN/Inf at {', '.join(nan)}; " if nan else "") + (f"over the masked threshold at {len(over)} of {len(good)}; " if over else f"under the masked threshold at all {len(good)}; ")
        if w:
            m = w[2]; detail += (f"worst {m['G']:+.1f} dB (limit {lim:+.0f}) at {m['f']:.0f} Hz, {w[0]} ({w[1] / 1000:g} kHz), {m['seg']} at {m['t']:.1f} s into the stimulus; "
                                 f"diagnostic: inaudible up to about {PM.ALIAS_REF_SPL - m['G']:.0f} dB SPL for the loud frames; next: "
                                 + ", ".join(f"{t[0]} ({t[1] / 1000:g} kHz) {t[2]['G']:+.1f}" for t in good[1:6])
                                 + f"; per DI at the worst setting: " + ", ".join(f"{k.split(' ')[0]} {v:+.1f}" for k, v in m["per_seg"].items())
                                 + f"; error re the 32x output {m['resid_db']:.1f} dB aligned, {m['lti_resid_db']:.1f} dB after the linear map"
                                 + f"; level raised {m['lift_db']:+.1f} dB" + (" (the 30 dB cap)" if m['lift_capped'] else ""))
        R.check("alias_music", gn, ok, detail, warn_only=not cab)
TESTS["alias_music"] = t_alias_music

# ---------------------------------------------------------------- pristine (2026-11-29, UH-20; any amp with the spec block)
# Clay's brief: the distorted voices keep the clean's pristine quality. pristine.py holds the stimulus and the measures (P1 fizz,
# H2-H3, roll-off; P2 IMD and spread on chords; P3 lows and sidebands; P4 sustain, start THD, tail; compression as
# jfet-pre/lead_targets.py's "comp"). Spec "pristine": {"cab": false (AMP output; true = REC), "refs_dir" (default
# jfet-pre/targets: the captures' renders of the stimulus, p_<tag>.wav), "sweep" (jfet-pre/sweep_ref.npy), and blocks:
#   <block>: {"knobs": {...} (one setting aimed at a reference) | "grid": {"knob", "from", "to", "step", "contexts": [{...}]}
#             (a continuous grid: every limit at every point, no point exceptions), "ref": tag (reported), "limits": {key: limit},
#             and sub-blocks {"point": {...}, key: limit, ...} judged at their point (e.g. "saturation", "ceiling")}
# A key is [P<n>_]<measure>_<max|min|between> (pristine.parse_key; measures: thd_<L>, fizz_<L>, h2h3_<L>, rolloff_<L>,
# compression_<L>, imd/hd/imd_hd/even/odd/spread_<chord30|chord18>, lows, thd82, thd330, sb82, sb165, sustain, thd_start, tail).
# A limit is a number, a reference tag ("fresh_crunch": that capture's own figure) or {"ref": tag, "margin_db": m} (max: the
# figure + m, min: - m), and for between a pair of those ([lo, hi], each widened outward by its margin). Reference figures come
# from analysing p_<tag>.wav with the same code, so limits taken from captures are reproduced, not copied. A key that is not of
# this form is a FAIL (no silent pass); compression_<L>_min_db / _max_db are refused as ambiguous (compression is signed: 0 =
# linear, negative = compressed; write compression_<L>_between [most compressed, least compressed]).
def _pristine_mod():
    import importlib
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); return importlib.import_module("pristine")

def t_pristine(amp, R, pool, quick):
    ps = amp.s.get("pristine")
    if not ps: return
    PR = _pristine_mod(); print("pristine: the distorted voices against the reference captures (P1-P4, pristine.py)")
    try: x = PR.make(ps.get("sweep")).astype(float)
    except FileNotFoundError as e:
        R.check("pristine", "stimulus", False, f"[not covered] {e}", warn_only=True); return
    cab = ps.get("cab", False); refs_dir = os.path.expanduser(ps.get("refs_dir", PR.REFS)); refc = {}
    def ref(tag):
        if tag not in refc:
            p = os.path.join(refs_dir, f"p_{tag}.wav")
            if not os.path.exists(p): refc[tag] = None
            else:
                import soundfile as sf
                y, _ = sf.read(p); refc[tag] = PR.analyse(y.mean(1) if y.ndim > 1 else y, ps.get("sweep"))
        return refc[tag]
    def vs_meas(k):
        s_ = k[3:] if len(k) > 3 and k[0] == "P" and k[1].isdigit() and k[2] == "_" else k
        PR.parse_key("x_max")   # (fills PR.MEASURES)
        if s_ not in PR.MEASURES: raise KeyError(f"'vs' names no measure: {k!r}")
        return s_
    def bound(v, meas, side, r):
        """(value, text) of one bound at one point (analysis r); side +1 widens up (a max), -1 down (a min). Forms: a number, a
        reference tag, {"ref", "margin_db"}, or (2026-11-29, UH-20) {"vs": key, "log_x", "points": [[x, limit]] | {"refs": [tags],
        "offset_db"}, "clamp_max" | "clamp_min", "clamp_below_x"}: a limit that depends on another measure at the same point"""
        if isinstance(v, (int, float)): return float(v), f"{v:g}"
        if isinstance(v, dict) and "vs" in v:
            vm = vs_meas(v["vs"]); x0 = float(r[vm]); lg = bool(v.get("log_x", False))
            P_ = v["points"]
            if isinstance(P_, dict):
                rp = []
                for tag in P_["refs"]:
                    rr_ = ref(tag)
                    if rr_ is None: raise KeyError(f"no reference render p_{tag}.wav in {refs_dir}")
                    rp.append((float(rr_[vm]), float(rr_[meas]) + float(P_.get("offset_db", 0.0)), tag))
                src = ", ".join(f"{t} ({a:.2f}, {b_:.1f})" for a, b_, t in rp); P2 = [(a, b_) for a, b_, _ in rp]
            else:
                P2 = [(float(a), float(b_)) for a, b_ in P_]; src = ", ".join(f"({a:g}, {b_:g})" for a, b_ in P2)
            P2.sort(); xs = np.array([a for a, _ in P2]); ys = np.array([b_ for _, b_ in P2])
            f = (lambda q: np.log(max(q, 1e-12))) if lg else (lambda q: q)
            y = float(np.interp(f(x0), [f(a) for a in xs], ys)); cl = ""
            if "clamp_below_x" in v and x0 <= float(v["clamp_below_x"]):
                if side > 0 and "clamp_max" in v and y > v["clamp_max"]: y = float(v["clamp_max"]); cl = f", clamped to {v['clamp_max']:g} at {v['vs']} <= {v['clamp_below_x']:g}"
                if side < 0 and "clamp_min" in v and y < v["clamp_min"]: y = float(v["clamp_min"]); cl = f", clamped to {v['clamp_min']:g} at {v['vs']} <= {v['clamp_below_x']:g}"
            return y, f"{y:.1f} (at {vm} {x0:.2f} on the line through {src}{', log x' if lg else ''}{cl})"
        tag, m = (v, 0.0) if isinstance(v, str) else (v["ref"], float(v.get("margin_db", 0.0)))
        r_ = ref(tag)
        if r_ is None: raise KeyError(f"no reference render p_{tag}.wav in {refs_dir}")
        return r_[meas] + side * m, f"{r_[meas] + side * m:.1f} ({tag} {r_[meas]:.1f}{f' {side * m:+g}' if m else ''})"
    def bound_at(lim, lim_hi, hi, meas, side, r, kn):
        """the bound at a point: the block's, or (limits_hi) interpolated along hi["knob"] (its full value: fixed, base and the
        point's knobs) from the block's at hi["from"] to limits_hi's at hi["to"], flat past either end"""
        b0, t0 = bound(lim, meas, side, r)
        if lim_hi is None: return b0, t0
        b1, t1 = bound(lim_hi, meas, side, r); kv = float({**amp.s.get("fixed", {}), **amp.s["base"], **kn}.get(hi["knob"], 0.0))
        fr_ = float(np.clip((kv - hi["from"]) / (hi["to"] - hi["from"]), 0.0, 1.0)); b = b0 + fr_ * (b1 - b0)
        return b, (t0 if fr_ == 0 else t1 if fr_ == 1 else f"{b:.1f} ({fr_:.2f} of the way from {t0} to {t1} at {hi['knob']} {kv:g})")
    def judge(vals, key, lim, lim_hi=None, hi=None):
        """(ok, text) for one key over [(where, analysis, knobs)]"""
        pk = PR.parse_key(key)
        if key.startswith("compression") and key.endswith("_db"):
            return False, f"{key!r} is ambiguous (compression is signed: 0 linear, negative compressed): write compression_<L>_between [most, least compressed]"
        if pk is None: return False, f"unknown limit key {key!r} (pristine.parse_key)"
        meas, op = pk; bad = []; texts = []
        try:
            for w, r, kn in vals:
                if op == "between":
                    (lo, tl), (hi_, th) = (bound_at(lim[0], lim_hi[0] if lim_hi else None, hi, meas, -1, r, kn),
                                           bound_at(lim[1], lim_hi[1] if lim_hi else None, hi, meas, +1, r, kn))
                    if lo > hi_: (lo, tl), (hi_, th) = (hi_, th), (lo, tl)
                    ok_ = lo <= r[meas] <= hi_; t_ = f"between {tl} and {th}"
                else:
                    b, tb = bound_at(lim, lim_hi, hi, meas, +1 if op == "max" else -1, r, kn)
                    ok_ = (r[meas] <= b + 1e-9) if op == "max" else (r[meas] >= b - 1e-9); t_ = f"{'at most' if op == 'max' else 'at least'} {tb}"
                texts.append((w, t_))
                if not ok_: bad.append((w, r[meas], t_))
        except KeyError as e:
            return False, f"[reference missing or malformed limit] {e}"
        ws = sorted(vals, key=lambda t: t[1][meas]); lo_, hi2 = ws[0], ws[-1]
        span = f"{lo_[1][meas]:.1f} ({lo_[0]}) .. {hi2[1][meas]:.1f} ({hi2[0]})" if len(vals) > 1 else f"{vals[0][1][meas]:.1f}"
        same = len({t for _, t in texts}) == 1
        ltxt = texts[0][1] if same else "per point (" + "; ".join(f"{w}: {t}" for w, t in texts[:4]) + ("; ..." if len(texts) > 4 else "") + ")"
        return not bad, (f"{len(bad)} of {len(vals)} outside: " + ", ".join(f"{w} {v:.1f} ({t})" if not same else f"{w} {v:.1f}" for w, v, t in bad[:6]) + "; " if bad else "") + f"{meas} {span}, limit {ltxt}"
    jobs = []
    for bn, b in ps.items():
        if bn.startswith("_") or not isinstance(b, dict): continue
        if "grid" in b:
            g = b["grid"]; vs = np.round(np.arange(g["from"], g["to"] + 1e-9, g["step"]), 6)
            pts = [(", ".join([f"{g['knob']} {v:g}"] + [f"{k} {c[k]:g}" for k in c]), dict(c, **{g["knob"]: float(v)})) for c in g.get("contexts", [{}]) for v in vs]
        elif "knobs" in b: pts = [(", ".join(f"{k} {v:g}" for k, v in b["knobs"].items()) or "base", dict(b["knobs"]))]
        else: pts = []
        subs = {sn: s for sn, s in b.items() if isinstance(s, dict) and "point" in s}
        jobs.append((bn, b, pts, subs))
    keys = {}
    for bn, b, pts, subs in jobs:
        for w, kn in pts: keys[json.dumps(kn, sort_keys=True)] = kn
        for s in subs.values(): keys[json.dumps(s["point"], sort_keys=True)] = s["point"]
    def run(kv):
        k, kn = kv; y = amp.render(x, kn, cab=cab)
        return k, (PR.analyse(y, ps.get("sweep")) if np.all(np.isfinite(y)) else None)
    res = dict(pool.map(run, keys.items()))
    for bn, b, pts, subs in jobs:
        vals = [(w, res[json.dumps(kn, sort_keys=True)], kn) for w, kn in pts]
        nan = [w for w, r, _ in vals if r is None]; vals = [(w, r, kn) for w, r, kn in vals if r is not None]
        if nan: R.check("pristine", f"{bn}: output", False, f"NaN/Inf at {', '.join(nan)}")
        rtag = b.get("ref"); rr = ref(rtag) if rtag else None
        where = 'grid ' + b['grid']['knob'] + ' ' + str(b['grid']['from']) + '-' + str(b['grid']['to']) if 'grid' in b else pts[0][0] if pts else '?'
        # (2026-11-29, UH-20) limits_hi {"knob", "from", "to", "limits"}: each key's limit interpolated from the block's at "from"
        # to limits_hi's at "to" along the knob's full value, flat past both; a limits_hi key the block lacks is a FAIL
        hi = b.get("limits_hi"); hl = {}
        if hi is not None:
            if not (isinstance(hi, dict) and all(k in hi for k in ("knob", "from", "to", "limits")) and hi["to"] > hi["from"]):
                R.check("pristine", f"{bn} ({where}): limits_hi", False, "malformed limits_hi: needs knob, from < to and limits"); hi = None
            else:
                hl = {k: v for k, v in hi["limits"].items() if not k.startswith("_")}
                for k in hl:
                    if k not in b.get("limits", {}): R.check("pristine", f"{bn} ({where}): limits_hi {k}", False, f"limits_hi key {k!r} has no limit in the block to interpolate from")
        for key, lim in b.get("limits", {}).items():
            if key.startswith("_") or not vals: continue
            ok, t = judge(vals, key, lim, hl.get(key) if hi else None, hi); pk = PR.parse_key(key)
            if rr and pk: t += f"; {rtag} {rr[pk[0]]:.1f}"
            R.check("pristine", f"{bn} ({where}): {key}", ok, t)
        for sn, s in subs.items():
            r = res[json.dumps(s["point"], sort_keys=True)]; w = ", ".join(f"{k} {v:g}" for k, v in s["point"].items())
            if r is None: R.check("pristine", f"{bn} {sn} ({w})", False, "NaN/Inf in the output"); continue
            for key, lim in s.items():
                if key in ("point",) or key.startswith("_"): continue
                ok, t = judge([(w, r, s["point"])], key, lim); R.check("pristine", f"{bn} {sn} ({w}): {key}", ok, t)

def pristine_limits_selftest(verbose=True):
    """(2026-11-29) pristine's limits_hi and the "vs" form on a linear mock (sustain x1.0 everywhere): limits_hi at both ends,
    the midpoint and past "to", the knob's full value from the base, a limits_hi key the block lacks (FAIL), the vs line in
    log x, its clamp, and its reference-derived points. Returns the number of failures."""
    PR = _pristine_mod(); fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    try: PR.make()
    except FileNotFoundError as e:
        if verbose: print(f"  SKIP  pristine limits: {e}")
        return 0
    class Mock:
        def __init__(s, ps): s.s = {"base": {"master": 7.0}, "fixed": {}, "pristine": ps, "gain_knobs": ["master"]}
        def render(s, x, kn, cab=False, **k): return 0.5 * np.asarray(x, float)
    class Pool:
        def map(s, f, it): return iter(list(map(f, it)))   # (2026-12-02) a one-shot iterator, as ThreadPoolExecutor.map
    import io, contextlib
    def rows(ps):
        Rp = Report()
        with contextlib.redirect_stdout(io.StringIO()): t_pristine(Mock(ps), Rp, Pool(), True)
        return {r["case"]: r for r in Rp.rows}
    hi = {"knob": "master", "from": 6, "to": 8, "limits": {"sustain_max": 2.5}}
    r = rows({"lead": {"grid": {"knob": "master", "from": 5, "to": 9, "step": 1}, "limits": {"sustain_max": 0.5}, "limits_hi": hi},
              "base": {"knobs": {}, "limits": {"sustain_max": 0.5}, "limits_hi": hi},
              "bad": {"knobs": {}, "limits": {"sustain_max": 9}, "limits_hi": dict(hi, limits={"sustain_min": 0})},
              "vs": {"knobs": {}, "limits": {"sustain_max": {"vs": "P4_sustain", "log_x": True, "points": [[0.5, 0.0], [2, 3.0]]}}},
              "vs_clamp": {"knobs": {}, "limits": {"sustain_max": {"vs": "P4_sustain", "log_x": True, "points": [[0.5, 0.0], [2, 3.0]], "clamp_max": 0.5, "clamp_below_x": 1.4}}},
              "vs_refs": {"knobs": {}, "limits": {"sustain_max": {"vs": "P4_sustain", "log_x": True, "points": {"refs": ["john", "slo_punch54"], "offset_db": 0.5}}}}})
    g = next((v for k, v in r.items() if k.startswith("lead") and k.endswith("sustain_max")), None)
    gd = g["detail"] if g else ""
    chk("limits_hi along the grid", g and g["status"] == "FAIL" and "2 of 5 outside" in gd and "master 5 " in gd and "master 6 " in gd and "0.50 of the way" in gd,
        gd[:230])
    b = next((v for k, v in r.items() if k.startswith("base") and k.endswith("sustain_max")), None)
    chk("limits_hi at the base's value", b and b["status"] == "PASS" and "0.50 of the way" in b["detail"], b["detail"][:160] if b else "no row")
    m = next((v for k, v in r.items() if "limits_hi sustain_min" in k), None)
    chk("a limits_hi key the block lacks", m is not None and m["status"] == "FAIL", (m["detail"] if m else "no row"))
    v = next((x for k, x in r.items() if k.startswith("vs (") and k.endswith("sustain_max")), None)
    chk("vs, log x", v and v["status"] == "PASS" and "at most 1.5" in v["detail"], v["detail"][:160] if v else "no row")
    c = next((x for k, x in r.items() if k.startswith("vs_clamp") and k.endswith("sustain_max")), None)
    chk("vs, clamped", c and c["status"] == "FAIL" and "clamped to 0.5" in c["detail"], c["detail"][:160] if c else "no row")
    f = next((x for k, x in r.items() if k.startswith("vs_refs") and k.endswith("sustain_max")), None)
    if f and "reference missing" not in f["detail"]:
        chk("vs, points from the references", f["status"] == "PASS" and "john (" in f["detail"] and "slo_punch54 (" in f["detail"], f["detail"][:200])
    return fails

def pristine_selftest(verbose=True):
    """the pristine measures on known cases (see CHANGELOG 2026-11-29); returns the number of failures"""
    PR = _pristine_mod(); fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    try: x = PR.make().astype(float)
    except FileNotFoundError as e:
        if verbose: print(f"  SKIP  pristine: {e}")
        return 0
    import soundfile as sf
    h = os.path.expanduser("~/Documents/REAPER Media/studio-tools/handoffs/uh20-helpers/pristine/pristine_stim.wav")
    if os.path.exists(h):
        s, _ = sf.read(h); d = float(np.max(np.abs(s[:len(x)] - x[:len(s)]))); chk("stimulus", d < 1e-6 and abs(len(s) - len(x)) == 0, f"the builder's pristine_stim.wav reproduced, max difference {d:.1e}")
    lin = PR.analyse(x)
    chk("a linear system", abs(lin["sustain"] - 1) < 0.05 and max(abs(lin[f"compression_{L}"]) for L in PR.LV) < 0.05 and lin["thd_-12"] < -80,
        f"sustain x{lin['sustain']:.3f}, compression within {max(abs(lin[f'compression_{L}']) for L in PR.LV):.3f} dB, THD at -12 {lin['thd_-12']:.0f} dB")
    g = 10 ** (6 / 20); lg = PR.analyse(0.5 * np.tanh(4 * x)); lg6 = PR.analyse(g * 0.5 * np.tanh(4 * x))
    inv = ["fizz_-12", "h2h3_-12", "rolloff_-12", "odd_chord18", "spread_chord18", "lows", "sb165", "tail", "sustain", "compression_-6"]
    dd = max(abs(lg[k] - lg6[k]) for k in inv); chk("output level", dd < 0.05, f"+6 dB on the output moves no ratio measure by over 0.05 dB (worst {dd:.3f})")
    # equal THD at -12 dBFS: a hard clipper has more fizz and a shallower roll-off than tanh (higher-order products: Geddes & Lee 2003)
    thd_t = lg["thd_-12"]; lo, hi = 0.01, 1.0
    for _ in range(40):
        c = (lo + hi) / 2; y12 = np.clip(x, -c, c); f, S = PR.spectrum(y12, 8.5 + 0.4, 8.5 + 1.4)   # (the -12 dBFS step)
        t_ = PR.db10(sum(PR.comp(f, S, 220 * k) for k in range(2, 6)) / PR.comp(f, S, 220))
        lo, hi = (lo, c) if t_ < thd_t else (c, hi)
        if abs(t_ - thd_t) < 0.05: break
    hc = PR.analyse(np.clip(x, -c, c))
    chk("hard vs soft clipping", hc["fizz_-12"] > lg["fizz_-12"] + 6 and hc["rolloff_-12"] > lg["rolloff_-12"],
        f"at THD {lg['thd_-12']:.1f} / {hc['thd_-12']:.1f} dB: fizz tanh {lg['fizz_-12']:.1f}, hard {hc['fizz_-12']:.1f} dB; roll-off {lg['rolloff_-12']:.1f} / {hc['rolloff_-12']:.1f} dB/oct")
    sq = PR.analyse(x + 0.3 * x ** 2 / 0.5)
    chk("even-order nonlinearity", sq["h2h3_-12"] > 30 and sq["even_chord18"] > sq["odd_chord18"] + 20, f"x + k x^2: H2-H3 {sq['h2h3_-12']:+.0f} dB, IMD even {sq['even_chord18']:.0f} / odd {sq['odd_chord18']:.0f} dB")
    lt = os.path.expanduser("~/Documents/REAPER Media/studio-tools/jfet-pre/lead_targets.json"); td = os.path.expanduser(PR.REFS)
    if os.path.exists(lt):
        T = json.load(open(lt)); rows = []
        for tag in ("full20s", "fresh_crunch", "slo_punch54", "john"):
            p = os.path.join(td, f"t_{tag}.wav")
            if tag in T and os.path.exists(p):
                y, _ = sf.read(p); y = y.mean(1) if y.ndim > 1 else y; cm = PR.compression(y); rows.append((tag, max(abs(cm[L] - c0) for L, c0 in zip(PR.LV, T[tag]["comp"])), cm[-6]))
        if rows: chk("compression as lead_targets", all(d < 0.01 for _, d, _ in rows), "; ".join(f"{t} at -6 {c6:.2f} dB (worst step off {d:.3f})" for t, d, c6 in rows))
    return fails
TESTS["pristine"] = t_pristine

# ---------------------------------------------------------------- onset_duck (2026-11-29: the dip-and-swell gap)
# Why: the UH-20's limiter ducked every hard pick by about 10 dB for 70 ms and swelled back, a sound Clay explicitly rejects; the
# pump check (a held note's rise) passed it at 0.08 dB and only the sweep's dropout rule caught it, by chance. The check: single
# picked notes (A2, D3, E4) and E power chords at soft / medium / hard picking (0.05 / 0.15 / 0.5 peak, the guitar DI's range),
# each alone after 0.6 s of silence, and isolated onsets in Clay's four real DIs (web-recordings, each cut with the 1 s of playing before it: a pick with no other pick in the
# 200 ms before or the 320 ms after, and no softer re-pick (its envelope never rising 3 dB over its running minimum 15-300 ms
# after), the strongest six of each (three in quick)). For each onset the amp's gain trajectory g(t) = the output's
# envelope less the input's (5 ms RMS, 1 ms hop, dB; the output aligned by its own latency): the input's own decay, however its
# shape, is taken out, so a smooth decay is never a duck. g at the input's attack peak and g's mean over 150-300 ms after the pick
# define a straight line; FAIL if g falls more than onset_duck_db (2 dB) below that line anywhere 15-150 ms after the pick (a
# dip, then a swell back to the sustain). (2026-11-29, coordinator's ruling) and below the amp's own static expectation: each
# setting's steady compression curve for each onset, from a multi-tone of that onset's own partials (up to 5, within 15 dB; one
# sine when one dominates), at the input's level at that instant; the depth is the
# smaller of the two dips, so a fast-attack limiter's L-shaped envelope (a pick spike, then an even sustain) is no duck, while a
# gain held under the static curve (a peak-detector hold, a lagging sag rail) still is. References keep the line measure. (The same setting's render of the input 40 dB down stands for the input: the amp's
# linear EQ moves a real note's envelope as its spectrum changes, up to 3 dB, and that is not a duck.) Grid: spec onset_duck.grid {knob: [values]} (every combination; quick tier: each knob's
# ends), on top of the base, plus the hot corners; amps without the field run the hot corners only.
LIMITS["onset_duck_db"] = 2.0
ONSET_DIS = 4

def _env_db_1ms(y, win=0.005):
    n = int(win * SR); c = np.concatenate([[0], np.cumsum(np.asarray(y, float) ** 2)]); h = SR // 1000
    i = np.arange(0, len(y) - n, h); return 10 * np.log10((c[i + n] - c[i]) / n + 1e-20)

def onset_stimulus(quick):
    """(x, [(name, onset sample)]): the synthetic picks, then the real DIs' windows (the same windows for every setting)"""
    rng = np.random.default_rng(11); parts = []; ons = []; pos = 0; gap = np.zeros(int(0.6 * SR))
    E2 = 82.41; st = lambda k: E2 * 2 ** (k / 12)
    ev = [(f"{nm} {lv}", (lambda kk=kk, a=a: pluck(st(kk), 0.9, a, rng)) if not ch else (lambda a=a: sum(pluck(st(d), 0.9, a / 2, rng) for d in (0, 7, 12))))
          for nm, kk, ch in (("A2", 5, False), ("D3", 10, False), ("E4", 24, False), ("E5 chord", 0, True)) for lv, a in (("soft", 0.05), ("medium", 0.15), ("hard", 0.5))]
    for nm, mk in ev:
        s = mk(); parts += [gap, s]; ons.append((nm, pos + len(gap))); pos += len(gap) + len(s)
    per = 3 if quick else 6; ONSET_SEGMENTS.clear(); ONSET_SEGMENTS["synthetic"] = (0, pos); ONSET_MISSING.clear()
    for p in ALIAS_MUSIC_DIS[:ONSET_DIS]:
        x, path = load_real_di(p)
        if x is None: ONSET_MISSING.append(p); continue
        seg0 = pos
        e = _env_db_1ms(x); found = []
        for i in range(60, len(e) - 330):
            if e[i] - e[i - 20] >= 10 and e[i] >= e[i - 1] and e[i] > e[max(0, i - 50):i].mean() + 10:
                pk = i + int(np.argmax(e[i:i + 30]))
                if not found or i - found[-1][0] > 200: found.append((i, e[pk]))
        iso = [(i, L) for j, (i, L) in enumerate(found) if (j == 0 or i - found[j - 1][0] > 200) and (j == len(found) - 1 or found[j + 1][0] - i > 320)]
        # (and no softer re-pick: the input's envelope may not rise 3 dB over its running minimum 15-300 ms after the pick)
        iso = [(i, L) for i, L in iso if i + 300 < len(e) and np.max(e[i + 15:i + 300] - np.minimum.accumulate(e[i + 15:i + 300])) <= 3.0]
        for i, L in sorted(iso, key=lambda t: -t[1])[:per]:
            # each onset in its own context: the 1 s of playing before it (the amp's real state), the pick, 0.5 s after
            c0 = max(0, i * (SR // 1000) - SR); seg = x[c0:i * (SR // 1000) + SR // 2].copy(); f = int(0.01 * SR); seg[:f] *= np.linspace(0, 1, f); seg[-f:] *= np.linspace(1, 0, f)
            ons.append((f"{os.path.splitext(os.path.basename(path))[0]} {i / 1000:.2f} s", pos + len(gap) + (i * (SR // 1000) - c0) - int(0.005 * SR)))
            parts += [gap, seg]; pos += len(gap) + len(seg)
        ONSET_SEGMENTS[os.path.splitext(os.path.basename(path))[0]] = (seg0, pos)
    parts.append(gap); return np.concatenate(parts), ons

ONSET_SEGMENTS, ONSET_MISSING = {}, []   # (filled by onset_stimulus: each part's sample range; the DIs not found)
def ONSET_MISSING_FULL():
    """the DIs missing from the full onset stimulus (in CI a measured reference is then judged on the segments present: the
    synthetic picks always, each real DI whose file is here)"""
    onset_stimulus(False); return list(ONSET_MISSING)
def onset_segment_shas(x):
    """{segment: sha256} of the stimulus's parts (the synthetic picks and each DI's), as float32"""
    import hashlib
    return {k: hashlib.sha256(np.asarray(x[a:b], np.float32).tobytes()).hexdigest() for k, (a, b) in ONSET_SEGMENTS.items()}

ONSET_CAP_MARGIN_DB = 1.5   # (2026-11-29, coordinator's ruling) onset_duck.reference.cap's default margin: the middle of the 1-2 dB
                            # transient-level JND; ruled after Rindu's Sag 5.6 V read 0.3 dB over the 1.0 dB cap on one pick
ONSET_STATIC_FREQS = (82.41, 164.81, 329.63, 659.26, 1318.5)
ONSET_STATIC_LEVELS = tuple(range(-50, 1, 5))

def onset_static_stimulus(freqs=ONSET_STATIC_FREQS, levels=ONSET_STATIC_LEVELS, step=0.5):
    """steady tones for the static compression curve: at each frequency, levels (dBFS rms) rising in steps of step s, 0.3 s of
    silence between the frequencies; returns (x, [(f, L, s0, s1)]) with s0..s1 each step's last 0.2 s"""
    parts, idx, pos = [], [], 0; n = int(step * SR); t = np.arange(n) / SR; gap = np.zeros(int(0.3 * SR))
    for f in freqs:
        for L in levels:
            a = np.sqrt(2) * 10 ** (L / 20); seg = a * np.sin(2 * np.pi * f * t); parts.append(seg); idx.append((f, L, pos + n - int(0.2 * SR), pos + n)); pos += n
        parts.append(gap); pos += len(gap)
    return np.concatenate(parts), idx

def onset_static_curve(render, freqs=ONSET_STATIC_FREQS):
    """the setting's static compression curve on steady tones: {"freqs", "levels", "g_low": [nf, nl] (out less the 40 dB-down
    render's out, dB: the frame onset_duck_measure uses with yl), "g_in": [nf, nl] (out less in)}; render(x) -> y"""
    x, idx = onset_static_stimulus(freqs); y = np.asarray(render(x), float); yl = np.asarray(render(x * 0.01), float) * 100.0
    lv = lambda v, a, b: 10 * np.log10(np.mean(v[a:b] ** 2) + 1e-30)
    gl = np.array([[lv(y, a, b) - lv(yl, a, b) for (f_, L, a, b) in idx if f_ == f] for f in freqs])
    gi = np.array([[lv(y, a, b) - L for (f_, L, a, b) in idx if f_ == f] for f in freqs])
    return {"freqs": list(freqs), "levels": list(ONSET_STATIC_LEVELS), "g_low": gl, "g_in": gi}

def onset_partials(x, o, n=5, within_db=15.0):
    """the onset's own spectrum: its strongest partials (up to n, within within_db of the strongest) in the input's 150-300 ms
    window after the pick: [(Hz, relative amplitude, phase)]; one partial when one dominates"""
    seg = np.asarray(x, float)[o + int(0.15 * SR):o + int(0.30 * SR)]; w = np.hanning(len(seg)); F = np.fft.rfft(seg * w); fq = np.fft.rfftfreq(len(seg), 1 / SR)
    A = np.abs(F); A[fq < 50] = 0; pk = [i for i in range(1, len(A) - 1) if A[i] >= A[i - 1] and A[i] > A[i + 1]]
    pk = sorted(pk, key=lambda i: -A[i]); out = []
    for i in pk:
        if len(out) >= n or A[i] < A[pk[0]] * 10 ** (-within_db / 20): break
        if all(abs(fq[i] - f) > 25 for f, _, _ in out):
            d = 0.5 * (np.log(A[i - 1] + 1e-30) - np.log(A[i + 1] + 1e-30)) / (np.log(A[i - 1] + 1e-30) - 2 * np.log(A[i] + 1e-30) + np.log(A[i + 1] + 1e-30) + 1e-30)
            out.append((float(fq[i] + d * SR / len(seg)), float(A[i] / A[pk[0]]), float(np.angle(F[i]))))
    return out

def onset_static_multi(x, ons, step=0.5):
    """(2026-11-29, the UH-20 builder's finding) each onset's static curve from a steady multi-tone with its own partials (their
    relative levels and phases from its 150-300 ms window), swept in 5 dB steps over the levels its envelope spans (5 dB past
    each end, within -60..0 dBFS rms): two strong partials compress about 3 dB more through a static saturator than one sine at
    the same rms, so a single-sine curve reads a static nonlinearity as a duck. Returns (stimulus, [(onset, L, s0, s1)])"""
    ex = _env_db_1ms(x); parts, idx, pos = [], [], 0; n = int(step * SR); t = np.arange(n) / SR; gap = np.zeros(int(0.3 * SR))
    for nm, o in ons:
        P_ = onset_partials(x, o)
        if not P_: continue
        i0 = o // (SR // 1000); e = ex[i0:i0 + 300]
        lo = max(-60, 5 * int(np.floor(e.min() / 5)) - 5); hi = min(0, 5 * int(np.ceil(e.max() / 5)) + 5)
        base = sum(a * np.sin(2 * np.pi * f * t + ph) for f, a, ph in P_); base /= np.sqrt(np.mean(base ** 2))
        for L in range(lo, hi + 1, 5):
            parts.append(base * 10 ** (L / 20)); idx.append((nm, L, pos + n - int(0.2 * SR), pos + n)); pos += n
        parts.append(gap); pos += len(gap)
    return (np.concatenate(parts) if parts else np.zeros(1)), idx

def onset_static_curves(render, x, ons):
    """{onset: {"levels", "g_low", "g_in"}} from onset_static_multi through render (and its 40 dB-down twin)"""
    st, idx = onset_static_multi(x, ons); y = np.asarray(render(st), float); yl = np.asarray(render(st * 0.01), float) * 100.0
    lv = lambda v, a, b: 10 * np.log10(np.mean(v[a:b] ** 2) + 1e-30); out = {}
    for nm, L, a, b in idx:
        d = out.setdefault(nm, {"levels": [], "g_low": [], "g_in": []}); d["levels"].append(L); d["g_low"].append(lv(y, a, b) - lv(yl, a, b)); d["g_in"].append(lv(y, a, b) - L)
    return out

def onset_duck_measure(x, y, ons, yl=None, static=None, detail=False):
    """[(name, worst dip dB below the line, at ms)] for each onset; y aligned to x by its latency first. With yl (the same
    setting's render of the input 40 dB down, scaled back up), the trajectory is env(y) - env(yl): the level-dependent gain only.
    A real note's spectrum changes as it rings (the attack's highs die first), and the amp's own linear EQ turns that into up to
    3 dB of envelope movement (UH-20 Drive 0 and Rindu at its base, both on the same Red Rocks onsets), which is not a duck.
    (2026-11-29, coordinator's ruling) With static (onset_static_curve), the depth at each instant is the smaller of the dip
    below the line and the dip below the amp's own static expectation (its steady-tone curve at the input's current level, at
    the onset's dominant frequency, interpolated in log f): a fast-attack limiter's pick spike then even sustain is no duck, a
    gain held below what the amp gives at that level (a peak-detector hold, a lagging sag rail) is. detail: also the line dip."""
    m = min(len(x), len(y)); X = np.fft.rfft(x[:m], 2 * m); Y = np.fft.rfft(y[:m], 2 * m); cc = np.fft.irfft(Y * np.conj(X), 2 * m)
    lag = int(np.argmax(np.abs(np.r_[cc[:int(0.01 * SR)], cc[-int(0.01 * SR):]])))
    lag = lag if lag < int(0.01 * SR) else lag - 2 * int(0.01 * SR)
    y = np.roll(y[:m], -lag); ex = _env_db_1ms(x[:m]); ey = _env_db_1ms(y)
    g = ey - (_env_db_1ms(np.roll(np.asarray(yl, float)[:m], -lag)) if yl is not None else ex); out = []
    for nm, o in ons:
        i0 = o // (SR // 1000)
        if i0 + 300 >= len(g): continue
        tp = i0 + int(np.argmax(ex[i0:i0 + 30])); gs = 10 * np.log10(np.mean(10 ** (g[i0 + 150:i0 + 300] / 10)))
        t = np.arange(i0 + 15, i0 + 150); line = g[tp] + (gs - g[tp]) * (t - tp) / max(i0 + 225 - tp, 1)
        dl = line - g[t]
        if static is not None and (nm in static.get("per_onset", {}) or "freqs" in static):
            if nm in static.get("per_onset", {}):   # the onset's own multi-tone curve
                c_ = static["per_onset"][nm]; lvls, row = c_["levels"], np.array(c_["g_low" if yl is not None else "g_in"])
            else:   # single sines at the dominant frequency (the fallback)
                seg = x[o + int(0.02 * SR):o + int(0.15 * SR)]; F = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))); fq = np.fft.rfftfreq(len(seg), 1 / SR)
                f0 = float(fq[np.argmax(F * (fq > 60))]); lf = np.log(np.array(static["freqs"])); G = static["g_low" if yl is not None else "g_in"]
                row = np.array([np.interp(np.log(max(f0, 1.0)), lf, G[:, j]) for j in range(G.shape[1])]); lvls = static["levels"]
            tt = np.arange(i0 + 5, i0 + 160); ds = np.interp(ex[tt], lvls, row) - g[tt]   # (flat past the curve's ends)
            # (over 20 ms: a chord's beating moves a 5 ms envelope faster than any detector follows; a duck lasts tens of ms)
            ds = np.convolve(ds, np.ones(20) / 20, "same")[10:10 + len(t)]
            d = np.minimum(dl, ds)
        else: d = dl
        k = int(np.argmax(d)); out.append((nm, float(d[k]), int(t[k] - i0)) + ((float(dl.max()),) if detail else ()))
    return out

class OnsetRefStale(Exception):
    """a measured reference JSON that does not belong to this suite's stimulus or measure: a FAIL, never a fallback"""

def onset_measure_version():
    """the onset measure's version: a hash of the code that turns a render into per-onset ducks (onset_duck_measure and its
    envelope), so any change to the measure invalidates every measured JSON written before it"""
    import hashlib, inspect
    src = inspect.getsource(onset_duck_measure) + inspect.getsource(_env_db_1ms)
    return "onset-line-" + hashlib.sha256(src.encode()).hexdigest()[:16]

def onset_stimulus_sha256():
    import hashlib
    return hashlib.sha256(onset_stimulus(False)[0].astype(np.float32).tobytes()).hexdigest()

def _file_sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(os.path.expanduser(path), "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()

_MEASURED = {}
def _measured_entry(spec):
    """'measured:<json>#<key>' -> the entry, checked against this suite's stimulus and measure version (OnsetRefStale if not)"""
    pth, key = spec[len("measured:"):].split("#", 1); pth = os.path.expanduser(pth)
    if pth not in _MEASURED:
        if not os.path.exists(pth): raise FileNotFoundError(f"measured reference JSON {pth} not found")
        J = json.load(open(pth))
        ok_ci = False
        if J.get("stimulus_sha256") != onset_stimulus_sha256() and CI["on"] and ONSET_MISSING_FULL() and J.get("segments_sha256"):
            # (CI mode) the stimulus differs only by Clay's private DIs being absent: every present segment must match
            cur = onset_segment_shas(onset_stimulus(False)[0]); ok_ci = all(J["segments_sha256"].get(k) == v for k, v in cur.items())
        if J.get("stimulus_sha256") != onset_stimulus_sha256() and not ok_ci:
            raise OnsetRefStale(f"{pth} was measured on another onset stimulus (sha256 {str(J.get('stimulus_sha256'))[:12]}..., this suite's {onset_stimulus_sha256()[:12]}...): re-render and re-measure (amp_sanity.py --measure-onset-refs)")
        if J.get("measure_version") != onset_measure_version():
            raise OnsetRefStale(f"{pth} was measured by onset measure {J.get('measure_version')}, this suite's is {onset_measure_version()}: re-measure it (amp_sanity.py --measure-onset-refs)")
        _MEASURED[pth] = J
    e = _MEASURED[pth]["entries"].get(key)
    if e is None: raise FileNotFoundError(f"no entry {key!r} in {pth}")
    return e

def _render_ducks(render, low, xs, ons, use_low=True):
    """{onset: dB} for one reference render: a path (with its 40 dB-down twin low, if any) measured live, or a measured JSON
    entry 'measured:<json>#<key>' (its ducks with the twin, or with the input as reference when use_low is False)"""
    if isinstance(render, str) and render.startswith("measured:"):
        e = _measured_entry(render); return e["ducks" if use_low else "ducks_in"]
    y, _ = load_real_di(render)
    if y is None: raise FileNotFoundError(f"reference render {render} not found")
    yl = None
    if use_low and low:
        yl, _ = load_real_di(low)
        if yl is None: raise FileNotFoundError(f"reference render {low} (40 dB down) not found")
    fit = lambda v: v[:len(xs)] if len(v) >= len(xs) else np.r_[v, np.zeros(len(xs) - len(v))]
    return {n: d for n, d, _ in onset_duck_measure(xs, fit(y), ons, fit(yl) if yl is not None else None)}

def measure_onset_refs(block, out, sources=None):
    """(--measure-onset-refs) every render in an onset_duck.reference block (renders, cap.renders, spice.renders,
    spice.grid.points; a cap list's every item) measured by the suite's own onset measure, with and without its twin, into a JSON with the stimulus's
    SHA-256, the measure version, each render's (and twin's) SHA-256 and its source; keys: tag, cap/<tag>, spice/<tag>,
    grid/<point>. Returns the JSON dict."""
    xs, ons = onset_stimulus(False); sources = sources or {}; ent = {}
    def add(key, r, lo):
        if isinstance(r, str) and r.startswith("measured:"): return
        ent[key] = {"render": r, "render_sha256": _file_sha256(r), "render_low": lo, "render_low_sha256": _file_sha256(lo) if lo else None,
                    "source": sources.get(key, block.get("sources", {}).get(key, "unspecified")),
                    "ducks": _render_ducks(r, lo, xs, ons), "ducks_in": _render_ducks(r, None, xs, ons, use_low=False)}
    for t, r in block.get("renders", {}).items(): add(t, r, block.get("renders_low", {}).get(t))
    c = block.get("cap") or {}
    if isinstance(c, list):   # (2026-11-29, Rindu) a blended cap list: every item; keys cap/<tag>, or cap<i>/<tag> if tags collide
        tg = [t for ci_ in c for t in ci_.get("renders", {})]; pref = (lambda i: f"cap{i}") if len(tg) != len(set(tg)) else (lambda i: "cap")
        for i, ci_ in enumerate(c):
            for t, r in ci_.get("renders", {}).items(): add(f"{pref(i)}/{t}", r, ci_.get("renders_low", {}).get(t))
    else:
        for t, r in c.get("renders", {}).items(): add(f"cap/{t}", r, c.get("renders_low", {}).get(t))
    sp = block.get("spice") or {}
    for t, r in sp.get("renders", {}).items(): add(f"spice/{t}", r, sp.get("renders_low", {}).get(t))
    for k, e in (sp.get("grid", {}) or {}).get("points", {}).items():
        if e.get("render"): add(f"grid/{k}", e["render"], e.get("render_low"))
    J = {"stimulus_sha256": onset_stimulus_sha256(), "measure_version": onset_measure_version(), "segments_sha256": onset_segment_shas(onset_stimulus(False)[0]), "suite": "amp_sanity.py onset_duck (line measure; references do not use the static rule)",
         "entries": ent}
    json.dump(J, open(out, "w"), indent=1); return J

def onset_reference(amp, od):
    """(2026-11-29; approved) onset_duck.reference: {"renders": {tag: path}, "renders_low": {tag: path} (optional: each render's
    40 dB-down twin, scaled back up, as the amp's own reference; without it the input stands in), "di": path (the input the
    renders are of: the suite's full onset stimulus, written by amp_sanity.py --write-onset-stimulus PATH; checked against it),
    "match": {tag: {knob: value}} (or {knob: {tag: value}}), "margin_db" (1), "spice": {"renders", "renders_low", "match",
    "region": {"knob", "from", "to"}} (netlist renders of the same stimulus; over the region, each onset's reference duck
    interpolated linearly along the knob between the nearest spice tags, flat past the outermost)}. Returns (ducks, err):
    ducks = {"caps": [(match knobs, {onset: dB})], "spice": (region, [(match knobs, {onset: dB})]) | None, "margin": dB}"""
    ref = od.get("reference")
    if not ref: return None, None
    import soundfile as sf
    xs, ons = onset_stimulus(False)
    if ref.get("di"):
        xd, _ = load_real_di(ref["di"])
        if xd is None: return None, f"no reference stimulus file {ref['di']}"
        if len(xd) != len(xs) or np.max(np.abs(xd - xs)) > 1e-4: return None, f"{ref['di']} is not the suite's onset stimulus (amp_sanity.py --write-onset-stimulus)"
    def tagducks(g, tags, low=True):
        """{tag: {onset: dB}} for the tags' renders (each with its renders_low twin as reference when low and given)"""
        out = {}
        for tag in tags:
            pth = g.get("renders", {}).get(tag)
            if pth is None: raise FileNotFoundError(f"no render for tag {tag!r}")
            out[tag] = _render_ducks(pth, g.get("renders_low", {}).get(tag), xs, ons, use_low=low)
        return out
    def build_cap(ref):
        """the cap: one object (its fade relaxes it toward ref + margin, as before), or (2026-11-29, Rindu) a list of caps blended
        by weight (each item's fade {knob, from, to, dir "in" | "out"} its weight; no fade: 1), with the reference's cap_fade
        relaxing the blend; per item, the worst duck over its renders + its margin_db"""
        c = ref.get("cap")
        if not c: return None
        def one(ci):
            cd = tagducks(ci, list(ci["renders"]))
            return {"margin": float(ci.get("margin_db", ONSET_CAP_MARGIN_DB)), "duck": {n: max(cd[t][n] for t in cd) for n in next(iter(cd.values()))}, "tags": sorted(cd)}
        if isinstance(c, dict): return dict(one(c), fade=c.get("fade"))
        return {"blend": [dict(one(ci), weight=ci.get("fade")) for ci in c], "fade": ref.get("cap_fade")}
    def group(g):
        mt = g.get("match", {})
        if mt and not set(mt) <= set(g.get("renders", {})):   # the {knob: {tag: value}} form: transposed
            tags = {t for v in mt.values() for t in v}; mt = {t: {k: v[t] for k, v in mt.items() if t in v} for t in tags}
        out = []
        for tag, pth in g.get("renders", {}).items():
            out.append((mt.get(tag, {}), _render_ducks(pth, g.get("renders_low", {}).get(tag), xs, ons), tag))
        return out
    try:
        al = ref.get("along")
        if al:   # (2026-11-29, Hanwell) captures anchored along a knob
            used = sorted({t for _, ts in al["anchors"] for t in ts}); diag = list(al.get("diagnostic", []))
            d_low = tagducks(ref, used); d_in = tagducks(ref, used, low=False); d_dg = tagducks(ref, diag) if diag else {}
            anc = sorted((float(v), list(ts)) for v, ts in al["anchors"])
            mk = lambda D: [(v, {n: max(D[t][n] for t in ts) for n in D[ts[0]]}, "+".join(ts)) for v, ts in anc]
            cap = build_cap(ref)
            return {"along": {"knob": al["knob"], "anchors": mk(d_low), "anchors_in": mk(d_in), "diag": d_dg}, "caps": [], "spice": None, "sgrid": None,
                    "cap": cap, "margin": float(ref.get("margin_db", 1.0))}, None
        caps = group(ref); sp = ref.get("spice"); spice = (sp["region"], group(sp)) if sp and "region" in sp else None
        sgrid = None
        if sp and "grid" in sp:   # (2026-11-29, Rindu) an N-dimensional grid of netlist renders
            gk = list(sp["grid"]["knobs"]); pts_ = {}; miss = []
            for key, e in sp["grid"]["points"].items():
                e = {"render": e} if isinstance(e, str) else e   # (a point may be a measured entry: "measured:<json>#grid/<point>")
                vv = tuple(float(z) for z in key.split(","))
                if len(vv) != len(gk): raise KeyError(f"spice.grid point {key!r} has {len(vv)} values for {len(gk)} knobs")
                try: pts_[vv] = _render_ducks(e["render"], e.get("render_low"), xs, ons) if e.get("render") else None
                except FileNotFoundError: pts_[vv] = None
                if pts_[vv] is None: pts_.pop(vv); miss.append(key)
            axes = [sorted({k_[i] for k_ in list(pts_) + [tuple(float(z) for z in m.split(",")) for m in miss]}) for i in range(len(gk))]
            sgrid = {"knobs": gk, "axes": axes, "points": pts_, "missing": miss}
        cap = build_cap(ref)   # (2026-11-29, Rindu) the cap: real amps' worst duck at each onset bounds the reference
    except OnsetRefStale as e:
        return None, "STALE " + str(e)
    except (FileNotFoundError, KeyError) as e:
        return None, str(e)
    return {"caps": caps, "spice": spice, "sgrid": sgrid, "cap": cap, "margin": float(ref.get("margin_db", 1.0))}, None

def onset_cap_weight(amp, fade, kn):
    """a blended cap's weight at a point: dir "in" clamp((knob - from) / (to - from)), "out" one less that, no fade 1"""
    if not fade: return 1.0
    v = float({**amp.s.get("fixed", {}), **amp.s["base"], **kn}.get(fade["knob"], 0.0)); w = float(np.clip((v - fade["from"]) / (fade["to"] - fade["from"]), 0.0, 1.0))
    return w if fade.get("dir", "in") == "in" else 1.0 - w

def onset_cap_value(amp, cap, on, kn):
    """the cap at an onset and point (before cap_fade): one cap's duck + margin, or the weight-normalised blend of a list's
    (Rindu's evalts.py: (1 - w) amp cap + w Drive cap); None where there is no cap (no cap, or every weight 0)"""
    if not cap: return None
    if "blend" not in cap: return cap["duck"][on] + cap["margin"] if on in cap["duck"] else None
    ws = [(onset_cap_weight(amp, c["weight"], kn), c) for c in cap["blend"] if on in c["duck"]]; W = sum(w for w, _ in ws)
    if W <= 0: return None
    return sum(w * (c["duck"][on] + c["margin"]) for w, c in ws) / W

def _onset_ref_limits(amp, refd, kn, inp=False):
    """{onset: reference duck} for a setting (the largest over matching captures; the spice line over its region; or the
    "along" line at the setting's full knob value, from each anchor's largest duck; inp: the input-referenced anchors), and a text"""
    full = {**amp.s.get("fixed", {}), **amp.s["base"], **kn}; out = {}; src = []
    if refd.get("along"):
        al = refd["along"]; A_ = al["anchors_in" if inp else "anchors"]; v = float(full.get(al["knob"], 0.0)); xs_ = [a[0] for a in A_]
        for n in A_[0][1]: out[n] = float(np.interp(v, xs_, [a[1].get(n, -99.0) for a in A_]))
        return out, f"along {al['knob']} {v:g} ({' / '.join(f'{a[0]:g}: {a[2]}' for a in A_)})"
    same = lambda m, skip=None: all(abs(float(full.get(k, 0.0)) - float(v)) < 1e-6 for k, v in m.items() if k != skip)
    for m, d, tag in refd["caps"]:
        if m and same(m):
            src.append(tag)
            for n, v in d.items(): out[n] = max(out.get(n, -99.0), v)
    sg = refd.get("sgrid"); gmiss = None
    if sg:   # multilinear over the cell holding the point (clamped at the grid's edges); a missing corner: no reference here
        vals = [float(np.clip(float(full.get(k, 0.0)), ax[0], ax[-1])) for k, ax in zip(sg["knobs"], sg["axes"])]
        lo_hi = []
        for v, ax in zip(vals, sg["axes"]):
            j = int(np.clip(np.searchsorted(ax, v, side="right") - 1, 0, max(len(ax) - 2, 0))); a0, a1 = ax[j], ax[min(j + 1, len(ax) - 1)]
            lo_hi.append((a0, a1, 0.0 if a1 == a0 else (v - a0) / (a1 - a0)))
        import itertools
        corners = list(itertools.product(*[(0, 1)] * len(vals))); acc = {}; ok_ = True
        for c in corners:
            key = tuple(lh[1] if b else lh[0] for lh, b in zip(lo_hi, c)); w = float(np.prod([lh[2] if b else 1 - lh[2] for lh, b in zip(lo_hi, c)]))
            if key not in sg["points"]:
                ok_ = False; gmiss = ",".join(f"{z:g}" for z in key); break
            for n, d_ in sg["points"][key].items(): acc[n] = acc.get(n, 0.0) + w * d_
        if ok_:
            src.append("spice grid " + ", ".join(f"{k} {v:g}" for k, v in zip(sg["knobs"], vals)))
            for n, v in acc.items(): out[n] = max(out.get(n, -99.0), v)
        else: src.append(f"[spice grid corner {gmiss} missing: 2 dB here]")
    if refd["spice"]:
        rg, sps = refd["spice"]; k = rg["knob"]; v = float(full.get(k, 0.0))
        cands = sorted(((float(m.get(k, 0.0)), d, tag) for m, d, tag in sps if same(m, skip=k)), key=lambda t: t[0])
        if cands and rg["from"] - 1e-9 <= v <= rg["to"] + 1e-9:
            xs_ = [c[0] for c in cands]; src.append(f"spice {k} {v:g} ({'/'.join(c[2] for c in cands)})")
            for n in cands[0][1]:
                val = float(np.interp(v, xs_, [c[1].get(n, -99.0) for c in cands])); out[n] = max(out.get(n, -99.0), val)
    return out, ", ".join(src)

def t_onset_duck(amp, R, pool, quick):
    print("onset_duck: no dip-and-swell after a pick (the amp's gain trajectory against the line from the attack to the sustain)")
    od = amp.s.get("onset_duck", {}); grid = od.get("grid", {})
    import itertools
    pts = []
    if grid:
        ks = list(grid); vals = [(sorted({v[0], v[-1]}) if quick else list(dict.fromkeys(v))) for v in (grid[k] for k in ks)]   # (no duplicate points)
        pts = [(", ".join(f"{k} {v:g}" for k, v in zip(ks, vs)), dict(zip(ks, vs))) for vs in itertools.product(*vals)]
    pts += [(n, kn) for n, kn in hot_corners(amp)]
    x, ons = onset_stimulus(quick); lim = LIMITS["onset_duck_db"]
    refd, rerr = onset_reference(amp, od)
    x, ons = onset_stimulus(quick)   # (again: onset_reference may have rebuilt it at the full size)
    if ONSET_MISSING: R.check("onset_duck", "real DIs", False, missing_di_note(ONSET_MISSING) + "; their onsets are not measured", warn_only=True)
    ci_soft = CI["on"] and od.get("reference") and refd is None and bool(ONSET_MISSING_FULL())   # (the reference needs the private DIs)
    if rerr and rerr.startswith("STALE "): R.check("onset_duck", "reference", False, f"stale measured reference: {rerr[6:]}; the 2 dB rule judges the onsets meanwhile")
    elif rerr: R.check("onset_duck", "reference", False, f"[not covered] {rerr}: the 2 dB rule judges every onset", warn_only=True)
    if refd and refd.get("sgrid") and refd["sgrid"]["missing"]:
        R.check("onset_duck", "reference spice grid", False, f"[not covered] {len(refd['sgrid']['missing'])} grid points have no render ({', '.join(refd['sgrid']['missing'][:8])}): the 2 dB rule in the cells that touch them", warn_only=True)
    if refd and refd.get("along"):
        nolow = sorted({t for _, ts in od["reference"]["along"]["anchors"] for t in ts} - set(od["reference"].get("renders_low", {})))
        if nolow: R.check("onset_duck", "reference renders_low", False, f"[not covered] no 40 dB-down twin for {', '.join(nolow)}: the input stands in as their reference (their linear EQ movement counts in their duck: the lenient side)", warn_only=True)
    fq = ONSET_STATIC_FREQS if not quick else ONSET_STATIC_FREQS[::2]
    def run(p):
        nm, kn = p; y = amp.render(x, kn); yl = amp.render(x * 0.01, kn) * 100.0
        if not (np.all(np.isfinite(y)) and np.all(np.isfinite(yl))): return nm, kn, None, None
        st = {"per_onset": onset_static_curves(lambda v: amp.render(v, kn), x, ons)}   # (cached per setting and onset: one render each)
        return nm, kn, onset_duck_measure(x, y, ons, yl, st), (onset_duck_measure(x, y, ons, None, st) if refd and refd.get("along") else None)
    res = list(pool.map(run, pts)); bad = []; worst = (-99, None, None, None); cov = []; dbad = []
    for nm, kn, r, ri in res:
        if r is None: bad.append(f"{nm}: NaN/Inf"); continue
        if ri is not None:   # (diagnostic: the same rule with the input as the reference on both sides)
            rli, _ = _onset_ref_limits(amp, refd, kn, inp=True)
            dbad += [f"{nm}: {on} {d:.1f} vs {max(lim, rli.get(on, -99) + refd['margin']):.1f}" for on, d, ms in ri if d > max(lim, rli.get(on, -99) + refd["margin"])]
        rl, src = _onset_ref_limits(amp, refd, kn) if refd else ({}, "")
        if src: cov.append(f"{nm} ({src})")
        for on, d, ms in r:
            l_ = max(lim, rl[on] + refd["margin"]) if on in rl else lim
            cv = onset_cap_value(amp, refd.get("cap"), on, kn) if on in rl else None
            if cv is not None:   # (the cap bounds the reference's allowance, never the 2 dB rule)
                rm_ = rl[on] + refd["margin"]; fd = refd["cap"].get("fade")
                if fd:   # (2026-11-29, Rindu) cap.fade / cap_fade: full at the knob <= from, none at >= to, linear from cap to ref + margin between
                    fv = float({**amp.s.get("fixed", {}), **amp.s["base"], **kn}.get(fd["knob"], 0.0)); fr_ = float(np.clip((fv - fd["from"]) / (fd["to"] - fd["from"]), 0.0, 1.0))
                    cv = cv + fr_ * (max(rm_, cv) - cv)
                l_ = max(lim, min(rm_, cv))
            if d - l_ > worst[0] - (worst[4] if len(worst) > 4 else lim): worst = (d, nm, on, ms, l_)
            if d > l_: bad.append(f"{nm}: {on} dips {d:.1f} dB at {ms} ms" + (f" (reference limit {l_:.1f})" if l_ > lim else ""))
    if ci_soft and bad: R.check("onset_duck", "reference", False, "[not covered: private DI] the onset reference was rendered on the full stimulus with Clay's private DIs, absent here: the ducks over 2 dB are reported, not gated (CI mode); commit a measured JSON (--measure-onset-refs) so CI judges with it", warn_only=True)
    R.check("onset_duck", f"{len(pts)} settings x {len(ons)} onsets", not bad or ci_soft, (f"{len(bad)} ducks over their limit: " + "; ".join(bad[:8]) + "; " if bad else "")
            + (f"closest to its limit: {worst[0]:+.1f} dB below the attack-to-sustain line (limit {worst[4]:.1f}; {worst[1]}, {worst[2]}, at {worst[3]} ms)" if worst[1] else "no onset measured")
            + f"; grid {', '.join(f'{k} {v}' for k, v in grid.items()) or 'none (spec onset_duck.grid)'} plus the hot corners"
            + (f"; reference limits (max({lim:g}, the reference's own duck + {refd['margin']:g})) at: {'; '.join(cov[:6])}" if cov else ""))
    if refd and refd.get("along"):
        dg = refd["along"]["diag"]
        R.check("onset_duck (input-referenced, diagnostic)", "along", not dbad, (f"{len(dbad)} over: " + "; ".join(dbad[:6]) if dbad else "none over")
                + " (the same rule with the input as the reference on both sides: the amp's and the captures' linear EQ movement left in)"
                + ("; diagnostic captures (not used): " + "; ".join(f"{t} worst {max(d.values()):.1f} dB ({max(d, key=d.get)})" for t, d in dg.items()) if dg else ""), warn_only=True)
TESTS["onset_duck"] = t_onset_duck

def onset_reference_selftest(verbose=True):
    """(2026-11-29) onset_duck.reference on a mock whose duck depth is its knob "k" in dB: a matched capture render ducking as
    deep lifts the limit (PASS); an unmatched setting keeps 2 dB (FAIL); spice renders at k 4 and 8 give k 6 a limit of 6 + 1
    (PASS at 6 dB, FAIL at 9); a stimulus file that is not the suite's is WARN. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    import tempfile, soundfile as sf, io, contextlib
    xs, ons = onset_stimulus(False); t = np.arange(int(0.12 * SR)) / SR; tri = np.clip(np.minimum(t / 0.01, (0.08 - t) / 0.01), 0, 1)
    def ducked(x, depth, extra=0.0):
        g = np.zeros(len(x))
        for _, o in ons:
            i = o + int(0.005 * SR); seg = g[i:i + len(tri)]; g[i:i + len(tri)] = np.maximum(seg, tri[:len(seg)])
        return np.tanh(3 * x) / 3 * 10 ** (-(depth + extra) * g / 20)
    d = tempfile.mkdtemp(prefix="onsetref_"); P = lambda n: os.path.join(d, n)
    sf.write(P("stim.wav"), xs.astype(np.float32), SR, subtype="FLOAT")
    for k in (4, 5, 8): sf.write(P(f"r{k}.wav"), ducked(xs, k).astype(np.float32), SR, subtype="FLOAT")
    class Mock:
        def __init__(s, spec, extra=0.0): s.s = dict({"base": {"k": 0}, "fixed": {}, "gain_knobs": ["k"], "presets": []}, **spec); s.extra = extra
        def render(s, x, kn, **a):
            k = {**s.s["base"], **kn}.get("k", 0)   # (a limiter: it ducks the playing, not the 40 dB-down reference)
            return ducked(x, k, s.extra) if np.max(np.abs(x)) > 0.05 else np.tanh(3 * x) / 3
    class Pool:
        def map(s, f, it): return iter(list(map(f, it)))   # (2026-12-02) a one-shot iterator, as ThreadPoolExecutor.map
    def run(spec, extra=0.0, quick=False):
        Rp = Report(); m = Mock(spec, extra)
        import amp_sanity as _A
        hc = globals()["hot_corners"]; globals()["hot_corners"] = lambda a: []
        try:
            with contextlib.redirect_stdout(io.StringIO()): t_onset_duck(m, Rp, Pool(), quick)
        finally: globals()["hot_corners"] = hc
        return Rp.rows
    ref = {"di": P("stim.wav"), "renders": {"cap5": P("r5.wav")}, "match": {"cap5": {"k": 5}}, "margin_db": 1.0}
    r1 = run({"onset_duck": {"grid": {"k": [5]}, "reference": ref}})
    chk("a matched capture lifts the limit", [r["status"] for r in r1] == ["PASS"], r1[-1]["detail"][:150])
    r2 = run({"onset_duck": {"grid": {"k": [6]}, "reference": ref}})
    chk("an unmatched setting keeps 2 dB", [r["status"] for r in r2] == ["FAIL"], r2[-1]["detail"][:120])
    sp = dict(ref, spice={"renders": {"s4": P("r4.wav"), "s8": P("r8.wav")}, "match": {"k": {"s4": 4, "s8": 8}}, "region": {"knob": "k", "from": 4, "to": 8}})
    r3 = run({"onset_duck": {"grid": {"k": [6]}, "reference": sp}}); r4 = run({"onset_duck": {"grid": {"k": [6]}, "reference": sp}}, extra=3.0)
    chk("spice: the region's line", [r["status"] for r in r3] == ["PASS"] and [r["status"] for r in r4] == ["FAIL"], r3[-1]["detail"][:150] + " | +3 dB: " + r4[-1]["detail"][:100])
    bad = dict(ref, di=P("r5.wav")); r5 = run({"onset_duck": {"grid": {"k": [5]}, "reference": bad}})
    chk("a stimulus that is not the suite's", r5[0]["status"] == "WARN" and r5[-1]["status"] == "FAIL", f"{[r['status'] for r in r5]}: {r5[0]['detail'][:100]}")
    # (2026-11-29) "along": anchors on k; two tags at one anchor (the max wins), linear between anchors, flat past the ends
    for k in (2, 6): sf.write(P(f"r{k}.wav"), ducked(xs, k).astype(np.float32), SR, subtype="FLOAT")
    al = {"di": P("stim.wav"), "renders": {"a": P("r2.wav"), "b": P("r6.wav"), "c": P("r8.wav"), "dg": P("r5.wav")}, "margin_db": 1.0,
          "along": {"knob": "k", "anchors": [[4, ["a", "b"]], [8, ["c"]]], "diagnostic": ["dg"]}}
    m = Mock({"onset_duck": {"reference": al}}); rd, err = onset_reference(m, m.s["onset_duck"])
    if rd is None: chk("along", False, f"no reference: {err}")
    else:
        A4, A8 = rd["along"]["anchors"][0][1], rd["along"]["anchors"][1][1]; on = "A2 hard"
        l4 = _onset_ref_limits(m, rd, {"k": 4})[0][on]; l6 = _onset_ref_limits(m, rd, {"k": 6})[0][on]
        l2 = _onset_ref_limits(m, rd, {"k": 2})[0][on]; l10 = _onset_ref_limits(m, rd, {"k": 10})[0][on]
        da = onset_duck_measure(xs, ducked(xs, 2), ons); db = onset_duck_measure(xs, ducked(xs, 6), ons)
        mx = max(dict((n, d) for n, d, _ in da)[on], dict((n, d) for n, d, _ in db)[on])
        chk("along: two tags at one anchor, the max", abs(A4[on] - mx) < 0.01 and abs(l4 - A4[on]) < 1e-9 and A4[on] > dict((n, d) for n, d, _ in da)[on] + 1, f"(the renders are float32 files) anchor 4 {A4[on]:.2f} dB = max(a, b) {mx:.2f}")
        chk("along: between anchors, linear", abs(l6 - (A4[on] + A8[on]) / 2) < 1e-9, f"k 6 {l6:.2f} = mean of {A4[on]:.2f} and {A8[on]:.2f}")
        chk("along: flat past the ends", abs(l2 - A4[on]) < 1e-9 and abs(l10 - A8[on]) < 1e-9, f"k 2 {l2:.2f}, k 10 {l10:.2f}")
        r6 = run({"onset_duck": {"grid": {"k": [6]}, "reference": al}})
        chk("along: a duck under the line passes, the diagnostic reported", [r["status"] for r in r6 if not r["case"].startswith("reference")][0] == "PASS" and any("dg worst" in r["detail"] for r in r6), " | ".join(f"{r['status']} {r['detail'][:80]}" for r in r6))
    alm = dict(al, renders=dict(al["renders"], c=P("missing.wav")))
    r7 = run({"onset_duck": {"grid": {"k": [6]}, "reference": alm}})
    chk("along: a missing render", r7[0]["status"] == "WARN" and "not found" in r7[0]["detail"] and r7[-1]["status"] == "FAIL", f"{[r['status'] for r in r7]}: {r7[0]['detail'][:90]}")
    # (2026-11-29) N-dimensional spice grid (k, j; the mock's depth k + j) and the cap
    class Mock2(Mock):
        def render(s, x, kn, **a):
            f_ = {**s.s["base"], **kn}; d_ = f_.get("k", 0) + f_.get("j", 0)
            return ducked(x, d_, s.extra) if np.max(np.abs(x)) > 0.05 else np.tanh(3 * x) / 3
    for kk in (0, 4, 8): sf.write(P(f"g{kk}.wav"), ducked(xs, kk).astype(np.float32), SR, subtype="FLOAT")
    sf.write(P("cap3.wav"), ducked(xs, 3).astype(np.float32), SR, subtype="FLOAT")
    gp = {f"{a},{b}": {"render": P(f"g{a + b}.wav")} for a in (0, 4) for b in (0, 4)}
    gref = {"di": P("stim.wav"), "renders": {}, "margin_db": 1.0, "spice": {"grid": {"knobs": ["k", "j"], "points": gp}}}
    m2 = Mock2({"base": {"k": 0, "j": 0}, "onset_duck": {"reference": gref}}); rd, err = onset_reference(m2, m2.s["onset_duck"])
    if rd is None: chk("spice grid", False, f"no reference: {err}")
    else:
        on = "A2 hard"; G = {k_: v[on] for k_, v in rd["sgrid"]["points"].items()}
        l22 = _onset_ref_limits(m2, rd, {"k": 2, "j": 2})[0][on]; l66 = _onset_ref_limits(m2, rd, {"k": 6, "j": 6})[0][on]; l30 = _onset_ref_limits(m2, rd, {"k": 3, "j": 0})[0][on]
        chk("spice grid: multilinear", abs(l22 - np.mean(list(G.values()))) < 1e-9 and abs(l30 - (0.25 * G[(0.0, 0.0)] + 0.75 * G[(4.0, 0.0)])) < 1e-9, f"(2, 2) {l22:.2f} = the four corners' mean; (3, 0) {l30:.2f}")
        chk("spice grid: clamped at the edges", abs(l66 - G[(4.0, 4.0)]) < 1e-9, f"(6, 6) {l66:.2f} = corner (4, 4) {G[(4.0, 4.0)]:.2f}")
    gpm = {k_: v for k_, v in gp.items() if k_ != "4,0"}; gpm["4,0"] = {"render": P("nope.wav")}
    m3 = Mock2({"base": {"k": 0, "j": 0}, "onset_duck": {"reference": dict(gref, spice={"grid": {"knobs": ["k", "j"], "points": gpm}})}}); rd3, _ = onset_reference(m3, m3.s["onset_duck"])
    lm, srcm = _onset_ref_limits(m3, rd3, {"k": 2, "j": 2}) if rd3 else ({}, "")
    chk("spice grid: a missing corner", rd3 is not None and rd3["sgrid"]["missing"] == ["4,0"] and not lm and "missing" in srcm, f"missing {rd3['sgrid']['missing'] if rd3 else '?'}; cell (2, 2): {srcm}")
    cref = dict(gref, cap={"renders": {"c3": P("cap3.wav")}, "margin_db": 1.0})
    def lim_at(spec_ref, kn, extra):
        Rp = Report(); mm = Mock2({"base": {"k": 0, "j": 0}, "onset_duck": {"grid": {"k": [kn[0]], "j": [kn[1]]}, "reference": spec_ref}}, extra)
        hc = globals()["hot_corners"]; globals()["hot_corners"] = lambda a: []
        try:
            with contextlib.redirect_stdout(io.StringIO()): t_onset_duck(mm, Rp, Pool(), False)
        finally: globals()["hot_corners"] = hc
        return [r for r in Rp.rows if r["test"] == "onset_duck" and "settings" in r["case"]][0]
    rc1 = lim_at(gref, (4, 4), 0.0); rc2 = lim_at(cref, (4, 4), 0.0)
    chk("the cap", rc1["status"] == "PASS" and rc2["status"] == "FAIL" and "reference limit" in rc2["detail"], f"no cap: {rc1['status']}; cap at a 3 dB render + 1: {rc2['status']} ({rc2['detail'][:110]})")
    # (2026-11-29) cap.fade along k: the cap in full at k <= 4, none at k >= 8 (ref + margin), linear between
    fref = dict(cref, cap=dict(cref["cap"], fade={"knob": "k", "from": 4, "to": 8}))
    class Mock3(Mock2):
        def render(s, x, kn, **a):   # the duck from j only, so the fade's knob k moves the cap and nothing else
            f_ = {**s.s["base"], **kn}
            return ducked(x, f_.get("j", 0) + s.extra) if np.max(np.abs(x)) > 0.05 else np.tanh(3 * x) / 3
    def limits_for(kv):
        mm = Mock3({"base": {"k": 0, "j": 0}, "onset_duck": {"reference": fref}}); rd_, _ = onset_reference(mm, mm.s["onset_duck"])
        rl_, _ = _onset_ref_limits(mm, rd_, {"k": kv, "j": 4}); on = "A2 hard"
        cv = rd_["cap"]["duck"][on] + 1.0; rm_ = rl_[on] + 1.0; fr_ = float(np.clip((kv - 4) / 4, 0, 1)); eff = cv + fr_ * (max(rm_, cv) - cv)
        return max(2.0, min(rm_, eff)), cv, rm_
    (l0, cv0, rm0), (l6, _, rm6), (l8, _, rm8) = limits_for(4), limits_for(6), limits_for(8)
    def row_at(kv, extra):
        Rp = Report(); mm = Mock3({"base": {"k": 0, "j": 0}, "onset_duck": {"grid": {"k": [kv], "j": [4]}, "reference": fref}}, extra)
        hc = globals()["hot_corners"]; globals()["hot_corners"] = lambda a: []
        try:
            with contextlib.redirect_stdout(io.StringIO()): t_onset_duck(mm, Rp, Pool(), False)
        finally: globals()["hot_corners"] = hc
        return [r for r in Rp.rows if "settings" in r["case"]][0]
    import re as _re
    lim_of = lambda r: [float(v) for v in _re.findall(r"A2 hard dips [0-9.]+ dB at [0-9]+ ms \(reference limit ([0-9.]+)\)", r["detail"])]
    a4, a6 = row_at(4, 4.0), row_at(6, 4.0); b8 = row_at(8, 2.0)
    l4, l6 = lim_of(a4), lim_of(a6)
    chk("cap.fade: the full cap, the midpoint, no cap", l4 and l6 and abs(l6[0] - (l4[0] + rm0) / 2) < 0.06 and abs(l4[0] - cv0) < 0.06 and b8["status"] == "PASS",
        f"the A2 hard limit: k 4 {l4[0] if l4 else '?'} (the cap {cv0:.2f}), k 6 {l6[0] if l6 else '?'} (halfway to ref + margin {rm0:.2f}), k 8 a 6 dB duck {b8['status']} (ref + margin governs)")
    # (2026-11-29) the cap's default margin is 1.5 dB
    mdef = Mock2({"base": {"k": 0, "j": 0}, "onset_duck": {"reference": dict(gref, cap={"renders": {"c3": P("cap3.wav")}})}})
    rdd, _ = onset_reference(mdef, mdef.s["onset_duck"]); mset = Mock2({"base": {"k": 0, "j": 0}, "onset_duck": {"reference": dict(gref, cap={"renders": {"c3": P("cap3.wav")}, "margin_db": 1.0})}})
    rds, _ = onset_reference(mset, mset.s["onset_duck"])
    chk("the cap's default margin", rdd is not None and rdd["cap"]["margin"] == 1.5 and rds["cap"]["margin"] == 1.0 and rdd["margin"] == 1.0,
        f"cap margin by default {rdd['cap']['margin'] if rdd else '?'} dB, when set to 1.0 {rds['cap']['margin'] if rds else '?'}; the reference's own margin_db still {rdd['margin'] if rdd else '?'}")
    # (2026-11-29) measured references: a JSON written by measure_onset_refs matches the live measure; a stale one FAILs
    mblock = {"renders": {"cap5": P("r5.wav")}, "renders_low": {}, "cap": {"renders": {"c3": P("cap3.wav")}},
              "spice": {"grid": {"knobs": ["k", "j"], "points": gp}}}
    J = measure_onset_refs(mblock, P("refs.json"), {"cap5": "test render"})
    live = {"cap5": _render_ducks(P("r5.wav"), None, xs, ons), "cap/c3": _render_ducks(P("cap3.wav"), None, xs, ons), "grid/4,4": _render_ducks(P("g8.wav"), None, xs, ons)}
    _MEASURED.clear(); dmax = max(abs(_render_ducks(f"measured:{P('refs.json')}#{k}", None, xs, ons)[n] - v[n]) for k, v in live.items() for n in v)
    chk("measured JSON = the live measure", dmax < 0.01 and J["entries"]["cap5"]["source"] == "test render" and len(J["entries"]["cap5"]["render_sha256"]) == 64, f"worst difference {dmax:.4f} dB over {len(J['entries'])} entries")
    mref = {"di": P("stim.wav"), "renders": {"cap5": f"measured:{P('refs.json')}#cap5"}, "match": {"cap5": {"k": 5}}, "margin_db": 1.0}
    r_ok = run({"onset_duck": {"grid": {"k": [5]}, "reference": mref}})
    for what, field, val in (("stimulus", "stimulus_sha256", "0" * 64), ("measure version", "measure_version", "onset-line-0000000000000000")):
        J2 = json.load(open(P("refs.json"))); J2[field] = val; json.dump(J2, open(P(f"refs_{field}.json"), "w")); _MEASURED.clear()
        rr = run({"onset_duck": {"grid": {"k": [5]}, "reference": dict(mref, renders={"cap5": f"measured:{P(f'refs_{field}.json')}#cap5"})}})
        st = [(r["case"], r["status"]) for r in rr]
        chk(f"measured JSON: a {what} mismatch", ("reference", "FAIL") in st and "stale" in rr[0]["detail"], f"{st}: {rr[0]['detail'][:110]}")
    chk("measured JSON in use", [r["status"] for r in r_ok] == ["PASS"], r_ok[-1]["detail"][:100])
    _MEASURED.clear()
    # (2026-11-29) caps blended by weight (Rindu: the amp cap at 1 - w, the Drive cap at w = clamp(k / 4) here), the reference's
    # cap_fade on top (j 0 -> 4); one cap from a measured JSON entry
    J = measure_onset_refs({"cap": {"renders": {"c3": P("cap3.wav")}}}, P("refs_cap.json")); _MEASURED.clear()
    bl = dict(gref, cap=[{"renders": {"amp": f"measured:{P('refs_cap.json')}#cap/c3"}, "margin_db": 1.0, "fade": {"knob": "k", "from": 0, "to": 4, "dir": "out"}},
                          {"renders": {"drive": P("g4.wav")}, "margin_db": 1.0, "fade": {"knob": "k", "from": 0, "to": 4, "dir": "in"}}],
              cap_fade={"knob": "j", "from": 0, "to": 8})
    mb = Mock3({"base": {"k": 0, "j": 0}, "onset_duck": {"reference": bl}}); rb, eb = onset_reference(mb, mb.s["onset_duck"]); on = "A2 hard"
    if rb is None: chk("blended caps", False, f"no reference: {eb}")
    else:
        ca, cd_ = rb["cap"]["blend"][0]["duck"][on] + 1.0, rb["cap"]["blend"][1]["duck"][on] + 1.0
        v0, v2, v4 = (onset_cap_value(mb, rb["cap"], on, {"k": k}) for k in (0, 2, 4))
        chk("blended caps: the ends and the midpoint", abs(v0 - ca) < 1e-9 and abs(v4 - cd_) < 1e-9 and abs(v2 - (ca + cd_) / 2) < 1e-9,
            f"k 0 {v0:.2f} (the amp cap {ca:.2f}, from a measured entry), k 2 {v2:.2f}, k 4 {v4:.2f} (the Drive cap {cd_:.2f})")
        v2 = onset_cap_value(mb, rb["cap"], on, {"k": 2, "j": 4})
        z = {"blend": [dict(c, weight={"knob": "k", "from": 1, "to": 2, "dir": "in"}) for c in rb["cap"]["blend"]]}
        chk("blended caps: every weight 0", onset_cap_value(mb, z, on, {"k": 0}) is None, "no cap where the weights sum to 0")
        rl_, _ = _onset_ref_limits(mb, rb, {"k": 2, "j": 4}); rm_ = rl_[on] + 1.0; want = max(2.0, min(rm_, v2 + 0.5 * (max(rm_, v2) - v2)))
        rr = row_at_kj = None
        Rp = Report(); mm = Mock3({"base": {"k": 0, "j": 0}, "onset_duck": {"grid": {"k": [2], "j": [4]}, "reference": bl}}, 8.0)
        hc = globals()["hot_corners"]; globals()["hot_corners"] = lambda a: []
        try:
            with contextlib.redirect_stdout(io.StringIO()): t_onset_duck(mm, Rp, Pool(), False)
        finally: globals()["hot_corners"] = hc
        rr = [r for r in Rp.rows if "settings" in r["case"]][0]
        got = [float(v) for v in _re.findall(r"A2 hard dips [0-9.]+ dB at [0-9]+ ms \(reference limit ([0-9.]+)\)", rr["detail"])]
        chk("blended caps: cap_fade on top", got and abs(got[0] - want) < 0.06 and v2 < want < rm_, f"k 2, j 4: limit {got[0] if got else '?'} = the blend {v2:.2f} relaxed halfway to ref + margin {rm_:.2f} ({want:.2f})")
    _MEASURED.clear()
    if True:
        Jl = measure_onset_refs({"cap": [{"renders": {"amp": P("cap3.wav")}}, {"renders": {"drive": P("g4.wav")}}]}, P("refs_list.json"))
        Jc = measure_onset_refs({"cap": [{"renders": {"x": P("cap3.wav")}}, {"renders": {"x": P("g4.wav")}}]}, P("refs_coll.json"))
        chk("--measure-onset-refs with a cap list", sorted(Jl["entries"]) == ["cap/amp", "cap/drive"] and sorted(Jc["entries"]) == ["cap0/x", "cap1/x"],
            f"keys {sorted(Jl['entries'])}; with colliding tags {sorted(Jc['entries'])}")
    return fails

def onset_static_selftest(verbose=True):
    """(2026-11-29) the static expectation on dynamics mocks (a limiter at -30 dBFS rms, ratio 8, its detector varied): a peak
    detector holding 70 ms must FAIL; a fast-attack averaging detector (2 ms attack, 20 ms release) must PASS; a static tanh
    clipper must PASS; a sag-like lag (instant attack, 80 ms release) must FAIL. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    T, Rt = -30.0, 8.0; G = lambda L: -np.maximum(0.0, L - T) * (1 - 1 / Rt)
    def lim(kind):
        def f(x):
            x = np.asarray(x, float); L = _env_db_1ms(np.r_[np.zeros(int(0.005 * SR)), x])[:len(x) // 48 + 1]; L = np.r_[L, np.full(len(x) // 48 + 2 - len(L), L[-1])]
            if kind == "peak": det = np.array([L[max(0, i - 70):i + 1].max() for i in range(len(L))])
            else:
                det = np.empty(len(L)); v = -200.0; aa, rr = (np.exp(-1 / 2.0), np.exp(-1 / 20.0)) if kind == "avg" else (0.0, np.exp(-1 / 80.0))
                for i, l in enumerate(L):
                    c = aa if l > v else rr; v = c * v + (1 - c) * l; det[i] = v
            g = np.repeat(G(det), 48)[:len(x)]; return x * 10 ** (g / 20)
        return f
    amps = {"peak detector (70 ms hold)": (lim("peak"), "FAIL"), "fast-attack averaging limiter": (lim("avg"), "PASS"),
            "static tanh clipper": ((lambda x: np.tanh(3 * np.asarray(x, float)) / 3), "PASS"), "sag-like lag (80 ms release)": (lim("sag"), "FAIL")}
    x, ons = onset_stimulus(True); syn = [(n, o) for n, o in ons if not n.endswith(" s")]
    for nm, (f, want) in amps.items():
        st = {"per_onset": onset_static_curves(f, x, syn)}; y = f(x); yl = f(x * 0.01) * 100.0
        r = onset_duck_measure(x, y, syn, yl, st, detail=True); w = max(r, key=lambda t: t[1])
        got = "FAIL" if w[1] > LIMITS["onset_duck_db"] else "PASS"
        chk(f"static expectation: {nm}", got == want, f"{got} (want {want}): worst depth {w[1]:.1f} dB ({w[0]}, {w[2]} ms; its line dip {w[3]:.1f} dB)")
    # (2026-11-29, the UH-20 builder's case) two-partial notes (350 + 700 Hz, 2 dB apart) through a presence lift and a static tanh: an
    # L-shaped envelope that a single-sine curve misreads (more compression on two partials than on one sine at the same rms)
    t = np.arange(int(0.9 * SR)) / SR; parts, ons2, pos = [], [], 0
    for a in (0.05, 0.1, 0.2):
        # the pick: 350 Hz alone for 10 ms, then 350 + 700 Hz (2 dB apart) at the same rms, slowly decaying: through a static
        # saturator the gain steps down as the second partial comes in (an L-shaped envelope), and stays there
        x1 = np.sin(2 * np.pi * 350 * t); two = (np.sin(2 * np.pi * 350 * t) + 10 ** (-2 / 20) * np.sin(2 * np.pi * 700 * t + 0.7)); two /= np.sqrt(np.mean(two ** 2) / 0.5)
        fade = np.clip((t - 0.010) / 0.003, 0, 1); note = a * ((1 - fade) * x1 + fade * two) * np.exp(-t * 2.0) * np.minimum(1, t / 0.002)
        parts += [np.zeros(int(0.6 * SR)), note]; ons2.append((f"350+700 at {a}", pos + int(0.6 * SR))); pos += int(0.6 * SR) + len(note)
    x2 = np.concatenate(parts + [np.zeros(int(0.6 * SR))])
    from scipy.signal import butter, sosfilt
    hp_ = butter(2, 500, "hp", fs=SR, output="sos")   # (a presence lift before the saturator, as in an amp: 700 Hz up 8 dB there)
    f = lambda v: np.tanh(12 * (np.asarray(v, float) + 3.0 * sosfilt(hp_, np.asarray(v, float)))) / 12
    y2, yl2 = f(x2), f(x2 * 0.01) * 100.0
    rm = onset_duck_measure(x2, y2, ons2, yl2, {"per_onset": onset_static_curves(f, x2, ons2)}, detail=True)
    rs = onset_duck_measure(x2, y2, ons2, yl2, onset_static_curve(f, (175.0, 350.0, 700.0, 1400.0)), detail=True)
    wm, ws = max(d for _, d, _, _ in rm), max(d for _, d, _, _ in rs)
    chk("static expectation: a static tanh on two-partial notes", wm <= LIMITS["onset_duck_db"] < ws, f"worst depth {wm:.2f} dB with the onsets' own multi-tone curves (single-sine curves: {ws:.2f} dB; line dips up to {max(l for *_, l in rm):.1f} dB)")
    return fails

def onset_duck_selftest(verbose=True):
    """a mock whose gain ducks 10 dB for 70 ms after each pick and swells back must FAIL; a plain decaying note through a
    static soft clipper must PASS (its decay is the input's, its gain trajectory smooth). Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    x, ons = onset_stimulus(True); syn = [(n, o) for n, o in ons if not n.endswith(" s")]
    yc = np.tanh(3 * x) / 3
    duck = np.ones(len(x)); t = np.arange(int(0.12 * SR)) / SR
    shape = 10 ** (-10 * np.clip(np.minimum(t / 0.01, (0.08 - t) / 0.01), 0, 1) / 20)   # 10 dB down from 10 ms, back by 80 ms
    for _, o in ons: duck[o + int(0.005 * SR):o + int(0.005 * SR) + len(shape)] = np.minimum(duck[o + int(0.005 * SR):o + int(0.005 * SR) + len(shape)], shape[:len(duck) - o - int(0.005 * SR)])
    from scipy.signal import butter, sosfilt
    lp = lambda v: sosfilt(butter(2, 1500, fs=SR, output="sos"), v)   # a tone stack after the clipper: linear, level-blind
    rp = onset_duck_measure(x, lp(yc), ons, lp(x)); rd = onset_duck_measure(x, lp(yc) * duck, ons, lp(x))
    wp = max(d for _, d, _ in rp); wd = min(d for n, d, _ in rd if not n.endswith(" s"))
    chk("a plain decaying note (static soft clip, then a 1.5 kHz low-pass)", wp <= LIMITS["onset_duck_db"], f"worst dip {wp:.2f} dB over {len(rp)} onsets ({len(syn)} synthetic, {len(rp) - len(syn)} from the DIs)")
    chk("a 10 dB, 70 ms duck", wd > LIMITS["onset_duck_db"], f"the smallest dip over the synthetic picks {wd:.1f} dB")
    return fails

# ---------------------------------------------------------------- spice_null (deep tier)
SPICE_DI = "~/Documents/REAPER Media/studio-tools/web-recordings/the-puzzle-remains-lead.wav"

SPICE_LIVE_DB = 30.0   # a band is judged only where the netlist's output is within this of its loudest band
SPICE_PREROLL_S = 0.2   # silence before every signal, on both sides, not analysed (start-up transients)
SPICE_TARGET_DB = {"clean": -30.0, "hot": -20.0}   # the agreement aimed at (the gate is max_band_db, tightened toward these)
SPICE_TOP_HZ = 16000.0 # ... and up to this centre (16 kHz, whose band ends at 17.8 kHz): above it the engines' own anti-aliasing
                       # filters (Butter8 at 18-19 kHz, intentional, absent from a netlist) dominate the 20 kHz band's residual
                       # (Rindu: -3 to -4 dB there against -12 or better below); convergence and the third-octave rules judge 20 kHz

def spice_multitone(fs, seconds=1.0, rms_dbfs=-26.0, lo=80.0, hi=8000.0, per_band=3, seed=17):
    """a spectrally broad guitar-level test signal: integer-Hz tones log-spaced from lo to hi, per_band to a third octave at
    equal amplitude (flat in third octaves, unlike a guitar DI, which falls 40-50 dB by 8 kHz), random phases, scaled to a DI's
    rms (-26 dBFS: Clay's Red Rocks and Shape rhythm DIs measure -25 to -27); 10 ms fades"""
    n_t = int(round(per_band * 3 * np.log2(hi / lo))) + 1; f = np.unique(np.round(lo * (hi / lo) ** (np.arange(n_t) / (n_t - 1))))
    rng = np.random.default_rng(seed); t = np.arange(int(seconds * fs)) / fs
    x = sum(np.sin(2 * np.pi * fk * t + rng.uniform(0, 2 * np.pi)) for fk in f)
    x *= 10 ** (rms_dbfs / 20) / np.sqrt(np.mean(x ** 2)); k = int(0.01 * fs); x[:k] *= np.linspace(0, 1, k); x[-k:] *= np.linspace(1, 0, k)
    return x

def spice_signals(sp, fs):
    """[(name, x)]: spice_null.signals ([{di, start_s, seconds} | {multitone: true, seconds, rms_dbfs}]), by default the puzzle
    lead's DI phrase (real playing) and the multitone (every band 80 Hz - 8 kHz within a few dB of the loudest)"""
    import soundfile as sf
    sigs = sp.get("signals") or [{"di": sp.get("di", SPICE_DI), "start_s": sp.get("start_s", 18), "seconds": sp.get("seconds", 1.0)},
                                 {"multitone": True, "seconds": 1.0}]
    out = []
    for s in sigs:
        if s.get("multitone"):
            hz = float(s.get("hi_hz", 8000.0))   # (2026-12-01) the top tone (default 8 kHz)
            out.append((f"multitone 80 Hz-{hz / 1000:g} kHz, {s.get('rms_dbfs', -26.0):g} dBFS rms", spice_multitone(fs, s.get("seconds", 1.0), s.get("rms_dbfs", -26.0), hi=hz)))
        else:
            d, f0 = sf.read(os.path.expanduser(s["di"]), dtype="float64"); d = d if d.ndim == 1 else d[:, 0]
            if f0 != fs: raise ValueError(f"{s['di']}: {f0} Hz, expected {fs}")
            st = int(s.get("start_s", 0) * fs); out.append((f"DI {os.path.basename(s['di'])} from {s.get('start_s', 0):g} s", d[st:st + int(s.get("seconds", 1.0) * fs)]))
    return out

def t_spice_null(amp, R, pool, quick):
    """(deep tier) the amp's own netlist, run by ngspice, against the engine circuit to circuit (2026-12-01): the engine at
    spice_null.UP x the host rate with its oversampling factor 1, fed the samples ngspice integrates (spice_null.OS1 per kind;
    spec engine {cli, rate} for a build with the factor fixed at 1), so neither side has converters; the 32x engine through its
    converters is each row's diagnostic. Cab off. Spec spice_null: {kind: hanwell | uh20 | rindu, repo (default "."), settings [{name, knobs}] (default base),
    signals (default: the puzzle lead's DI from 18 s, 1 s, and a 1 s guitar-level multitone, flat in third octaves 80 Hz -
    8 kHz; see spice_signals), dt_us (1.3: 768 kHz, twice the engines' 8x rate), max_band_db}. Per signal and setting: the
    least-squares gain and the best alignment (to a twentieth of a sample, within +/-64), the residual in all; and per third
    octave (50 Hz - 20 kHz) the level difference and the residual left after that band's own best gain, phase and delay (what
    no linear filter explains), judged only in bands within SPICE_LIVE_DB (30 dB) of the netlist output's loudest band (a DI
    phrase is 34-44 dB down in some bands, where a small absolute mismatch reads large) and centred at or under SPICE_TOP_HZ
    (16 kHz: above it the engines' anti-aliasing filters, which a netlist has not, dominate). FAIL: that worst judged band over
    max_band_db, the per-amp limit set from what its netlist and engine achieve, with a margin (circuit-is-the-product: the
    plug-in must agree with the netlist). No max_band_db: reported as WARN. Beside the gate, a target (SPICE_TARGET_DB: -30 dB
    per judged band at clean and moderate settings, -20 dB at hot ones, sp_hot: a gain knob at 8 or more) is reported as a
    per-setting, per-band "target misses" WARN row: the builders' to-do list, toward which max_band_db is tightened. spice_null.py
    holds the three adapters."""
    sp = amp.s.get("spice_null")
    if not sp:
        R.check("spice_null", "netlist", False, "[not covered] no spice_null in the spec (deep tier: the repo's netlist in ngspice against the engine)", warn_only=True); return
    try:
        import spice_null as SN
    except ImportError:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import spice_null as SN
    a32 = amp32(amp) or amp; which32 = "32x" if a32 is not amp else "shipping (no 32x build)"; fs = SR
    # (2026-12-01, the lead's ruling) circuit to circuit: the engine at SN.UP x the host rate with OS 1, fed the samples ngspice
    # gets (spice_null.OS1 says per kind how the converters are bypassed; spec engine {cli, rate} overrides). The old comparison
    # (the 32x build at the host rate, through its converters) stays as a diagnostic in each row.
    eng = sp.get("engine", {}); erate = int(eng.get("rate", SN.UP * fs))
    if eng.get("cli"): e1 = Amp(amp.s, eng["cli"]); how = f"{eng['cli']} (spec engine.cli, OS 1)"
    elif SN.OS1.get(sp["kind"]) or eng.get("shipping_os1"): e1 = amp; how = SN.OS1.get(sp["kind"]) or "the shipping build (spec engine.shipping_os1)"
    else:
        R.check("spice_null", "engine with OS 1", False, f"{sp['kind']}: no engine build with its oversampling fixed at 1 (spec spice_null.engine.cli; for the UH-20 a build with -DUH20_OS=1): the netlist has no converters, so the engine is compared without them, never through them"); return
    if eng.get("cli") and not os.path.exists(e1.cli):
        R.check("spice_null", "engine with OS 1", False, f"spec engine.cli {eng['cli']} does not exist: build it (OS fixed at 1)"); return
    sigs = spice_signals(sp, fs)
    sets = [(c["name"], c["knobs"]) for c in sp.get("settings", [{"name": "base", "knobs": {}}])]
    lim = sp.get("max_band_db")
    print(f"spice_null: {sp['kind']} netlist in ngspice (step {sp.get('dt_us', 1.3)} us) on {len(sigs)} signals x {len(sets)} settings, against the engine at {erate / 1000:g} kHz with OS 1 ({how}), the same input; diagnostic: the {which32} engine at {fs / 1000:g} kHz, cab off")
    jobs = [(si, c) for si in range(len(sigs)) for c in sets]; misses = []
    def run(j):
        si, (n, kn) = j; x = sigs[si][1]; full = {**amp.s.get("fixed", {}), **amp.s["base"], **kn}
        f5 = int(0.005 * fs); w5 = np.ones(len(x)); w5[:f5] = np.linspace(0, 1, f5); w5[-f5:] = np.linspace(1, 0, f5)   # the same fades spice_null gives its input
        # (2026-11-29, Rindu's builder) SPICE_PREROLL_S of silence first, on both sides: each simulator starts from its own DC
        # operating point, and a signal entering at t = 0 puts both start-up transients into the analysed window (Rindu
        # Glass 10: -1 to -24 dB per band without it, -36 to -81 dB with it); the analysis starts after it
        x = np.concatenate([np.zeros(int(SPICE_PREROLL_S * fs)), x * w5]); w5 = np.ones(len(x))
        try:
            ys = SN.render(sp["kind"], sp.get("repo", "."), full, x, fs, sp.get("dt_us", 1.3))
        except Exception as e:   # a netlist that does not generate or run is a FAIL, not a crash
            return j, f"{type(e).__name__}: {str(e).strip().splitlines()[-1] if str(e).strip() else ''}"[:400], None
        ye = SN.engine_output(e1.render(SN.engine_input(x, fs), kn, cab=False, sr=erate, keep_channels=True)[:, 0], len(x)) if erate == SN.UP * fs else None
        if ye is None: raise ValueError(f"spice_null engine rate {erate} must be {SN.UP} x {fs} (the rate ngspice's input is given at)")
        yo = a32.render(x * w5, kn, cab=False, sr=fs, keep_channels=True)[:, 0]   # (diagnostic: through the converters)
        return j, ys, (ye, yo)
    for (si, (n, kn)), ys, eo in pool.map(run, jobs):
        nm = f"{n}, {sigs[si][0]}"
        if eo is None: R.check("spice_null", nm, False, f"the netlist did not run: {ys}"); continue
        ye, yo = eo
        if not (np.all(np.isfinite(ys)) and np.all(np.isfinite(ye))): R.check("spice_null", nm, False, "NaN/Inf"); continue
        res = spice_bands(ys, ye, fs); old = spice_bands(ys, yo, fs) if np.all(np.isfinite(yo)) else None
        cs, lv, nl, bl, e, dlt, g = res
        live = np.isfinite(nl) & (bl > bl.max() - SPICE_LIVE_DB) & (cs <= SPICE_TOP_HZ)
        wi = int(np.nanargmax(np.where(live, nl, np.nan))); worst = nl[wi]
        ow = float(np.nanmax(np.where(live, old[2], np.nan))) if old is not None else float("nan")
        ok = lim is not None and worst <= lim
        hot = sp_hot(amp, kn); tgt = SPICE_TARGET_DB["hot" if hot else "clean"]
        miss = [(c_, v) for c_, v, k_ in zip(cs, nl, live) if k_ and v > tgt]
        misses.append((n, sigs[si][0], "hot" if hot else "clean/moderate", tgt, miss))
        R.check("spice_null", nm, ok, f"worst judged third octave {worst:+.1f} dB at {cs[wi]:.0f} Hz after its own gain/phase/delay ({int(live.sum())} bands within {SPICE_LIVE_DB:g} dB of the loudest)"
                + (f", limit {lim:+.1f} dB" if lim is not None else ", reported: no max_band_db in the spec")
                + f"; residual {10 * np.log10(e):.1f} dB in all (engine x {g:.4g}, delay {-dlt:+.2f} samples); by judged band (level difference / residual): "
                + ", ".join(f"{c_:.0f} {l_:+.1f}/{v:+.0f}" for c_, l_, v, k_ in zip(cs, lv, nl, live) if k_)
                + f"; diagnostic, the {which32} engine through its converters: worst {ow:+.1f} dB", warn_only=lim is None)
    if misses: _spice_targets(R, misses)

def spice_bands(ys, ye, fs):
    """the netlist output ys against an engine output ye (host rate): (third-octave centres, level difference, residual after each
    band's own gain/phase/delay, the netlist's band levels, the broadband residual ratio, the delay, the gain)"""
    if True:
        skip = int(SPICE_PREROLL_S * fs); a, b = ys[skip:] - ys[skip:].mean(), ye[skip:] - ye[skip:].mean()
        L = 1 << int(np.ceil(np.log2(2 * len(a)))); A = np.fft.rfft(a, L); B = np.fft.rfft(b, L); w = np.fft.rfftfreq(L) * 2 * np.pi
        xc = np.fft.irfft(B * np.conj(A), L); lags = np.r_[0:65, -64:0]; k = lags[np.argmax(np.abs(xc[lags]))]
        best = None
        for dlt in k + np.arange(-1, 1.0001, 0.05):
            bs = np.fft.irfft(B * np.exp(1j * w * dlt), L)[:len(a)]; g = np.dot(a, bs) / np.dot(bs, bs); r = g * bs - a
            e = np.sum(r ** 2) / np.sum(a ** 2)
            if best is None or e < best[0]: best = (e, dlt, g, r)
        e, dlt, g, r = best
        # per third octave: the level difference (the linear response) and the residual left after that band's own best gain,
        # phase and delay (+/-3 samples): what no linear filter explains (the oversampling filters' phase near 19 kHz differs
        # from the netlist's, which has none, so the broadband residual alone rises at the top octave by construction)
        cs = 1000 * 2.0 ** (np.arange(-13, 14) / 3); fr = np.fft.rfftfreq(L, 1 / fs); lv, nl, bl = [], [], []
        for c_ in cs:
            m = (fr >= c_ / 2 ** (1 / 6)) & (fr < c_ * 2 ** (1 / 6)); Ab, Bb = A[m], B[m]; pa, pb = np.sum(np.abs(Ab) ** 2), np.sum(np.abs(Bb) ** 2)
            bl.append(10 * np.log10(pa + 1e-30))
            if pa <= 0 or pb <= 0: lv.append(np.nan); nl.append(np.nan); continue
            lv.append(10 * np.log10(pb * g * g / pa)); wb = w[m]; bestb = 1.0
            for dd in np.arange(-3, 3.0001, 0.1):
                Bs = Bb * np.exp(1j * wb * (dlt + dd)); H = np.sum(np.conj(Bs) * Ab) / np.sum(np.abs(Bs) ** 2)
                bestb = min(bestb, np.sum(np.abs(Ab - H * Bs) ** 2) / pa)
            nl.append(10 * np.log10(bestb + 1e-30))
        lv, nl, bl = np.array(lv), np.array(nl), np.array(bl)
        return cs, lv, nl, bl, e, dlt, g

def sp_hot(amp, kn):
    """a hot setting for the spice target: any gain knob (or hot_context knob) at 8 or more in the setting (with base)"""
    full = {**amp.s["base"], **kn}
    return any(float(full.get(g, 0)) >= 8 for g in set(amp.s["gain_knobs"]) | set(amp.s.get("hot_context", [])))

def _spice_targets(R, misses):
    n_miss = sum(len(m) for *_, m in misses)
    rows = [f"{n} / {s} ({cls}, target {t:+.0f} dB): " + (", ".join(f"{c:.0f} Hz {v:+.0f}" for c, v in m) if m else "meets it") for n, s, cls, t, m in misses]
    R.check("spice_null", "target misses (to-do)", n_miss == 0, f"{n_miss} band(s) over the target ({SPICE_TARGET_DB['clean']:+.0f} dB clean and moderate, "
            f"{SPICE_TARGET_DB['hot']:+.0f} dB hot; the gate is max_band_db, tightened toward the target as builders close the gaps): " + " | ".join(rows), warn_only=True)

TESTS["spice_null"] = t_spice_null
DEEP_ONLY.add("spice_null")
TESTS["clip_envelope"] = t_clip_envelope; DEEP_ONLY.add("clip_envelope")   # (2026-12-11) 105 contexts x 4 DIs x 2 Clip settings on the UH-20


# ---------------------------------------------------------------- speaker DC (2026-11-29)
LIMITS.update({"spk_dc_steady_v": 0.050, "spk_dc_overshoot": 0.50, "spk_dc_overshoot_floor_v": 0.010, "spk_xmax_share": 0.5})
SPK_DC_RANDOM = {"quick": 12, "full": 60, "deep": 300}

# The reference speaker for the cone-excursion rule: a real 12" guitar driver with a published Thiele/Small set and Xmax. Celestion
# publishes only Fs and Re for its G12 guitar speakers (G12M Greenback: Fs 75 Hz, Re 6.7 ohm), so the set is Eminence's published
# spec sheet for the Legend V128, 8 ohm, a 12" "classic British rock guitar tone" driver (G12-class: Fs 89 vs the Greenback's 75
# Hz, both 1.75" coils): Fs 89 Hz, Re 6.37 ohm, Le 0.64 mH, Qms 11.98, Qes 0.83, Qts 0.77, Vas 39.4 l, Cms 0.10 mm/N, BL 11.5 T m,
# Mms 30 g (incl. air load), Sd 519.5 cm^2, Vd 42 cc, Xmax 0.8 mm (Maximum Linear Excursion). Self-consistent within 3 %:
# 1/(2 pi sqrt(Mms Cms)) = 91.9 Hz, 2 pi Fs Mms Re / BL^2 = 0.81, Sd Xmax = 41.6 cc. Free air (open back) by default; a closed box
# adds its air spring rho c^2 Sd^2 / Vb (spec speaker_model.box {"type": "closed", "vb_l": litres}).
SPK_TS = dict(fs=89.0, re=6.37, le=0.64e-3, qms=11.98, mms=0.030, cms=0.10e-3, bl=11.5, sd=519.5e-4, xmax=0.8e-3)

def cone_excursion(v, sr, zout, ts=SPK_TS, box=None):
    """cone displacement (m) of the reference speaker driven by voltage v (V) behind zout ohm: (zout + Re + j w Le) I + j w BL X
    = V, (Kms + Kbox - w^2 Mms + j w Rms) X = BL I, Rms = 2 pi Fs Mms / Qms, Kbox = rho c^2 Sd^2 / Vb for a closed box (0 open
    back); solved in the frequency domain, zero-padded (no wrap-around)"""
    n = len(v); N = 1 << int(np.ceil(np.log2(2 * n))); w = 2 * np.pi * np.fft.rfftfreq(N, 1 / sr)
    rms_ = 2 * np.pi * ts["fs"] * ts["mms"] / ts["qms"]; kms = 1 / ts["cms"]
    if box and box.get("type") == "closed": kms += 1.18 * 343.0 ** 2 * ts["sd"] ** 2 / (box["vb_l"] * 1e-3)
    ze = zout + ts["re"] + 1j * w * ts.get("le", 0.0)
    H = ts["bl"] / (ze * (kms - w ** 2 * ts["mms"] + 1j * w * rms_) + 1j * w * ts["bl"] ** 2)
    return np.fft.irfft(np.fft.rfft(v, N) * H, N)[:n]

def lf_mode_pairs(hv, hd, flo, ovl):
    """(2026-11-29, 2026-12-01 ruled) the underdamped pairs of post-playing half-cycles hv (their lengths hd): judged once three are
    over flo, from (2, 3) on, a half-cycle over ovl x the one before, and only where the half-cycles it closes (i - 2 .. i) have
    lengths within spk_mode_period_tol of their median (periodic: a mode; a step's decay plus one blip is not one)"""
    if sum(1 for h in hv if h > flo) < 3: return []
    def periodic(i): d = hd[max(0, i - 2):i + 1]; md = float(np.median(d)); return md > 0 and all(abs(x - md) <= LIMITS["spk_mode_period_tol"] * md for x in d)
    return [(i, hv[i] / hv[i - 1]) for i in range(2, len(hv)) if hv[i - 1] > 0 and hv[i] > flo and hv[i] > ovl * hv[i - 1] and periodic(i)]

def t_speaker_dc(amp, R, pool, quick):
    """(2026-11-29) speaker DC and what the cone does after playing, cab off (the speaker signal), each channel, in volts (spec
    speaker_v_per_fs: speaker volts per 1.0 of cab-off output; without it the held rule runs against -60 dBFS and the excursion
    rule cannot run, WARN [not covered]). Signal: 1 s of idle, a hard 1 s burst (an E5 power chord at 0.5, picked), 3 s of
    recovery; the burst stops as a palm mute does, its last 40 ms under exp(-t / 10 ms) (the primary stop, judged), and again
    with a 10 ms linear fade (a diagnostic, WARN: no real note stops that fast, and an edge that quick pushes energy through
    any subsonic). Three rules, physical rather than generic (revised twice with the coordinator: the UH-20 showed
    that a post-playing low-frequency step is a faithful property of asymmetric clipping into coupling caps, its engine
    matching its netlist, so a level-against-peak rule judged physics, not design):
      held DC (safety)   the 100 ms moving mean under spk_dc_steady_v (50 mV) at idle (0.5-0.95 s) and settled (the last 0.5 s)
      cone excursion     the speaker voltage through the reference 12" guitar speaker (SPK_TS, cone_excursion: Eminence Legend
                         V128's published set) behind the amp's output impedance (spec speaker_model.zout_ohm: Hanwell and Rindu
                         about 70 ohm, current drive; UH-20 its netlist's voltage-driven LM3886) in the amp's intended cab (spec
                         speaker_model.box; default open back): the peak excursion from 50 ms after the burst on (the notes'
                         own motion rung out: behind 70 ohm the driver's total Q is about 5, a 20 ms ring time) under the
                         larger of spk_xmax_share (50 %) of the speaker's published Xmax (0.8 mm) and the peak the playing itself
                         reached (at extreme settings the music drives the cone past Xmax / 2, so the speaker already takes
                         that; continuous, and it still catches thumps bigger than the music at normal settings): safety. (Not "after under
                         during": below Fs excursion per volt is flat and above it falls as (Fs/f)^2, so a 2-10 Hz release step
                         of a few volts out-moves 20 V notes in any asymmetric-clipping amp, real ones included)
      damping            a test for an underdamped or unstable slow mode, not for size (the cone limit covers size): the
                         post-playing 100 ms mean's successive half-cycles (its largest |value| between zero crossings, from
                         its largest on): once at least three are over spk_dc_overshoot_floor_v (10 mV), no half-cycle from the
                         third on may exceed spk_dc_overshoot (50 %) of the one before (a mode keeps a constant ratio; a single
                         doublet, e.g. a bias recovering through two high-passes, has one large second lobe and passes), and the excursion's sub-20 Hz content may not grow from one 0.5 s
                         window to the next nor sustain (the last window over a tenth of the first while above 1 % of the
                         playing's peak excursion). The ordinary step response of cascaded AC couplings overshoots through zero
                         once and dies (two first-order high-passes: a single lobe of e^-2 = 14 %); a free decay with half-
                         cycles at 50 % of each other is a mode of Q about 2.3
    At the hot corners, presets and alias corners, and at the fuzz check's random settings (effects off; quick 12, full 60,
    deep 300)."""
    from scipy.signal import butter, sosfiltfilt
    tier = TIER["name"]; k = amp.s.get("speaker_v_per_fs"); zout = amp.s.get("speaker_model", {}).get("zout_ohm"); box = amp.s.get("speaker_model", {}).get("box")
    box_s = f"closed box {box['vb_l']:g} l" if box and box.get("type") == "closed" else "open back"
    print("speaker DC: held DC, cone excursion after playing against during it, and ringing (cab off)")
    if not k: R.check("speaker_dc", "volts", False, "[not covered] spec speaker_v_per_fs is not set: held DC judged against -60 dBFS, the excursion rule not run", warn_only=True)
    if zout is None: R.check("speaker_dc", "output impedance", False, "[not covered] spec speaker_model.zout_ohm is not set: the excursion model assumes voltage drive (0.05 ohm)", warn_only=True); zout = 0.05
    fx_off = {f: 0 for f in amp.s.get("fx_knobs", [])}
    sets = [(n, kn) for n, kn in hot_corners(amp)] + [(c["name"], c["knobs"]) for c in amp.s.get("alias_corners", [])]
    sets += [(f"random {i}", dict(kn, **fx_off)) for i, kn in enumerate([kn for kn in random_settings(amp, 6 * SPK_DC_RANDOM[tier], seed=97) if not muted_probe(amp, dict(kn, **fx_off), "speaker_dc")][:SPK_DC_RANDOM[tier]])]
    # (2026-11-29) two stops: the primary a palm-mute-like damped decay (the chord's last 40 ms under exp(-t / 10 ms), its last 2 ms
    # faded: no real note stops in 10 ms, and an edge that fast pushes energy through any subsonic); the 10 ms fade as a diagnostic
    rng = np.random.default_rng(5); chord = sum(pluck(SR / n, 1.0, .5, rng) for n in (582, 388, 291))
    stops = {}
    for nm_, n_dec in (("mute", int(0.04 * SR)), ("fade", SR // 100)):
        b = chord.copy()
        if nm_ == "mute":
            env = np.exp(-np.arange(n_dec) / (0.01 * SR)); env[-SR // 500:] *= np.linspace(1, 0, SR // 500); b[-n_dec:] *= env
        else: b[-n_dec:] *= np.linspace(1, 0, n_dec)
        stops[nm_] = np.concatenate([np.zeros(SR), b, np.zeros(3 * SR)])
    b0, b_end = SR, 2 * SR
    lim_s = LIMITS["spk_dc_steady_v"] if k else 10 ** (-60 / 20); ovl = LIMITS["spk_dc_overshoot"]; flo = LIMITS["spk_dc_overshoot_floor_v"] if k else 10 ** (-70 / 20)
    lp = butter(4, 20.0, "lp", fs=SR, output="sos")
    def run(c):
        (n, kn), stop = c; x = stops[stop]; y = amp.render(x, dict(kn, **fx_off), cab=False, keep_channels=True)
        out = []
        for ch in range(y.shape[1]):
            if not np.all(np.isfinite(y[:, ch])): out.append(None); continue
            v = y[:, ch] * (k or 1.0); w = SR // 10; c_ = np.concatenate([[0.0], np.cumsum(v)]); st_ = np.arange(0, len(v) - w, SR // 100)
            mean = (c_[st_ + w] - c_[st_]) / w; t0 = st_ / SR
            idle = float(np.max(np.abs(mean[(t0 >= 0.5) & (t0 + 0.1 <= 0.95)]))); tail = float(np.max(np.abs(mean[t0 >= len(v) / SR - 0.6])))
            rec = mean[t0 >= b_end / SR + 0.05]; i1 = int(np.argmax(np.abs(rec))); e1 = float(rec[i1])
            # the post-playing LF motion's half-cycles: the largest |value| between successive zero crossings, from its largest one on
            seg = rec[i1:]; sg = np.sign(seg); cuts = np.flatnonzero(np.diff(sg) != 0) + 1
            parts = [p for p in np.split(seg, cuts) if len(p)]
            halves = [float(np.max(np.abs(p))) for p in parts]; hdur = [len(p) for p in parts]   # (2026-12-01) and each one's length
            o = dict(idle=idle, tail=tail, e1=e1, halves=halves, hdur=hdur)
            if k:
                xe = cone_excursion(v, SR, zout, box=box); o["x_play"] = float(np.max(np.abs(xe[b0:b_end]))); a0 = b_end + SR // 20
                o["x_after"] = float(np.max(np.abs(xe[a0:]))); o["t_after"] = float(np.argmax(np.abs(xe[a0:])) / SR) + 0.05   # from 50 ms on: the playing's own motion rung out
                xl = sosfiltfilt(lp, xe)[b_end + SR // 10:]; win = SR // 2; rw = [float(np.sqrt(np.mean(xl[i:i + win] ** 2))) for i in range(0, len(xl) - win + 1, win)]
                o["lf"] = rw
            out.append(o)
        return c, out
    fmt = (lambda v: f"{v * 1000:.1f} mV" if abs(v) < 1 else f"{v:.2f} V") if k else (lambda v: f"{20 * np.log10(abs(v) + 1e-12):.0f} dBFS")
    mm = lambda v: f"{v * 1000:.2f} mm"
    bad_rand = []; fade_bad = []; nr = sum(1 for n, _ in sets if n.startswith("random"))
    for ((n, kn), stop), out in pool.map(run, [(s, st) for s in sets for st in ("mute", "fade")]):
        bad = []; det = []
        for ch, o in enumerate(out):
            if o is None: bad.append(f"ch{ch + 1} NaN/Inf"); continue
            if o["idle"] > lim_s: bad.append(f"ch{ch + 1} held DC {fmt(o['idle'])} at idle")
            if o["tail"] > lim_s: bad.append(f"ch{ch + 1} held DC {fmt(o['tail'])} settled")
            # (2026-11-29, Rindu's builder) a mode keeps a constant ratio, a doublet (a bias recovering through two high-passes)
            # does not: judged only once at least three half-cycles are over the floor, on pairs from (2, 3) on
            hv = o["halves"]; nf = sum(1 for h in hv if h > flo)
            # (2026-11-29) a half-cycle after one of exactly 0 (no prior excursion) has no ratio: judged on its absolute value
            # against the held-DC limit instead (Hanwell's CI crashed dividing by it; never a silent pass)
            # (2026-12-01, ruled) a mode is periodic: a pair counts only where the half-cycles it closes (i - 2, i - 1, i) alternate in
            # sign (they do: they are split at zero crossings) with lengths within spk_mode_period_tol (30 %) of their median, so
            # a step's decay plus one blip (Rindu random 26) is not read as a mode; the held-DC limits still judge the step itself
            under = lf_mode_pairs(hv, o.get("hdur", [1] * len(hv)), flo, ovl)
            for i in range(1, len(hv)):
                if hv[i - 1] <= 0 and hv[i] > lim_s: bad.append(f"ch{ch + 1} a {fmt(hv[i])} half-cycle after the playing with no prior excursion (half-cycle {i + 1}; over {fmt(lim_s)})")
            if under:
                i_, r_ = max(under, key=lambda t: t[1])
                bad.append(f"ch{ch + 1} an underdamped LF mode after the playing: half-cycle {i_ + 1} is {100 * r_:.0f} % of the one before ({fmt(hv[i_])} after {fmt(hv[i_ - 1])}; limit {100 * ovl:.0f} %)")
            if "x_play" in o:
                xl_ = max(LIMITS["spk_xmax_share"] * SPK_TS["xmax"], o["x_play"])   # (2026-11-29) or what the music itself drove the cone to
                if o["x_after"] > xl_: bad.append(f"ch{ch + 1} the cone moves {mm(o['x_after'])} {o['t_after']:.2f} s after the playing, over the limit {mm(xl_)} (the larger of half the reference speaker's {mm(SPK_TS['xmax'])} Xmax and the {mm(o['x_play'])} the playing reached)")
                rw = o["lf"]; big = o["x_play"] * 0.01
                grow = [i for i in range(1, len(rw)) if rw[i] > rw[i - 1] * 10 ** (1 / 20) and rw[i] > big]
                if grow: bad.append(f"ch{ch + 1} sub-20 Hz cone motion grows after the playing ({', '.join(mm(r) for r in rw)} rms per 0.5 s)")
                elif rw and rw[-1] > 0.1 * rw[0] and rw[-1] > big: bad.append(f"ch{ch + 1} sub-20 Hz cone motion sustains ({', '.join(mm(r) for r in rw)} rms per 0.5 s)")
            if ch == 0:
                hv = o["halves"]
                det.append(f"held DC idle {fmt(o['idle'])}, settled {fmt(o['tail'])} (limit {fmt(lim_s)}); post-playing LF half-cycles {' / '.join(fmt(h) for h in hv[:4])}"
                           + (f" (ratios {', '.join((f'{100 * hv[i] / hv[i - 1]:.0f}' if hv[i - 1] > 0 else 'n/a') for i in range(1, min(len(hv), 4)))} %, limit {100 * ovl:.0f} % over {fmt(flo)})" if len(hv) > 1 else " (no zero crossing)")
                           + (f"; cone {mm(o['x_after'])} after the playing (limit {mm(max(LIMITS['spk_xmax_share'] * SPK_TS['xmax'], o['x_play']))}: half Xmax or the {mm(o['x_play'])} during it), zout {zout:g} ohm, {box_s}" if "x_play" in o else ""))
        if stop == "fade":   # the diagnostic stop: WARN only
            if bad: fade_bad.append((n, bad))
            continue
        if n.startswith("random"):
            if bad: bad_rand.append((n, bad, kn))
            continue
        R.check("speaker_dc", n, not bad, ("; ".join(bad) + " | " if bad else "") + "; ".join(det))
    for n, b, kn in bad_rand[:10]:
        R.check("speaker_dc", n, False, "; ".join(b) + "  [" + " ".join(f"{a_}={v}" for a_, v in kn.items()) + "]")
    R.check("speaker_dc", f"{nr} random settings", not bad_rand, f"{len(bad_rand)} of {nr} over a limit" if bad_rand else "all within the limits")
    R.check("speaker_dc (10 ms stop, diagnostic)", f"{len(sets)} settings", not fade_bad, (f"{len(fade_bad)} settings over a limit with the burst cut in 10 ms (no real note stops that fast): "
            + "; ".join(f"{n}: {b[0]}" for n, b in fade_bad[:6])) if fade_bad else "all within the limits with the 10 ms stop too", warn_only=True)

TESTS["speaker_dc"] = t_speaker_dc

# ---------------------------------------------------------------- post-note infrasonics (2026-12-09)
# (2026-12-09, the lead's ruling, from Rickhouse's SPICE: a driver stage's supply rode the sagging rails, and after every note stopped
# the Line output swung at 10-20 Hz, -10 to -13 dB re the playing rms, 0.4-2.9 V peak at the speaker. No check caught it: on a mock of
# that mechanism speaker_dc, stability and pump passed a -21 dB swing, and speaker_dc and stability passed -8.6 dB: speaker_dc's
# 100 ms moving mean nulls 10 and 20 Hz, its excursion limit is the playing's own, its sub-20 Hz rule fires only on growth or a long
# sustain; stability looks at 2.5-3 s, cab on)
POST_INFRA = {"margin_db": -30.0, "floor_dbfs": -90.0}   # (calibrated 2026-12-09, the lead's form: the post-stop peak re the note's playing rms; the
                                                         # absolute floor only a lower clamp on that limit. Worst faithful: -37.7 dB (UH-20), -37.9
                                                         # (Hanwell), -48.8 (Rindu); Rickhouse's swing -10 to -13; the -21 dB mock FAILs by 9 dB)
POST_INFRA_CLAMP_DB = 6.0      # the limit never under max(idle, floor_dbfs) + this (near-silent playing)
# (the decay rule, by half-cycles: a window rule against the running minimum FAILed every faithful coupling tail that crosses zero once,
# the UH-20's second lobe rising 13 dB out of the crossing's dip at 46 dB under the first; a 10-20 Hz ring is shorter than the windows)
POST_INFRA_RANDOM = {"ci": 0, "quick": 6, "full": 24, "deep": 120}
POST_INFRA_RISE_DB = 1.0       # the decay rule: no half-cycle more than this over the largest before it ...
POST_INFRA_RISE_ABOVE = 3.0    # ... where it is this far over the floor (under it, noise)

def post_infra_cfg(spec):
    """(2026-12-09) spec post_note_infra: {"line": "cab_off" or {knob: value} (the Line output: Hanwell and Rindu cabmode 0, the
    Speaker-out Line position; others cab off), "margin_db" (re the playing rms) with "_margin_note" and "floor_dbfs" with "_floor_note"
    (per-amp overrides of the calibrated defaults, each at most the default + 6 dB, only with the note), "netlist_ref" (optional: {"provenance":
    {"netlist_commit", "script"}, "tol_db" (0, 0.5], "rows": {"<setting> / <note|chord>": [post-stop peak sub-20 Hz rms dBFS per
    channel]}}: a row whose engine peak matches the amp's own netlist within tol is the circuit's, excused). (cfg, errors)"""
    c = spec.get("post_note_infra"); E = []
    if c is None or not isinstance(c, dict) or "line" not in c: return None, (["post_note_infra must be an object"] if c is not None and not isinstance(c, dict) else [])
    out = {"cab_kn": {}, "margin": POST_INFRA["margin_db"], "floor": POST_INFRA["floor_dbfs"], "tags": [], "ref": None}
    ln = c.get("line")
    if ln == "cab_off": pass
    elif isinstance(ln, dict) and ln: out["cab_kn"] = dict(ln)
    else: E.append(f"line {ln!r} must be \"cab_off\" or {{knob: value}}")
    unk = sorted(set(c) - {"line", "margin_db", "floor_dbfs", "netlist_ref"} - {k for k in c if k.startswith("_")})
    if unk: E.append(f"unknown field(s) {', '.join(unk)}")
    for f, nf, key in (("margin_db", "_margin_note", "margin"), ("floor_dbfs", "_floor_note", "floor")):
        if f not in c: continue
        dflt = POST_INFRA[f]
        try: v = float(c[f])
        except (TypeError, ValueError): v = float("nan")
        if not (isinstance(c.get(nf), str) and c.get(nf).strip()): E.append(f"{f} overrides the default {dflt:g} but there is no {nf}")
        elif not np.isfinite(v) or v > dflt + 6.0: E.append(f"{f} {c[f]!r} is over the default {dflt:g} + 6 dB")
        else: out[key] = v; out["tags"].append(f"{f} {v:g} [declared, default {dflt:g}]")
    nr = c.get("netlist_ref")
    if nr is not None:
        pv = nr.get("provenance") if isinstance(nr, dict) else None
        try: tol = float(nr.get("tol_db")) if isinstance(nr, dict) else float("nan")
        except (TypeError, ValueError): tol = float("nan")
        rows = nr.get("rows") if isinstance(nr, dict) else None
        if not (isinstance(pv, dict) and all(isinstance(pv.get(f), str) and pv.get(f).strip() for f in ("netlist_commit", "script"))): E.append("netlist_ref.provenance needs netlist_commit and script")
        elif not (np.isfinite(tol) and 0 < tol <= 0.5): E.append("netlist_ref.tol_db must be over 0 and at most 0.5")
        elif not (isinstance(rows, dict) and rows and all(isinstance(v, list) and v and all(isinstance(u, (int, float)) and np.isfinite(u) for u in v) for v in rows.values())): E.append("netlist_ref.rows must be {row: [dBFS per channel]}")
        elif len({json.dumps(v) for v in rows.values()}) < len(rows): E.append("netlist_ref.rows: two rows with identical values (each row needs its own netlist run)")
        else: out["ref"] = {"tol": tol, "prov": f"netlist {pv['netlist_commit']}, {pv['script']}", "rows": {k: [float(u) for u in v] for k, v in rows.items()}}
    return out, E

def post_infra_measure(y, stop_i, sr=SR):
    """(2026-12-09) a Line render's sub-20 Hz motion: a zero-phase 4th-order 20 Hz low-pass, rms in 100 ms windows hopped 50 ms (dBFS).
    {idle: the loudest window within 0.1-0.6 s (before the note, clear of the zero-phase filter's pre-ring), play_rms: the note's
    broadband rms (dBFS), play: the loudest during the note, post: [(t after the stop, dB)]
    from the stop + 0.1 s to 0.2 s before the end (the filter's edge)}"""
    from scipy.signal import butter, sosfiltfilt
    lp = sosfiltfilt(butter(4, 20.0, "lp", fs=sr, output="sos"), np.asarray(y, float)); w = sr // 10; h = sr // 20
    c = np.concatenate([[0.0], np.cumsum(lp ** 2)]); st = np.arange(0, len(lp) - w, h); L = 10 * np.log10((c[st + w] - c[st]) / w + 1e-30); t = st / sr
    idle = float(L[(t >= 0.1) & (t + 0.1 <= 0.6)].max()); play = float(L[(t >= 1.0) & (t + 0.1 <= stop_i / sr)].max())
    y_ = np.asarray(y, float)[sr: stop_i]; prms = float(10 * np.log10(np.mean(y_ ** 2) + 1e-30))
    m = (t >= stop_i / sr + 0.1) & (t + 0.1 <= len(lp) / sr - 0.2)
    # (the decay rule's half-cycles: between zero crossings of the low-passed signal from the stop to 0.2 s before the end, each one's
    # |peak| (dBFS) at its time after the stop)
    seg = lp[stop_i: len(lp) - sr // 5]; zc = np.flatnonzero(np.diff(np.signbit(seg).astype(np.int8)) != 0) + 1; ed = np.r_[0, zc, len(seg)]
    lobes = [((a + int(np.argmax(np.abs(seg[a:b])))) / sr, float(20 * np.log10(np.abs(seg[a:b]).max() + 1e-30))) for a, b in zip(ed[:-1], ed[1:]) if b > a]
    return {"idle": idle, "play": play, "play_rms": prms, "post": list(zip((t[m] - stop_i / sr).tolist(), L[m].tolist())), "lobes": lobes}

def post_infra_judge(ms, margin, floor_abs):
    """(2026-12-09, the lead's form) the two rules on one channel's measure. Size: the post-stop peak (100 ms rms) under the limit
    max(the note's playing rms + margin (dB, negative), max(idle, floor_abs) + POST_INFRA_CLAMP_DB). Decay, by half-cycles of the
    low-passed signal: none from the stop + 0.1 s on reaches more than POST_INFRA_RISE_DB over the largest before it (the first 0.1 s
    included), where it is POST_INFRA_RISE_ABOVE over the floor. (bad list, the peak dB, the limit dB, the worst rise (dB, at s))"""
    fl = max(ms["idle"], floor_abs); post = ms["post"]; bad = []
    pk = max((v for _, v in post), default=-300.0); worst = (0.0, 0.0); lim = max(ms["play_rms"] + margin, fl + POST_INFRA_CLAMP_DB)
    hi = max((v for t_, v in ms["lobes"] if t_ < 0.1), default=None)
    for t_, v in ms["lobes"]:
        if t_ < 0.1: continue
        if hi is not None and v > fl + POST_INFRA_RISE_ABOVE and v - max(hi, fl) > worst[0]: worst = (v - max(hi, fl), t_)
        hi = v if hi is None else max(hi, v)
    if not pk <= lim: bad.append(f"sub-20 Hz {pk:.1f} dBFS after the stop, {pk - ms['play_rms']:+.1f} dB re the playing rms (limit {lim:.1f} dBFS: playing {margin:+g} dB" + (f", clamped at the floor {fl:.1f} + {POST_INFRA_CLAMP_DB:g}" if lim > ms["play_rms"] + margin else "") + ")")
    if worst[0] > POST_INFRA_RISE_DB: bad.append(f"sub-20 Hz grows back: a half-cycle {worst[0]:.1f} dB over every one before it at {worst[1]:.2f} s after the stop (it must decay; limit {POST_INFRA_RISE_DB:g} dB)")
    return bad, pk, lim, worst

def t_post_note_infra(amp, R, pool, quick):
    """(2026-12-09, the lead's ruling) after a note or chord stops, the Line output's sub-20 Hz content must decay monotonically and
    stay margin_db (-30) under the note's playing rms, the idle floor (at least floor_dbfs) + 6 dB a lower clamp (post_infra_judge).
    Stimuli: 1 s idle, then a low E pluck or the speaker_dc E5 chord for 1 s, stopped as a palm mute (its last 40 ms under exp(-t /
    10 ms): judged) and with a 10 ms fade (a diagnostic, WARN), 3 s after. At the contexts, hot corners and presets, and random
    settings (POST_INFRA_RANDOM by tier), effects off. The spec declares the Line output (post_infra_cfg): without it [not covered]
    (WARN; FAIL under --strict)."""
    cfg, E = post_infra_cfg(amp.s)
    print("post-note infrasonics: the Line output's sub-20 Hz content after a note stops decays, and stays near the idle floor")
    if cfg is None and not E:
        R.check("post_note_infra", "line output", False, "[not covered] the spec declares no post_note_infra.line (the Line output: \"cab_off\" or {knob: value}): the post-note infrasonic check can't run (WARN; FAIL under --strict)", warn_only=not STRICT["on"]); return
    if E: R.check("post_note_infra", "declaration", False, "; ".join(E) + (": the defaults apply" if cfg else ""))
    if cfg is None: return
    fx_off = {f: 0 for f in amp.s.get("fx_knobs", [])}; tier = TIER["name"]
    sets = [(n, kn) for n, kn in ctx_list(amp)] + [(n, kn) for n, kn in hot_corners(amp) if n != "base"]
    nr = POST_INFRA_RANDOM.get(tier, 24)
    sets += [(f"random {i}", kn) for i, kn in enumerate([kn for kn in random_settings(amp, 6 * nr, seed=113) if not muted_probe(amp, dict(kn, **fx_off), "post_note_infra")][:nr])]
    rng = np.random.default_rng(5); note = pluck(SR / 582, 1.0, .5, rng); rng = np.random.default_rng(5); chord = sum(pluck(SR / n, 1.0, .5, rng) for n in (582, 388, 291))
    stims = {}
    for sn, b0 in (("note", note), ("chord", chord)):
        for stop, n_dec in (("mute", int(0.04 * SR)), ("fade", SR // 100)):
            b = b0.copy()
            if stop == "mute": env = np.exp(-np.arange(n_dec) / (0.01 * SR)); env[-SR // 500:] *= np.linspace(1, 0, SR // 500); b[-n_dec:] *= env
            else: b[-n_dec:] *= np.linspace(1, 0, n_dec)
            stims[(sn, stop)] = np.concatenate([np.zeros(SR), b, np.zeros(3 * SR)])
    stop_i = 2 * SR
    def run(j):
        si, key = j; n, kn = sets[si]; y = amp.render(stims[key], dict(kn, **fx_off, **cfg["cab_kn"]), cab=False, keep_channels=True)
        if y.ndim == 1: y = y[:, None]
        if not np.all(np.isfinite(y)): return j, None
        return j, [post_infra_measure(y[:, c], stop_i) for c in range(y.shape[1])]
    res = dict(pool.map(run, [(i_, k_) for i_ in range(len(sets)) for k_ in stims]))
    if getattr(R, "post_infra", None) is not None: R.post_infra.update({(sets[i_][0], k_): v for (i_, k_), v in res.items()})
    bad_rand = []; fade_bad = []; ref = cfg["ref"]; tag = (" [" + "; ".join(cfg["tags"]) + "]") if cfg["tags"] else ""
    for si, (n, kn) in enumerate(sets):
        for sn in ("note", "chord"):
            for stop in ("mute", "fade"):
                o = res[(si, (sn, stop))]; rn = f"{n} / {sn}"
                if o is None: bad = ["NaN/Inf"]; det = ""
                else:
                    bad = []; det = []
                    for ch, ms in enumerate(o):
                        b_, pk, fl, worst = post_infra_judge(ms, cfg["margin"], cfg["floor"])
                        rv = (ref["rows"].get(rn) if ref else None)
                        if b_ and rv is not None and ch < len(rv) and abs(pk - rv[ch]) <= ref["tol"] + 1e-9 and stop == "mute":
                            det.append(f"ch{ch + 1} excused: the netlist's own ({pk:.1f} vs netlist {rv[ch]:.1f} dBFS, {ref['prov']})"); b_ = []
                        bad += [f"ch{ch + 1} {x_}" for x_ in b_]
                        det.append(f"ch{ch + 1} playing {ms['play_rms']:.1f} dBFS (sub-20 Hz idle {ms['idle']:.1f}, playing {ms['play']:.1f}), after the stop peak {pk:.1f} dBFS ({pk - ms['play_rms']:+.1f} dB re the playing; limit {fl:.1f} dBFS), worst rise {worst[0]:.1f} dB")
                    det = "; ".join(det)
                if stop == "fade":
                    if bad: fade_bad.append((rn, bad))
                    continue
                if n.startswith("random"):
                    if bad: bad_rand.append((rn, bad, kn))
                    continue
                R.check("post_note_infra", rn, not bad, ("; ".join(bad) + " | " if bad else "") + det + tag)
    for rn, b, kn in bad_rand[:10]: R.check("post_note_infra", rn, False, "; ".join(b) + "  [" + " ".join(f"{a_}={v}" for a_, v in kn.items()) + "]")
    R.check("post_note_infra", f"{nr} random settings", not bad_rand, f"{len(bad_rand)} of {2 * nr} renders over a limit" if bad_rand else "all within the limits")
    R.check("post_note_infra (10 ms stop, diagnostic)", f"{len(sets)} settings", not fade_bad, (f"{len(fade_bad)} renders over a limit with the stop in 10 ms (no real note stops that fast): "
            + "; ".join(f"{n}: {b[0]}" for n, b in fade_bad[:6])) if fade_bad else "all within the limits with the 10 ms stop too", warn_only=True)

TESTS["post_note_infra"] = t_post_note_infra

# ---------------------------------------------------------------- (2026-12-10) the Jubilee reference (clip_character.jubilee)
# Clay: does the amps' Clip push LED clipping "higher than it goes on the silver jubilee", into "a very specific kind of clipped way"
# that gets uncomfortable at the top? Data only (the lead, 2026-12-10: Clay hasn't decided whether it becomes a limit): at each
# clip_character context and Clip step, sines into the amp (cab off) at the same guitar volts as the Jubilee reference's, and per
# stimulus: pdl, crest, HF (3-20 kHz harmonics re H1), H2-H15, the peak asymmetry (|20 log10(max / -min)| of the AC part: one-sided
# clipping) and the even-order share (H2+H4+..+H14 over H3+..+H15). Each beside the Jubilee clipper stage (V2A's grid) at the Gain where
# its pdl equals the amp's (the lowest such Gain), or flagged "beyond the Jubilee" where the amp's pdl exceeds the Jubilee's largest.
# The reference (jubilee_ref.json, next to this file) is vendored from work/jubilee_ref's netlist by work/jubilee_review/make_ref.py,
# with two LED models (its uncertainty).
# (2026-12-10, the lead) Whole amp vs Jubilee stage: context only, not like for like. The amp's numbers include every stage after its
# clipper (tone stack, power amp, its own clean distortion), the Jubilee's stop at V2A's grid, so a difference here (HF most of all)
# can come from those stages and not the clipper: Hanwell's +30-50 dB HF here was about 0 dB stage against stage. Never a target or a
# design constraint. The like-for-like comparison (the amp's clip node against the Jubilee's t, its stage output against g, at the
# spec's input_v_per_fs) is work/jubilee_ref/jubilee_ref.py's stage mode through each amp's netlist hook; it is not in the suite (the
# suite renders an amp's CLI, which has no clip node to probe). Every row carries JUB_FRAMING in its text and its JSON.
JUB_FRAMING = "whole amp vs Jubilee stage: context only, not like for like"
JUB_LIKE = ("the like-for-like comparison (the amp's clip node against the Jubilee's t, its stage output against V2A's grid, at the spec's input_v_per_fs) "
            "is work/jubilee_ref/jubilee_ref.py stage with the amp's netlist hook, not this check")
JUB_REF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jubilee_ref.json")
JUB_FIELDS = ("input_v_per_fs", "_input_v_per_fs_note", "strings_v", "_strings_v_note")
JUB_TOP_FIELDS = JUB_FIELDS + ("knob", "contexts", "steps", "_contexts_note")   # (2026-12-11) the top-level jubilee: also where it plays
JUB_STEPS_QUICK = [0, 5, 10]

def jubilee_ref_load(path=None):
    """(ref, errors): the vendored reference, validated (provenance, gains ascending from 0 to 10, every variant with the same sine
    stimuli, rows per gain at the judged node with pdl / crest / hf / asym_db / even_db / H)"""
    path = path or JUB_REF
    try: ref = json.load(open(path))
    except Exception as e: return None, [f"the Jubilee reference {os.path.basename(path)} can't be read ({type(e).__name__})"]
    E = []; pv = ref.get("provenance") if isinstance(ref, dict) else None
    if not (isinstance(pv, dict) and all(pv.get(k) for k in ("drawing", "circuit", "tool", "script", "leds", "date"))): E.append("its provenance needs drawing, circuit, tool, script, leds and date")
    g = ref.get("gains") if isinstance(ref, dict) else None
    if not (isinstance(g, list) and len(g) >= 3 and g[0] == 0 and g[-1] == 10 and all(b > a for a, b in zip(g, g[1:]))): E.append("gains must ascend from 0 to 10")
    V = ref.get("variants") if isinstance(ref, dict) else None; node = (ref or {}).get("judged_node", "g") if isinstance(ref, dict) else "g"
    if not (isinstance(V, dict) and V): E.append("no variants"); V = {}
    keys = None
    for vn, st in V.items():
        if keys is None: keys = set(st)
        if set(st) != keys: E.append(f"variant {vn} has other stimuli"); continue
        for sn, d in st.items():
            rows = (d.get("rows") or {}).get(node) if isinstance(d, dict) else None
            if not (isinstance(d, dict) and isinstance(d.get("f"), (int, float)) and isinstance(d.get("v"), (int, float)) and isinstance(rows, list) and isinstance(g, list) and len(rows) == len(g)
                    and all(isinstance(r, dict) and all(isinstance(r.get(k), (int, float)) and np.isfinite(r.get(k)) for k in ("pdl", "crest", "hf", "asym_db", "even_db")) and isinstance(r.get("H"), dict) for r in rows)):
                E.append(f"variant {vn}, {sn}: rows at node {node} incomplete")
    return (None if E else ref), E

def jubilee_cfg(spec):
    """(cfg or None, errors, not covered): jubilee {"input_v_per_fs": the guitar volts that full scale stands for (the amp's input
    calibration), "_input_v_per_fs_note", optional "strings_v": [positive, negative] clip-string volts as designed (reported beside the
    Jubilee's 2.9 / 2.35 V), "_strings_v_note"}. (2026-12-11, the lead) Declared at the spec's top level, so a plain Clip (clip_mode
    plain) can declare it too, with optional "knob", "contexts" ([{name, knobs}]) and "steps" (else clip_character's, else a knob
    named clip and the default steps); clip_character.jubilee is still read (the fields above only); both at once is refused. A spec
    with a Clip knob and neither: not covered. cfg {"vpf", "strings", "knob", "contexts", "steps"}"""
    cc = spec.get("clip_character") or {}; top = spec.get("jubilee"); old = cc.get("jubilee") if isinstance(cc, dict) else None
    if top is not None and old is not None: return None, ["jubilee is declared both at the top level and under clip_character: declare it once (the top level)"], False
    if top is None and old is None: return None, [], bool(clip_knob_names(spec))
    j, where, fields = (top, "jubilee", JUB_TOP_FIELDS) if top is not None else (old, "clip_character.jubilee", JUB_FIELDS)
    if not isinstance(j, dict): return None, [f"{where} must be an object"], False
    E = []; xf = sorted(set(j) - set(fields))
    if xf: E.append(f"{where} has fields the suite doesn't read: {xf} (it reads {', '.join(fields)})")
    knob = j.get("knob") or cc.get("knob") or next(iter(sorted(clip_knob_names(spec))), None)
    if not knob: E.append(f"{where}: no Clip knob (jubilee.knob, clip_character.knob or a knob named clip)")
    ctxs = j.get("contexts") if j.get("contexts") is not None else cc.get("contexts")
    if not (isinstance(ctxs, list) and ctxs and all(isinstance(c, dict) and isinstance(c.get("knobs"), dict) for c in ctxs)):
        E.append(f"{where}: no contexts to play it at (jubilee.contexts [{{name, knobs}}] or clip_character.contexts)")
    steps = j.get("steps") if j.get("steps") is not None else cc.get("steps", [0, 2.5, 5, 7.5, 10])
    if not (isinstance(steps, list) and steps and all(isinstance(q, (int, float)) and not isinstance(q, bool) and 0 <= q <= 10 for q in steps)): E.append(f"{where}: steps must be Clip positions in [0, 10]")
    v = j.get("input_v_per_fs")
    if not (isinstance(v, (int, float)) and not isinstance(v, bool) and 0.05 <= v <= 20): E.append(f"input_v_per_fs {v!r} must be a number of volts in [0.05, 20]")
    if not (isinstance(j.get("_input_v_per_fs_note"), str) and j["_input_v_per_fs_note"].strip()): E.append("input_v_per_fs needs _input_v_per_fs_note (where the calibration comes from)")
    sv = j.get("strings_v")
    if sv is not None and not (isinstance(sv, list) and len(sv) == 2 and all(isinstance(q, (int, float)) and q > 0 for q in sv) and isinstance(j.get("_strings_v_note"), str) and j["_strings_v_note"].strip()):
        E.append("strings_v must be [positive, negative] volts (> 0), with _strings_v_note")
    return (None if E else {"vpf": float(v), "strings": sv, "knob": knob, "contexts": ctxs, "steps": steps}), E, False

def jub_metrics(y, yl, f0, sr=SR):
    """the reference's metrics (work/jubilee_ref/common.py's definitions) on an amp's steady sine y (and its -40 dB copy yl x 100):
    harmonics on whole cycles, crest and the peak asymmetry at 2x the rate (as the reference's 96 kHz)"""
    from scipy.signal import resample_poly
    PM = _perceptual(); z = resample_poly(np.asarray(y, float), 2, 1); fs = 2 * sr
    n = int(np.floor(len(z) * f0 / fs) * fs / f0); q = z[:n] - z[:n].mean()
    Y = np.abs(np.fft.rfft(q)) * 2 / n; fr = np.fft.rfftfreq(n, 1 / fs); hmax = int(min(20000, fs / 2 - 1) // f0)
    A = np.array([Y[int(np.argmin(np.abs(fr - h * f0)))] for h in range(1, hmax + 1)]); hs = np.arange(1, len(A) + 1) * f0; sel = (hs >= 3000) & (hs <= 20000)
    H = {h: float(20 * np.log10(A[h - 1] / A[0] + 1e-15)) for h in range(2, 16)}; P = {h: 10 ** (v / 10) for h, v in H.items()}
    return {"pdl": float(PM.pdl_of(np.asarray(y, float), np.asarray(yl, float), sr)), "crest": float(20 * np.log10(np.max(np.abs(q)) / np.sqrt(np.mean(q ** 2)))),
            "hf": float(10 * np.log10(np.sum(A[sel] ** 2) / A[0] ** 2 + 1e-30)), "asym_db": float(abs(20 * np.log10(q.max() / -q.min()))),
            "even_db": float(10 * np.log10(sum(P[h] for h in range(2, 16, 2)) / sum(P[h] for h in range(3, 16, 2)) + 1e-30)), "H": {str(h): round(v, 2) for h, v in H.items()}}

def jub_match(ref, variant, sn, pdl):
    """the Jubilee stage at the amp's pdl: (gain, interpolated row) at the lowest Gain whose pdl reaches it, or (None, the Jubilee's
    largest-pdl row and its gain) when the amp's pdl exceeds every Gain's (beyond the Jubilee)"""
    g = ref["gains"]; rows = ref["variants"][variant][sn]["rows"][ref.get("judged_node", "g")]; v = [r["pdl"] for r in rows]
    for i in range(len(v) - 1):
        if (v[i] - pdl) * (v[i + 1] - pdl) <= 0:
            u = 0.0 if v[i + 1] == v[i] else (pdl - v[i]) / (v[i + 1] - v[i])
            lerp = lambda a, b: {k: lerp(a[k], b[k]) for k in a if k in b} if isinstance(a, dict) else float(a + u * (b - a))
            return float(g[i] + u * (g[i + 1] - g[i])), lerp(rows[i], rows[i + 1])
    if pdl < v[0]: return float(g[0]), rows[0]
    im = int(np.argmax(v)); return None, dict(rows[im], gain=g[im])

def t_jubilee_ceiling(amp, R, pool, quick, ref_path=None):
    """(2026-12-10, the lead) clip_character.jubilee: data only (never FAILs on the data; a missing or refused declaration, or an
    unreadable reference, does): see the block comment above"""
    cfg, E, nc = jubilee_cfg(amp.s)
    if cfg is None and not E and not nc: return   # (no Clip knob and nothing declared)
    print(f"jubilee_ceiling: Clip against the Silver Jubilee 2555's LED clipper at equal apparent distortion (data only, not a limit; {JUB_FRAMING})")
    if nc: R.check("jubilee_ceiling", "declaration", False, "[not covered] the spec declares no jubilee.input_v_per_fs (top level, or clip_character.jubilee; the guitar volts full scale stands for): Clip is not compared with the Jubilee (WARN; FAIL under --strict)", warn_only=not STRICT["on"]); return
    if E: R.check("jubilee_ceiling", "declaration", False, "; ".join(E) + ": refused, Clip is not compared with the Jubilee"); return
    ref, RE = jubilee_ref_load(ref_path)
    if RE: R.check("jubilee_ceiling", "reference", False, "; ".join(RE[:4]) + ": Clip is not compared with the Jubilee"); return
    knob = cfg["knob"]; steps = JUB_STEPS_QUICK if quick else sorted(set(cfg["steps"]) | {0, 5, 10})
    ctxs = [(c.get("name", ", ".join(f"{a} {b}" for a, b in c["knobs"].items())), c["knobs"]) for c in cfg["contexts"]]
    fx_off = {f: 0 for f in amp.s.get("fx_knobs", [])}; var = list(ref["variants"]); v0 = var[0]
    stims = [(sn, d["f"], d["v"]) for sn, d in sorted(ref["variants"][v0].items(), key=lambda kv: (kv[1]["f"], kv[1]["v"]))]
    jobs = [(ci, st, si) for ci in range(len(ctxs)) for st in steps for si in range(len(stims))]
    def run(j):
        ci, st, si = j; sn, f0, vp = stims[si]; kn = dict(ctxs[ci][1], **fx_off, **{knob: st}); x = sine(f0, vp / cfg["vpf"], dur=1.0)
        y = amp.render(x, kn, cab=False)[int(0.4 * SR):int(1.0 * SR)]; yl = amp.render(x * 0.01, kn, cab=False)[int(0.4 * SR):int(1.0 * SR)] * 100
        return j, jub_metrics(y, yl, f0)
    M = dict(pool.map(run, jobs)); vf = lambda x_: f"{x_:.1f}"
    ss = f"; designed strings {cfg['strings'][0]:g} / {cfg['strings'][1]:g} V ({max(cfg['strings']) / min(cfg['strings']):.1f}:1, the Jubilee's 2.9 / 2.35 V, 1.2:1)" if cfg["strings"] else ""
    summ = []
    for ci, (cn, _) in enumerate(ctxs):
        parts = []; data = {}
        for st in steps:
            beyond = 0; dd = {}
            for si, (sn, f0, vp) in enumerate(stims):
                m = M[(ci, st, si)]; mt = {vn: jub_match(ref, vn, sn, m["pdl"]) for vn in var}
                beyond += mt[v0][0] is None; dd[sn] = {"amp": m, "jubilee": {vn: {"gain": g_, "row": r_} for vn, (g_, r_) in mt.items()}}
            k0 = "sine220_0.15" if "sine220_0.15" in dd else stims[-1][0]; a_ = dd[k0]["amp"]; jj = dd[k0]["jubilee"]
            gtx = ", ".join((f"Jubilee Gain {jj[vn]['gain']:.1f}" if jj[vn]["gain"] is not None else f"beyond the Jubilee (its largest pdl {jj[vn]['row']['pdl']:.1f} at Gain {jj[vn]['row']['gain']:g})") + f" [{vn}]" for vn in var)
            j0 = jj[v0]["row"]
            parts.append(f"Clip {st:g}: pdl {a_['pdl']:.1f} ({gtx}); crest {a_['crest']:.2f} vs {j0['crest']:.2f} dB, asymmetry {a_['asym_db']:.1f} vs {j0['asym_db']:.1f} dB, "
                         f"even {a_['even_db']:+.0f} vs {j0['even_db']:+.0f} dB, HF {a_['hf']:.0f} vs {j0['hf']:.0f} dB, H3/H9/H15 {'/'.join(vf(a_['H'][h]) for h in ('3', '9', '15'))} vs {'/'.join(vf(j0['H'][h]) for h in ('3', '9', '15'))}"
                         + (f"; beyond the Jubilee on {beyond} of {len(stims)} sines" if beyond else ""))
            data[str(st)] = dd
            summ.append((cn, st, beyond, a_["asym_db"] - j0["asym_db"], a_["crest"] - j0["crest"]))
        R.check("jubilee_ceiling", f"{cn} (data)", True, f"[data only, not a limit; {JUB_FRAMING}: the whole amp cab off, every stage after its clipper included, against the Jubilee clipper stage at V2A's grid, at equal pdl; not a target or a constraint; {JUB_LIKE}; {k0} shown, all {len(stims)} sines in the JSON] " + " | ".join(parts) + ss)
        R.rows[-1]["data"] = {"comparison": JUB_FRAMING, "like_for_like": JUB_LIKE, "steps": data, "variants": var, "reference": ref["provenance"]}
    wb = max(summ, key=lambda q: q[2]); wa = max(summ, key=lambda q: q[3]); wc = max(summ, key=lambda q: q[4])
    R.check("jubilee_ceiling", "summary (data)", True, f"[data only; {JUB_FRAMING}] beyond the Jubilee's largest pdl: most at {wb[0]} Clip {wb[1]:g} ({wb[2]} of {len(stims)} sines); "
            f"asymmetry over the Jubilee's at equal pdl: most {wa[3]:+.1f} dB ({wa[0]} Clip {wa[1]:g}); crest over the Jubilee's: most {wc[4]:+.2f} dB ({wc[0]} Clip {wc[1]:g}); reference {ref['provenance']['date']}, LED models {', '.join(var)}; {JUB_LIKE}")
    R.rows[-1]["data"] = {"comparison": JUB_FRAMING, "like_for_like": JUB_LIKE}

TESTS["jubilee_ceiling"] = t_jubilee_ceiling


# ---------------------------------------------------------------- (2026-12-10) lf_convergence (data only)
# (the lead, from Rickhouse 722ebb7: at 1x a stage that switches rail to rail aliased enough to halve the sub-20 Hz bias shift
# downstream, which changes how an amp breathes and blocks under hard playing; at 4x it matched SPICE within 0.3 dB in every band.)
# convergence compares the shipping engine with its 32x build only from 50 Hz up, on whole-render averages at moderate drive, so it
# can't see this. lf_convergence renders both (the spec's cli_32x or --cli32; a host-rate 4x is no reference: the engines hold
# their internal rate) at the hot settings (every knob at 10 but the effects, also at Clip 0; the hot corners, the lead / hot contexts, the clip_character contexts at Clip 0 and 10, the
# Sag "supply" contexts at Sag 10), effects off, the Line output (post_note_infra.line, else cab off with a [not covered] WARN),
# with hard playing (each loudness DI's loudest 8 s, a chord struck every 0.5 s eight times, the post_note_infra note and chord),
# and compares, over the frames within 20 dB of the loudest (the 32x render's): the 0-20 Hz and 20-40 Hz rms (zero-phase 4th
# order), each re the playing rms, and the breathing: the 60 Hz - 8 kHz envelope (50 ms rms, 10 ms hop) over frames within 30 dB of
# its loudest, the largest |difference| after the median difference is taken out (the level is convergence's). The floor guard
# (the lead, 2026-12-10, after calibration): a band more than LFC["guard_db"] (45 dB) under the playing in both engines is
# reported (its largest difference, "below -45 dB re playing, not flagged") but never flagged: a ratio of two near-silent bands
# (Hanwell gain 3: -60.8 vs -48.6 dB, "-13 dB") said little and led the summary. Over LFC["flag_db"] (1 dB) in
# any of the three: a WARN, tagged data only (the lead: calibration before it becomes a limit); within: PASS. No 32x build:
# [not covered] (WARN; FAIL under --strict).
# Calibration (work/lf_convergence/, 2026-12-10): 1 dB does not separate Rickhouse's 1x from its shipping 4x (1x crosses it only
# at the hot corner, +1.25 dB, on two DIs): 722ebb7's halving of the sub-20 Hz bias shift came mostly from its Q2 and J-curve
# fixes, not the sampling rate (the g4a node at 1x matches 16x within 0.5 dB at HEAD). The breathing doesn't carry the effect
# through the output coupling (1x <= 0.26 dB). Hanwell's and UH-20's 8x are not converged under 40 Hz (16x vs 32x about a
# third of 8x vs 32x: first order), so the 32x reference itself carries about a third of that gap.
# The edge (the lead, 2026-12-10; found by the Hanwell builder, confirmed by UH-20's): scipy's sosfiltfilt pads with an odd
# extension and starts from steady-state initial conditions, so a render that starts mid-attack (the chug at sample 0, a DI cut
# mid-playing) gets a large LF step at its edges, sized by its first few samples. Those differ slightly between oversampling builds
# (their resampler cascades), and the step then dominated 0-20 Hz and shrank with the factor, which looked like first-order
# non-convergence (the first calibration's Hanwell/UH-20 flags). Every render is now zero-padded by LFC["pad_s"] on both sides
# before the zero-phase filters and trimmed after, and the stimuli include a chug after 0.5 s of real silence.
LFC = {"flag_db": 1.0, "guard_db": 45.0, "play_db": 20.0, "env_db": 30.0, "pad_s": 1.0}
LFC_RATES = {"quick": (48000,), "full": (48000,), "deep": (44100, 48000, 96000)}

def lfc_settings(amp, quick):
    """[(name, knobs)]: the hot settings lf_convergence renders"""
    fx = set(amp.s.get("fx_knobs") or []); ck = (amp.s.get("clip_character") or {}).get("knob")
    all10 = {k: 10 for k in amp.s["knobs"] if k not in fx}   # every knob at 10 but the effects (convergence's "every knob at 10")
    s = ([("every knob 10, " + ck + " 0", dict(all10, **{ck: 0}))] if ck in all10 else []) + [("every knob 10", all10)]
    s += [(n, kn) for n, kn in hot_corners(amp) if n != "base"]
    s += [(c["name"], c["knobs"]) for c in amp.s.get("contexts", []) if c.get("role") in ("lead", "hot")]
    cc = amp.s.get("clip_character")
    if cc:
        ck = cc.get("knob", "clip")
        for c in cc.get("contexts", []):
            nm = c.get("name", ", ".join(f"{a} {b}" for a, b in c["knobs"].items()))
            s += [(f"{nm}, {ck} {v}", dict(c["knobs"], **{ck: v})) for v in (0, 10)]
    rk = amp.s.get("range_knobs", {}).get(amp.s.get("pump_supply_knob", "sag"), {})
    if rk.get("measure") == "supply":
        sk = amp.s.get("pump_supply_knob", "sag")
        s += [(", ".join(f"{a} {b}" for a, b in c.items() if a != "_limits") + f", {sk} 10", dict({a: b for a, b in c.items() if a != "_limits"}, **{sk: 10})) for c in rk.get("contexts", [])]
    out, seen = [], set()
    for n, kn in s:
        k = json.dumps(kn, sort_keys=True, default=str)
        if k not in seen: seen.add(k); out.append((n, kn))
    return out[:2] if quick else out

def lfc_stimuli(amp, quick):
    """{name: (x, attack sample indices)}: the hard-playing stimuli"""
    rng = np.random.default_rng(7); st = {}
    ch = lambda r: sum(pluck(SR / n, 0.5, .5, r) for n in (582, 388, 291))
    hit = int(0.5 * SR); chug = np.zeros(int(4.5 * SR)); att = []
    for i in range(8):
        c = ch(rng); i0 = i * hit; chug[i0:i0 + len(c)] += c[:len(chug) - i0]; att.append(i0)
    st["chug (chord every 0.5 s)"] = (chug, att)
    st["chug after 0.5 s of silence"] = (np.concatenate([np.zeros(SR // 2), chug]), [a_ + SR // 2 for a_ in att])   # (2026-12-10) a true silent onset
    rng = np.random.default_rng(5); note = pluck(SR / 582, 1.0, .5, rng); rng = np.random.default_rng(5); chord = sum(pluck(SR / n, 1.0, .5, rng) for n in (582, 388, 291))
    if not quick: st["note (post_note_infra)"] = (np.concatenate([np.zeros(SR), note, np.zeros(3 * SR)]), [SR])
    st["chord (post_note_infra)"] = (np.concatenate([np.zeros(SR), chord, np.zeros(3 * SR)]), [SR])
    cc = amp.s.get("clip_character") or {}
    ld = clip_loudness_dis(cc) if cc and loudness_dis_spec(cc) else clip_loudness_dis({"loudness_dis": {"dis": ALIAS_MUSIC_DIS, "seconds": 8}})
    for n_, x_ in ((ld[0] if ld else [])[:1] if quick else (ld[0] if ld else [])):
        x_ = np.asarray(x_[:int(8 * SR)], float); e = env_db(x_); d = np.diff(e); fr = len(x_) / len(e)
        st[f"DI {n_}"] = (x_, [int(i * fr) for i in np.where(d > 6)[0]])
    return st

def lfc_metrics(y, y32, sr=SR):
    """the three differences (shipping - 32x, dB) and the levels: {lf0_20, lf20_40: (ship re playing, 32x re playing, diff, under
    the guard: both more than LFC["guard_db"] under the playing), breath: (largest |env diff - median|, median env diff)}"""
    from scipy.signal import butter, sosfiltfilt
    n = min(len(y), len(y32)); y = np.asarray(y[:n], float); y32 = np.asarray(y32[:n], float)
    pad = int(LFC["pad_s"] * sr); z = np.zeros(pad)
    def zf(sos, v): return sosfiltfilt(sos, np.concatenate([z, v, z]))[pad:pad + len(v)]   # (2026-12-10) zero-padded: no edge step
    hop = int(0.01 * sr); win = int(0.05 * sr)
    def frames(v):
        c = np.concatenate([[0], np.cumsum(v ** 2)]); i = np.arange(0, len(v) - win, hop); return np.sqrt((c[i + win] - c[i]) / win + 1e-30)
    f32 = frames(y32); play = 20 * np.log10(f32) > 20 * np.log10(f32.max()) - LFC["play_db"]
    if not play.any(): return None
    def rms_play(v):
        f = frames(v); return float(10 * np.log10(np.mean(f[play] ** 2) + 1e-30))
    pr, pr32 = rms_play(y), rms_play(y32); out = {"play_db": (pr, pr32)}
    for key, sos in (("lf0_20", butter(4, 20, fs=sr, output="sos")), ("lf20_40", butter(4, [20, 40], "bandpass", fs=sr, output="sos"))):
        a, b = rms_play(zf(sos, y)) - pr, rms_play(zf(sos, y32)) - pr32
        out[key] = (a, b, a - b, max(a, b) < -LFC["guard_db"])
    sos = butter(4, [60, 8000], "bandpass", fs=sr, output="sos"); e, e32 = 20 * np.log10(frames(zf(sos, y))), 20 * np.log10(frames(zf(sos, y32)))
    m = e32 > e32.max() - LFC["env_db"]; d = (e - e32)[m]; md = float(np.median(d)) if d.size else 0.0
    out["breath"] = (float(np.max(np.abs(d - md))) if d.size else 0.0, md)
    return out

def t_lf_convergence(amp, R, pool, quick, ref=None):
    """(2026-12-10, the lead) see the block comment above; data only. ref: the 32x engine (an Amp-like object; amp32(amp) by default)"""
    a32 = ref if ref is not None else amp32(amp); tier = TIER["name"]
    print("lf_convergence: the shipping engine against its 32x build under 40 Hz and in the breathing, hot settings, hard playing (data only)")
    if a32 is None:
        R.check("lf_convergence", "32x engine", False, "[not covered] no 32x build (spec cli_32x or --cli32): the sub-40 Hz and breathing convergence can't be judged (WARN; FAIL under --strict)", warn_only=not STRICT["on"]); return
    cfg, E = post_infra_cfg(amp.s); cab_kn = (cfg or {}).get("cab_kn", {})
    if cfg is None:
        R.check("lf_convergence", "line output", False, "[not covered] the spec declares no post_note_infra.line (the Line output): rendered cab off instead (WARN; FAIL under --strict)", warn_only=not STRICT["on"])
    fx_off = {f: 0 for f in amp.s.get("fx_knobs", [])}; sets = lfc_settings(amp, quick); st = lfc_stimuli(amp, quick); rates = LFC_RATES.get(tier, (48000,))
    from scipy.signal import resample_poly
    from fractions import Fraction
    def run(j):
        si, sn, sr = j; n, kn = sets[si]; x = st[sn][0]
        if sr != SR: fr = Fraction(sr, SR); x = resample_poly(x, fr.numerator, fr.denominator)
        k = dict(kn, **fx_off, **cab_kn); y = amp.render(x, k, cab=False, sr=sr, keep_channels=True); y32 = a32.render(x, k, cab=False, sr=sr, keep_channels=True)
        y = y[:, None] if y.ndim == 1 else y; y32 = y32[:, None] if y32.ndim == 1 else y32
        if not (np.all(np.isfinite(y)) and np.all(np.isfinite(y32))): return j, None
        return j, [lfc_metrics(y[:, c], y32[:, c], sr) for c in range(min(y.shape[1], y32.shape[1]))]
    res = dict(pool.map(run, [(si, sn, sr) for si in range(len(sets)) for sn in st for sr in rates]))
    fl = LFC["flag_db"]; worst_all = []
    for si, (n, kn) in enumerate(sets):
        data = {}; flags = []; w = {"lf0_20": (0.0, ""), "lf20_40": (0.0, ""), "breath": (0.0, "")}; nan = []; g = {"lf0_20": (0.0, ""), "lf20_40": (0.0, "")}
        for sn in st:
            for sr in rates:
                o = res[(si, sn, sr)]; tag = sn + (f" @ {sr / 1000:g} kHz" if len(rates) > 1 else "")
                if o is None: nan.append(tag); continue
                for ch, m in enumerate(o):
                    if m is None: continue
                    data[f"{tag} ch{ch + 1}"] = {k: [round(float(u), 3) if not isinstance(u, (bool, np.bool_)) else bool(u) for u in v] for k, v in m.items()}
                    for k in ("lf0_20", "lf20_40"):
                        a, b, d, under = m[k]
                        if not under and (abs(d) > abs(w[k][0]) or not w[k][1]): w[k] = (d, f"{tag}: {a:.1f} vs {b:.1f} dB re playing")
                        if under and (abs(d) > abs(g[k][0]) or not g[k][1]): g[k] = (d, f"{tag}: {a:.1f} vs {b:.1f} dB re playing")
                    if m["breath"][0] > w["breath"][0] or not w["breath"][1]: w["breath"] = (m["breath"][0], f"{tag}: level {m['breath'][1]:+.2f} dB")
        for k, lab in (("lf0_20", "0-20 Hz"), ("lf20_40", "20-40 Hz"), ("breath", "breathing")):
            if abs(w[k][0]) > fl: flags.append(lab)
        worst_all.append((n, max(abs(w["lf0_20"][0]), abs(w["lf20_40"][0])), w["breath"][0], max(abs(g["lf0_20"][0]), abs(g["lf20_40"][0]))))
        gt = "; ".join(f"{lab} {g[k][0]:+.2f} dB ({g[k][1]})" for k, lab in (("lf0_20", "0-20 Hz"), ("lf20_40", "20-40 Hz")) if g[k][1])
        det = (f"[data only, not a limit; shipping - 32x, over {fl:g} dB flagged] 0-20 Hz {w['lf0_20'][0]:+.2f} dB ({w['lf0_20'][1] or 'below the guard everywhere'}); "
               f"20-40 Hz {w['lf20_40'][0]:+.2f} dB ({w['lf20_40'][1] or 'below the guard everywhere'}); breathing {w['breath'][0]:.2f} dB ({w['breath'][1]})"
               + (f"; below -{LFC['guard_db']:g} dB re playing in both, not flagged: {gt}" if gt else "")
               + (f"; NaN/Inf in {', '.join(nan)}" if nan else "") + (f"; FLAGGED: {', '.join(flags)}" if flags else ""))
        R.check("lf_convergence", n, not flags and not nan, det, warn_only=True); R.rows[-1]["data"] = {"stimuli": data, "knobs": kn}
    wl = max(worst_all, key=lambda q: q[1]); wb = max(worst_all, key=lambda q: q[2]); wg = max(worst_all, key=lambda q: q[3])
    R.check("lf_convergence", "summary (data)", True, f"[data only] largest sub-40 Hz difference {wl[1]:.2f} dB ({wl[0]}); largest breathing difference {wb[2]:.2f} dB ({wb[0]}); "
            + (f"largest below the guard (-{LFC['guard_db']:g} dB re playing in both, not flagged) {wg[3]:.2f} dB ({wg[0]}); " if wg[3] > 0 else "") +
            f"{len(sets)} settings x {len(st)} stimuli x {len(rates)} rate(s); the 32x engine {getattr(a32, 'cli', 'mock')}")

TESTS["lf_convergence"] = t_lf_convergence

def provenance_module(marker, name):
    """(2026-12-11) the suite a source-diff provenance check ("against the previous suite: only these functions changed") judges:
    the archived release that introduced `marker` (the earliest work/suite_versions/amp_sanity_*.py, by archive time, whose text has
    it), or this module while no archive has it (the candidate being cut). A later suite re-checks that release's own diff, which
    doesn't change, instead of failing on every later feature. (module, label)"""
    import glob, hashlib, importlib.util
    me = sys.modules[__name__]; here = os.path.abspath(__file__)
    try: own = hashlib.sha256(open(here, "rb").read()).hexdigest()
    except OSError: return me, "this suite"
    hits = sorted((os.path.getmtime(p), p) for p in glob.glob(os.path.join(os.path.dirname(here), "work", "suite_versions", "amp_sanity_*.py")) if marker in open(p, encoding="utf-8", errors="replace").read())
    if not hits: return me, "this suite"
    p = hits[0][1]
    if hashlib.sha256(open(p, "rb").read()).hexdigest() == own: return me, "this suite"
    sp = importlib.util.spec_from_file_location(name, p); m = importlib.util.module_from_spec(sp); sys.modules[name] = m   # (2026-12-13) registered: inspect reads a class's source through it
    sp.loader.exec_module(m); return m, os.path.basename(p)

def lfc_selftest(verbose=True, old_suite=None):
    """(2026-12-10) lf_convergence on mocks: a hard stage whose output carries a slow bias shift (the rectified output, 3 Hz) and a
    blocking gain (its own time constant), both engines' output through a 10 Hz coupling high-pass. (a) identical engines: PASS, every
    difference under 0.05 dB; (b) the shipping engine's bias shift halved (Rickhouse's 1x): the 0-20 Hz difference flagged (WARN),
    data only; (c) its blocking recovery 4x faster: the breathing flagged; (d) a 5 % bias-shift difference: under the flag (PASS);
    (e) no 32x build: [not covered] WARN, FAIL under --strict; (f) no post_note_infra.line: cab off with a [not covered] WARN;
    (g) against the previous suite (a087f40e): the TESTS plus lf_convergence, no other function's source changed but the self-test
    list's; (h) the floor guard (the lead, 2026-12-10): a 6 dB sub-20 Hz difference with both engines below -45 dB re playing is
    reported, not flagged; (i) the same difference about -30 dB re playing is flagged; (j) the edge (2026-12-10): two renders that
    start mid-attack and differ only in their first 32 samples don't flag (every band above the guard within 0.1 dB), and the stimuli include the
    chug after silence. Returns the failures."""
    import io, contextlib, inspect, importlib.util
    from scipy.signal import butter, sosfilt
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    lp3 = butter(1, 3, fs=SR, output="sos"); hp10 = butter(2, 10, "hp", fs=SR, output="sos"); hp60 = butter(4, 60, "hp", fs=SR, output="sos")
    class LMock:
        def __init__(s_, bias=0.5, tau=0.15, line=True, sub=0.0, clean=False, fade=0):
            s_.bias, s_.tau, s_.sub, s_.clean, s_.fade = bias, tau, sub, clean, fade; s_.cli = "mock"
            s_.s = {"name": "lmock", "knobs": ["gain"], "gain_knobs": ["gain"], "base": {"gain": 5}, "fixed": {}, "cab_on": {}, "cab_off": {}, "fx_knobs": [],
                    "contexts": [{"name": "lead", "role": "lead", "knobs": {"gain": 8}}]}
            if line: s_.s["post_note_infra"] = {"line": "cab_off"}
        def render(s_, x, kn, cab=True, sr=SR, keep_channels=False, **k):
            g = float(kn.get("gain", 5)); x = np.asarray(x, float) * (1 + g)
            if s_.clean:   # (the guard cases) a plain stage through a 60 Hz high-pass plus a 12 Hz sine of amplitude sub
                out = sosfilt(hp60, np.tanh(4 * x)) + s_.sub * np.sin(2 * np.pi * 12 * np.arange(len(x)) / sr)
                if s_.fade: out[:s_.fade] *= np.linspace(0, 1, s_.fade)   # (the edge case) a different onset: the first samples ramp in
                return out[:, None] if keep_channels else out
            y = np.tanh(4 * x + 0.3); r = sosfilt(lp3, np.abs(y)) * 4 * s_.bias      # the slow bias shift (one-sided duty), large
            a = np.exp(-1 / (s_.tau * sr)); e = np.zeros_like(y); v = 0.0; ax = np.minimum(np.abs(x), 1.0)
            for i in range(len(y)): v = max(ax[i], a * v); e[i] = v   # the input's peak follower, decaying with tau: blocking
            out = sosfilt(hp10, y / (1 + 2.0 * e) + r)
            return out[:, None] if keep_channels else out
    def run(m, ref, strict=False):
        R_ = _QuietReport(); so = STRICT["on"]; STRICT["on"] = strict; tn = TIER["name"]; TIER["name"] = "quick"
        try:
            with contextlib.redirect_stdout(io.StringIO()): t_lf_convergence(m, R_, Pool(), True, ref=ref)
        finally: STRICT["on"] = so; TIER["name"] = tn
        return R_.rows
    row = lambda rows, c: next((r for r in rows if r["case"] == c), None)
    nm = "every knob 10"
    ra = run(LMock(), LMock()); a = row(ra, nm)
    chk("(a) identical engines: PASS, every difference under 0.05 dB", a and a["status"] == "PASS" and "[data only" in a["detail"]
        and all(abs(v[2]) < 0.05 for d in a["data"]["stimuli"].values() for k, v in d.items() if k.startswith("lf")) and all(d["breath"][0] < 0.05 for d in a["data"]["stimuli"].values()), (a or {}).get("detail", "no row")[:200])
    rb = run(LMock(bias=0.25), LMock()); b = row(rb, nm)
    chk("(b) the bias shift halved in the shipping engine: 0-20 Hz flagged, WARN, data only", b and b["status"] == "WARN" and "0-20 Hz" in b["detail"].split("FLAGGED:")[-1] and "[data only" in b["detail"], (b or {}).get("detail", "no row")[:260])
    rc = run(LMock(tau=0.0375), LMock()); c = row(rc, nm)
    chk("(c) blocking recovery 4x faster: the breathing flagged", c and c["status"] == "WARN" and "breathing" in c["detail"].split("FLAGGED:")[-1], (c or {}).get("detail", "no row")[:260])
    rd = run(LMock(bias=0.475), LMock()); d = row(rd, nm)
    chk("(d) a 5 % bias-shift difference: under the flag, PASS", d and d["status"] == "PASS", (d or {}).get("detail", "no row")[:200])
    m0 = LMock(); re_ = run(m0, None); res_ = run(m0, None, strict=True); e = row(re_, "32x engine"); es = row(res_, "32x engine")
    chk("(e) no 32x build: [not covered] WARN, FAIL under --strict", e and e["status"] == "WARN" and "[not covered]" in e["detail"] and es and es["status"] == "FAIL", (e or {}).get("detail", "no row")[:120])
    rf = run(LMock(line=False), LMock(line=False)); f = row(rf, "line output")
    chk("(f) no post_note_infra.line: cab off with a [not covered] WARN", f and f["status"] == "WARN" and "[not covered]" in f["detail"] and row(rf, nm) is not None, (f or {}).get("detail", "no row")[:120])
    rh = run(LMock(clean=True, sub=0.0015), LMock(clean=True, sub=0.00075)); h = row(rh, nm); hs = (h or {}).get("data", {}).get("stimuli", {})
    hg = [v["lf0_20"] for v in hs.values() if v["lf0_20"][3] and abs(v["lf0_20"][2]) > 3]
    chk("(h) the floor guard: a 6 dB difference with both bands below -45 dB re playing: reported, not flagged (PASS)",
        h and h["status"] == "PASS" and bool(hg) and "not flagged: 0-20 Hz" in h["detail"], (h or {}).get("detail", "no row")[:300])
    ri = run(LMock(clean=True, sub=0.03), LMock(clean=True, sub=0.015)); i_ = row(ri, nm)
    chk("(i) the same 6 dB difference about -30 dB re playing: flagged (WARN)", i_ and i_["status"] == "WARN" and "0-20 Hz" in i_["detail"].split("FLAGGED:")[-1], (i_ or {}).get("detail", "no row")[:260])
    rj = run(LMock(clean=True, fade=32), LMock(clean=True)); j_ = row(rj, nm); js = (j_ or {}).get("data", {}).get("stimuli", {})
    jw = max([abs(v[k][2]) for v in js.values() for k in ("lf0_20", "lf20_40") if not v[k][3]] or [0.0]) if js else 99.0
    chk("(j) the edge: renders that start mid-attack and differ only in their first 32 samples (a ramp-in): no flag, every band above the guard within 0.1 dB",
        j_ and j_["status"] == "PASS" and jw < 0.1 and any(k.startswith("chug after") for k in js), f"largest band difference above the guard {jw:.2f} dB; " + (j_ or {}).get("detail", "no row")[:240])
    old_suite = old_suite or os.path.join(os.path.dirname(os.path.abspath(__file__)), "work", "suite_versions", "amp_sanity_a087f40e.py")
    try:
        sp = importlib.util.spec_from_file_location("_lfc_old", old_suite); om = importlib.util.module_from_spec(sp); sp.loader.exec_module(om)
        me, ml = provenance_module("def lfc_selftest(", "_lfc_prov"); extra = set(me.TESTS) - set(om.TESTS); gone = set(om.TESTS) - set(me.TESTS)   # (2026-12-11) the introducing release
        fn = lambda m_: {k: v for k, v in vars(m_).items() if inspect.isfunction(v) and v.__module__ == m_.__name__}
        fo, fm = fn(om), fn(me); diff = sorted(n for n in fo if n in fm and inspect.getsource(fo[n]) != inspect.getsource(fm[n]))
        chk("(g) against the previous suite: the TESTS plus lf_convergence, no other function changed but main (the self-test list) and jubilee_selftest (its provenance check)",
            extra == {"lf_convergence"} and not gone and set(diff) <= {"main", "jubilee_selftest"} and set(fo) <= set(fm), f"{ml}: added {sorted(extra)}, removed {sorted(gone)}, changed {diff}")
    except Exception as e_: chk("(g) against the previous suite", False, f"the previous suite can't be loaded: {type(e_).__name__}: {e_}")
    if verbose: print(f"lf_convergence self-test: {10 - fails} of 10 pass")
    return fails

def jubilee_selftest(verbose=True, old_suite=None):
    """(2026-12-10) clip_character.jubilee on mocks against a synthetic reference (a tanh stage over Gain 0-10, the vendored
    reference's stimuli): (a) a symmetric soft-clip Clip: every step matched to a Jubilee Gain, asymmetry and even share near 0, PASS,
    tagged data only; (b) a lopsided Clip (strings 0.48 / 2.74): asymmetry and even share up, and over the reference's at equal pdl;
    (c) a Clip driven past the reference's largest pdl: "beyond the Jubilee", still PASS (data only); (d) the lopsided mock inverted:
    the same asymmetry (polarity-free); (e) no declaration: [not covered] WARN, FAIL under --strict, no data rows; (f) refusals
    (input_v_per_fs 0, no note, an unread field, bad strings_v): a FAIL row, no data rows; (g) an unreadable, provenance-less or
    short reference: a FAIL row; (h) against the previous suite (68c2a21c; 2026-12-11: as a087f40e, the release that introduced the framing, via provenance_module): the same TESTS, and the only functions whose source
    changed are jubilee_ceiling's, the self-tests' and stale_binaries; (i) the vendored jubilee_ref.json validates, its stage pdl rising
    over Gain 0-3; (j) (2026-12-10, the lead) every whole-amp row and the summary say "whole amp vs Jubilee stage: context only, not
    like for like" in the text and as data["comparison"], and name the like-for-like stage comparison (jubilee_ref.py stage)."""
    import io, contextlib, tempfile, inspect, importlib.util
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class Pool:
        def map(s_, f, it): return iter(list(map(f, it)))
    STIMS = [(f, a) for f in (110, 220, 440) for a in (0.05, 0.15)]
    def stage(x, g, pos=1.0, neg=1.0, drive=1.0):   # (a soft clipper with separate thresholds; drive x (1 + 4 g) in volts)
        u = np.asarray(x, float) * (1 + 4 * g) * drive
        return np.where(u > 0, pos * np.tanh(u / pos), neg * np.tanh(u / neg))
    td = tempfile.mkdtemp(prefix="jub_"); PM = _perceptual()
    def mk_ref(path, **over):
        gains = list(range(11)); V = {}
        for vn, dr in (("soft", 1.0), ("hard", 1.4)):
            st = {}
            for f, a in STIMS:
                rows = []
                for g in gains:
                    x = sine(f, a, dur=1.0); y = stage(x, g, drive=dr)[int(0.4 * SR):]; yl = stage(x * 0.01, g, drive=dr)[int(0.4 * SR):] * 100
                    rows.append(jub_metrics(y, yl, f))
                st[f"sine{f}_{a}"] = {"f": f, "v": a, "rows": {"g": rows}}
            V[vn] = st
        r = {"provenance": {"drawing": "mock", "circuit": "tanh", "tool": {"x": "0"}, "script": "selftest", "leds": {"soft": "", "hard": ""}, "date": "2026-12-10"},
             "gains": gains, "judged_node": "g", "variants": V}; r.update(over); json.dump(r, open(path, "w")); return r
    rp = os.path.join(td, "ref.json"); ref = mk_ref(rp)
    class JMock:
        def __init__(s_, pos=1.0, neg=1.0, inv=False, drive=1.0, jub=None, strict=False):
            s_.pos, s_.neg, s_.inv, s_.drive = pos, neg, inv, drive
            s_.s = {"name": "jmock", "knobs": ["gain", "clip"], "gain_knobs": ["gain"], "base": {"gain": 5, "clip": 0}, "fixed": {}, "cab_on": {}, "cab_off": {}, "fx_knobs": [],
                    "clip_character": {"knob": "clip", "gain_knob": "gain", "contexts": [{"name": "crunch", "knobs": {"gain": 4}}, {"name": "lead", "knobs": {"gain": 7}}]}}
            if jub is not False: s_.s["clip_character"]["jubilee"] = jub if jub is not None else {"input_v_per_fs": 1.0, "_input_v_per_fs_note": "mock"}
        def render(s_, x, kn, cab=True, **k):
            x = np.asarray(x, float); g = float(kn.get("gain", 5)) / 2; c = float(kn.get("clip", 0)) / 10
            soft = stage(x, g * 0.6); lop = stage(x, g * (0.6 + 1.4 * c), s_.pos, s_.neg, s_.drive)
            y = (1 - c) * soft + c * lop; return -y if s_.inv else y
    def run(m, strict=False, path=rp):
        R_ = _QuietReport(); so = STRICT["on"]; STRICT["on"] = strict
        try:
            with contextlib.redirect_stdout(io.StringIO()): t_jubilee_ceiling(m, R_, Pool(), True, ref_path=path)
        finally: STRICT["on"] = so
        return R_.rows
    row = lambda rows, c: next((r for r in rows if r["case"] == c), None)
    def amp_at(rows, ctx, clip, key="asym_db", sn="sine220_0.15"): return rows and row(rows, f"{ctx} (data)") and row(rows, f"{ctx} (data)")["data"]["steps"][str(clip)][sn]["amp"][key]
    def jub_at(rows, ctx, clip, key="asym_db", sn="sine220_0.15"):
        j = row(rows, f"{ctx} (data)")["data"]["steps"][str(clip)][sn]["jubilee"]["soft"]; return j["gain"], j["row"][key]
    rs = run(JMock()); a = row(rs, "lead (data)")
    gs = [rs and row(rs, "lead (data)")["data"]["steps"][str(c)]["sine220_0.15"]["jubilee"]["soft"]["gain"] for c in JUB_STEPS_QUICK]
    chk("(a) a symmetric soft Clip: every step matched to a Jubilee Gain, asymmetry and even share near 0, PASS, tagged data only",
        a and a["status"] == "PASS" and "[data only" in a["detail"] and all(g_ is not None for g_ in gs) and abs(amp_at(rs, "lead", 10)) < 0.3 and amp_at(rs, "lead", 10, "even_db") < -40,
        f"gains {gs}, asym {amp_at(rs, 'lead', 10):.2f} dB, even {amp_at(rs, 'lead', 10, 'even_db'):.0f} dB")
    rl = run(JMock(pos=0.48, neg=2.74))
    al = amp_at(rl, "lead", 5)
    mb = [(sn_, amp_at(rl, "lead", 5, sn=sn_), amp_at(rl, "lead", 5, "even_db", sn=sn_)) + jub_at(rl, "lead", 5, sn=sn_) for sn_ in row(rl, "lead (data)")["data"]["steps"]["5"]]
    mm = [q for q in mb if q[3] is not None]; bq = max(mm, key=lambda q: q[1]) if mm else None
    chk("(b) a lopsided Clip (strings 0.48 / 2.74): asymmetry and even share up, over the reference's at equal pdl (the sines the reference reaches)", bq is not None and bq[1] > 1.5 and bq[2] > -20 and bq[1] > bq[4] + 1.5,
        (f"Clip 5, {bq[0]}: asym {bq[1]:.1f} dB vs the reference {bq[4]:.1f} dB at Gain {bq[3]:.1f}, even {bq[2]:.0f} dB; {len(mm)} of {len(mb)} sines matched" if bq else "no sine matched"))
    rb = run(JMock(drive=20.0)); bb = row(rb, "lead (data)")
    chk("(c) a Clip past the reference's largest pdl: beyond the Jubilee, still PASS (data only)", bb and bb["status"] == "PASS" and "beyond the Jubilee" in bb["detail"], (bb or {}).get("detail", "no row")[-200:])
    ri = run(JMock(pos=0.48, neg=2.74, inv=True))
    chk("(d) the lopsided Clip inverted: the same asymmetry (polarity-free)", abs(amp_at(ri, "lead", 5) - al) < 0.05, f"{amp_at(ri, 'lead', 5):.2f} vs {al:.2f} dB")
    rn = run(JMock(jub=False)); rns = run(JMock(jub=False), strict=True); dn = row(rn, "declaration"); dns = row(rns, "declaration")
    chk("(e) no declaration: [not covered] WARN, FAIL under --strict, no data rows", dn and dn["status"] == "WARN" and "[not covered]" in dn["detail"] and dns and dns["status"] == "FAIL" and not row(rn, "lead (data)"),
        (dn or {}).get("detail", "no row")[:120])
    bad = {"zero volts": {"input_v_per_fs": 0, "_input_v_per_fs_note": "x"}, "no note": {"input_v_per_fs": 1.6}, "unread field": {"input_v_per_fs": 1.6, "_input_v_per_fs_note": "x", "level": 2},
           "bad strings": {"input_v_per_fs": 1.6, "_input_v_per_fs_note": "x", "strings_v": [0.48]}}
    rf = {w: run(JMock(jub=v)) for w, v in bad.items()}
    chk("(f) refusals: a FAIL row and no data rows", all(row(r_, "declaration") and row(r_, "declaration")["status"] == "FAIL" and not row(r_, "lead (data)") for r_ in rf.values()),
        ", ".join(f"{w} {'refused' if row(r_, 'declaration') and row(r_, 'declaration')['status'] == 'FAIL' else 'ACCEPTED'}" for w, r_ in rf.items()))
    p1 = os.path.join(td, "none.json"); p2 = os.path.join(td, "noprov.json"); p3 = os.path.join(td, "short.json")
    r2 = dict(ref); r2.pop("provenance"); json.dump(r2, open(p2, "w"))
    r3 = json.loads(json.dumps(ref)); r3["variants"]["soft"]["sine110_0.05"]["rows"]["g"] = r3["variants"]["soft"]["sine110_0.05"]["rows"]["g"][:5]; json.dump(r3, open(p3, "w"))
    rr = {w: run(JMock(), path=p_) for w, p_ in (("missing", p1), ("no provenance", p2), ("short rows", p3))}
    chk("(g) an unreadable, provenance-less or short reference: a FAIL row", all(row(r_, "reference") and row(r_, "reference")["status"] == "FAIL" and not row(r_, "lead (data)") for r_ in rr.values()),
        "; ".join(f"{w}: {(row(r_, 'reference') or {}).get('detail', 'no row')[:70]}" for w, r_ in rr.items()))
    old_suite = old_suite or os.path.join(os.path.dirname(os.path.abspath(__file__)), "work", "suite_versions", "amp_sanity_68c2a21c.py")
    try:
        sp = importlib.util.spec_from_file_location("_jub_old", old_suite); om = importlib.util.module_from_spec(sp); sp.loader.exec_module(om)
        me, ml = provenance_module("JUB_FRAMING = ", "_jub_prov"); extra = set(me.TESTS) - set(om.TESTS); gone = set(om.TESTS) - set(me.TESTS)   # (2026-12-11) a087f40e, the introducing release
        fn = lambda m_: {k: v for k, v in vars(m_).items() if inspect.isfunction(v) and v.__module__ == m_.__name__}
        fo, fm = fn(om), fn(me); diff = sorted(n for n in fo if n in fm and inspect.getsource(fo[n]) != inspect.getsource(fm[n]))
        allowed = {"t_jubilee_ceiling", "jubilee_selftest", "stale_binaries", "stale_selftest"}
        chk("(h) against the previous suite: the same TESTS, only jubilee_ceiling, the self-tests and stale_binaries changed",
            not extra and not gone and set(diff) <= allowed and {"t_jubilee_ceiling", "stale_binaries"} <= set(diff) and set(fo) <= set(fm),
            f"{ml}: added {sorted(extra)}, removed {sorted(gone)}, changed {diff}, functions gone {sorted(set(fo) - set(fm))}")
    except Exception as e: chk("(h) against the previous suite", False, f"the previous suite can't be loaded: {type(e).__name__}: {e}")
    vr, ve = jubilee_ref_load()
    if vr is None: chk("(i) the vendored jubilee_ref.json validates", False, "; ".join(ve))
    else:
        rise = all(vr["variants"][vn][sn]["rows"]["g"][3]["pdl"] > vr["variants"][vn][sn]["rows"]["g"][0]["pdl"] for vn in vr["variants"] for sn in vr["variants"][vn])
        chk("(i) the vendored jubilee_ref.json validates, its stage pdl rising over Gain 0-3", rise, f"variants {list(vr['variants'])}, {len(vr['variants'][list(vr['variants'])[0]])} sines, gains {vr['gains'][0]}-{vr['gains'][-1]}, {vr['provenance']['date']}")
    lab = [r_ for r_ in rs if r_["case"].endswith("(data)")]
    okj = len(lab) == 3 and all(JUB_FRAMING in r_["detail"] and "jubilee_ref.py stage" in r_["detail"] and (r_.get("data") or {}).get("comparison") == JUB_FRAMING
                                 and "jubilee_ref.py stage" in (r_.get("data") or {}).get("like_for_like", "") for r_ in lab)
    chk("(j) every whole-amp row and the summary labelled: whole amp vs Jubilee stage, context only, not like for like (text and JSON), naming the stage comparison",
        okj, f"{len(lab)} rows ({', '.join(r_['case'] for r_ in lab)}); " + ("; ".join(f"{r_['case']}: {'labelled' if JUB_FRAMING in r_['detail'] else 'NO LABEL'}, data {(r_.get('data') or {}).get('comparison')!r}" for r_ in lab))[:300])
    if verbose: print(f"jubilee self-test: {10 - fails} of 10 pass")
    return fails

class _InfraMock:
    """(2026-12-09) post_note_infra self-test amp: "clean" (tanh), "noise" (clean plus a -80 dBFS hiss), "couple" (an asymmetric
    clipper into AC couplings at 3 and 8 Hz: the faithful post-note step, one excursion decaying through zero), "rail" (Rickhouse's
    mechanism: a driver stage riding the sagging rail, its recovery after every note through a 15 Hz resonance; amt in dB re the
    playing rms of its worst row: set by rail_gain), "swell" (clean plus a 12 Hz burst 1 s after each stop: small, but it rises after the decay)"""
    RAIL_K = {}
    def __init__(s, kind, amt=0.0, spec=None):
        s.kind, s.amt = kind, amt
        s.s = dict({"knobs": ["g"], "gain_knobs": ["g"], "base": {"g": 5}, "fixed": {}, "cab_on": {}, "cab_off": {}, "contexts": [{"name": "ctx", "knobs": {}}],
                    "post_note_infra": {"line": "cab_off"}}, **(spec or {}))
    @staticmethod
    def _lp1(x, tau):
        from scipy.signal import lfilter
        a = np.exp(-1 / (tau * SR)); return lfilter([1 - a], [1, -a], x)
    @staticmethod
    def _hp1(x, fc):
        from scipy.signal import lfilter
        a = np.exp(-2 * np.pi * fc / SR); return lfilter([(1 + a) / 2, -(1 + a) / 2], [1, -a], x)
    def render(s, x, kn, cab=True, keep_channels=False, tail=0.0, **a):
        from scipy.signal import lfilter
        x = np.concatenate([np.asarray(x, float), np.zeros(int(tail * SR))]); g = float(dict(s.s["base"], **kn).get("g", 5))
        if s.kind == "couple": y = 0.5 * (np.tanh((0.5 + g / 5) * 3 * x + 0.6) - np.tanh(0.6)); y = s._hp1(s._hp1(y, 3.0), 8.0)
        elif s.kind == "couple_x": y = 0.5 * (np.tanh((0.5 + g / 5) * 3 * x + 0.08) - np.tanh(0.08)); y = s._hp1(s._hp1(y, 0.5), 1.5)   # (a slow pair: its tail crosses zero once)
        else: y = 0.5 * np.tanh((0.5 + g / 5) * 3 * x)
        if s.kind == "rail":
            env = s._lp1(np.abs(x), 0.01); rail = s._lp1(env, 0.25); w0 = 2 * np.pi * 15.0 / SR; al = np.sin(w0) / 3.0
            y = y + s.amt * lfilter([al, 0, -al], [1 + al, -2 * np.cos(w0), 1 - al], np.minimum(np.diff(rail, prepend=0), 0) * SR * 0.05)   # (the recovery only: the rail coming back after the note)
        if s.kind == "swell":
            on = np.abs(x) > 1e-4; idx = np.flatnonzero(on)
            if len(idx):
                t0 = idx[-1] + SR; n_ = int(0.4 * SR)
                if t0 + n_ < len(y): y[t0:t0 + n_] += 10 ** (s.amt / 20) * np.hanning(n_) * np.sin(2 * np.pi * 12 * np.arange(n_) / SR)
        if s.kind == "noise": y = y + 1e-4 * np.random.default_rng(1).standard_normal(len(y))
        return np.stack([y, y], 1) if keep_channels else y

def post_infra_selftest(verbose=True):
    """(2026-12-09) post_note_infra: Rickhouse's mechanism at -13 and -21 dB re the playing FAILs; a clean amp, a hiss floor and a
    faithful coupling step PASS; a swell after the decay FAILs the monotone rule; no line declaration is [not covered] (WARN, FAIL
    under --strict); overrides without a note or over the default + 6 dB are refused; a declared override is honoured and tagged; a
    matching netlist_ref excuses a row, a 1 dB-off one does not"""
    import io, contextlib
    class Pool:
        def map(s, f, it): return iter(list(map(f, it)))
    res = []; tier0 = TIER["name"]; TIER["name"] = "ci"
    def chk(n, ok, d): res.append(ok); print(f"  {'PASS' if ok else 'FAIL'}  {n}: {d[:300]}") if verbose else None
    def run(m, strict=False):
        R = Report(); R.post_infra = {}; st0 = STRICT["on"]; STRICT["on"] = strict
        try:
            with contextlib.redirect_stdout(io.StringIO()): t_post_note_infra(m, R, Pool(), True)
        finally: STRICT["on"] = st0
        return R
    rows = lambda R: [(r["test"], r["case"], r["status"], r["detail"]) for r in R.rows if r["test"].startswith("post_note_infra")]
    fails = lambda R: [r for r in rows(R) if r[2] == "FAIL"]
    def worst_re(R): return max(max(v for _, v in ms["post"]) - ms["play_rms"] for o in R.post_infra.values() if o for ms in o)
    try:
        def rail_gain(db):
            g_ = 100.0
            for _ in range(4): g_ *= 10 ** ((db - worst_re(run(_InfraMock("rail", g_)))) / 20)
            return g_
        G = {-21.0: rail_gain(-21.0), -13.0: rail_gain(-13.0)}
        for kind, amt, want in (("clean", 0, True), ("noise", 0, True), ("couple", 0, True), ("rail", -21.0, False), ("rail", -13.0, False)):
            R = run(_InfraMock(kind, G.get(amt, amt) if kind == "rail" else amt)); f = fails(R)
            chk(f"({kind}{f' {amt:g} dB' if kind == 'rail' else ''}) {'PASS' if want else 'FAIL'}", (not f) == want,
                f"worst post-stop sub-20 Hz {worst_re(R):+.1f} dB re the playing; " + ("; ".join(f"{r[1]}: {r[3]}" for r in f[:2]) if f else "no FAIL"))
        R = run(_InfraMock("couple_x")); f = fails(R); ox = 0.0
        for o in R.post_infra.values():
            for ms in (o or []):
                lo = None
                for _, v in ms["post"]:
                    if lo is not None and v - lo > ox: ox = v - lo
                    lo = v if lo is None else min(lo, v)
        chk("(couple_x) a slow coupling pair whose tail crosses zero once PASSes (a window rule against the running minimum FAILed it)", not f and ox > 1.0,
            f"worst {worst_re(R):+.1f} dB re the playing; the old window rule's rise {ox:.1f} dB; " + ("; ".join(f"{r[1]}: {r[3]}" for r in f[:2]) if f else "no FAIL"))
        ms_q = {"idle": -150.0, "play_rms": -100.0, "play": -140.0, "post": [(0.1, -96.0), (0.2, -100.0)], "lobes": [(0.0, -93.0), (0.3, -99.0)]}
        bq, _, lq, _ = post_infra_judge(ms_q, POST_INFRA["margin_db"], POST_INFRA["floor_dbfs"]); bq2, _, _, _ = post_infra_judge(ms_q, POST_INFRA["margin_db"], -300.0)
        chk("(clamp) near-silent playing (-100 dBFS): -96 dBFS after the stop passes under the floor clamp, FAILs without it", not bq and bool(bq2), f"limit {lq:.1f} dBFS; without the clamp: {bq2[:1]}")
        R = run(_InfraMock("swell", -45.0)); f = fails(R)
        chk("(swell) a 12 Hz burst 1 s after the stop FAILs the monotone rule", any("grows back" in r[3] for r in f), "; ".join(f"{r[1]}: {r[3]}" for r in f[:1]) or "no FAIL")
        m = _InfraMock("clean"); m.s.pop("post_note_infra")
        R = run(m); Rs = run(m, strict=True); r1 = rows(R); r2 = rows(Rs)
        chk("(no line) [not covered]: WARN, FAIL under --strict", len(r1) == 1 and "[not covered]" in r1[0][3] and r1[0][2] == "WARN" and fails(Rs), r1[0][3] if r1 else "no row")
        bad = []
        for spec_, why in (({"line": "cab_off", "margin_db": POST_INFRA["margin_db"] + 3}, "no note"), ({"line": "cab_off", "margin_db": POST_INFRA["margin_db"] + 7, "_margin_note": "x"}, "over the cap"),
                           ({"line": "cab_off", "floor_dbfs": POST_INFRA["floor_dbfs"] + 7, "_floor_note": "x"}, "floor over the cap"), ({"line": 3}, "bad line"), ({"line": "cab_off", "margn_db": 1}, "unknown field"),
                           ({"line": "cab_off", "netlist_ref": {"provenance": {"netlist_commit": "abc"}, "tol_db": 0.2, "rows": {"ctx / note": [-50.0]}}}, "no script"),
                           ({"line": "cab_off", "netlist_ref": {"provenance": {"netlist_commit": "abc", "script": "s"}, "tol_db": 0.8, "rows": {"ctx / note": [-50.0]}}}, "tol"),
                           ({"line": "cab_off", "netlist_ref": {"provenance": {"netlist_commit": "abc", "script": "s"}, "tol_db": 0.2, "rows": {"ctx / note": [-50.0], "ctx / chord": [-50.0]}}}, "reused")):
            c_, E = post_infra_cfg({"post_note_infra": spec_}); bad.append((why, bool(E)))
        chk("(refusals) every bad declaration is refused", all(b for _, b in bad), ", ".join(f"{w} {'ok' if b else 'ACCEPTED'}" for w, b in bad))
        R = run(_InfraMock("rail", G[-13.0], {"post_note_infra": {"line": "cab_off", "margin_db": POST_INFRA["margin_db"] + 6, "_margin_note": "test"}}))
        tg = [r for r in rows(R) if "[declared, default" in r[3]]
        chk("(override) a noted margin is honoured and tagged", bool(tg) and f"margin_db {POST_INFRA['margin_db'] + 6:g}" in tg[0][3], tg[0][3][-160:] if tg else "no tagged row")
        m = _InfraMock("rail", G[-13.0]); R0 = run(m)
        refv = {}
        for (n, key), o in R0.post_infra.items():
            if key[1] == "mute" and o and n == "ctx": refv[f"{n} / {key[0]}"] = [max(v for _, v in ms["post"]) for ms in o]
        m.s["post_note_infra"] = {"line": "cab_off", "netlist_ref": {"provenance": {"netlist_commit": "abc1234", "script": "hardware/verify/thump.py"}, "tol_db": 0.25, "rows": refv}}
        R1 = run(m); exc = [r for r in rows(R1) if "excused" in r[3]]
        m.s["post_note_infra"]["netlist_ref"]["rows"] = {k: [u + 1.0 for u in v] for k, v in refv.items()}; R2 = run(m)
        chk("(netlist_ref) the netlist's own values excuse the rows; 1 dB off does not", len(exc) == 2 and not [r for r in fails(R1) if r[1] in refv] and [r for r in fails(R2) if r[1] in refv],
            f"{len(exc)} rows excused ({', '.join(refv)}), {len([r for r in fails(R1) if r[1] in refv])} of them FAIL; off by 1 dB: {len([r for r in fails(R2) if r[1] in refv])} FAIL")
    finally: TIER["name"] = tier0
    n = sum(1 for r in res if not r)
    if verbose: print(f"post_note_infra self-test: {len(res) - n} of {len(res)} pass")
    return n


# ---------------------------------------------------------------- brief (2026-11-29): does the amp do what its brief says
def stepped_thd(amp, kn, db_in, f0=220.0, harmonics=(2, 5), cab=True):
    """THD (%) of a 220 Hz sine at db_in dBFS, 1 s from a fresh render, harmonics harmonics[0]..harmonics[1] over the fundamental
    on the last 0.5 s (exact bins), cab on or off (default H2-H5 with the cab on: the measure Hanwell's --probe and capture-fit
    scripts apply to its TONEX waypoint renders; the UH-20's references were measured H2-H15 with the cab off: spec
    gain_map_measure)"""
    t = np.arange(SR) / SR; y = amp.render(10 ** (db_in / 20) * np.sin(2 * np.pi * f0 * t), kn, cab=cab)
    s = y[SR // 2:]; tt = t[SR // 2:]
    h = {k: 2 * np.hypot(np.mean(s * np.cos(2 * np.pi * f0 * k * tt)), np.mean(s * np.sin(2 * np.pi * f0 * k * tt))) for k in [1] + list(range(harmonics[0], harmonics[1] + 1)) if f0 * k < SR / 2}
    return 100 * float(np.sqrt(sum(v * v for k, v in h.items() if k > 1)) / max(h[1], 1e-15))

def _pct_db(p): return 20 * np.log10(max(p, 1e-9) / 100)

def t_brief(amp, R, pool, quick):
    """(2026-11-29: Clay heard Hanwell's Gain top out "pretty modest" at 9, where its brief says Rectifier / Soundgarden; every
    check passed because nothing encoded the brief) the brief, measured. Spec gain_map, either
      {"points": [...], "tol_db" (default 3), "monotone": {...}}   or a plain list of points (the UH-20's form),
    and spec gain_map_measure {"harmonics": [lo, hi] (default [2, 5]), "cab": true | false (default true)}: each map judged the way
    its references were measured (Hanwell: H2-H5 with the cab on, as its waypoint renders; UH-20: H2-H15 with the cab off).
    A point: {"name", "knobs" (on base; Clip as given, usually 0), "reference" or "ref", and one of
      "thd36" / "thd18": [lo, hi] %  (a single figure [x, x]; "clean" [0, x]), widened by tol_db each way
      "thd_db": {"-36": dB, "-18": dB} re the fundamental, within the point's tol_db (or the map's)
      "thd_max_db": {"-36": dB, "-18": dB}: at most this;  "thd_min_db": the same, at least this
      "mode": "at_least", "of": <another point's name>: at each level at least that point's measured figure, less at_least_tol_db (the point's
              or the map's, default 0 dB; Hanwell 3), e.g.
              Hanwell's Master 8 points against its Master 4 ones (Master drives the power section: the same targets there would
              forbid what Master does; approved 2026-11-29)}: FAIL on a miss.
    Monotone: along the knob at each context, THD at -36 dBFS may not fall by more than max_dip_db from one value to the next
    where either is over min_thd_pct (0.5 %) (the map rises with gain at every Master): FAIL."""
    gm = amp.s.get("gain_map")
    if not gm:
        R.check("brief", "gain map", False, "[not covered] no gain_map in the spec: the amp's gain range is not checked against its brief", warn_only=True); return
    if isinstance(gm, list): gm = {"points": gm}
    ms = amp.s.get("gain_map_measure", {}); hr = tuple(ms.get("harmonics", (2, 5))); cab = ms.get("cab", True)
    meas = f"H{hr[0]}-H{hr[1]}, cab {'on' if cab else 'off'}"
    print(f"brief: the gain map against the brief's targets (THD at -36 and -18 dBFS, stepped sines, {meas})")
    tol0 = gm.get("tol_db", 3.0); pts = gm.get("points", [])
    jobs = [(i, d) for i in range(len(pts)) for d in (-36, -18)]
    res = dict(pool.map(lambda j: (j, stepped_thd(amp, pts[j[0]].get("knobs", {}), j[1], harmonics=hr, cab=cab)), jobs))
    byname = {p["name"]: i for i, p in enumerate(pts)}
    for i, p in enumerate(pts):
        bad = []; got = {d: res[(i, d)] for d in (-36, -18)}; tol = p.get("tol_db", tol0)
        # (2026-11-29) a point with no target form the check knows is a FAIL, never a silent pass (the UH-20's thd_min_db
        # point passed unjudged until this)
        forms = ("thd36", "thd18", "thd_db", "thd_max_db", "thd_min_db")
        if not any(k in p for k in forms) and p.get("mode") != "at_least":
            bad.append(f"no target form the check knows (one of {', '.join(forms)} or mode at_least; got keys {sorted(k for k in p if k not in ('name', 'knobs'))})")
        for d in (-36, -18):
            g, gdb = got[d], _pct_db(got[d]); key = "thd36" if d == -36 else "thd18"
            if key in p:
                lo, hi = p[key]
                if not (lo / 10 ** (tol / 20) <= g <= hi * 10 ** (tol / 20)): bad.append(f"{g:.1f}% at {d} dBFS, target {lo:g}-{hi:g}% (+/-{tol:g} dB)")
            if str(d) in p.get("thd_db", {}):
                t = p["thd_db"][str(d)]
                if abs(gdb - t) > tol: bad.append(f"{gdb:.1f} dB at {d} dBFS, target {t:g} +/- {tol:g} dB")
            if str(d) in p.get("thd_max_db", {}):
                t = p["thd_max_db"][str(d)]
                if gdb > t: bad.append(f"{gdb:.1f} dB at {d} dBFS, at most {t:g} dB")
            if str(d) in p.get("thd_min_db", {}):
                t = p["thd_min_db"][str(d)]
                if gdb < t: bad.append(f"{gdb:.1f} dB at {d} dBFS, at least {t:g} dB")
            if p.get("mode") == "at_least":
                j = byname.get(p.get("of"))
                if j is None: bad.append(f"no point named {p.get('of')!r} to be at least"); break
                r_ = res[(j, d)]
                # (only where the reference is over at_least_floor_pct, 1 %: under it a clean point's THD is bias and noise, and
                # what Master does to it means nothing for the brief)
                # at_least_tol_db (the point's, else the map's; default 0): how far under the reference's figure the point may sit
                # (2026-11-29: Hanwell uses 3; its power section stays nearly linear through Master 8 and its H2 partly cancels the
                # preamp's, so THD dips about 2 dB as Master rises: circuit behaviour, not lost distortion)
                alt = p.get("at_least_tol_db", gm.get("at_least_tol_db", 0.0))
                if r_ > gm.get("at_least_floor_pct", 1.0) and _pct_db(g) < _pct_db(r_) - alt:
                    bad.append(f"{g:.1f}% at {d} dBFS ({_pct_db(g) - _pct_db(r_):+.1f} dB), under the {r_:.1f}% of {p['of']} less {alt:g} dB")
        R.check("brief", p["name"], not bad, ("; ".join(bad) + " | " if bad else "") + f"THD {got[-36]:.1f}% / {got[-18]:.1f}% ({_pct_db(got[-36]):.1f} / {_pct_db(got[-18]):.1f} dB) at -36 / -18 dBFS, {meas} ("
                + (", ".join(f"{k} {v}" for k, v in p.get("knobs", {}).items()) or "base") + f"); reference: {p.get('reference', p.get('ref', '?'))}")
    mo = gm.get("monotone")
    if mo:
        vals = mo["values"]; k = mo["knob"]; ctxs = mo.get("contexts", [{}])
        mres = dict(pool.map(lambda j: (j, stepped_thd(amp, dict(ctxs[j[0]], **{k: j[1]}), -36, harmonics=hr, cab=cab)), [(ci, v) for ci in range(len(ctxs)) for v in vals]))
        for ci, c in enumerate(ctxs):
            # dips judged only where the higher of the two is over min_thd_pct (0.5 %: at clean settings THD is a few hundredths of
            # a percent, the amp's bias asymmetry, and its ratios mean nothing)
            th = [mres[(ci, v)] for v in vals]; fl = mo.get("min_thd_pct", 0.5)
            dips = [(vals[i], vals[i + 1], 20 * np.log10(th[i] / max(th[i + 1], 1e-9)) if max(th[i], th[i + 1]) > fl else 0.0) for i in range(len(vals) - 1)]
            worst = max(dips, key=lambda t: t[2]); nm = ", ".join(f"{a_} {b}" for a_, b in c.items()) or "base"
            R.check("brief", f"{k} rises ({nm})", worst[2] <= mo.get("max_dip_db", 0.5), f"THD at -36 dBFS along {k} {'/'.join(f'{v:g}' for v in vals)}: " + " / ".join(f"{x:.1f}" for x in th)
                    + f" %; worst step {k} {worst[0]:g} -> {worst[1]:g} {-worst[2]:+.1f} dB (a fall over {mo.get('max_dip_db', 0.5)} dB fails)")

def t_capture_fit(amp, R, pool, quick):
    """(2026-11-29) a capture fit may not hide a shifted gain map: the knob settings each fit landed on (spec capture_fits: {"glob":
    files of fit results, JSON with "tag" and the fitted knobs, relative to the working directory; "ranges": {tag: {knob: [lo,
    hi], "reference": text}}}) must lie inside the brief's range for that reference: FAIL; a fit whose tag has no range is a
    WARN (say in the spec where that capture sits on the brief). No files: WARN [not covered] (fit results are often kept out of
    the repo)."""
    cf = amp.s.get("capture_fits")
    if not cf: return
    import glob as _g
    files = sorted(_g.glob(os.path.expanduser(cf["glob"])))
    if not files:
        R.check("capture_fit", "fits", False, f"[not covered] no fit results at {cf['glob']}", warn_only=True); return
    print(f"capture_fit: {len(files)} capture fits against the brief's knob ranges")
    for f in files:
        try: d = json.load(open(f))
        except Exception as e: R.check("capture_fit", os.path.basename(f), False, f"unreadable: {e}"); continue
        tag = d.get("tag", os.path.basename(f)); rg = cf.get("ranges", {}).get(tag)
        got = {k: v for k, v in d.items() if isinstance(v, (int, float)) and k in amp.s["knobs"]}
        if not rg:
            R.check("capture_fit", f"{os.path.basename(f)} ({tag})", False, f"landed on {got}; no brief range for {tag} in capture_fits.ranges", warn_only=True); continue
        bad = [f"{k} {got[k]:g} outside {lo:g}-{hi:g}" for k, (lo, hi) in ((k, v) for k, v in rg.items() if k != "reference") if k in got and not lo <= got[k] <= hi]
        R.check("capture_fit", f"{os.path.basename(f)} ({tag})", not bad, ("; ".join(bad) + " | " if bad else "") + f"landed on {', '.join(f'{k} {v:g}' for k, v in got.items())}; brief range " + ", ".join(f"{k} {v[0]:g}-{v[1]:g}" for k, v in rg.items() if k != "reference") + f" ({rg.get('reference', '')})")

TESTS["brief"] = t_brief
TESTS["capture_fit"] = t_capture_fit


# ---------------------------------------------------------------- expansion (Rindu 2.2.1)
# (2026-12-23) Rindu 2.2.0 shipped a fuzz whose last stage was nearly off at rest: soft notes sat 20-28 dB under the overdrive and the
# output rose 3.6 dB per dB of input as a note passed the stage's knee, so tails gated and crackled like static. Every check passed:
# the compression figures were matched to a circuit with the same fault, and nothing asked how fast the output rises. Now: over a
# continuous range of input level (a sine whose level climbs evenly in dB), the output's steepest rise at any setting may not exceed
# the steepest at the same setting with the reference knobs (e.g. Fuzz 0), or 1 dB per dB if that is more, by over expansion_excess.
# Spec: expansion {"reference": {knob: value} (required: the same setting without the stage under test), "grid": {knob: [values]}
# (every combination on every context), "contexts" (default the spec's), "freqs" (default [110, 220, 440]), "random": settings of every
# non-effect knob, extremes over-weighted, the pedal kept in with "random_min" {knob: floor} (default 40)}. No setting is excused.
LIMITS.update({"expansion_excess": 0.15})
EXP_LO, EXP_HI, EXP_RATE, EXP_HOLD, EXP_SPAN = -60.0, -2.0, 30.0, 0.3, 3.0   # dBFS peak, dB/s, s, and the input dB a slope is read over

def expansion_ramp(f, sr=SR):
    n0 = int(EXP_HOLD * sr); n = n0 + int((EXP_HI - EXP_LO) / EXP_RATE * sr); t = np.arange(n) / sr
    return 10 ** ((EXP_LO + EXP_RATE * np.maximum(t - EXP_HOLD, 0)) / 20) * np.sin(2 * np.pi * f * t)

def expansion_curve(y, f, sr=SR):
    """(input dBFS, output dB, slope dB/dB) along the ramp: the level in windows of a whole number of periods (about 40 ms), its own mean taken out,
    every 5 ms; the slope a straight line over EXP_SPAN dB of input"""
    w = int(round(max(1, round(0.04 * f)) * sr / f)); h = int(0.005 * sr); c1 = np.cumsum(np.r_[0, y]); c2 = np.cumsum(np.r_[0, y * y])
    st = np.arange(int(EXP_HOLD * sr) - w, len(y) - w, h); m = (c1[st + w] - c1[st]) / w; L = db((c2[st + w] - c2[st]) / w - m * m)
    x = EXP_LO + EXP_RATE * np.maximum((st + w / 2) / sr - EXP_HOLD, 0); k = int(round(EXP_SPAN / EXP_RATE / 0.005)); t = np.arange(k + 1) - k / 2
    S = np.convolve(L, t[::-1], "valid") / (t @ t) / (EXP_RATE * 0.005); return x[k // 2:k // 2 + len(S)], L[k // 2:k // 2 + len(S)], S

def t_expansion(amp, R, pool, quick):
    ex = amp.s.get("expansion")
    if not ex: return
    print(f"expansion: the output never rises much faster than the input, at any level from {EXP_LO:.0f} to {EXP_HI:.0f} dBFS")
    ref = ex.get("reference")
    if not isinstance(ref, dict) or not ref:
        R.check("expansion", "declaration", False, "[not covered] expansion needs reference {knob: value}: the same setting without the stage under test"); return
    import itertools
    fx = {k: 0 for k in amp.s.get("fx_knobs", [])}; grid = ex.get("grid", {}); ctxs = ex.get("contexts") or amp.s.get("contexts") or [{"name": "base", "knobs": {}}]
    if quick: ctxs = ctxs[:3]
    freqs = (220,) if TIER["name"] in ("ci", "quick") else tuple(ex.get("freqs", (110, 220, 440)))
    sets = [(c["name"], dict(fx, **c["knobs"], **dict(zip(grid, v)))) for c in ctxs for v in itertools.product(*grid.values())]
    lo = ex.get("random_min", {}); n = 8 if quick else ex.get("random", 40); rnd = [{k: v for k, v in kn.items() if k not in amp.s.get("fx_knobs", [])} for kn in random_settings(amp, 4 * n)]
    rnd = [dict(kn, **fx, **{k: max(v, float(kn.get(k, 0))) for k, v in lo.items()}) for kn in rnd]; rnd = [kn for kn in rnd if not muted_probe(amp, kn, "expansion")][:n]
    sets += [("random settings", kn) for kn in rnd]
    key = lambda kn: tuple(sorted(kn.items())); refd = lambda kn: dict(kn, **ref)
    need = {key(k): k for _, kn in sets for k in (kn, refd(kn))}
    def one(j):
        x, L, S = expansion_curve(amp.render(expansion_ramp(j[1]), need[j[0]], cab=False), j[1])
        ok = L > -120.0; i = int(np.argmax(np.where(ok, S, -1e9))); return j, (float(S[i]), float(x[i])) if ok.any() else (0.0, EXP_LO)
    res = dict(pool.map(one, [(k, f) for k in need for f in freqs])); groups = {}
    for nm, kn in sets:
        for f in freqs:
            s, at = res[(key(kn), f)]; r = max(1.0, res[(key(refd(kn)), f)][0]); groups.setdefault(nm, []).append((s - r, s, r, at, f, kn))
    for nm, rows in groups.items():
        w = max(rows, key=lambda t: t[0]); over = sum(t[0] > LIMITS["expansion_excess"] for t in rows); show = list(grid) if nm != "random settings" else [k for k in w[5] if w[5][k]]
        R.check("expansion", nm, not over, f"{over} of {len(rows)} over; steepest rise {w[1]:.2f} dB per dB at {w[3]:.0f} dBFS, {w[4]} Hz, against {w[2]:.2f} at "
                + ", ".join(f"{k} {v:g}" for k, v in ref.items()) + f" ({w[0]:+.2f}, limit +{LIMITS['expansion_excess']:g}) [" + " ".join(f"{k}={w[5][k]:g}" for k in show) + "]")

def expansion_selftest(verbose=True):
    """a gating stage fails and says where; a saturating one, a linear one, and a steep amp judged against itself pass. Returns the failures"""
    fails = 0
    class M:
        def __init__(s, kind): s.kind = kind; s.s = {"knobs": ["fuzz", "gain"], "gain_knobs": ["gain"], "fx_knobs": [], "base": {"fuzz": 0, "gain": 5}, "fixed": {}, "contexts": [{"name": "base", "knobs": {}}],
                                                     "expansion": {"reference": {"fuzz": 0}, "grid": {"fuzz": [2.5, 5, 10]}, "random": 4}}
        def render(s, x, kn, cab=True, **a):
            b = float(dict(s.s["base"], **kn)["fuzz"]) / 10; x = np.asarray(x, float); amp_ = np.tanh(3 * x) / 3
            if s.kind == "steep": return x * np.abs(x)                                  # the whole amp expands, the same with the fuzz out
            wet = {"gate": np.sign(x) * np.maximum(np.abs(x) - 0.03, 0) + 0.02 * x, "fuzz": np.tanh(30 * x) / 6, "linear": x}[s.kind]; return (1 - b) * amp_ + b * wet
    import io, contextlib
    for kind, want in (("gate", False), ("fuzz", True), ("linear", True), ("steep", True)):
        Rp = Report()
        with ThreadPoolExecutor(2) as pool, contextlib.redirect_stdout(io.StringIO()): t_expansion(M(kind), Rp, pool, False)
        ok = (Rp.fails == 0) == want and len(Rp.rows) == 2; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  expansion, {kind}: {Rp.rows[0]['detail']}")
    Rp = Report(); m = M("linear"); m.s["expansion"] = {"grid": {"fuzz": [5]}}
    with contextlib.redirect_stdout(io.StringIO()): t_expansion(m, Rp, None, False)
    ok = Rp.fails == 1; fails += not ok
    if verbose: print(f"  {'PASS' if ok else 'FAIL'}  expansion, no reference: a FAIL, not a silent pass")
    return fails

TESTS["expansion"] = t_expansion


# (2026-11-30, Clay: Hanwell's CI took over 4 hours, nearly all of it the suite on a 3-core runner) the CI smoke tier: breakage,
# not tuning, in about 10-15 minutes there. Stability, blocking, NaN and runaway at the hot corners and a few random settings
# (stability, nan_recovery, fuzz at 16 settings); every sample rate (rates_all) and block size (automation: one walk per rate,
# the odd-block equality); clicks on knob moves and switches; presets load and render; mono; speaker_dc (4 random settings).
# The quick, full and deep tiers stay the LOCAL release gates: run them before every release. (Web parity is each repo's own test.)
CI_TESTS = ["stability", "nan_recovery", "fuzz", "rates_all", "automation", "clicks", "switches", "presets", "mono", "speaker_dc", "silence_moves", "knob_jumps"]   # (2026-12-02) silence_moves: the first and last contexts
CI_SIZES = {"WALK_N": 1, "SPK_DC_RANDOM": 4}
def ci_tier_tables():
    """give every tier-indexed table a "ci" entry: the quick one, or CI_SIZES' smaller figure"""
    g = globals()
    for nm, v in list(g.items()):
        if isinstance(v, dict) and {"quick", "full", "deep"} <= set(v) and "ci" not in v: v["ci"] = CI_SIZES.get(nm, v["quick"])

def ci_tier_selftest(verbose=True):
    """(2026-11-30) the CI tier on a mock amp (a stereo tanh, with presets, switches and automation): every CI test runs without an
    exception and the whole tier takes under 120 s with 3 workers. Returns the number of failures."""
    fails = 0
    def chk(name, ok, detail):
        nonlocal fails; fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    class Mock:
        def __init__(s): s.s = {"name": "mock", "knobs": ["gain", "tone"], "gain_knobs": ["gain"], "base": {"gain": 5, "tone": 5}, "fixed": {}, "automation": True,
                                "switches": [{"knob": "tone", "from": 0, "to": 10}], "presets": [{"name": "p1", "knobs": {"gain": 7}}], "speaker_v_per_fs": 40.0,
                                "speaker_model": {"zout_ohm": 0.1}}
        def render(s, x, kn, cab=True, sr=SR, tail=0.0, keep_channels=False, **a):
            x = np.concatenate([np.asarray(x, float), np.zeros(int(tail * sr))]); g = {**s.s["base"], **{k: v for k, v in kn.items() if "@" not in k}}.get("gain", 5)
            y = np.tanh((1 + g) * x) / (1 + g) * 4; return np.stack([y, y], 1) if keep_channels else y
    old = TIER["name"]; TIER["name"] = "ci"; ci_tier_tables(); amp = Mock(); Rp = Report(); di = guitar_di(); errs = []; t0 = time.time()
    import io, contextlib
    try:
        with ThreadPoolExecutor(3) as pool, contextlib.redirect_stdout(io.StringIO()):
            for nm in CI_TESTS:
                try: (TESTS[nm](amp, Rp, pool, True, di) if nm in NEEDS_DI else TESTS[nm](amp, Rp, pool, True))
                except Exception as e: errs.append(f"{nm}: {type(e).__name__}: {e}")
    finally: TIER["name"] = old
    dt = time.time() - t0; tests = sorted({r["test"] for r in Rp.rows})
    chk("the CI tier runs", not errs, ("; ".join(errs)[:300] if errs else f"{len(Rp.rows)} rows from {len(tests)} tests: {', '.join(tests)}"))
    chk("the CI tier is fast", dt < 120, f"{dt:.0f} s on the mock with 3 workers (under 120)")
    return fails

# ---------------------------------------------------------------- sharding (2026-12-01: the slow tiers in the cloud)
# --shard i/N runs the tier's work items split N ways; --merge combines the shard files into the normal report and verdict.
# A work item is one call of a check's job function inside pool.map (every render and measurement the checks parallelise: the
# checks x contexts x settings). In a shard, ShardPool computes the items that fall to it (within each pool.map call, item k
# goes to shard (k + h(call site)) mod N: balanced call by call, deterministic) and returns a placeholder for the others; the
# check stops at its first use of a placeholder (its rows are not the verdict) and the shard writes the results it computed.
# The merge runs every check again with ReplayPool, which returns each item's result from the shard files (computing any item
# no shard reached, e.g. a stage that depends on an earlier stage's results, and saying how many), so the merged report is the
# unsharded run's, row for row. Work done outside pool.map (a few direct renders per check) runs in every shard and in the merge.
# The merge FAILs if any shard of 1..N is missing, or if the shards ran a different spec, suite file, CLI or tier.
import hashlib, pickle, zlib, base64, gzip

class _ShardSkip(Exception):
    pass

class _Missing:
    """the placeholder for another shard's result: any use stops the check (_ShardSkip)"""
    def _no(self, *a, **k): raise _ShardSkip()
    __iter__ = __getitem__ = __len__ = __bool__ = __float__ = __int__ = __index__ = __add__ = __radd__ = __sub__ = __rsub__ = _no
    __mul__ = __rmul__ = __truediv__ = __rtruediv__ = __lt__ = __le__ = __gt__ = __ge__ = __neg__ = __abs__ = __array__ = _no
    def __getattr__(self, n): raise _ShardSkip()
_MISSING = _Missing()

def _site(f, depth=0):
    """the job function's identity for the item keys: its code (file, line, name) and everything it closes over (its closure
    cells, defaults and bound self, pickled and hashed; a function in a cell by its own _site). The same lambda over the same
    values in a loop over knobs differs only in the closed-over knob: without the cells those items collide (the 2026-12-01
    Hanwell proof: the sweep's per-knob renders replayed one knob's results for every knob). None if anything cannot be
    hashed (then its items are computed in the merge, never replayed)"""
    c = getattr(f, "__code__", None)
    if c is None: return None
    parts = [f"{os.path.basename(c.co_filename)}:{c.co_firstlineno}:{c.co_name}"]
    vals = [cl.cell_contents for cl in (f.__closure__ or ())] + list(f.__defaults__ or ()) + sorted((f.__kwdefaults__ or {}).items()) + ([f.__self__] if hasattr(f, "__self__") else [])
    for v in vals:
        # the report and the pool are write-only for a job (its rows differ between a shard and the merge): by type only
        if isinstance(v, (Report, ShardPool, ThreadPoolExecutor)): parts.append(type(v).__name__); continue
        # an Amp by what it renders (its spec, CLI and 32x CLI), not its pickle: its temp folder and render counter differ between
        # processes and grow during a run (the 2026-12-01 proof's merge replayed nothing until this)
        if isinstance(v, Amp): parts.append("amp:" + hashlib.sha1((json.dumps(v.s, sort_keys=True, default=str) + v.cli + str(getattr(v, "cli32", ""))).encode()).hexdigest()); continue
        import types as _ty
        if isinstance(v, _ty.ModuleType): parts.append("module:" + v.__name__); continue   # code, not data (perceptual, peaq)
        if isinstance(v, type): parts.append("type:" + v.__module__ + "." + v.__qualname__); continue
        if isinstance(v, (_ty.BuiltinFunctionType, np.ufunc)): parts.append("builtin:" + getattr(v, "__name__", repr(v))); continue
        if callable(v) and getattr(v, "__code__", None) is not None:
            if depth > 3: return None
            sv = _site(v, depth + 1)
            if sv is None: return None
            parts.append(sv); continue
        try: parts.append(hashlib.sha1(pickle.dumps(v, protocol=4)).hexdigest())
        except Exception: return None
    return "|".join(parts)

def _item_key(site, x):
    if site is None: return None
    try: return hashlib.sha1(site.encode() + pickle.dumps(x, protocol=4)).hexdigest()
    except Exception: return None

def _pack(r):
    """a job result for the shard file: float64 arrays that are exactly float32 values (the CLIs' renders are float32) stored as
    float32 (half the size, the same numbers back), recursively through tuples, lists and dicts"""
    if isinstance(r, np.ndarray) and r.dtype == np.float64 and r.size > 64:
        f = r.astype(np.float32)
        if np.array_equal(f.astype(np.float64), r, equal_nan=True): return ("__f32__", f)
        return r
    if isinstance(r, tuple): return tuple(_pack(x) for x in r)
    if isinstance(r, list): return [_pack(x) for x in r]
    if isinstance(r, dict): return type(r)((k, _pack(v)) for k, v in r.items()) if type(r) is dict else r
    return r

def _unpack(r):
    if isinstance(r, tuple) and len(r) == 2 and isinstance(r[0], str) and r[0] == "__f32__" and isinstance(r[1], np.ndarray): return r[1].astype(np.float64)
    if isinstance(r, tuple): return tuple(_unpack(x) for x in r)
    if isinstance(r, list): return [_unpack(x) for x in r]
    if isinstance(r, dict) and type(r) is dict: return {k: _unpack(v) for k, v in r.items()}
    return r

def _enc(r): return base64.b64encode(zlib.compress(pickle.dumps(_pack(r), protocol=4), 6)).decode()
def _dec(b): return _unpack(pickle.loads(zlib.decompress(base64.b64decode(b))))

class ShardPool:
    """the checks' pool in a shard (mode "shard": compute this shard's items) or in the merge (mode "replay": the shards' results)"""
    def __init__(self, ex, mode, i=0, n=1, cache=None, prior=None):
        self.ex, self.mode, self.i, self.n = ex, mode, i, n; self.cache = {} if cache is None else cache; self.prior = prior or {}
        self.stats = {"computed": 0, "replayed": 0, "placeholders": 0, "uncacheable": 0}; self.owned = []
    def map(self, f, it):
        items = list(it); site = _site(f); keys = [_item_key(site, x) for x in items]
        if self.mode == "shard":
            off = int(hashlib.sha1((site or "").encode()).hexdigest(), 16) % self.n
            have = [k for k, key in enumerate(keys) if key is not None and key in self.prior]   # (a later round: earlier rounds' results)
            mine = [k for k, key in enumerate(keys) if key is not None and key not in self.prior and (k + off) % self.n == self.i]
            out = [_MISSING] * len(items)
            for k in have: out[k] = _dec(self.prior[keys[k]])
            self.stats["replayed"] += len(have)
            for k, r in zip(mine, self.ex.map(f, [items[k] for k in mine])):
                out[k] = r; self.owned.append(keys[k])
                try: self.cache[keys[k]] = _enc(r)
                except Exception: self.stats["uncacheable"] += 1
            self.stats["computed"] += len(mine); self.stats["placeholders"] += len(items) - len(mine) - len(have); return out
        need = [k for k, key in enumerate(keys) if key is None or key not in self.cache]
        out = [None] * len(items)
        for k, r in zip(need, self.ex.map(f, [items[k] for k in need])): out[k] = r
        for k, key in enumerate(keys):
            if k not in need: out[k] = _dec(self.cache[key])
        self.stats["computed"] += len(need); self.stats["replayed"] += len(items) - len(need); return out

def _sha_file(p):
    try: return hashlib.sha256(open(p, "rb").read()).hexdigest()
    except Exception: return None

class _QuietReport(Report):
    def check(self, test, name, ok, detail, warn_only=False):
        st = "PASS" if ok else ("WARN" if warn_only else "FAIL"); self.rows.append({"test": test, "case": name, "status": st, "detail": detail}); self.fails += st == "FAIL"

def run_checks(amp, R, pool, quick, di, only=None, skip=None, shard=False):
    """every check of the tier, in order (main's loop); in a shard a check that reaches another shard's result stops there"""
    for name, fn in TESTS.items():
        if only and name not in only.split(","): continue
        if skip and name in skip.split(","): continue
        if name in DEEP_ONLY and TIER["name"] != "deep" and not (only and name in only.split(",")): continue
        if TIER["name"] == "ci" and name not in CI_TESTS and not only: continue
        try:
            fn(amp, R, pool, quick, di) if name in NEEDS_DI else fn(amp, R, pool, quick)
        except _ShardSkip:
            if not shard: raise
        except Exception as e:
            if not shard: raise
            print(f"  (shard: {name} stopped: {type(e).__name__}: {str(e)[:120]}; its later stages are computed in the merge)")

def shard_meta(a, spec_path, amp):
    return {"tier": TIER["name"], "only": a.only, "skip": a.skip, "ci": CI["on"], "spec_sha256": _sha_file(spec_path),
            "suite_sha256": _sha_file(os.path.abspath(__file__)), "cli_sha256": _sha_file(amp.cli), "cli32_sha256": _sha_file(amp.cli32) if getattr(amp, "cli32", None) else None}

def write_shard(path, meta, i, n, sp, secs):
    d = dict(meta, shard=i + 1, of=n, seconds=round(secs, 1), stats=sp.stats, items={k: sp.cache[k] for k in sp.owned if k in sp.cache}, guard_log=GUARD["log"], mute_log=MUTE_SKIPS)
    op = gzip.open if path.endswith(".gz") else open
    with op(path, "wt") as f: json.dump(d, f)

def read_shards(paths):
    out = []
    for p in paths:
        op = gzip.open if p.endswith(".gz") else open
        with op(p, "rt") as f: out.append(json.load(f))
    return out

def check_shards_rounds(shards, meta):
    """check_shards for each round present (a later round's shards are checked like the first's)"""
    probs = []
    for rd in sorted({s.get("round", 1) for s in shards}):
        probs += [f"round {rd}: {p}" for p in check_shards([s for s in shards if s.get("round", 1) == rd], meta)]
    return probs

def check_shards(shards, meta):
    """problems with a set of shard files: missing shards of 1..N, duplicates, mixed N, or a different spec, suite, CLI or tier"""
    if not shards: return ["no shard files"]
    probs = []; ns = {s["of"] for s in shards}
    if len(ns) != 1: return [f"shards of different N: {sorted(ns)}"]
    n = ns.pop(); have = sorted(s["shard"] for s in shards)
    miss = sorted(set(range(1, n + 1)) - set(have)); dup = sorted({x for x in have if have.count(x) > 1})
    if miss: probs.append(f"missing shard(s) {miss} of {n}")
    if dup: probs.append(f"duplicate shard(s) {dup}")
    for k in ("tier", "only", "skip", "ci", "spec_sha256", "suite_sha256", "cli_sha256", "cli32_sha256"):
        vals = {json.dumps(s.get(k)) for s in shards} | {json.dumps(meta.get(k))}
        if len(vals) > 1: probs.append(f"{k} differs between the shards and this merge: {sorted(vals)}")
    return probs

def main():
    if "--measure-onset-refs" in sys.argv:   # (2026-11-29) a spec's onset_duck.reference measured into a JSON (big SPICE sets)
        sp_ = json.load(open(sys.argv[sys.argv.index("--measure-onset-refs") + 1])); blk_ = sp_.get("onset_duck", {}).get("reference", sp_)
        out = sys.argv[sys.argv.index("-o") + 1] if "-o" in sys.argv else "onset_refs.json"
        src = sys.argv[sys.argv.index("--source") + 1] if "--source" in sys.argv else None
        J = measure_onset_refs(blk_, out)
        if src:
            for e in J["entries"].values():
                if e["source"] == "unspecified": e["source"] = src
            json.dump(J, open(out, "w"), indent=1)
        print(f"wrote {out}: {len(J['entries'])} entries, measure {J['measure_version']}, stimulus {J['stimulus_sha256'][:12]}...; point a render at it as 'measured:{out}#<key>'"); return
    if "--stamp" in sys.argv:   # (2026-12-02) after building: amp_sanity.py --stamp CLI [CLI ...] --spec SPEC writes <cli>.stamp
        i_ = sys.argv.index("--stamp"); sp_ = sys.argv[sys.argv.index("--spec") + 1]; clis_ = [c for c in sys.argv[i_ + 1:] if not c.startswith("--")]
        clis_ = clis_[:clis_.index(sp_)] if sp_ in clis_ else clis_
        write_stamps(json.load(open(sp_)), clis_); return
    if "--ci" in sys.argv: CI["on"] = True; sys.argv.remove("--ci")   # (2026-11-29) CI mode: see CI above
    if "--write-onset-stimulus" in sys.argv:   # (2026-11-29) the full onset stimulus, for reference renders (onset_duck.reference)
        import soundfile as sf
        out = sys.argv[sys.argv.index("--write-onset-stimulus") + 1]; x, ons = onset_stimulus(False); sf.write(out, x.astype(np.float32), SR, subtype="FLOAT")
        json.dump([[n, int(o)] for n, o in ons], open(os.path.splitext(out)[0] + "_onsets.json", "w"), indent=0); print(f"wrote {out} ({len(x) / SR:.1f} s, {len(ons)} onsets)"); return
    if "--selftest" in sys.argv:
        f = _P().selftest() + selftest_round3() + pristine_selftest() + pristine_limits_selftest() + ci_tier_selftest() + level_switches_selftest() + switches_selftest() + onset_duck_selftest() + onset_reference_selftest() + onset_static_selftest() + expansion_selftest() + quarters_extra_selftest() + clip_clean_thd_selftest() + ci_mode_selftest() + speaker_dc_zero_selftest() + clip_halves_selftest() + clip_pdl_real_selftest() + cliffs_thd_selftest() + std_music_selftest() + alias_music_mute_selftest() + switch_in_real_selftest() + spice_os1_selftest() + shard_selftest() + quarters_strict_selftest() + detector_rulings_selftest() + low_rate_block_selftest() + pluck_rise_selftest() + stale_selftest() + end_steps_selftest() + knob_names_selftest() + cab_switch_selftest() + touch_clip_selftest() + clip_ceiling_selftest() + clip_holdset_selftest() + clip_decl_selftest() + clip_pdlrule_selftest() + clip_hs_gainknob_selftest() + quarter_half_override_selftest() + pump_netlist_selftest() + mono_netlist_selftest() + post_infra_selftest() + ear_delta_selftest() + kj_netlist_selftest() + jubilee_selftest() + lfc_selftest() + clip_plain_selftest() + envelope_selftest() + halves_guard_selftest() + envelope_aud_selftest() + halves_watch_selftest() + rates_quiet_selftest() + pump_fx_selftest() + tap_mask_selftest() + clip_wide_selftest() + clip_wide_soft_selftest() + knob_jumps_selftest() + mute_selftest() + guard_lowrate_selftest() + walk_steady_selftest() + collapse_tap_selftest() + attack_align_selftest() + knob_lag_selftest() + silence_moves_selftest() + clip_half_rule_selftest() + clip_desc_cont_selftest() + cliff_local_selftest() + shape_mask_selftest() + cliffs_hs_live_selftest() + gate_selftest() + fuzz_silent_selftest() + rates_late_selftest() + touch_reference_selftest()
        try:
            import peaq
        except ImportError:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import peaq
        f += peaq.selftest()
        try:
            import spice_null
        except ImportError:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import spice_null
        f += spice_null.selftest()   # (2026-11-29) every adapter builds its netlist, without ngspice
        print(f"amp_sanity selftest: {f} failed"); sys.exit(f)
    ap = argparse.ArgumentParser(); ap.add_argument("spec"); ap.add_argument("--cli"); ap.add_argument("--quick", action="store_true", help="the same as --tier quick")
    ap.add_argument("--tier", choices=("ci", "quick", "full", "deep"), default=None, help="ci (the CI smoke tier: breakage, not tuning; minutes), quick, full (before a demo or release: the default), deep (adds ngspice and the largest grids); quick, full and deep are local release gates")
    ap.add_argument("--cli32", help="the same engine built at 32x oversampling (spec cli_32x): the ground truth for convergence and standard")
    ap.add_argument("--strict", action="store_true", help="(2026-12-07) declaration gaps that are a [not covered] WARN by default (a Clip knob without clip_margin and a hold set) FAIL"); ap.add_argument("--only"); ap.add_argument("--skip", help="tests to leave out"); ap.add_argument("--json"); ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--shard", help="i/N: run this shard of the tier's work items and write them to --shard-out (2026-12-01)")
    ap.add_argument("--shard-out", help="the shard's result file (.json or .json.gz; default shard_<i>_of_<N>.json.gz)")
    ap.add_argument("--merge", nargs="+", help="shard files to combine into the report and verdict (all of 1..N must be there)")
    ap.add_argument("--shard-in", nargs="+", help="a later round: the earlier rounds' shard files (all of them); this shard replays them and computes its share of what they did not reach")
    a = ap.parse_args(); STRICT["on"] = bool(a.strict)
    TIER["name"] = a.tier or ("quick" if a.quick else "full"); quick = TIER["name"] in ("quick", "ci")
    if TIER["name"] == "ci": ci_tier_tables()
    spec = json.load(open(a.spec)); amp = Amp(spec, a.cli); amp.cli32 = os.path.expanduser(a.cli32) if a.cli32 else None
    try: quarter_half_max_cfg(spec)   # (2026-12-09, the lead's ruling) a per-knob half limit without its derivation, or past the cap, stops the run
    except ValueError as e_: sys.exit(f"{a.spec}: {e_}")
    R = Report(); di = guitar_di()
    print(f"{spec['name']}: {amp.cli} (tier {TIER['name']})"); t0 = time.time()
    # (2026-12-02, the lead's rulings) before the first render: every CLI this run uses carries a build stamp matching the checked-out
    # engine sources (spec engine_sources, mandatory; stale_binaries); a stale, unstamped or missing one, or no source list, stops the
    # run with a FAIL (a build that built nothing once left the previous engine to be measured without an error)
    st_ = stale_binaries(amp)
    if st_:
        R.check("binaries", "fresh", False, "; ".join(f"{p_}: {m_}" for p_, m_ in st_))
        if a.json: json.dump({"amp": spec["name"], "tier": TIER["name"], "limits": LIMITS, "results": R.rows}, open(a.json, "w"), indent=1)
        print(f"\n{spec['name']}: stopped before any render: stale, missing or unlisted engine binaries"); sys.exit(1)
    R.check("binaries", "fresh", True, "every CLI's build stamp matches the checked-out engine sources (" + str(len(amp.s["engine_sources"])) + " glob(s))")
    for k in spec.get("known_exceptions", []):
        R.check("known_exceptions", f"{k.get('test')}: {k.get('case')}", False, "rejected: no point exceptions (Clay, 2026-11-28). Remove the entry; "
                "the check it names now runs over a region with a continuous, perceptual criterion (alias_masked, touch_region)")
    if a.shard:   # (2026-12-01) one shard of the tier: its items' results to a file, no verdict
        i, n = (int(v) for v in a.shard.split("/"))
        if not 1 <= i <= n: sys.exit(f"--shard {a.shard}: i must be 1..N")
        out = a.shard_out or f"shard_{i}_of_{n}.json.gz"
        prior = {}
        if a.shard_in:
            prev = read_shards(a.shard_in); probs = [p_ for p_ in check_shards_rounds(prev, shard_meta(a, a.spec, amp))]
            if probs: sys.exit("--shard-in: " + "; ".join(probs))
            for s_ in prev: prior.update(s_["items"])
        with ThreadPoolExecutor(a.jobs) as ex:
            sp = ShardPool(ex, "shard", i - 1, n, prior=prior); run_checks(amp, _QuietReport(), sp, quick, di, a.only, a.skip, shard=True)
        write_shard(out, dict(shard_meta(a, a.spec, amp), round=1 + (max(s_.get("round", 1) for s_ in read_shards(a.shard_in)) if a.shard_in else 0)), i - 1, n, sp, time.time() - t0)
        print(f"shard {i}/{n}" + (f" (round {1 + max(s_.get('round', 1) for s_ in read_shards(a.shard_in))})" if a.shard_in else "") + f": {sp.stats['computed']} items computed, {sp.stats['replayed']} from earlier rounds ({sp.stats['placeholders']} left to other shards), {time.time() - t0:.0f} s -> {out}"); return
    if a.merge:   # (2026-12-01) the shards' results into the normal report and verdict
        shards = read_shards(a.merge); probs = check_shards_rounds(shards, shard_meta(a, a.spec, amp))
        for p_ in probs: R.check("shards", "merge", False, p_)
        if probs:
            print(f"\n{spec['name']}: {R.fails} failed: the shards cannot be merged"); sys.exit(min(R.fails, 100))
        cache = {}
        for s_ in shards: cache.update(s_["items"])
        with ThreadPoolExecutor(a.jobs) as ex:
            rp = ShardPool(ex, "replay", cache=cache); run_checks(amp, R, rp, quick, di, a.only, a.skip)
        guard_rows(amp, R, [s_.get("guard_log", []) for s_ in shards])
        mute_rows(amp, R, [s_.get("mute_log", []) for s_ in shards])
        print(f"merge of {len(shards)} shard files ({len({s_.get('round', 1) for s_ in shards})} round(s)): {rp.stats['replayed']} items from the shards, {rp.stats['computed']} computed here; shard times "
              + ", ".join(f"r{s_.get('round', 1)}/{s_['shard']}: {s_.get('seconds', 0):.0f} s" for s_ in sorted(shards, key=lambda s_: (s_.get("round", 1), s_["shard"]))))
    else:
        with ThreadPoolExecutor(a.jobs) as pool:
            run_checks(amp, R, pool, quick, di, a.only, a.skip)
        guard_rows(amp, R)
        mute_rows(amp, R)
    print(f"\n{spec['name']}: {R.fails} failed of {len(R.rows)} checks, tier {TIER['name']}, {time.time() - t0:.0f} s")
    if a.json: json.dump({"amp": spec["name"], "tier": TIER["name"], "limits": LIMITS, "results": R.rows}, open(a.json, "w"), indent=1)
    sys.exit(min(R.fails, 100))

if __name__ == "__main__":
    main()
