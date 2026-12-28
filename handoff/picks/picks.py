#!/usr/bin/env python3
"""picks.py: does a harder pick come out quieter? One setting, a bank of picks, -12..+12 dB in 2 dB steps.

  python3 picks.py --repo REPO --bin ./pk_new --knobs "volume=8 master=10 glass=10 treble=10 bass=10 drive=10 fuzz=10 clip=5"
      --synthetic   the 12 synthetic picks, each at all four speaker outputs (without it: 16 picks, each at one output)
      --turned      every pick times -1
Both runs (without and with --synthetic) are needed before a setting counts as passed.

The rule: along the steps, the loudness (ISO 532-1, time-varying, free field; 80 and 100 dB SPL) in each window after the onset
(0-20 ms, 20-100 ms, the rest) may fall at most .7 phon under the highest value at any softer step. A fall in level (dB) of up to
.3 needs only that; a larger one must also stay within .15 dB of the same amp with its slow capacitors held (needs the study
engine: ../study). Outputs: the speaker terminals and three fixed filters of them (Cab, Mic classic, Mic SM57), outputs.npy.
Needs numpy, scipy, soundfile (libsndfile 1.1 or newer, for Opus) and mosqito 1.2.1. One thread, 3 to 5 minutes a run."""
import os
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"): os.environ[k] = "1"
import sys, json, struct, subprocess, tempfile, argparse, numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__)); SR = 48000; LAG = 34   # 24 samples of look-ahead and about 10 of filters
OUTS = ["terminals", "Cab", "Mic classic", "Mic SM57"]; WIN = [(0, .02), (.02, .1), (.1, 9)]; WN = ("0-20", "20-100", "held"); LV = list(range(-12, 13, 2))

