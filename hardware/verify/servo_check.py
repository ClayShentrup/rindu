#!/usr/bin/env python3
"""servo_check.py: V1's source servo (hardware/README.md, step 1), the one op-amp position the plug-in holds fixed.

The servo is an OPA2192 follower of V1's source through 1M into 10u (10 s), its output through 100R into 1000u: the node V1's
220u and Glass's rheostat return to. The plug-in has that node fixed at the source's rest. This checks what the hardware's
servo does instead (the coordinator's ruling 2026-12-15, condition 3, and the filter's checks):

  1. the renders: the hardest sustained playing, a real lead DI's loudest 6 s looped at +12 dB for 30 s, then at +0 dB for 42 s,
     Volume, Master and Clip 10, the pedal at Drive, Fuzz and Level 10 and out, Glass 0 and 10, through rindu_cli_optrack (built
     with RND_OPTRACK=1), which writes V1's source 2000 times a second to the file RND_TAPVS names. The servo's output is that,
     low-passed at 10 s. Reported: its largest move from rest and its room to the rails, where it heads under the +0 playing and
     how soon it is within 1 mV of that, how soon it would be back at rest in silence, and a bound on its level effect: the
     current its move pushes through the 220u into the source (C dm/dt), as if all of it were in the stage's 0.417 mA, through
     gain ~ gm ~ sqrt(Id).
  2. the netlist (rindu.cir.tmpl via verify_rindu.build_net, input shorted): the servo's node let go from 0 (power-on) and from
     the move in 1., with the output filter and without it: the times to within 1 mV and 0.1 mV of rest, any overshoot, and how far
     V1's source moves meanwhile.

    python3 hardware/verify/servo_check.py --cli build/rindu_cli_optrack --di path/to/a-lead-DI.wav
"""
import argparse, os, re, subprocess, sys, tempfile
import numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ngrun   # (2026-12-16) every ngspice run checked: exit status, no errors, reached its end, not zero or constant
import verify_rindu as V

SR = 48000; T12 = 30.0; TAU = 10.0; RAIL = 17.58; C220 = 220e-6; RSRC = 490.0   # R0 390R + the 100R bypass carry the source's DC


