"""jfet_check: the engine's J201 (jfet_check.cpp, built from source/dsp/JfetKit.h) against ngspice's J201MX (j201_ps.lib): the
channel (J201X's level-2 card without its 1-ohm resistors and gate diodes, which the engine models apart) on a grid of
Vgs and Vds, and V1's DC transfer (24 V, 22k / 100R bypassed). Run in hardware/spice.
SPDX-License-Identifier: AGPL-3.0-or-later"""
import subprocess, os, re, tempfile, numpy as np
H = os.path.dirname(os.path.abspath(__file__))
# the channel alone: J201X's inner level-2 card (no 1-ohm Rd/Rs, no gate diodes), as a top-level model
lib = open(os.path.join(H, "j201_ps.lib")).read()
CARD = re.search(r"^\.model J201MXC NJF\(.*?\)\s*$", lib, re.M | re.S).group(0).replace("J201MXC", "J201CH")
subprocess.run(["clang++", "-std=c++20", "-O2", "jfet_check.cpp", "-o", "jfet_check"], cwd=H, check=True)
op = subprocess.run(["./jfet_check"], cwd=H, capture_output=True, text=True, check=True).stdout; vs = float(op.split()[2])
c = np.loadtxt(os.path.join(H, "jfet_cpp_id.txt")); worst = wabs = 0; IDSS = 0.4763e-3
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
    # (the engine runs Rootstock's fast path: within 4.5e-7 of the exact model above 0.1% of IDSS, 1.5e-6 of IDSS anywhere)
    ref = np.interp(c[sel, 1], s[:, 0], s[:, 1]); big = c[sel, 2] > 0.001 * IDSS
    rel = np.abs(ref - c[sel, 2])[big] / c[sel, 2][big]; ab = np.abs(ref - c[sel, 2]).max() / IDSS
    worst = max(worst, rel.max()); wabs = max(wabs, ab)
    print(f"Vds {vds:g} V: drain current within {rel.max():.2g} of ngspice above 0.1% of IDSS, {ab:.2g} of IDSS anywhere")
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
ok = worst < 1e-6 and wabs < 3e-6 and dv < 2e-3
print(f"worst {worst:.2g} relative, {wabs:.2g} of IDSS absolute; " + ("PASS" if ok else "FAIL") + " (limits 1e-6 and 3e-6, Rootstock's fast-path bounds with a margin; the transfer within 2 mV, ngspice's own DC tolerances)")