def bank(repo):
    """[(name, samples, onset)]: 12 synthetic picks from the suite's own generator, the recorded ones cut from the repo's published recordings"""
    sys.dont_write_bytecode = True; sys.path.insert(0, os.path.join(repo, "tools")); import amp_sanity as A
    A.ALIAS_MUSIC_DIS = ["/nonexistent/%d.wav" % i for i in range(4)]
    x, ons = A.onset_stimulus(False); out = [(n, np.array(x[max(0, o - SR):o + int(.52 * SR)]), min(o, SR)) for n, o in ons]
    J = json.load(open(HERE + "/picks.json")); rec = {}
    for name, i in J["onsets"].items():
        r = name.rsplit(" ", 2)[0]
        if r not in rec:
            y, fs = sf.read(os.path.join(repo, "docs/play/recordings", r + ".opus"), dtype="float64"); assert fs == SR; rec[r] = y.mean(1) if y.ndim == 2 else y
        s = rec[r][i - SR:i + SR // 2].copy(); f = SR // 100; s[:f] *= np.linspace(0, 1, f); s[-f:] *= np.linspace(1, 0, f)
        s = np.r_[np.zeros(28800), s, np.zeros(28800)]; o = 28800 + SR - 240; out.append((name, s[o - SR:o + int(.52 * SR)], SR))
    return out
def drop(L):
    m = np.maximum.accumulate(L, -1); return L - np.concatenate([L[..., :1], m[..., :-1]], -1)

def main():
    a = argparse.ArgumentParser(); a.add_argument("--repo", required=True); a.add_argument("--bin", required=True); a.add_argument("--knobs", required=True)
    a.add_argument("--synthetic", action="store_true"); a.add_argument("--turned", action="store_true"); a.add_argument("--gain", type=float, default=0); a = a.parse_args()
    J = json.load(open(HERE + "/picks.json")); O = {n: 0 for n in J["synthetic"]} if a.synthetic else J["outputs"]
    P = [p for p in bank(a.repo) if p[0] in O]; assert len(P) == len(O), "a pick is missing"
    if a.turned: P = [(n, -w, o) for n, w, o in P]
    T = tempfile.mkdtemp(prefix="picks_"); segs = [np.r_[w, np.zeros(LAG + 200)].astype(np.float32) for _, w, _ in P]
    with open(T + "/bank", "wb") as f:
        f.write(struct.pack("i", len(P)))
        for s, (_, _, o) in zip(segs, P): f.write(struct.pack("ii", len(s), o)); f.write(s.tobytes())
    base = dict(drive=10, fuzz=10, level=5, clip=0, sag=0); base.update(q.split("=") for q in a.knobs.split()); line = ";" + ",".join("%g" % (g + a.gain) for g in LV) + ";" + " ".join(f"{k}={v}" for k, v in base.items()) + "\n"
    r = subprocess.run([a.bin, T + "/bank"], input=line.encode(), stdout=subprocess.PIPE, check=True).stdout; r = np.frombuffer(r, np.float32).astype(float); Y = []; q = 0
    for s in segs: Y.append(r[q:q + len(s) * len(LV)].reshape(len(LV), len(s))); q += len(s) * len(LV)
    assert q == len(r), "the pick tool wrote another length"
    F = np.load(HERE + "/outputs.npy")
    def outs(y):
        n = y.shape[-1]; N = 1 << int(np.ceil(np.log2(n + F.shape[1]))); Z = np.fft.rfft(y, N); return [y] + [np.fft.irfft(Z * np.fft.rfft(f, N), N)[..., :n] for f in F]
    Q = [outs(y) for y in Y]; ref = [max(np.std(q[j][:, o + LAG + 960:o + LAG + 4800], axis=-1).max() for q, (_, _, o) in zip(Q, P)) for j in range(4)]
    hop = 57600; W = []; low = []; lev = 0
    for oi in (range(4) if a.synthetic else (None,)):
        S = np.zeros(hop * (len(P) * len(LV) + 1) + 24000, np.float32); pos = {}; n = 0
        for q, (p, w, o) in zip(Q, P):
            j = O[p] if oi is None else oi; y = q[j] / ref[j]; Lp = min(y.shape[-1] - LAG - 200 - o, 24960); pre = min(o, 4800); pos[p] = []
            d = []
            for u, v in WIN: i0, i1 = o + LAG + int(u * SR), min(o + LAG + int(v * SR), y.shape[-1] - 200); d.append(10 * np.log10(np.mean(y[:, i0:i1] ** 2, -1) + 1e-20))
            lev = min(lev, drop(np.array(d)).min())
            for g in range(len(LV)): s = 24000 + n * hop; c = y[g, o - pre:o + LAG + Lp]; S[s - pre:s - pre + len(c)] += c; pos[p].append([s + LAG, Lp]); n += 1
        json.dump(pos, open(T + "/pos.json", "w")); sf.write(T + "/o.wav", S, SR, subtype="FLOAT")
        if os.path.exists(T + "/out.json"): os.remove(T + "/out.json")
        subprocess.run([sys.executable, HERE + "/phonfast.py", T + "/out.json", T + "/o.wav"], check=True, capture_output=True, env={**os.environ, "POS": T + "/pos.json"})
        for key, v in json.load(open(T + "/out.json"))["o"].items():
            spl, nm = key.split("|", 1); q = drop(np.array(v)); i = np.unravel_index(q.argmin(), q.shape); peak = 1.6 * np.abs(next(w for n_, w, _ in P if n_ == nm)).max()
            W.append((float(q.min()), nm, WN[i[0]], LV[i[1]], spl, OUTS[O[nm] if oi is None else oi])); low += [(peak * 10 ** ((LV[j] + a.gain) / 20), LV[j] + a.gain, nm) for j in np.flatnonzero(q.min(0) < -.7)]
    W.sort(); w = W[0]; bad = {}
    for q in W:
        if q[0] < -.7 and q[1] not in bad: bad[q[1]] = q[0]
    print(f"{a.knobs}{' SYNTHETIC' if a.synthetic else ''}{' TURNED' if a.turned else ''} | {'PASS' if w[0] >= -.7 else 'FAIL'} {w[0]:+.2f} phon ({w[1]}, {w[5]}, {w[2]} ms, {w[3]:+d} dB, {w[4]} dB SPL) | over .7: {len(bad)} of {len(P)}: "
          f"{', '.join(f'{n} {v:+.2f}' for n, v in bad.items())} | from {f'{min(low)[0]:.2f} V at the input ({min(low)[1]:+.0f} dB, {min(low)[2]})' if low else 'none'} | largest fall in level {lev:+.2f} dB")
if __name__ == "__main__": main()
