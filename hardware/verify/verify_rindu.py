"""Rindu: the plugin's circuit against ngspice running the netlist (hardware/spice/rindu.cir.tmpl), node by node.
  verify_rindu.py [key=value ...]          tone bursts at 440 Hz, -40 to -4 dBFS (stepped sines)
  verify_rindu.py pluck [key=value ...]    a plucked string (196 Hz), for Sag's compression in time
Prints the residual of each node (after removing DC) relative to that node's signal, then, at the speaker, the fundamental and
THD of each burst in both simulations, and the Sag rail's droop and recovery."""
import numpy as np, subprocess, os, sys, tempfile
H = os.path.dirname(os.path.abspath(__file__)); SP = os.path.join(H, "..", "spice")
FS = 384000.0
KLM = 0.15   # the LM3886's gain relative to v2.0 (Rindu.h kLM)
def taperA(x): return 0.2 * x if x <= 0.5 else 0.1 + 1.8 * (x - 0.5)
def clamp(x, a, b): return max(a, min(b, x))
def taperMaster(x): return taperA(x) if x >= 0.7 else 0.46 * 10 ** (2.5 * (x - 0.7)) * min(1.0, x / 0.1)   # Rindu.h

def bursts(levels=(-40, -22, -10, -4), f0=440.0):
    seg = [np.zeros(int(0.15 * FS))]; spans = []
    for db in levels:
        n = int(0.12 * FS); tt = np.arange(n) / FS; env = np.minimum(1, np.minimum(tt, tt[::-1]) / 0.005)
        start = sum(len(s) for s in seg); spans.append((start, start + n, db))
        seg.append(1.6 * 10 ** (db / 20) * np.sin(2 * np.pi * f0 * tt) * env); seg.append(np.zeros(int(0.05 * FS)))
    return np.concatenate(seg), spans

def pluck(f0=196.0, peak=0.5, seconds=0.75):
    n = int(seconds * FS); y = np.zeros(n); rng = np.random.default_rng(7); L = int(round(FS / f0))
    buf = rng.uniform(-0.5, 0.5, L); buf /= np.abs(buf).max(); s0 = int(0.15 * FS); p = 0
    for i in range(s0, n):   # Karplus-Strong at the 384 kHz rate
        q = (p + 1) % L; v = buf[p]; buf[p] = 0.49993 * (buf[p] + buf[q]); p = q; y[i] = v
    return 1.6 * peak * y, [(s0, n, 0)]

