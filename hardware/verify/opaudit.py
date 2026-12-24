#!/usr/bin/env python3
"""opaudit.py: every op-amp position's largest excursion against the bought part's guaranteed limits on the rails it runs from.

The plug-in has no op-amp swing limits (G's buffer aside), so the hardware must follow wherever the circuit goes: each position's
common-mode input must stay inside its part's guaranteed input range, and its output inside its guaranteed swing into its load,
on the rails at the bottom of their tolerance (+/-17.75 V set within 0.05 V, less the LM317/LM337's typical drift over
temperature, 0.7% (TI SLVS044, typical only): 17.58 V). This renders a search through
rindu_cli_optrack (the renderer built with RND_OPTRACK=1: every position's input and output, min and max, in volts, read at the
engine's own nodes, never at a tap) and prints the table: units are volts, absolute (positions referenced to the power pair's 4 V
bias have it added), with the setting that reached each extreme.

    python3 hardware/verify/opaudit.py --cli build/rindu_cli_optrack [--quick]

Two outputs are limited in the engine itself, at the part's swing on the nominal rails (G's, kGSwing, and the pedal's output
stage, kPedalSwing): they are judged against that (the model can't exceed the part), and the difference the tolerance's bottom
makes there is a sound check, hardware/verify/swing_check.py.

The search: a 2^(8-4) resolution-IV fraction of Volume 5/10, Glass, Master 5/10, Treble, Bass, Clip, Cut and Sag at 0/10, and the
all-low and all-high corners; the pedal out, Drive 10 with Fuzz 10, 5 and 0 at Level 10, and Drive 5 Fuzz 5 Level 5; the
inputs: a real guitar DI (the lead, its loudest 6 s) at +0 and +12 dB, a 0 dBFS 82 Hz square and a 0 dBFS 40 Hz-10 kHz sweep.
--quick runs the corners only. A hardware check: release_gate.sh reports it, and it does not gate the plug-in.

Parts (2.2.0, the coordinator's ruling 2026-12-15): OPA2192 everywhere, the input buffer included, every op-amp in the amp and
the pedal on one rail pair, +/-17.75 V. OPA2192 (SBOS620E): input (V-) - 0.1 to (V+) + 0.1 V; output within 110 mV of a rail
into 10k and 500 mV into 2k (between: 300 mV is taken for loads of 2-10k). G's wiper is the one position whose input passes its range, by ruling: its input
diode conducts at the hardest settings (hardware/README.md, G), so it is reported and not judged.
"""
import argparse, itertools, os, re, subprocess, sys, tempfile
import numpy as np, soundfile as sf
from multiprocessing import Pool

