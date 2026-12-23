"""ac_check: the high-frequency limits. The whole amp's netlist (rindu.cir.tmpl at a setting) in an ngspice AC analysis, small-
signal from the guitar input to the speaker, against the plug-in's engine at its 384 kHz inner rate (white noise at -60 dBFS
through amp(), the response by cross-spectrum), both normalized at 1 kHz; and the netlist again with the J201s' junction
capacitances removed, to show what they do. Every band limit the netlist has must be in the engine (circuit first): this is
the check. Usage: ac_check.py [knob=value ...]. SPDX-License-Identifier: AGPL-3.0-or-later"""
import os, re, sys, subprocess, tempfile, numpy as np
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
import ngrun   # (2026-12-16) every ngspice run checked: exit status, no errors, reached its end, not zero or constant
import verify_rindu as vr, fresh   # (fresh: the stale-binary guard)
FR = np.array([1000, 2000, 5000, 8000, 10000, 12500, 16000, 20000, 25000, 31500, 40000])

def spice(knobs, caps=True):
    net = vr.build_net(**knobs)
    net = re.sub(r"^AIN .*$", "VIN in 0 DC 0 AC 1", net, flags=re.M); net = re.sub(r"^\.model insrc .*$", "", net, flags=re.M)
    if not caps:   # the same J201MX without its junction capacitances (the channel and the gate diodes kept)
        net = net + "\n.subckt J201N d g s\nRd d di 1\nRs s si 1\nJ1 di g si J201NC\nDgs g si J201NGS\nDgd g di J201NGD\n.model J201NC NJF(level=2 Beta=1.304m Vto=-0.5961 Lambda=2.8m Vst=0.051704 Mvst=0 P=2 Q=2 Z=8 Xi=1000 Vbi=0.5 Is=1e-30 N=1 Cgs=0 Cgd=0)\n.model J201NGS D(Is=114.5f N=1 Isr=1.091p Nr=2)\n.model J201NGD D(Is=114.5f N=1 Isr=1.091p Nr=2)\n.ends J201N\n"
        net = re.sub(r"J201MX$", "J201N", net, flags=re.M)
    net = re.sub(r"^\.tran .*$", "", net, flags=re.M)
    a = net.index(".control"); b = net.index(".endc") + 5
    d = tempfile.mkdtemp(); o = os.path.join(d, "ac.txt")
    freqs = " ".join(f"{f}" for f in FR)
    net = net[:a] + f".ac dec 40 500 50k\n.control\nrun\nwrdata ac.txt v(spx)\n.endc" + net[b:]
    open(os.path.join(d, "a.cir"), "w").write(net); r = ngrun.run("a.cir", d)
    if not os.path.exists(o): raise RuntimeError(r.stdout[-800:] + r.stderr[-800:])
    z = np.loadtxt(o); f, re_, im = z[:, 0], z[:, 1], z[:, 2]; g = 20 * np.log10(np.hypot(re_, im))
    return np.interp(FR, f, g) - np.interp(1000, f, g)

def engine(knobs):
    k = dict(volume=3, treble=5, bass=2, body=3, cut=2, master=7, clip=0, glass=0, sag=0); k.update(knobs)
    fs = 384000; n = 1 << 20; x = np.random.default_rng(5).normal(0, 1e-3, n)
    d = tempfile.mkdtemp(); x.astype(np.float64).tofile(os.path.join(d, "in.f64"))
    fresh.require(os.path.join(H, "plugin_nodes")); subprocess.run([os.path.join(H, "plugin_nodes"), os.path.join(d, "in.f64"), os.path.join(d, "pl.f64")] + [str(k[a]) for a in ("volume", "treble", "bass", "body", "cut", "master", "clip", "glass", "sag")], check=True)
    y = np.fromfile(os.path.join(d, "pl.f64")).reshape(-1, 11)[:, 8]
    seg = 1 << 14; win = np.hanning(seg); X = Y = 0
    for i in range(seg, n - seg, seg // 2):   # (the first segment skipped: the start-up)
        a = np.fft.rfft(x[i:i + seg] * win); b = np.fft.rfft(y[i:i + seg] * win); X = X + np.abs(a) ** 2; Y = Y + b * np.conj(a)
    fr = np.fft.rfftfreq(seg, 1 / fs); g = 20 * np.log10(np.abs(Y / X))
    return np.interp(FR, fr, g) - np.interp(1000, fr, g)

if __name__ == "__main__":
    fresh.require(os.path.join(H, "plugin_nodes"))   # (before ngspice runs: a stale engine FAILs, it is never measured)
    knobs = {a: float(b) for a, b in (x.split("=") for x in sys.argv[1:])}
    s, s0, e = spice(knobs), spice(knobs, caps=False), engine(knobs)
    print("speaker re 1 kHz, small signal " + (" ".join(f"{a}={b:g}" for a, b in knobs.items()) or "(base)"))
    print("  Hz       " + " ".join(f"{f:>7.0f}" for f in FR))
    print("  netlist  " + " ".join(f"{v:+7.2f}" for v in s))
    print("  no caps  " + " ".join(f"{v:+7.2f}" for v in s0))
    print("  engine   " + " ".join(f"{v:+7.2f}" for v in e))
    d = e - s; band = FR <= 20000
    print(f"  engine - netlist, worst to 20 kHz: {np.abs(d[band]).max():.2f} dB (at {FR[band][np.argmax(np.abs(d[band]))]} Hz)")