def stimulus(di, d):
    x, sr = sf.read(di, always_2d=True); assert sr == SR; x = x[:, 0]
    w = 6 * SR; e = np.convolve(x ** 2, np.ones(SR // 10), "same"); k = int(np.argmax(np.convolve(e, np.ones(w), "valid")))
    lead = x[k:k + w]; y = np.concatenate([np.tile(lead * 10 ** (12 / 20), 5), np.tile(lead, 7)])
    f = os.path.join(d, "in.wav"); sf.write(f, y.astype(np.float32), SR, subtype="FLOAT"); return f, len(y) / SR


def render(cli, fi, dur, glass, pedal, d):
    tp = os.path.join(d, "vs.bin"); fo = os.path.join(d, "o.wav")
    kn = ["volume=10", "master=10", "clip=10", f"glass={glass}"] + (["drive=10", "fuzz=10", "level=10"] if pedal else ["drive=0"])
    r = subprocess.run([cli, fi, fo] + kn, env=dict(os.environ, RND_TAPVS=tp, RINDU_CLI_TAIL="0"), check=True, capture_output=True, text=True)
    if "instrumented build" not in r.stderr: sys.exit(f"{cli}: not an instrumented build: build rindu_cli_optrack (RND_OPTRACK=1)")
    vs = np.fromfile(tp, dtype=np.float64); os.remove(tp); os.remove(fo)
    if not len(vs): sys.exit("the renderer wrote no source tap: build rindu_cli_optrack (RND_OPTRACK=1)")
    return vs, len(vs) / dur


def servo(vs, ft):
    rest = vs[0]; al = 1 - np.exp(-1 / (ft * TAU)); m = np.empty(len(vs)); y = rest
    for i in range(len(vs)): y += al * (vs[i] - y); m[i] = y
    return rest, m


def renders(cli, di):
    d = tempfile.mkdtemp(prefix="servo_"); fi, dur = stimulus(di, d)
    for pedal in (True, False):
        for glass in (0, 10):
            vs, ft = render(cli, fi, dur, glass, pedal, d); rest, m = servo(vs, ft); t = np.arange(len(vs)) / ft
            mv = m - rest; k = int(np.argmax(np.abs(mv))); end12 = mv[int(T12 * ft)]
            eq = np.mean(vs[t > T12 + 6]) - rest; after = t > T12
            far = np.where(np.abs(mv[after] - eq) > 1e-3)[0]; settle = (t[after][far[-1]] - T12) if len(far) else 0.0
            sil = [TAU * np.log(abs(end12) / th) if abs(end12) > th else 0.0 for th in (1e-3, 1e-4)]
            dm = np.abs(np.diff(m)) * ft; Id = rest / RSRC
            bound = max(20 * np.log10(np.sqrt(1 + C220 * np.max(dm[int(s * ft):int((s + 1) * ft)]) / Id)) for s in range(int(T12), int(T12) + 5))
            print(f"pedal {'10/10/10' if pedal else 'out':8s} Glass {glass:2d}: source rest {rest:.4f} V, its mean over the +12 passage "
                  f"{(np.mean(vs[t < T12]) - rest) * 1e3:+.1f} mV; servo's largest move {mv[k] * 1e3:+.1f} mV ({RAIL - np.max(np.abs(m)):.2f} V from "
                  f"a {RAIL} V rail); {end12 * 1e3:+.1f} mV at the passage's end; under the +0 playing it heads to {eq * 1e3:+.1f} mV and is "
                  f"within 1 mV of that {settle:.0f} s on; in silence back within 1 mV of rest in {sil[0]:.0f} s, 0.1 mV in {sil[1]:.0f} s; "
                  f"level bound over the 5 s after {bound:.3f} dB", flush=True)
    os.remove(fi); os.rmdir(d)


NOFILT = ("EBUF ms 0 lp 0 1\n", "RSV ms m 100\n", "CSV m 0 1000u\n")


def unfilter(net):
    for a in NOFILT: assert a in net, a
    return net.replace(NOFILT[1], "").replace(NOFILT[2], "").replace(NOFILT[0], "EBUF m 0 lp 0 1\n")


def spice(net, ctl):
    net = re.sub(r"^AIN .*$", "VIN in 0 DC 0", net, flags=re.M); net = re.sub(r"^\.model insrc .*$", "", net, flags=re.M)
    net = re.sub(r"^\.tran .*$", "", net, flags=re.M); a = net.index(".control"); b = net.index(".endc") + 5
    net = net[:a] + ".control\n" + ctl + "\n.endc" + net[b:]
    d = tempfile.mkdtemp(prefix="servo_sp_"); open(os.path.join(d, "a.cir"), "w").write(net)
    r = ngrun.run("a.cir", d); return d, r


def netlist(kicks):
    for glass, kick in zip((0, 10), kicks):
        base = V.build_net(volume=5, glass=glass)
        for filt in (True, False):
            net = base if filt else unfilter(base)
            d, r = spice(net, "op\nprint v(s1) v(m)\n")
            op = {k: float(x) for k, x in re.findall(r"^v\((\w+)\) = (\S+)$", r.stdout, flags=re.M)}; m0, s0 = op["m"], op["s1"]
            for lab, v0 in (("power-on", 0.0), ("after the passage", m0 + kick)):
                ic = f".ic v(lp)={v0} v(m)={v0}" + (f" v(ms)={v0}" if filt else "")
                d, r = spice(net.replace(".control", ic + "\n.control", 1), "tran 10m 150 0 10m\nwrdata st.txt v(m) v(s1)\n")
                z = np.loadtxt(os.path.join(d, "st.txt")); t, dv, s = z[:, 0], z[:, 1] - m0, z[:, 3]
                def within(th):
                    i = np.where(np.abs(dv) > th)[0]; return t[i[-1]] if len(i) else 0.0
                sg = np.sign(v0 - m0); over = max(0.0, -sg * float(np.min(sg * dv)))
                print(f"netlist Glass {glass:2d}, {'filter' if filt else 'no filter':9s}, {lab:17s}: from {(v0 - m0) * 1e3:+.1f} mV, within 1 mV at "
                      f"{within(1e-3):.1f} s and 0.1 mV at {within(1e-4):.1f} s, overshoot {over * 1e3:.3f} mV, V1's source moves at most "
                      f"{np.max(np.abs(s[t > 0.05] - s0)) * 1e3:.3f} mV", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cli", default="build/rindu_cli_optrack"); ap.add_argument("--di", required=True)
    ap.add_argument("--netlist-only", action="store_true", help="skip the renders (the netlist starts from 46.1 / 33.6 mV)")
    a = ap.parse_args()
    if not a.netlist_only: renders(a.cli, a.di)
    netlist((46.1e-3, 33.6e-3))


if __name__ == "__main__":
    main()
