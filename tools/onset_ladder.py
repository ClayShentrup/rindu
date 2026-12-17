#!/usr/bin/env python3
"""onset_ladder.py: input-stage blocking. Does the amp get quieter the harder it is picked?

A gate that conducts on a hard pick and charges a coupling capacitor shifts its stage's bias for that network's time
constant: for 30-60 ms after the pick the amp then gets quieter the harder it is hit (UH-20, 2026-12-14: up to 6 dB lost on
picks 5-6 dB hotter than normal). This renders the sanity suite's onset stimulus (its 24 picks, amp_sanity.onset_stimulus)
at 0 to +12 dB in 1 dB steps and measures the output's rms 30-60 ms after each pick (latency-aligned on the 0 dB render).
Per pick: the steepest fall between neighbouring levels (dB per dB) and the loss from the curve's maximum to +12 dB.

    python3 tools/onset_ladder.py --cli build/rindu_cli                    the four settings below, judged
    python3 tools/onset_ladder.py --cli build/rindu_cli --knobs volume=10 master=2 [--windows]
    python3 tools/onset_ladder.py --refs DIR TAG [TAG ...]                 captures rendered as DIR/onset_<tag>_g+N.wav

--windows also reads 5-25, 60-100, 150-300 and 300-500 ms: a bias shift decays with its network, a steady squash doesn't.
--stim WAV --onsets JSON take a saved stimulus (a list of [name, sample]) instead of building it (which needs the DIs).

Limits (the coordinator's rule for every amp, 2026-12-15): the slope limit is the references' lowest slope less 0.1 dB per dB,
the loss limit their largest loss plus 0.5 dB. The working figures are -0.267 dB/dB and 1.69 dB (the captures' figures as
measured for Hanwell, at Sag 0). Beside them, Rindu's own Astra captures (astra5, and astra3ts/4ts/5ts with a TS808 in front,
rendered through TONEX offline at the same levels) give -0.073 (astra3ts) and 0.28 dB at 30-60 ms, so -0.173 / 0.78 by the same
rule; the working figures are the ruled ones. The ladder is judged at Sag 0 (Sag has its own checks: its droop is meant to
take level on a hard pick).

The division (the coordinator's item-4 ruling, 2026-12-15, carried through the same day): this ladder judges the amp's own input
stage against the amp's own limits, so every setting here runs with the pedal out. A pedal-on setting is judged against captures
that were fed the pedal, which is tools/pedal_ladder.py's job; the one setting this ladder had with the pedal on (everything hot,
Drive, Fuzz and Level 10: PEDAL_ON_GIVEN_UP) is that ladder's cell "Fuzz 10, amp hot, Level 10, Clip 10", and release_gate.sh
asserts by name that the pedal ladder's region still holds it (pedal_ladder.py --covers-onset), so it can't fall between the two.
"""
import argparse, json, os, shutil, subprocess, sys, tempfile
import numpy as np, soundfile as sf

SR = 48000
LEVELS = list(range(0, 13))
SETTINGS = [("defaults", []), ("Volume 10, Master 2", ["volume=10", "master=2"]), ("Volume 1, Master 10", ["volume=1", "master=10"]),
            ("everything hot, pedal out", ["volume=10", "master=10", "glass=10", "clip=10", "sag=0", "drive=0", "treble=10", "bass=10"])]
# the setting this ladder gave up (the item-4 ruling, 2026-12-15, carried through on 2026-12-15): everything hot with the pedal at
# Drive, Fuzz and Level 10. A pedal-on setting is judged against captures fed the pedal, so it is tools/pedal_ladder.py's cell
# "Fuzz 10, amp hot, Level 10, Clip 10"; release_gate.sh fails unless pedal_ladder.py --covers-onset finds it in that region
PEDAL_ON_GIVEN_UP = ("everything hot, pedal on", ["volume=10", "master=10", "glass=10", "clip=10", "sag=0", "drive=10", "fuzz=10", "level=10",
                                                  "treble=10", "bass=10"])
WINDOWS = [(0.005, 0.025), (0.03, 0.06), (0.06, 0.1), (0.15, 0.3), (0.3, 0.5)]


def stimulus(a):
    if a.stim:
        x, sr = sf.read(a.stim); assert sr == SR
        return (x if x.ndim == 1 else x[:, 0]), [tuple(o) for o in json.load(open(a.onsets))]
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import amp_sanity
    x, ons = amp_sanity.onset_stimulus(False)
    if amp_sanity.ONSET_MISSING: print(f"(DIs not found, their picks left out: {', '.join(amp_sanity.ONSET_MISSING)})")
    return x, ons


def lag_of(x, y):
    m = min(len(x), len(y)); cc = np.fft.irfft(np.fft.rfft(y[:m], 2 * m) * np.conj(np.fft.rfft(x[:m], 2 * m)), 2 * m)
    w = int(0.01 * SR); l = int(np.argmax(np.abs(np.r_[cc[:w], cc[-w:]]))); return l if l < w else l - 2 * w


