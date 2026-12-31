"""pedal_hiss.py: the hiss at the speaker with the pedal in, over Fuzz and Drive (2.2.1), in ngspice.

.noise of the pedal's netlist (drive.cir.tmpl) at its output, through the amp's netlist (rindu.cir.tmpl, .ac from its input to the speaker), plus
the amp's own noise as opnoise.py counts it. Counted in the pedal: every resistor and J201 (thermal, shot, flicker, as the cards have
them), and each op-amp's voltage noise (OPA2192, 5.5 nV/rtHz at 1 kHz with its 1/f, opnoise.py's figures) times its stage's noise gain;
the blend pot's own resistance. Not counted: the summer's resistors (no values recorded), supply noise.
Input: shorted, and with a pickup (8.2k + 4.4 H in series, 470 pF to ground: a typical humbucker with cable, a stated typical, not a
measured pickup). 20 Hz-20 kHz, A-weighted. "playing" is a 220 Hz tone at -24 dBFS (0.10 V peak) through the plug-in at the same setting,
compression included, placed on the netlist's scale by the small-signal gain at 220 Hz: how far the hiss sits under a note.

    pedal_hiss.py [--cli build/rindu_cli] [volume=3 master=7 ...]"""
import argparse, os, re, subprocess, sys, tempfile
import numpy as np
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H); sys.path.insert(0, os.path.join(H, "..", "..", "tools"))
import opnoise as N, verify_drive as VD, verify_rindu as V, ngrun
import amp_sanity as A
P = N.PARTS["OPA2192"]

def pedal(net, blend, kod, ksh, kfz, pickup):
    """(f, output noise PSD, complex gain) of the pedal at its output"""
    src = "VIN src 0 DC 0 AC 1\nRPU src pu 8.2k\nLPU pu in 4.4\nCPU in 0 470p" if pickup else "VIN in 0 DC 0 AC 1"
    net = re.sub(r"^AIN .*$", src, net, flags=re.M); net = re.sub(r"^\.model insrc .*$", "", net, flags=re.M); net = re.sub(r"^\.tran .*$", "", net, flags=re.M)
    f = np.geomspace(20, 20e3, 121); en = P["w"]; q = N.KT4
    # each op-amp's noise gain (2.2.0's fuzz inverters are written as unity sources: noise gain 2)
    new = "EINV2" in net; pot = np.sqrt(q * 100e3 * blend * (1 - blend))
    ng = [("EINV", 3.0 if new else 2.0), ("ESB", 1.0), ("EOUT", kfz)]
    if new: ng.append(("EINV2", 1.316))
    ng += [(e, 1.0) for e in ("EGA", "EGB") if f"\n{e} " in net]   # (2.2.2) the overdrive's gate buffers
    ebl = np.sqrt(en ** 2 * (1 + ((1 - blend) * kod * (2 + ksh) / kfz) ** 2 + (0 if new else (2 * blend) ** 2)) + pot ** 2)
    for el, g in ng: net = N.add_noise(net, el, en * g)
    net = N.add_noise(net, "EBL", ebl)
    a = net.index(".control"); b = net.index(".endc") + 5
    net = net[:a] + ".control\nac dec 40 20 20k\nwrdata ac.txt v(out)\nnoise v(out) VIN dec 40 20 20k\nsetplot noise1\nwrdata nz.txt onoise_spectrum\n.endc" + net[b:]
    d = tempfile.mkdtemp(prefix="pedhiss_"); open(os.path.join(d, "a.cir"), "w").write(net); ngrun.run("a.cir", d)
    z = np.loadtxt(os.path.join(d, "ac.txt")); n = np.loadtxt(os.path.join(d, "nz.txt")); return n[:, 0], n[:, 1] ** 2, np.hypot(z[:, 1], z[:, 2])

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--cli", default=os.path.join(H, "..", "..", "build", "rindu_cli")); ap.add_argument("knobs", nargs="*")
    a = ap.parse_args(); kn = dict(volume=3, treble=7, bass=2, body=3, cut=2, master=7, clip=0, glass=2, sag=0); kn.update({k: float(v) for k, v in (x.split("=") for x in a.knobs)})
    net = V.build_net(**kn); f, own = N.count(net, "2.2", "OPA2192", 0.15 * 0.75, N.subs(net)); own = sum(v for k, v in own.items() if k != "LM3886 (max)")
    d = N.run(net, "ac dec 40 20 20k\nwrdata ac.txt v(spx)\n"); z = np.loadtxt(os.path.join(d, "ac.txt")); g2 = z[:, 1] ** 2 + z[:, 2] ** 2
    sr = 48000; t = np.arange(int(0.4 * sr)) / sr; amp = A.Amp(__import__("json").load(open(os.path.join(H, "..", "..", "tests", "sanity", "rindu.json"))), a.cli)
    def tone(dr, fz, l): y = amp.render((10 ** (l / 20) * np.sin(2 * np.pi * 220 * t)).astype(np.float32), dict(kn, drive=dr, fuzz=fz, level=5), cab=False); return 10 * np.log10(np.mean(y[-sr // 5:] ** 2))
    print("knobs " + " ".join(f"{k}={v:g}" for k, v in kn.items()) + f"; the amp alone, input shorted: {N.a_db(f, own):.1f} dBV(A)")
    for dr in (2, 4.7, 8, 10):
        ref = {}
        for fz in (0, 5, 10):
            x = V.clamp(V.knob_map("drive", dr) / 10, 0, 1) if hasattr(V, "clamp") else VD.clamp(VD.knob_map("drive", dr) / 10, 0, 1)
            kfz = 4.0 * 10 ** (VD.law11(VD.FZMAKE, x) / 20); ar = VD.aRef(x); ksh = (1 - ar) * (1e6 / (115e3 + 1e6)) / ar; kod = VD.odMake(x) * VD.stopGain(x) * VD.BUFTRIM; out = []
            for pk in (False, True):
                fp, psd, gp = pedal(VD.build_net(dr, fz, 5, 1.0), fz / 10, kod, ksh, kfz, pk); assert np.allclose(fp, f)
                h = N.a_db(f, psd * g2 + own)
                if not pk:   # the note on the netlist's scale: 0.1 V peak at 220 Hz times the small-signal gain, less the engine's compression
                    g220 = 10 * np.log10(np.interp(220, f, gp ** 2 * g2)); lin = 20 * np.log10(1.6 * 10 ** (-24 / 20) / np.sqrt(2)) + g220
                    play = lin + (tone(dr, fz, -24) - tone(dr, fz, -60) - 36)
                out += [h]; ref.setdefault(pk, h)
            print(f"drive {dr:<4} fuzz {fz:<3}: hiss {out[0]:6.1f} dBV(A) shorted ({out[0] - ref[False]:+5.1f} re Fuzz 0), {out[1]:6.1f} with the pickup ({out[1] - ref[True]:+5.1f}); a -24 dBFS note "
                  f"{play:6.1f} dBV, {play - out[0]:.1f} dB over the hiss shorted, {play - out[1]:.1f} with the pickup", flush=True)

if __name__ == "__main__":
    main()