RAIL = 17.58   # the bottom of the rails' tolerance
NOMINAL = 17.75   # the rails' set-point: where the engine's modeled swings (kGSwing, kPedalSwing) are taken
SR = 48000
# index: (position, what is read, part, "in" or "out", the stage's reference (V, added), the output's headroom from the rail (V))
POS = {
    0: ("input buffer", "in = out (the amp's input), into the pad (8.13k)", "OPA2192", "both", 0.0, 0.3),
    1: ("volume buffer", "in: V1's drain less its rest (via CB1)", "OPA2192", "in", 0.0, None),
    2: ("volume buffer", "out: x 1.066 x Glass's gang A, into 5.1k + 5n", "OPA2192", "out", 0.0, 0.3),
    3: ("G (the wiper's buffer)", "in: the Volume wiper", "OPA2192", "wiper", 0.0, None),
    4: ("G (the wiper's buffer)", "out, into the 10k stopper", "OPA2192", "modeled", 0.0, 0.11),
    5: ("Clip-in buffer", "in = out (after 100n into 3.947M), into 1u + 22k", "OPA2192", "both", 0.0, 0.11),
    6: ("stack buffer", "in = out (node X), into the stack", "OPA2192", "both", 0.0, 0.3),
    7: ("master stage", "in: after Master and the 0.28 divider", "OPA2192", "in", 0.0, None),
    8: ("master stage", "out: x Glass's gang B, into 0.53u + 100k", "OPA2192", "out", 0.0, 0.11),
    9: ("Glass buffer", "in: the feedback divider's node", "OPA2192", "in", 0.0, None),
    10: ("Glass buffer", "out: the PI's second gate less 4 V", "OPA2192", "out", 4.0, 0.11),
    11: ("PI stage A", "out (x 0.6, inverting; its input sits at 4 V), into 7.32k", "OPA2192", "out", 4.0, 0.3),
    12: ("PI stage B", "out (x 0.6, inverting; its input sits at 4 V), into 7.32k", "OPA2192", "out", 4.0, 0.3),
    13: ("Cut buffer A", "in = out (the Cut node, on the pair's bias), into 4.7k + 0.39u", "OPA2192", "both", 4.0, 0.3),
    14: ("Cut buffer B", "in = out (the Cut node, on the pair's bias), into 4.7k + 0.39u", "OPA2192", "both", 4.0, 0.3),
    15: ("bias follower", "in = out (113k / 127k / 698k from the rail and -17.75 V), into two 100k leaks", "OPA2192", "both", 0.0, 0.11),
    16: ("Sag rectifier", "out (5 V per amp of the power amp's current)", "OPA2192", "out", 0.0, 0.3),
    17: ("pedal: overdrive's bass buffer", "in = out (the overdrive's output after its 1u)", "OPA2192", "both", 0.0, 0.3),
    18: ("pedal: overdrive's summer", "out (before the Drive gang's divide)", "OPA2192", "out", 0.0, 0.3),
    19: ("pedal: fuzz inverter", "out: x -3.32 (332k over 100k after 10n; its inputs sit at 0 V)", "OPA2192", "out", 0.0, 0.11),
    20: ("pedal: fuzz re-inverter", "out (x -0.2, 20k over 100k)", "OPA2192", "out", 0.0, 0.11),
    24: ("pedal: blend follower", "in = out (the blend pot's wiper), DC-coupled into the Level track (100k)", "OPA2192", "both", 0.0, 0.11),
    21: ("pedal: output stage", "in: Level's wiper (the blend follower DC-coupled into the 100k track)", "OPA2192", "in", 0.0, None),
    22: ("pedal: output stage", "out (x the fuzz makeup), into the amp's input buffer", "OPA2192", "modeled", 0.0, 0.11),
    25: ("strings' return: inverter", "out: -kG x node X through its 72 kHz pole (2026-12-16, the bootstrap; Glass above 3), into "
         "100k || 22p and the Clip module's 10k; its inputs sit at 0 V (inverting)", "OPA2192", "out", 0.0, 0.3),
    26: ("strings' return: follower", "in = out (the Clip module's wiper, wC x the inverter's output), into the strings", "OPA2192", "both", 0.0, 0.3),
}
IN_RANGE = {"OPA2192": (-RAIL - 0.1, RAIL + 0.1)}
F = ["volume", "glass", "master", "treble", "bass", "clip", "cut", "sag"]; LO = [5, 0, 5, 0, 0, 0, 0, 0]; HI = [10] * 8
PED = {"off": ["drive=0"], "D10 F10 L10": ["drive=10", "fuzz=10", "level=10"], "D10 F5 L10": ["drive=10", "fuzz=5", "level=10"],
       "D10 F0 L10": ["drive=10", "fuzz=0", "level=10"], "D5 F5 L5": ["drive=5", "fuzz=5", "level=5"]}


def design(quick):
    rows = [[0] * 8, [1] * 8]
    if not quick:
        rows += [[a, b, c, d, b ^ c ^ d, a ^ c ^ d, a ^ b ^ c, a ^ b ^ d] for a, b, c, d in itertools.product((0, 1), repeat=4)]
    return [{F[i]: (HI[i] if r[i] else LO[i]) for i in range(8)} for r in rows]


