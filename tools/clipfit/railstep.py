"""(builder 11, the lead's check) the Sag loop's step response in the NETLIST: a steady 196 Hz tone (amplitude A, 1.5 s, then 0.8 s of
silence) at the failing pump_fx context's amp settings (Volume 6.41, Treble 3.6, Cut 2.7, Glass 0, Master 10, Sag 10), the rail (vsg)
and the speaker's 20 ms rms through ngspice, for a list of adjust-node capacitors / sense bleed resistors (patched into a copy of the
template). Overshoot: the rail's lowest point under the steady tone against where it settles (its mean over 1.2-1.5 s); the speaker's
level rise after its minimum.
  railstep.py [A] CADJ:RENV ...   e.g. railstep.py 0.1 1u:100k 22u:100k 22u:470k"""
import sys, os, subprocess, tempfile, numpy as np
H = os.path.expanduser("~/rindu-v22/hardware/verify"); sys.path.insert(0, H)
import verify_rindu as VR
FS = 384000.0
def main():
    args = sys.argv[1:]; A = float(args.pop(0)) if args and ":" not in args[0] else 0.1
    T1, T2 = 1.5, 2.3; t = np.arange(int(T2 * 48000)) / 48000.0
    u = A * np.sin(2 * np.pi * 196 * t) * np.minimum(1, t / 0.005) * (t < T1)
    tmpl0 = open(os.path.join(VR.SP, "rindu.cir.tmpl")).read()
    for ar in args:
        cadj, renv = ar.split(":")
        d = tempfile.mkdtemp(prefix="railstep_")
        np.savetxt(os.path.join(d, "in.pwl"), np.c_[t, u], fmt="%.9e")
        net = VR.build_net(volume=6.41, treble=3.6, cut=2.7, glass=0, master=10, sag=10, tend=T2)
        import re
        net = re.sub(r"^CADJ adj 0 \S+", f"CADJ adj 0 {cadj}", net, flags=re.M)
        net = re.sub(r"^RENV env 0 \S+", f"RENV env 0 {renv}", net, flags=re.M)
        open(os.path.join(d, "r.cir"), "w").write(net)
        subprocess.run(["ngspice", "-b", "r.cir"], capture_output=True, timeout=6000, cwd=d)
        sp = np.loadtxt(os.path.join(d, "sp.txt")); tt = sp[:, 0]; sv = sp[:, 1::2]
        rail = sv[:, -1]; spk = sv[:, -2]
        m = (tt > 0.05) & (tt < T1); lo = rail[m].min(); tlo = tt[m][np.argmin(rail[m])]; fin = rail[(tt > 1.2) & (tt < T1)].mean()
        W = 0.02; edges = np.arange(0.05, T1, W)
        lv = np.array([10 * np.log10(np.mean(spk[(tt >= a) & (tt < a + W)] ** 2) + 1e-30) for a in edges])
        i = int(np.argmin(lv[5:])) + 5; rise = lv[i:].max() - lv[i]
        print(f"CADJ {cadj:5s} RENV {renv:5s}: rail rests 24 V, lowest {lo:.2f} V at {1000 * tlo:.0f} ms, settles {fin:.2f} V (overshoot {fin - lo:+.2f} V); "
              f"speaker level: lowest at {1000 * edges[i]:.0f} ms, then rises {rise:.2f} dB", flush=True)
if __name__ == "__main__": main()
