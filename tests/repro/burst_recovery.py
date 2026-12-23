"""burst recovery (the UH-20 power section's finding, 2026-12-13, run on Rindu): an 8x-hot pluck burst, then silence; the output
must come back to rest. A copy of UH-20's burst_repro.py for rindu_cli (wav in, stereo float out), over the hot corners.
python3 tests/repro/burst_recovery.py [build/rindu_cli]
stimulus: 0.5 s of zeros (the rest), then 5 Karplus-Strong plucks (82.41, 220, 329.63, 493.88, 659.26 Hz, 60 ms apart, seeded), 1 s,
peak 4.0, then 3 s of zeros (4.5 s), 48 kHz; the effects off (their tails would trip it honestly)
verdict, each channel: the last 0.5 s (4.0-4.5 s) against the rest before the burst (0.25-0.5 s): FAIL if its AC rms > 1e-4 or its
mean moved > 1e-2. Corners: Volume and Master 8, 9, 10 (each with each), Sag 0 and 10, Clip 0 and 10."""
import sys, os, subprocess, tempfile, itertools, numpy as np, soundfile as sf
SR = 48000
def plucks(seconds, peak):
    n = int(seconds * SR); y = np.zeros(n); r = 12345
    for k, f0 in enumerate((82.41, 220.0, 329.63, 493.88, 659.26)):
        start = int(k * 0.06 * SR); L = int(round(SR / f0)); buf = np.zeros(L)
        for j in range(L): r = (r * 1664525 + 1013904223) & 0xffffffff; buf[j] = ((r >> 8) / 16777216.0 - 0.5)
        p = 0
        for i in range(start, n):
            q = (p + 1) % L; v = buf[p]; buf[p] = 0.4985 * (buf[p] + buf[q]); p = q; y[i] += v
    return (y / np.abs(y).max() * peak).astype(np.float32)
cli = sys.argv[1] if len(sys.argv) > 1 else "build/rindu_cli"
x = np.zeros(int(4.5 * SR), np.float32); x[SR // 2:SR // 2 + SR] = plucks(1.0, 4.0)
d = tempfile.mkdtemp(); fi, fo = os.path.join(d, "in.wav"), os.path.join(d, "out.wav"); sf.write(fi, x, SR, subtype="FLOAT")
fx_off = ["chorus=0", "echo=0", "reverb=0", "swell=0"]
n_fail = 0; w_ac = (0.0, ""); w_mv = (0.0, "")
for vol, mas, sag, clip in itertools.product((8, 9, 10), (8, 9, 10), (0, 10), (0, 10)):
    args = [f"volume={vol}", f"master={mas}", f"sag={sag}", f"clip={clip}"] + fx_off
    subprocess.run([cli, fi, fo] + args, check=True, capture_output=True, env=dict(os.environ, RINDU_CLI_TAIL="0"))
    o, _ = sf.read(fo); o = np.atleast_2d(o.T).T
    for c in range(o.shape[1]):
        rest = o[SR // 4:SR // 2, c].mean(); y = o[int(4.0 * SR):int(4.5 * SR), c]; ac, mv = float(y.std()), float(y.mean() - rest)
        bad = ac > 1e-4 or abs(mv) > 1e-2; n_fail += bad
        at = " ".join(args[:4]) + f" ch{c + 1}"
        if ac > w_ac[0]: w_ac = (ac, at)
        if abs(mv) > abs(w_mv[0]): w_mv = (mv, at)
        if bad: print(f"FAIL  ch{c + 1} tail AC rms {ac:.3g}  mean moved {mv:+.4g} (rest {rest:+.4g})  ({' '.join(args[:4])})")
print(f"burst recovery: {n_fail} FAIL of {3 * 3 * 2 * 2 * 2} (36 corners x 2 channels); worst tail AC rms {w_ac[0]:.3g} at {w_ac[1]} (limit 1e-4), worst mean moved {w_mv[0]:+.3g} at {w_mv[1]} (limit 1e-2)")
sys.exit(1 if n_fail else 0)
