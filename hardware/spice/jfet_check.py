"""jfet_check: the engine's J201 (jfet_check.cpp, built from source/dsp/JfetKit.h) against ngspice's J201X (j201_ps.lib): the
channel (J201X's level-2 card without its 1-ohm resistors and gate diodes, which the engine models apart) on a grid of
Vgs and Vds, and V1's DC transfer (24 V, 22k / 100R bypassed). Run in hardware/spice.
SPDX-License-Identifier: AGPL-3.0-or-later"""
import subprocess, os, re, tempfile, numpy as np
H = os.path.dirname(os.path.abspath(__file__))
# the channel alone: J201X's inner level-2 card (no 1-ohm Rd/Rs, no gate diodes), as a top-level model
lib = open(os.path.join(H, "j201_ps.lib")).read()
CARD = re.search(r"^\.model J201XC NJF\(.*?\)\s*$", lib, re.M | re.S).group(0).replace("J201XC", "J201CH")
subprocess.run(["clang++", "-std=c++20", "-O2", "jfet_check.cpp", "-o", "jfet_check"], cwd=H, check=True)
op = subprocess.run(["./jfet_check"], cwd=H, capture_output=True, text=True, check=True).stdout; vs = float(op.split()[2])
c = np.loadtxt(os.path.join(H, "jfet_cpp_id.txt")); worst = 0
for vds in np.unique(c[:, 0]):
    sel = c[:, 0] == vds; d = tempfile.mkdtemp(); o = os.path.join(d, "o.txt")
    open(os.path.join(d, "c.cir"), "w").write(f"""* channel check
{CARD}
VD d 0 {vds}
VG g 0 0
J1 d g 0 J201CH
.options gmin=0
.dc VG -1.3 0.5 0.02
.control
run
wrdata {o} -i(VD)
.endc
.end""")
    subprocess.run(["ngspice", "-b", "c.cir"], cwd=d, capture_output=True); s = np.loadtxt(o)
    # ngspice zeroes the current below Vgs - Vto = -10 Vst (7 fA); compare where the channel carries over 1 pA
    big = c[sel, 2] > 1e-12; rel = np.abs(np.interp(c[sel, 1], s[:, 0], s[:, 1]) - c[sel, 2])[big] / c[sel, 2][big]
    worst = max(worst, rel.max()); print(f"Vds {vds:g} V: drain current within {100 * rel.max():.3f}% of ngspice (where over 1 pA)")
d = tempfile.mkdtemp(); o = os.path.join(d, "o.txt")
open(os.path.join(d, "c.cir"), "w").write(f"""* V1 transfer, channel only
{CARD}
VDD dd 0 24
VG g 0 0
J1 d g s J201CH
RD dd d 22k
VS s 0 {vs}
.dc VG -3 1 0.004
.control
run
wrdata {o} v(d)
.endc
.end""")
subprocess.run(["ngspice", "-b", "c.cir"], cwd=d, capture_output=True); s = np.loadtxt(o); cp = np.loadtxt(os.path.join(H, "jfet_cpp.txt"))
dv = np.abs(np.interp(cp[:, 0], s[:, 0], s[:, 1]) - cp[:, 1]).max()
print(f"V1 transfer (Vg -3 .. 1 V): within {1000 * dv:.2f} mV of ngspice over a {np.ptp(cp[:, 1]):.1f} V swing")
print(f"worst relative current difference {worst:.2g}; " + ("PASS" if worst < 1e-6 and dv < 2e-3 else "FAIL") + " (limits 1e-6, and 2 mV: ngspice's own DC tolerances)")
