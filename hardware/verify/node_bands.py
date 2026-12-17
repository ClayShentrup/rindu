"""node_bands: where the plug-in's large-signal behavior departs from the netlist. The puzzle lead DI (18 s on, 0.6 s, as
spice_null plays it, at 384 kHz) through the netlist in ngspice and through the engine's amp() (plugin_nodes), and per probed
node the residual in each third octave after that band's own least-squares gain and delay (what no linear filter explains).
Usage: node_bands.py [knob=value ...]. SPDX-License-Identifier: AGPL-3.0-or-later"""
import os, sys, subprocess, tempfile, numpy as np, soundfile as sf
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import fresh   # (the stale-binary guard)
import ngrun   # (2026-12-16) every ngspice run checked: exit status, no errors, reached its end, not zero or constant
from scipy.signal import resample_poly
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
import verify_rindu as vr
knobs = {a: float(b) for a, b in (x.split("=") for x in sys.argv[1:])}
k = dict(volume=3, treble=5, bass=2, body=3, cut=2, master=7, clip=0, glass=0, sag=0); k.update(knobs)
x, sr = sf.read(os.path.join(H, "..", "..", "tests", "reference", "signals", "the-puzzle-remains-lead.flac"))
x = x[int(18 * sr):int(18.6 * sr)]; x = resample_poly(x, 8, 1) if sr == 48000 else resample_poly(x, 384000, sr)
x *= 1.6   # dBFS to the guitar's volts (Params::inputVolts)
pre = np.zeros(int(0.15 * vr.FS)); u = np.concatenate([pre, x]); tv = np.arange(len(u)) / vr.FS
d = tempfile.mkdtemp(); ngrun.table(os.path.join(d, "in.pwl"), tv, u); u.astype(np.float64).tofile(os.path.join(d, "in.f64"))
open(os.path.join(d, "r.cir"), "w").write(vr.build_net(**k, tend=len(u) / vr.FS))
sv = ngrun.tran("r.cir", d, timeout=20000)[:, 1::2]
fresh.require(os.path.join(H, "plugin_nodes")); subprocess.run([os.path.join(H, "plugin_nodes"), os.path.join(d, "in.f64"), os.path.join(d, "pl.f64")] + [str(k[a]) for a in ("volume", "treble", "bass", "body", "cut", "master", "clip", "glass", "sag")], check=True)
pl = np.fromfile(os.path.join(d, "pl.f64")).reshape(-1, 11); n = min(len(sv), len(pl)); sv, pl = sv[:n], pl[:n]
nodes = {"V1 drain": (sv[:, 0], pl[:, 0]), "follower": (sv[:, 1], pl[:, 1]), "stack out": (sv[:, 3], pl[:, 3]), "PI d1": (sv[:, 4], pl[:, 4]),
         "power stage": (sv[:, 6] - sv[:, 7], pl[:, 6]), "speaker": (sv[:, 9], pl[:, 8])}
cs = 1000 * 2.0 ** (np.arange(-12, 13) / 3); a0 = int(0.2 * vr.FS)
print("residual per third octave after its own gain and delay (dB re the band), " + " ".join(f"{a}={b:g}" for a, b in knobs.items()))
print(f"{'node':14s}" + "".join(f"{c:>7.0f}" for c in cs))
for nm, (s, p) in nodes.items():
    s = s[a0:] - s[a0:].mean(); p = p[a0:] - p[a0:].mean(); N = len(s); S = np.fft.rfft(s); P = np.fft.rfft(p); f = np.fft.rfftfreq(N, 1 / vr.FS); row = []
    ref = max((np.abs(S[(f >= c / 2 ** (1 / 6)) & (f < c * 2 ** (1 / 6))]) ** 2).sum() for c in cs)
    for c in cs:
        m = (f >= c / 2 ** (1 / 6)) & (f < c * 2 ** (1 / 6)); Sb, Pb = S[m], P[m]; e = (np.abs(Sb) ** 2).sum()
        if e < ref * 1e-3: row.append("     ."); continue
        best = 0
        for dl in np.linspace(-4, 4, 161):   # a delay (samples) and a complex gain per band
            Q = Pb * np.exp(-2j * np.pi * f[m] * dl / vr.FS); g = (Sb * np.conj(Q)).sum() / (np.abs(Q) ** 2).sum()
            r = (np.abs(Sb - g * Q) ** 2).sum() / e; best = r if dl == -4 else min(best, r)
        row.append(f"{10 * np.log10(best + 1e-30):7.0f}")
    print(f"{nm:14s}" + "".join(row), flush=True)
