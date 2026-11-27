"""Rindu: the plugin's circuit against ngspice running the netlist (hardware/spice/rindu.cir.tmpl), node by node, on tone
bursts from -40 to -4 dBFS. Prints the residual of each node (after removing DC) relative to that node's signal."""
import numpy as np, subprocess, os, sys, tempfile
H = os.path.dirname(os.path.abspath(__file__)); SP = os.path.join(H, "..", "spice"); R = os.path.join(H, "..", "..")
FS = 384000.0
def taperA(x): return 0.2 * x if x <= 0.5 else 0.1 + 1.8 * (x - 0.5)
def clamp(x, a, b): return max(a, min(b, x))
def run(volume=3, treble=6, bass=4, body=3, cut=3, master=7, clip=0, levels=(-40, -22, -10, -4), f0=440.0):
    d = tempfile.mkdtemp()
    seg = []; t = 0.0
    sil = np.zeros(int(0.15 * FS)); seg.append(sil)
    for db in levels:
        n = int(0.12 * FS); tt = np.arange(n) / FS; env = np.minimum(1, np.minimum(tt, tt[::-1]) / 0.005)
        seg.append(1.6 * 10 ** (db / 20) * np.sin(2 * np.pi * f0 * tt) * env); seg.append(np.zeros(int(0.05 * FS)))
    u = np.concatenate(seg); tv = np.arange(len(u)) / FS
    np.savetxt(os.path.join(d, "in.pwl"), np.c_[tv, u], fmt="%.9e")
    u.astype(np.float64).tofile(os.path.join(d, "in.f64"))
    va = clamp(taperA(volume / 10), 0.001, 0.999); tt_ = clamp(taperA(clamp(treble / 10, 0.002, 0.998)), 0.001, 0.999); bb = clamp(taperA(clamp(bass / 10, 0.002, 0.998)), 0.001, 0.999)
    rbody = 330 + 10e3 * taperA(clamp(body / 10, 0, 1)); rclip = (220 + 100e3 * taperA(1 - clamp(clip / 10, 0, 1))) if clip >= 0.05 else 1e12
    mas = clamp(taperA(master / 10), 0.001, 1); rcut = 100e3 * (1 - clamp(cut / 10, 0, 1)) + 1000
    nU, nD = 0.13 / 0.025852, 0.12 / 0.025852; isU, isD = 1e-3 / np.exp(2.75 / 0.13), 1e-3 / np.exp(2.15 / 0.12)
    net = open(os.path.join(SP, "rindu.cir.tmpl")).read()
    for k, v in dict(PWL="in.pwl", OUT="sp.txt", TEND=f"{len(u)/FS:.6f}", VA=va, TT=tt_, BB=bb, RBODY=rbody, RCLIP=rclip,
                     MAS=mas, RCUT=rcut, KPAD=0.175 * 1e6 / 1.068e6, KVOL=1.066, KMIX=0.3946, KPP=2.137, ISU=f"{isU:.6e}", ISD=f"{isD:.6e}", NU=nU, ND=nD).items():
        net = net.replace(f"__{k}__", str(v))
    open(os.path.join(d, "r.cir"), "w").write(net.replace(".include j201.lib", f".include {os.path.join(SP, 'j201.lib')}"))
    subprocess.run(["ngspice", "-b", "r.cir"], capture_output=True, timeout=3000, cwd=d)
    sp = np.loadtxt(os.path.join(d, "sp.txt")); sv = sp[:, 1::2]
    exe = os.path.join(H, "plugin_nodes"); subprocess.run([exe, os.path.join(d, "in.f64"), os.path.join(d, "pl.f64")] + [str(x) for x in (volume, treble, bass, body, cut, master, clip)], check=True)
    pl = np.fromfile(os.path.join(d, "pl.f64")).reshape(-1, 8)
    n = min(len(sv), len(pl)); sv = sv[:n]; pl = pl[:n]
    pre = slice(int(0.05 * FS), int(0.14 * FS)); act = np.arange(n) >= int(0.15 * FS)
    spice = {"V1 drain": sv[:, 0], "follower": sv[:, 1], "Clip node": sv[:, 2] - sv[:, 1] + sv[:, 1], "stack out": sv[:, 3], "phase inverter d1": sv[:, 4], "phase inverter d2": sv[:, 5], "power stage (across limiter)": sv[:, 6] - sv[:, 7]}
    plug = {"V1 drain": pl[:, 0], "follower": pl[:, 1], "Clip node": pl[:, 2], "stack out": pl[:, 3], "phase inverter d1": pl[:, 4], "phase inverter d2": pl[:, 5], "power stage (across limiter)": pl[:, 6]}
    print(f"volume {volume} treble {treble} bass {bass} body {body} cut {cut} master {master} clip {clip}:")
    for k in spice:
        a = spice[k] - spice[k][pre].mean(); b = plug[k] - plug[k][pre].mean()
        r = 20 * np.log10(np.sqrt(np.mean((a[act] - b[act]) ** 2)) / np.sqrt(np.mean(a[act] ** 2)) + 1e-30)
        print(f"   {k:30s} residual {r:6.1f} dB   (signal rms {np.sqrt(np.mean(a[act]**2)):.3g} V)")
if __name__ == "__main__":
    args = dict(a.split("=") for a in sys.argv[1:]); run(**{k: float(v) for k, v in args.items()})