def run(mode="bursts", volume=3, treble=6, bass=4, body=3, cut=3, master=7, clip=0, glass=0, sag=0):
    d = tempfile.mkdtemp()
    u, spans = pluck() if mode == "pluck" else bursts()
    tv = np.arange(len(u)) / FS
    np.savetxt(os.path.join(d, "in.pwl"), np.c_[tv, u], fmt="%.9e")
    u.astype(np.float64).tofile(os.path.join(d, "in.f64"))
    va = clamp(taperA(volume / 10), 0.001, 0.999); tt_ = clamp(taperA(clamp(treble / 10, 0.002, 0.998)), 0.001, 0.999); bb = clamp(taperA(clamp(bass / 10, 0.002, 0.998)), 0.001, 0.999)
    rbody = 330 + 10e3 * taperA(clamp(body / 10, 0, 1))
    # The drive stage's op-amp: open-loop gain 1e5 with one pole (10 MHz gain-bandwidth; the OPA2134's is 8), its internal node
    # clamped at the +/-13.5 V rails by near-ideal diodes, a unity buffer out (a hard clamp after an ideal high-gain stage leaves
    # ngspice at a too-small timestep where the output slams into a rail). The makeup's rails, +/-13.5 V, rounded within 14 mV.
    sclamp = lambda u, k=0.02: f"(({u})-{k}*ln(1+exp((({u})-13.5)/{k}))+{k}*ln(1+exp((-({u})-13.5)/{k})))"
    if clip >= 0.05:   # the Clip stage (Rindu.h clipStage): ideal op-amps clipping at +/-13.5 V
        rf = 4.7e3 + 100e3 * taperA(clamp(clip / 10, 0, 1))
        clipin = "\n".join(["CCL fb clc 1u", "RCL1 clc cli 39k", "RCL2 cli 0 4.7k", "GCLA 0 cloi cli clfb 1m", "CCLI cloi 0 15.9p", "RCLI cloi 0 100Meg", "DCL1 cloi clp DCLAMP", "VCLP clp 0 13.5", "DCL2 cln cloi DCLAMP", "VCLN cln 0 -13.5", "ECLO clo 0 cloi 0 1",
                            f"RCLF clo clfb {rf}", "CCLF clo clfb 1n", "RCLG clfb 0 4.7k", "RCLS clo clk 4.7k", "DCLU clk 0 LEDU", "DCLD 0 clk LEDD",
                            f"BCLM x 0 V={sclamp('4.65*V(clk)')}"])
    else: clipin = "EBX x 0 fb 0 1"   # the pot's switch: the stage bypassed
    mas = clamp(taperMaster(master / 10), 0.001, 1); rcut = 100e3 * (1 - clamp(cut / 10, 0, 1)) + 1000
    gl = clamp(glass / 10, 0, 1); rglass = 9.1e3 + 100e3 * taperA(1 - gl) if gl > 0.01 else 1e12
    def sag_law(x):   # the Sag pot's wiper, 100k lin with 33k from the wiper to its top (Rindu.h sagLaw)
        if x <= 0: return 0.0
        if x >= 1: return 1.0
        gu = 1 / (100e3 * (1 - x)) + 1 / 33e3; return gu / (gu + 1 / (100e3 * x))
    gsag = sag_law(clamp(sag / 10, 0, 1)) if sag >= 0.05 else 0
    nU, nD = 0.13 / 0.025852, 0.12 / 0.025852; isU, isD = 1e-3 / np.exp(2.75 / 0.13), 1e-3 / np.exp(2.15 / 0.12)
    spkn = (70 + 8.0) / 8.0 / 70 * KLM
    net = open(os.path.join(SP, "rindu.cir.tmpl")).read()
    for k, v in dict(PWL="in.pwl", OUT="sp.txt", TEND=f"{len(u)/FS:.6f}", VA=va, TT=tt_, BB=bb, RBODY=rbody, CLIPIN=clipin,
                     MAS=mas, RCUT=rcut, KPAD=0.175 * 1e6 / 1.068e6, KVOL=1.066, KMIX=0.28, KPP=0.6, KPWR=-242.5, ISU=f"{isU:.6e}", ISD=f"{isD:.6e}", NU=nU, ND=nD,
                     RGLASS=rglass, KFB=0.0756 / KLM * (2.137 / 0.6), GSAG=gsag, KAMPA=3.125 * spkn, SPKN=spkn, KRAIL=32.0 / 3.125).items():
        net = net.replace(f"__{k}__", str(v))
    open(os.path.join(d, "r.cir"), "w").write(net.replace(".include j201.lib", f".include {os.path.join(SP, 'j201.lib')}"))
    subprocess.run(["ngspice", "-b", "r.cir"], capture_output=True, timeout=6000, cwd=d)
    sp = np.loadtxt(os.path.join(d, "sp.txt")); sv = sp[:, 1::2]
    exe = os.path.join(H, "plugin_nodes"); subprocess.run([exe, os.path.join(d, "in.f64"), os.path.join(d, "pl.f64")] + [str(x) for x in (volume, treble, bass, body, cut, master, clip, glass, sag)], check=True)
    pl = np.fromfile(os.path.join(d, "pl.f64")).reshape(-1, 10)
    n = min(len(sv), len(pl)); sv = sv[:n]; pl = pl[:n]
    pre = slice(int(0.05 * FS), int(0.14 * FS)); act = np.arange(n) >= int(0.15 * FS)
    spice = {"V1 drain": sv[:, 0], "follower": sv[:, 1], "Clip node": sv[:, 2], "stack out": sv[:, 3], "phase inverter d1": sv[:, 4], "phase inverter d2": sv[:, 5],
             "power stage (across limiter)": sv[:, 6] - sv[:, 7], "speaker": sv[:, 9]}
    plug = {"V1 drain": pl[:, 0], "follower": pl[:, 1], "Clip node": pl[:, 2], "stack out": pl[:, 3], "phase inverter d1": pl[:, 4], "phase inverter d2": pl[:, 5],
            "power stage (across limiter)": pl[:, 6], "speaker": pl[:, 8]}
    print(f"{mode}: volume {volume} treble {treble} bass {bass} body {body} cut {cut} master {master} clip {clip} glass {glass} sag {sag}")
    for k in spice:
        a = spice[k] - spice[k][pre].mean(); b = plug[k] - plug[k][pre].mean()
        r = 20 * np.log10(np.sqrt(np.mean((a[act] - b[act]) ** 2)) / np.sqrt(np.mean(a[act] ** 2)) + 1e-30)
        print(f"   {k:30s} residual {r:6.1f} dB   (signal rms {np.sqrt(np.mean(a[act]**2)):.3g} V)")
    print(f"   speaker before the rails: peak {np.abs(sv[:, 8]).max():.2f} / {np.abs(pl[:, 7]).max():.2f} (rails at {32 / 3.125:.2f})")
    if mode == "bursts":   # the speaker: fundamental and THD over the last 50 ms of each burst (22 cycles of 440 Hz)
        for s0, s1, db in spans:
            seg = slice(s1 - int(0.055 * FS), s1 - int(0.005 * FS)); t = np.arange(seg.stop - seg.start) / FS
            def harm(y):
                h = [2 * abs(np.dot(y[seg] - y[seg].mean(), np.exp(-2j * np.pi * 440 * k * t))) / len(t) for k in range(1, 11)]
                return 20 * np.log10(h[0] + 1e-30), 100 * np.sqrt(np.sum(np.square(h[1:]))) / h[0]
            fs_, ts_ = harm(spice["speaker"]); fp_, tp_ = harm(plug["speaker"])
            print(f"   {db:4d} dBFS at the speaker: fundamental {fs_:6.2f} / {fp_:6.2f} dB (ngspice / plug-in, {fp_ - fs_:+.2f}), THD {ts_:5.1f}% / {tp_:5.1f}%")
    vs_, vp_ = sv[:, 10], pl[:, 9]
    if sag >= 0.05:
        print(f"   sag rail: lowest {vs_.min():.2f} V / {vp_.min():.2f} V (ngspice / plug-in), largest difference {np.abs(vs_ - vp_).max() * 1000:.0f} mV")
        for s0, s1, db in spans:
            for name, v in (("ngspice", vs_), ("plug-in", vp_)):
                w = v[s0:s1]; drop = 24 - w.min(); k63 = int(np.argmax(24 - w >= 0.63 * drop)) if drop > 1e-3 else 0
                if mode == "bursts":
                    rec = v[s1:s1 + int(0.05 * FS)]; d0 = 24 - v[s1]; kr = int(np.argmax(24 - rec <= 0.37 * d0)) if d0 > 1e-3 else 0
                    print(f"      {db:4d} dBFS {name}: droop {drop:5.2f} V, 63% of it after {1000 * k63 / FS:5.1f} ms; back to 37% of it {1000 * kr / FS:5.1f} ms after the note")
                else:
                    print(f"      pluck {name}: droop {drop:5.2f} V, 63% of it after {1000 * k63 / FS:5.1f} ms; rail 0.1 / 0.3 / 0.5 s after the pluck: " + " / ".join(f"{v[s0 + int(T * FS)]:.2f}" for T in (0.1, 0.3, 0.5)) + " V")
if __name__ == "__main__":
    a = sys.argv[1:]; mode = "bursts"
    if a and "=" not in a[0]: mode = a.pop(0)
    args = dict(x.split("=") for x in a); run(mode, **{k: float(v) for k, v in args.items()})
