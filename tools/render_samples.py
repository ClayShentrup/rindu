"""Render docs/samples from docs/samples/permutations.txt: the puzzle-remains lead DI (samples/src, not in the repo; or pass its
path) through rindu_cli, then -18 LUFS (measured on the stereo file) with a transparent lookahead peak limiter (-1.5 dBFS ceiling,
no other compression, so the amp's own dynamics are what you hear), and Opus (128 kbps VBR) encoded straight from the float WAV.
Needs numpy, scipy, soundfile, pyloudnorm and ffmpeg with libopus.

permutations.txt lines are  name|key=value ...  with an optional third field  |group=NAME. Samples in a group share one gain, the
one that puts the group's first sample at -18 LUFS, so a knob that changes level (Sag) is heard doing it. Each grouped sample's
intended offset from -18 is written to docs/samples/levels.json, which tools/check_samples.py reads.

Every name starts with what the setting measurably is, and the script refuses to run if a name disagrees. It measures distortion
of a 196 Hz tone at medium picking level (0.1) with the cab and effects off: under 5% is Clean, 5-15% Edge of breakup, 15-30%
Crunch, over 30% Heavy crunch. `render_samples.py --check-labels` runs only that check (no DI needed; CI runs it).

Usage: render_samples.py [DI.wav] [--only 06,07,...]  (--only: just those sample numbers; a grouped sample also renders the rest of
its group so they share the gain)"""
import numpy as np, soundfile as sf, subprocess, os, sys, tempfile, json
from scipy.ndimage import minimum_filter1d
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T = tempfile.mkdtemp()
args = sys.argv[1:]; ONLY = None
if "--only" in args: i = args.index("--only"); ONLY = set(args[i + 1].split(",")); del args[i:i + 2]
CLI = os.path.join(R, "build", "rindu_cli")
AMP_ONLY = ["cab=0", "chorus=0", "echo=0", "reverb=0", "swell=0"]   # the pedal stays in: it is part of what a setting measures

def medium_thd(knobs, f=196.0, a=0.1):
    t = np.arange(2 * 48000) / 48000
    sf.write(f"{T}/s.wav", (a * np.sin(2 * np.pi * f * t) * np.minimum(1, t / 0.02)).astype(np.float32), 48000, subtype="FLOAT")
    subprocess.run([CLI, f"{T}/s.wav", f"{T}/s_out.wav"] + knobs.split() + AMP_ONLY, check=True)
    y, _ = sf.read(f"{T}/s_out.wav"); y = y[28800:76800, 0]; y = y - y.mean()
    Y = np.abs(np.fft.rfft(y * np.blackman(len(y)))) ** 2; fr = np.fft.rfftfreq(len(y), 1 / 48000)
    H = [Y[np.abs(fr - k * f) < 5].sum() for k in range(1, 60)]; return 100 * np.sqrt(sum(H[1:]) / H[0])

def character(knobs):
    d = medium_thd(knobs)
    return ("clean" if d < 5 else "edge of breakup" if d < 15 else "crunch" if d < 30 else "heavy crunch"), d

def check_labels():
    bad = 0
    for l in open(f"{R}/docs/samples/permutations.txt"):
        if not l.strip(): continue
        name, knobs = l.rstrip("\n").split("|")[:2]; c, d = character(knobs)
        head = name[3:].split(" - ")[0].lower()
        ok = head.startswith(c) and not (c == "crunch" and head.startswith("heavy crunch"))
        bad += not ok; print(f"{'PASS' if ok else 'FAIL'}  {name[:60]}: measures {c} ({d:.1f}% at medium picking)")
    return bad

if "--check-labels" in args: sys.exit(check_labels())
if check_labels(): sys.exit("a sample's name disagrees with what it measures; rename it first")
import pyloudnorm as pl
DI = args[0] if args else f"{R}/samples/src/puzzle_lead_cut.wav"

def limit(y, sr, ceil_db=-1.5, look=0.003, rel=0.05):   # lookahead peak limiter: gain = min over the window of ceiling/|x|, smoothed
    ceil = 10 ** (ceil_db / 20); a = np.abs(y).max(1); need = np.minimum(1, ceil / np.maximum(a, 1e-12))
    g = minimum_filter1d(need, size=2 * int(look * sr) + 1); k = np.exp(-1 / (rel * sr)); s = 1.0; out = np.empty_like(g)
    for i in range(len(g)):
        s = g[i] if g[i] < s else k * s + (1 - k) * g[i]; out[i] = s
    return y * out[:, None]

lines = [l.rstrip("\n").split("|") for l in open(f"{R}/docs/samples/permutations.txt") if l.strip()]
groups = {}
for f in lines:
    if len(f) > 2 and f[2].startswith("group="): groups.setdefault(f[2][6:], []).append(f[0])
want = {f[0] for f in lines if not ONLY or f[0].split()[0] in ONLY}
for g, members in groups.items():
    if want & set(members): want |= set(members)
lp = f"{R}/docs/samples/levels.json"; levels = json.load(open(lp)) if os.path.exists(lp) else {}
gain = {}
for f in lines:
    name, knobs = f[0], f[1]; grp = f[2][6:] if len(f) > 2 and f[2].startswith("group=") else None
    if name not in want: continue
    subprocess.run([CLI, DI, f"{T}/r.wav"] + knobs.split(), check=True)
    y, sr = sf.read(f"{T}/r.wav"); meter = pl.Meter(sr)
    env = np.abs(y).max(1); last = np.where(env > 10 ** (-50 / 20) * env.max())[0][-1]   # keep the effects' tail down to -50 dB
    y = y[:last + int(0.3 * sr)]
    L = meter.integrated_loudness(y); g = -18 - L if grp is None else gain.setdefault(grp, -18 - L)
    y = limit(y * 10 ** (g / 20), sr); Lf = meter.integrated_loudness(y)
    key = name.split()[0]
    if grp is None: levels.pop(key, None)
    else: levels[key] = round(Lf + 18, 1)
    sf.write(f"{T}/u.wav", y.astype(np.float32), sr, subtype="FLOAT")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", f"{T}/u.wav", "-c:a", "libopus", "-b:a", "128k", "-vbr", "on",
                    "-compression_level", "10", "-application", "audio", f"{R}/docs/samples/{name}.opus"], check=True)
    print(f"{name}: {Lf:.1f} LUFS" + (f" (group {grp})" if grp else ""))
json.dump(dict(sorted(levels.items())), open(lp, "w"), indent=1)