def inputs(di, d):
    """the four inputs, written as float WAVs in d"""
    out = {}
    x, sr = sf.read(di, always_2d=True); assert sr == SR; x = x[:, 0]
    w = 6 * SR; e = np.convolve(x ** 2, np.ones(SR // 10), "same"); k = int(np.argmax(np.convolve(e, np.ones(w), "valid")))
    lead = x[k:k + w]
    for g in (0, 12): out[f"lead +{g} dB"] = lead * 10 ** (g / 20)
    t = np.arange(6 * SR) / SR
    out["0 dBFS 82 Hz square"] = np.sign(np.sin(2 * np.pi * 82.41 * t)) * 0.999
    ph = 2 * np.pi * 40 * 6 / np.log(250) * (np.exp(np.log(250) * t / 6) - 1); out["0 dBFS sweep"] = 0.999 * np.sin(ph)
    files = {}
    for k_, v in out.items():
        f = os.path.join(d, re.sub(r"\W+", "_", k_) + ".wav"); sf.write(f, v.astype(np.float32), SR, subtype="FLOAT"); files[k_] = f
    return files


def one(a):
    cli, knobs, ped, name, fi = a
    fo = tempfile.mktemp(suffix=".wav")
    r = subprocess.run([cli, fi, fo] + [f"{k}={v}" for k, v in knobs.items()] + PED[ped], capture_output=True, text=True, check=True)
    os.remove(fo)
    if "instrumented build" not in r.stderr: sys.exit(f"{cli}: not an instrumented build: build rindu_cli_optrack (RND_OPTRACK=1)")
    t = {int(m.group(1)): (float(m.group(2)), float(m.group(3))) for m in re.finditer(r"^optrack (\d+) (\S+) (\S+)$", r.stderr, flags=re.M)}
    if not t: sys.exit("the renderer printed no optrack lines: build rindu_cli_optrack (RND_OPTRACK=1)")
    return (knobs, ped, name), t


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cli", default="build/rindu_cli_optrack"); ap.add_argument("--di", required=True, help="a real guitar DI (the lead)")
    ap.add_argument("--quick", action="store_true"); ap.add_argument("--jobs", type=int, default=2)
    a = ap.parse_args()
    d = tempfile.mkdtemp(prefix="opaudit_"); ins = inputs(a.di, d)
    jobs = [(a.cli, k, p, n, f) for k in design(a.quick) for p in PED for n, f in ins.items()]
    worst = {}
    with Pool(a.jobs) as pool:
        for (k, p, n), t in pool.imap_unordered(one, jobs):
            for i, (lo, hi) in t.items():
                w = worst.setdefault(i, dict(lo=1e9, hi=-1e9))
                if lo < w["lo"]: w["lo"], w["lo_at"] = lo, (k, p, n)
                if hi > w["hi"]: w["hi"], w["hi_at"] = hi, (k, p, n)
    for f in ins.values(): os.remove(f)
    os.rmdir(d)
    fails = 0
    print(f"op-amp audit: {len(jobs)} renders; volts, absolute; rails +/-{RAIL} V (the bottom of +/-17.75 V set within 0.05 V, less the regulators' typical drift)")
    print(f"{'position':34s} {'read':62s} {'part':8s} {'min':>8s} {'max':>8s}  limit        margin  verdict")
    for i in sorted(POS):
        if i not in worst: continue
        nm, what, part, kind, ref, head = POS[i]; lo, hi = worst[i]["lo"] + ref, worst[i]["hi"] + ref
        lims = []
        if kind in ("in", "both", "wiper"): lims.append(IN_RANGE[part])
        if kind in ("out", "both"): lims.append((-RAIL + head, RAIL - head))
        if kind == "modeled": lims.append((-NOMINAL + head, NOMINAL - head))   # the engine limits here at the part's swing on the nominal rails
        llo, lhi = max(l[0] for l in lims), min(l[1] for l in lims); margin = min(lo - llo, lhi - hi)
        verdict = "reported (ruled: the input diode conducts)" if kind == "wiper" else ("PASS" if margin >= -1e-6 else "FAIL")
        if kind == "modeled" and verdict == "PASS": verdict = f"PASS (modeled: the engine limits at {NOMINAL - head:.2f} V; at the tolerance bottom the part limits {NOMINAL - RAIL:.2f} V lower)"
        fails += verdict == "FAIL"
        print(f"{nm:34s} {what:62s} {part:8s} {lo:+8.3f} {hi:+8.3f}  {llo:+.2f}..{lhi:+.2f}  {margin:+6.2f}  {verdict}")
        for side in ("lo", "hi"):
            k, p, n = worst[i][side + "_at"]
            print(f"{'':34s}   {'lowest' if side == 'lo' else 'highest'} at " + " ".join(f"{a_}={b}" for a_, b in k.items()) + f", pedal {p}, {n}")
    if 27 in worst:   # (2026-12-16) the strings' return follower's output current: the strings' own current (it feeds them directly)
        lo, hi = worst[27]["lo"], worst[27]["hi"]; peak = max(-lo, hi); lim = (RAIL - 0.5) / 2e3
        # TI SBOS620E, Electrical Characteristics (VS = +/-18 V): the output swings within 500 mV of each rail into RLOAD = 2 kOhm (at most),
        # so its guaranteed current at that swing is (rail - 0.5 V) / 2k; short-circuit current +/-65 mA (typical)
        ok = peak <= lim; fails += not ok
        print(f"{'strings return: follower, current':34s} {'out: the strings current (mA), against the sheet: 500 mV from the rail into 2k':62s} {'OPA2192':8s} "
              f"{1e3 * lo:+8.3f} {1e3 * hi:+8.3f}  +/-{1e3 * lim:.2f} mA  {1e3 * (lim - peak):+6.2f}  {'PASS' if ok else 'FAIL'} (short-circuit +/-65 mA typical)")
    print(f"op-amp audit: {'every position inside its part' if not fails else f'{fails} position(s) outside their part'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