def measure(x, ons, Y, w0=0.03, w1=0.06):
    lag = lag_of(x, Y[0]); rows = []
    for nm, o in ons:
        a, b = o + lag + int(w0 * SR), o + lag + int(w1 * SR)
        L = np.array([10 * np.log10(np.mean(Y[g][a:b] ** 2) + 1e-30) for g in LEVELS]); s = np.diff(L); k = int(np.argmin(s))
        rows.append(dict(pick=nm, slope=float(s[k]), at=LEVELS[k + 1], loss=float(L.max() - L[-1]), L=[round(float(v), 3) for v in L]))
    return lag, rows


ALIASES = {"hall": "reverb", "hallmix": "reverb", "delaymix": "echo", "delayms": "time", "feedback": "repeats", "trim": "output"}


def check_applied(stderr, knobs):
    """(2026-12-14, the coordinator's guard) the renderer's "applied:" line must hold every knob asked for, at its value: a knob
    list that reached it as one word (an unsplit shell variable) rendered at the first knob alone, silently"""
    line = next((l for l in stderr.decode("utf-8", "replace").splitlines() if l.startswith("applied:")), None)
    if line is None: sys.exit("the renderer printed no 'applied:' line: can't confirm the settings it rendered")
    got = dict(kv.split("=", 1) for kv in line.split()[1:])
    for kv in knobs:
        if kv.split("=", 1)[0] in ("block", "pedal_tap", "smooth", "clip_strings", "stereo_in"): continue
        k, v = kv.split("=", 1); k = ALIASES.get(k, k)
        if k not in got or abs(float(got[k]) - float(v)) > 1e-9: sys.exit(f"asked {kv}, the renderer applied {k}={got.get(k)}: {line}")
    return line


def render(cli, x, knobs):
    d = tempfile.mkdtemp(prefix="onset_ladder_"); Y = {}
    try:
        for g in LEVELS:
            fi, fo = os.path.join(d, "in.wav"), os.path.join(d, "out.wav")
            sf.write(fi, (x * 10 ** (g / 20)).astype(np.float32), SR, subtype="FLOAT")
            pr = subprocess.run([cli, fi, fo] + knobs, check=True, capture_output=True)
            applied = check_applied(pr.stderr, knobs)
            if g == 0: print(f"      ({applied})", flush=True)
            y, _ = sf.read(fo); Y[g] = y[:, 0] if y.ndim == 2 else y
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return Y


def report(name, x, ons, Y, a):
    lag, rows = measure(x, ons, Y); ws = min(rows, key=lambda r: r["slope"]); wl = max(rows, key=lambda r: r["loss"])
    ok = ws["slope"] >= a.slope_limit and wl["loss"] <= a.loss_limit
    print(f"{'PASS' if ok else 'FAIL'}  {name}: steepest {ws['slope']:+.3f} dB/dB ({ws['pick']}, at {ws['at']:+d} dB; limit {a.slope_limit:+.3f}), "
          f"worst loss {wl['loss']:.2f} dB ({wl['pick']}; limit {a.loss_limit:.1f}) (lag {lag})", flush=True)
    for r in sorted(rows, key=lambda r: r["slope"])[:3]: print(f"      {r['pick']:36s} slope {r['slope']:+.3f} at {r['at']:+d}, loss {r['loss']:.2f}")
    if a.windows:
        for w0, w1 in WINDOWS:
            _, rw = measure(x, ons, Y, w0, w1); wl = max(rw, key=lambda r: r["loss"])
            print(f"      {int(w0 * 1000):3d}-{int(w1 * 1000):3d} ms: worst loss {wl['loss']:.2f} dB ({wl['pick']}), steepest {min(r['slope'] for r in rw):+.3f}")
    return ok, rows


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cli"); ap.add_argument("--knobs", nargs="*"); ap.add_argument("--refs", nargs="+", metavar=("DIR", "TAG"))
    ap.add_argument("--stim"); ap.add_argument("--onsets"); ap.add_argument("--windows", action="store_true"); ap.add_argument("--json")
    ap.add_argument("--slope-limit", type=float, default=-0.267); ap.add_argument("--loss-limit", type=float, default=1.69)
    a = ap.parse_args()
    x, ons = stimulus(a); out = {}; fails = 0
    if a.refs:
        for tag in a.refs[1:]:
            Y = {}
            for g in LEVELS:
                y, _ = sf.read(os.path.join(a.refs[0], f"onset_{tag}_g{g:+d}.wav")); Y[g] = y.mean(1) if y.ndim == 2 else y
            ok, out[tag] = report(tag, x, ons, Y, a); fails += not ok
    else:
        if not a.cli: ap.error("--cli or --refs")
        for name, kn in ([(" ".join(a.knobs), a.knobs)] if a.knobs is not None else SETTINGS):
            ok, out[name] = report(name, x, ons, render(a.cli, x, kn), a); fails += not ok
    if a.json: json.dump(out, open(a.json, "w"), indent=1)   # (the applied settings are printed per setting above)
    print(f"onset ladder: {'all PASS' if not fails else f'{fails} FAILED'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
