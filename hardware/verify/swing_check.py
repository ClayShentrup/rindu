#!/usr/bin/env python3
"""swing_check.py: the plug-in's op-amp limits at the bottom of the rails' tolerance (the coordinator's ruling 2026-12-15).

The engine limits two op-amp outputs at the OPA2192's swing on the nominal ±17.75 V rails: G's (the Volume wiper's buffer) and
the pedal's output stage; the power pair's bias divider returns to the negative rail too. At the bottom of the rails' tolerance
(17.58 V: set within 0.05 V, less the regulators' typical drift) the part swings 0.17 V less. hardware/verify/opaudit.py judges
those two outputs against the nominal swing ("modeled"); this is the sound check that goes with it: rindu_cli (RND_RAIL 17.75)
against rindu_cli_railmin (RND_RAIL=17.58), at the op-amp audit's worst settings for G's output (Volume 10, Glass 0, Master 5,
Treble 0, Bass 0, Clip 10, Cut 10, Sag 10; the pedal at 10/10/10 and out) and three other hot ones (Volume 10, Glass 0, the
rest at their defaults: the pedal at 10/10/10, at Drive 10 with Fuzz 0, and out), on four inputs (a lead DI's loudest 6 s at
+0 and +12 dB, a rhythm DI's at +6 dB, a 0 dBFS 82 Hz square). Prints each case's loudness difference and difference R and the
worst. A hardware check: release_gate.sh reports it, and it does not gate the plug-in. Look at it again whenever Glass, Volume,
the Top Boost stage or the pedal change.

    python3 hardware/verify/swing_check.py --dis path/to/the/guitar/DIs
"""
import argparse, os, subprocess, sys, tempfile
import numpy as np, soundfile as sf
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools"))
import perceptual as PM

SR = 48000
A = ["volume=10", "glass=0", "master=5", "treble=0", "bass=0", "clip=10", "cut=10", "sag=10"]
CASES = [("the audit's worst, pedal 10/10/10", A + ["drive=10", "fuzz=10", "level=10"]),
         ("the audit's worst, pedal out", A + ["drive=0"]),
         ("Volume 10 Glass 0, pedal 10/10/10", ["volume=10", "glass=0", "drive=10", "fuzz=10", "level=10"]),
         ("Volume 10 Glass 0, Drive 10 Fuzz 0 Level 10", ["volume=10", "glass=0", "drive=10", "fuzz=0", "level=10"]),
         ("Volume 10 Glass 0, pedal out", ["volume=10", "glass=0", "drive=0"])]


def loudest(path, sec=6):
    x, sr = sf.read(path, always_2d=True); assert sr == SR; x = x[:, 0]; w = sec * SR
    k = int(np.argmax(np.convolve(np.convolve(x ** 2, np.ones(SR // 10), "same"), np.ones(w), "valid"))); return x[k:k + w]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--nominal", default="build/rindu_cli"); ap.add_argument("--railmin", default="build/rindu_cli_railmin")
    ap.add_argument("--dis", required=True, help="the folder holding the-puzzle-remains-lead.wav and shape-of-the-almost-rhythm.wav")
    a = ap.parse_args()
    lead = loudest(os.path.join(a.dis, "the-puzzle-remains-lead.wav")); rhy = loudest(os.path.join(a.dis, "shape-of-the-almost-rhythm.wav"))
    t = np.arange(6 * SR) / SR
    ins = {"lead +0": lead, "lead +12": lead * 10 ** (12 / 20), "rhythm +6": rhy * 10 ** (6 / 20), "square": 0.999 * np.sign(np.sin(2 * np.pi * 82.41 * t))}
    d = tempfile.mkdtemp(prefix="swing_"); files = {}
    for n, y in ins.items():
        files[n] = os.path.join(d, n.replace(" ", "_").replace("+", "p") + ".wav"); sf.write(files[n], y.astype(np.float32), SR, subtype="FLOAT")
    worst_lu, worst_r, at = 0.0, 1.0, ""
    for lab, kn in CASES:
        row = []
        for n, fi in files.items():
            o = []
            for cli in (a.nominal, a.railmin):
                fo = os.path.join(d, "o.wav")
                r = subprocess.run([cli, fi, fo] + kn, env=dict(os.environ, RINDU_CLI_TAIL="0"), check=True, capture_output=True, text=True)
                if ("instrumented build" in r.stderr) != (cli == a.railmin):   # (2.2.0) the railmin renderer says so; the nominal one must not
                    sys.exit(f"{cli}: expected {'an instrumented' if cli == a.railmin else 'the shipped (not instrumented)'} build")
                o.append(sf.read(fo, always_2d=True)[0][:, 0]); os.remove(fo)
            dl = PM.lufs(o[1], SR) - PM.lufs(o[0], SR); R = PM.difference_R(o[0], o[1], SR); peak = float(np.max(np.abs(o[1] - o[0])))
            row.append(f"{n} {dl:+.3f} LU R {R:.5f} (peak sample difference {peak:.2e})")
            if abs(dl) > worst_lu or R < worst_r: at = f"{lab}, {n}"
            worst_lu, worst_r = max(worst_lu, abs(dl)), min(worst_r, R)
        print(f"{lab}: " + "; ".join(row), flush=True)
    for f in files.values(): os.remove(f)
    os.rmdir(d)
    print(f"swing check: rails at 17.58 V against 17.75 V, worst {worst_lu:.3f} LU and difference R {worst_r:.5f} ({at or 'none differ'})")


if __name__ == "__main__":
    main()
