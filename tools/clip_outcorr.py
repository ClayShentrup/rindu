#!/usr/bin/env python3
"""Clip's output-makeup correction by Master (source/dsp/RinduClipTables.h kClipOutCorrDb), measured.

(2.2, the lead's ruling 2026-11-30) Clip's loudness makeup sits in the output path, after the power section (Rindu.h clipO):
ahead of the power stage it lifted Clip's compressed soft notes into a breaking-up power stage (Volume 10, Master 10: soft
picks 3.4 dB dirtier at Clip 5 than at Clip 0). After it, the makeup solved at the calibration's Master (7) no longer fits
other Masters: the power stage compresses Clip 0's hotter level more than Clip's held-back one (Torn chime, Master 9: the four
DIs' mean +0.65 LU at Clip 5; Volume 8, Master 4: -0.31). So the controller reads Master too and scales the output makeup by
this correction: at each of MASTERS, each Volume unit and Clip column, the dB that brings the four DIs' mean loudness
(clip_calibrate.loud: each one's loudest 8 s) back to Clip 0's at that Master. Between the Masters a C1 Hermite law (Rindu.h
clipOutCorr: the secants' harmonic means as slopes, flat at both ends; held below the first and above the last).

  clip_outcorr.py --cli build/rindu_cli [--jobs N] [--out source/dsp/RinduClipTables.h]   (the renderer must take cal_b/cal_g/
  cal_m, which bypass the correction, and clip_calibrate.py's tables must already be in the header)
"""
import argparse, json, os, re, sys
import numpy as np
from concurrent.futures import ProcessPoolExecutor

H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(H, "..")
sys.path.insert(0, H)
import amp_sanity as A
import clip_calibrate as CC

MASTERS = [4.0, 7.0, 9.0, 10.0]

def tables():   # gang B, the drive and the makeup [Volume unit][column], and the columns
    cols, B, G, M = CC.read_header(); return B, G, M, cols

def cell(args):
    mi, v, cli = args
    spec = json.load(open(os.path.join(ROOT, "tests/sanity/rindu.json"))); amp = A.Amp(spec, cli)
    B, G, M, cols = tables(); base = {"volume": CC.knob(float(v)), "master": MASTERS[mi]}
    L0 = CC.loud(amp, base); out = []
    for c in range(len(cols)):
        if cols[c] == 0 and B[v][c] == 0 and G[v][c] == 0 and M[v][c] == 0: out.append(0.0); continue   # (transparent: nothing to correct)
        l = CC.loud(amp, dict(base, clip=max(cols[c], 0.05), cal_b=B[v][c], cal_g=G[v][c], cal_m=M[v][c]))
        out.append(-float(np.mean(l - L0)))
    print(f"master {MASTERS[mi]:g} volume {v}: " + " ".join(f"{x:+.2f}" for x in out), flush=True)
    return (mi, v), out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--cli", default=os.path.join(ROOT, "build/rindu_cli")); ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--out", default=os.path.join(ROOT, "source/dsp/RinduClipTables.h"))
    a = ap.parse_args()
    with ProcessPoolExecutor(a.jobs) as pp: res = dict(pp.map(cell, [(mi, v, a.cli) for mi in range(len(MASTERS)) for v in range(11)]))
    json.dump({f"{MASTERS[k[0]]:g}/{k[1]}": v for k, v in res.items()}, open(a.out + ".outcorr.json", "w"), indent=1)
    nc = len(tables()[3])
    def tab(mi): return "{" + ",\n        ".join("{" + ", ".join(f"{res[(mi, v)][c]:.2f}" for c in range(nc)) + "}" for v in range(11)) + "}"
    src = open(a.out).read()
    if "kClipOutCorrDb" in src: src = src[:src.index("    // the output makeup's correction by Master")]
    src += ("    // the output makeup's correction by Master (tools/clip_outcorr.py): [Master kClipOutM][Volume unit][Clip column], dB\n"
            f"    static constexpr double kClipOutM[{len(MASTERS)}] = {{{', '.join(f'{m:g}' for m in MASTERS)}}};\n"
            f"    static constexpr double kClipOutCorrDb[{len(MASTERS)}][11][kClipNC] = {{" + ",\n        ".join(tab(mi) for mi in range(len(MASTERS))) + "};\n")
    open(a.out, "w").write(src); print("wrote", a.out)

if __name__ == "__main__": main()
