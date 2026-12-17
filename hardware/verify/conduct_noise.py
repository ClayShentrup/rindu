"""conduct_noise (2026-12-16): the strings' return's noise while the strings conduct: Glass 10, Clip 10 (Volume 7, Master 7),
the strings held conducting by a DC current into X at five biases across their working range; .noise at the operating point there.
Noise at X and at the speaker (A-weighted, real speaker volts: the model's x 3.125), the return's contributions listed (its inverter,
its follower, its four resistors), against the signal that bias stands for: a sine at X whose peak is X's DC there, carried to the
speaker by the netlist's own X -> speaker gain at 1 kHz. Uses opnoise and verify_rindu unchanged. Run: python3 hardware/verify/conduct_noise.py"""
import os, re, sys, numpy as np
sys.argv = ["x"]; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import opnoise as O, verify_rindu as V
SCALE = 20 * np.log10(3.125)
RET_R = ("RBI", "RBF", "RCW1", "RCW2")

def at_x(net):   # the same netlist, observed at X instead of the speaker
    return net.replace("v(spx)", "v(x)")

def psd(net, node):
    d = O.run(net, f"noise v({node}) VIN {O.GRID}\nsetplot noise1\nwrdata nz.txt onoise_spectrum\n"); z = np.loadtxt(os.path.join(d, "nz.txt")); return z[:, 0], z[:, 1] ** 2

def h2(net, node):
    net = re.sub(r"^AIN .*$", "VIN in 0 DC 0", net, flags=re.M)
    d = O.run(net, f"ac {O.GRID}\nwrdata ac.txt v({node})\n"); z = np.loadtxt(os.path.join(d, "ac.txt")); return z[:, 0], z[:, 1] ** 2 + z[:, 2] ** 2

def op(net):
    d = O.run(net, "op\nprint v(x) v(xr) i(VHOLDM)\n"); return d

P = O.PARTS["OPA2192"]
for ihold in (0.01e-3, 0.02e-3, 0.06e-3, 0.2e-3, 0.6e-3):   # from just past the knee to the strings' working top
    net = V.build_net(volume=7, glass=10, clip=10, master=7)
    net = net.replace("\nRCLX x 0 1Meg", f"\nRCLX x 0 1Meg\nIHOLD 0 xh DC {ihold}\nVHOLDM xh x DC 0")   # the hold current into X, metered
    pn = O.prep(net, "2.2", "OPA2192")
    # the operating point: X, the return, and the strings' current (the hold current less what the 1M and the buffer input take)
    dd = O.run(pn, "op\nwrdata op.txt v(x) v(xr) v(xro)\n"); z = np.loadtxt(os.path.join(dd, "op.txt")); vx, vxr, vxro = z[1], z[3], z[5]
    istr = ihold - vx / 1e6
    res = {}
    for node in ("x", "spx"):
        f, p0 = psd(pn, node)
        nl = pn
        for r in RET_R: nl = O.noiseless_r(nl, r)
        f1, p0nl = psd(nl, node)
        en2 = P["w"] ** 2 * (1 + P["fc"] / f)
        _, hb = h2(pn.replace("\nEBOOT 0 xro nb 0 1e6", "\nEBOOT 0 xro nb nbq 1e6\nVAC_BOOT nbq 0 DC 0 AC 1"), node)
        _, hf = h2(O.series_ac(pn, "ERET"), node)
        parts = {"netlist (resistors, JFETs, the strings' diodes, noise-only sources)": p0, "return resistors (RBI, RBF, RCW1-2)": p0 - p0nl,
                 "return inverter (OPA2192)": hb * en2, "return follower (OPA2192)": hf * en2}
        if node == "spx":   # the counted op-amp positions and the rest, as the audit counts them
            fa, out = O.count(net, "2.2", "OPA2192", 0.15 * 0.75, O.subs(net))
            tot = O.total(fa, out)
        else:
            tot = O.a_db(f, p0 + hb * en2 + hf * en2)
        res[node] = (f, parts, tot)
    # X -> speaker at 1 kHz: a unit AC current into X, the ratio of the speaker's to X's response
    n2 = re.sub(r"^AIN .*$", "VIN in 0 DC 0", pn, flags=re.M).replace("\nIHOLD 0 xh DC", "\nIHOLD 0 xh AC 1 DC")
    d2 = O.run(n2, "ac lin 1 1000 1000\nwrdata g.txt v(spx) v(x)\n"); g = np.loadtxt(os.path.join(d2, "g.txt"))
    gx = abs(complex(g[1], g[2]) / complex(g[4], g[5]))
    sig_x = 20 * np.log10(abs(vx) / np.sqrt(2)); sig_spk = sig_x + 20 * np.log10(gx) + SCALE
    fx, px, tx = res["x"]; fs, ps, ts = res["spx"]; ts_real = ts + SCALE
    print(f"hold {ihold * 1e3:.2f} mA: X {vx:+.3f} V, R {vxr:+.3f} V (inverter out {vxro:+.3f} V), the strings {istr * 1e3:.3f} mA; X -> speaker {20 * np.log10(gx):+.2f} dB at 1 kHz")
    print(f"   signal that bias stands for (a sine peaking at X's level): X {sig_x:+.1f} dBV, speaker {sig_spk:+.1f} dBV (real)")
    print(f"   noise at X {tx:+.1f} dBV(A): " + ", ".join(f"{k} {O.a_db(fx, v):+.1f}" for k, v in px.items() if np.trapezoid(v, fx) > 0))
    print(f"   noise at the speaker {ts_real:+.1f} dBV(A) real (the audit's full count); its return terms: " + ", ".join(f"{k} {O.a_db(fs, v) + SCALE:+.1f}" for k, v in ps.items() if k.startswith('return') and np.trapezoid(v, fs) > 0))
    ret = 10 * np.log10(sum(np.trapezoid(v * O.aw(fs) ** 2, fs) for k, v in ps.items() if k.startswith("return"))) + SCALE
    # the condition (the coordinator's ruling 2026-12-16) is on the return's own noise; the total is the amp's ordinary hiss, which the idle
    # audit judges and which conduction only lowers (shown, not judged here)
    print(f"   the return under the signal: {sig_spk - ret:.1f} dB  {'PASS (>= 60 dB)' if sig_spk - ret >= 60 else 'FAIL (under 60 dB)'}; "
          f"total signal to noise (shown, not judged): at X {sig_x - tx:.1f} dB, at the speaker {sig_spk - ts_real:.1f} dB", flush=True)
