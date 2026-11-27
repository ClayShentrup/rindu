"""Render docs/samples from docs/samples/permutations.txt: the puzzle-remains lead DI (samples/src, not in the repo) through
kintsugi_cli, trimmed, -18 LUFS, Ogg Vorbis (oggenc -q 5, VBR ~160 kbps, past where listeners can tell it from the original).
Needs numpy, soundfile, pyloudnorm and oggenc (brew install vorbis-tools)."""
import numpy as np, soundfile as sf, pyloudnorm as pl, subprocess, os, glob
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T = f"{R}/samples/tmp"; os.makedirs(T, exist_ok=True)
CLI = f"{R}/build/kintsugi_cli"
for line in open(f"{R}/docs/samples/permutations.txt"):
    name, args = line.rstrip("\n").split("|")
    subprocess.run([CLI, f"{R}/samples/src/puzzle_lead_cut.wav", f"{T}/r.wav"] + args.split(), check=True)
    x, sr = sf.read(f"{T}/r.wav")
    env = np.abs(x).max(1); last = np.where(env > 10 ** (-66 / 20))[0][-1]; x = x[:last + int(0.3 * sr)]
    y = x * 10 ** ((-18 - pl.Meter(sr).integrated_loudness(x)) / 20)
    if np.abs(y).max() > 0.89: y *= 0.89 / np.abs(y).max()
    sf.write(f"{T}/u.wav", y.astype(np.float32), sr, subtype="FLOAT")
    subprocess.run(["oggenc", "-Q", "-q", "5", "-o", f"{R}/docs/samples/{name}.ogg", f"{T}/u.wav"], check=True)
    print(name)
