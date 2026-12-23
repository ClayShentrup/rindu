"""loop_gain: the Glass loop's gain and its margins, small-signal, from the netlist in ngspice (Middlebrook's voltage
injection at the phase inverter's second-gate drive, whose input is ideal: the loop gain is exactly -V(gfb) / V(gfbx), the
return over the injected side). Usage: loop_gain.py [knob=value ...]. SPDX-License-Identifier: AGPL-3.0-or-later"""
import os, re, sys, subprocess, tempfile, numpy as np
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
import ngrun   # (2026-12-16) every ngspice run checked: exit status, no errors, reached its end, not zero or constant
import verify_rindu as vr
knobs = {a: float(b) for a, b in (x.split("=") for x in sys.argv[1:])}
net = vr.build_net(**knobs)
net = re.sub(r"^AIN .*$", "VIN in 0 DC 0", net, flags=re.M); net = re.sub(r"^\.model insrc .*$", "", net, flags=re.M)
assert "EG2 g2 b4g gfb 0" in net
net = net.replace("EG2 g2 b4g gfb 0", "VINJ gfbx gfb DC 0 AC 1\nEG2 g2 b4g gfbx 0")
net = re.sub(r"^\.tran .*$", "", net, flags=re.M); a = net.index(".control"); b = net.index(".endc") + 5
net = net[:a] + ".ac dec 50 0.1 200k\n.control\nrun\nwrdata lg.txt v(gfb) v(gfbx)\n.endc" + net[b:]
d = tempfile.mkdtemp(); open(os.path.join(d, "a.cir"), "w").write(net); r = ngrun.run("a.cir", d)
z = np.loadtxt(os.path.join(d, "lg.txt")); f = z[:, 0]; ret = z[:, 1] + 1j * z[:, 2]; inj = z[:, 4] + 1j * z[:, 5]; T = -ret / inj
mag = 20 * np.log10(np.abs(T)); ph = np.degrees(np.angle(T))
print("Glass loop gain, " + (" ".join(f"{a}={b:g}" for a, b in knobs.items()) or "base") + f": peak |T| {mag.max():+.1f} dB at {f[np.argmax(mag)]:.3g} Hz")
x = np.flatnonzero(np.diff(np.sign(mag)) != 0)
for i in x: print(f"  |T| crosses 0 dB at {f[i]:.3g} Hz: phase {ph[i]:+.0f} deg, phase margin {180 - abs(ph[i]):.0f} deg")
if not len(x): print("  |T| stays under 0 dB: no crossover, unconditionally stable")
for fx in (1, 3, 10, 30, 100, 1000, 10000):
    i = np.argmin(abs(f - fx)); print(f"  {fx:>6} Hz: |T| {mag[i]:+6.1f} dB, phase {ph[i]:+5.0f} deg")
