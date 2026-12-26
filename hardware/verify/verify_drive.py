"""Rindu 2.2's pedal in front: the plug-in's circuit (rnd::Pedal) against ngspice running the netlist (hardware/spice/
drive.cir.tmpl), node by node.
  verify_drive.py [drive=5 fuzz=0 level=5]          tone bursts at 196 Hz, -40 to -4 dBFS (guitar volts: 1.6 V at 0 dBFS)
  verify_drive.py pluck [drive=... ]                a plucked string (196 Hz)
Prints each node's residual (after removing DC) relative to that node's signal, then, at the pedal's output, the fundamental and
THD of each burst in both simulations."""
import numpy as np, subprocess, os, sys, tempfile
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import fresh   # (the stale-binary guard)
import ngrun   # (2026-12-16) every ngspice run checked: exit status, no errors, reached its end, not zero or constant
H = os.path.dirname(os.path.abspath(__file__)); SP = os.path.join(H, "..", "spice")
sys.path.insert(0, SP); import topology   # (the netlist's wiring self-check)
sys.path.insert(0, H); from verify_rindu import pluck as amp_pluck, _table, law11, knob_map
DRIVEMAP, FZMAKE, LEVELLAW = _table("kDriveMap"), _table("kFzMakeDb"), _table("kLevelLaw")
import re as _re
from verify_rindu import _SRC
FZB = [float(v) for v in _re.search(r"fzBottom\(double x\) \{ return ([0-9.e]+) \+ ([0-9.e]+) \* clampd", _SRC).groups()]   # Rindu.h Pedal::fzBottom   # Rindu.h Pedal: Drive's law read through this map (2.2 voicing)
FUZZP = float(_re.search(r"fuzzLaw\(double x\) \{ return std::pow\(clampd\(x, 0, 1\), ([0-9.]+)\)", _SRC).group(1))   # Rindu.h Pedal::fuzzLaw
FS = 384000.0; F0 = 196.0
def expLaw(x, b): return (b ** x - 1) / (b - 1)
def taperA(x): return expLaw(x, 81.0)   # Rindu.h: a smooth audio law, 0.1 at half way
def clamp(x, a, b): return max(a, min(b, x))

def bursts(levels=(-40, -22, -10, -4)):
    seg = [np.zeros(int(0.15 * FS))]; spans = []
    for db in levels:
        n = int(0.15 * FS); tt = np.arange(n) / FS; env = np.minimum(1, np.minimum(tt, tt[::-1]) / 0.005)
        start = sum(len(s) for s in seg); spans.append((start, start + n, db))
        seg.append(1.6 * 10 ** (db / 20) * np.sin(2 * np.pi * F0 * tt) * env); seg.append(np.zeros(int(0.05 * FS)))
    return np.concatenate(seg), spans

# Rindu.h Pedal: the Drive pot (kDrivePot over kDriveLeg), its law (divDb: the 2.2 law aRef from half way up, a Hermite cubic in
# dB below it from the leg's divide, its start slope kDriveS0 x the mean), the summer's gain (odMakeLaw, kOdLevel0Db)
RPOT, RLEG = [float(v) for v in _re.search(r"kDrivePot = ([0-9.e]+), kDriveLeg = ([0-9.e]+);", _SRC).groups()]
OD_L0 = float(_re.search(r"kOdLevel0Db = (-?[0-9.]+);", _SRC).group(1)); DS0 = float(_re.search(r"kDriveS0 = ([0-9.]+);", _SRC).group(1))
def aRef(x): return (15e3 + 100e3 * expLaw(law11(DRIVEMAP, clamp(x, 0, 1)), 245.4)) / 115e3   # the 2.2 pot's divide
def divDb(x):
    x = clamp(x, 0, 1)
    if x >= 0.5: return 20 * np.log10(aRef(x))
    d0, d5 = 20 * np.log10(RLEG / (RPOT + RLEG)), 20 * np.log10(aRef(0.5)); s5 = (20 * np.log10(aRef(0.5 + 1e-7)) - d5) / 1e-7; s0 = DS0 * (d5 - d0) / 0.5
    h = 0.5; t = x / h
    return (2*t**3 - 3*t**2 + 1) * d0 + (t**3 - 2*t**2 + t) * h * s0 + (-2*t**3 + 3*t**2) * d5 + (t**3 - t**2) * h * s5
def odMake(x):
    x = clamp(x, 0, 1)
    if x >= 0.5: return 1.0
    u = 1 - x / 0.5; return aRef(x) / 10 ** (divDb(x) / 20) * 10 ** (OD_L0 * u * u / 20)

# Rindu.h Pedal: Drive's seventh module (stopB: a rheostat in series with the second gate's stopper, smoothstep out by kStopEnd)
# and the summer's gain that gives its divide back, less a trim (stopGain, stopTrimDb)
STOP = [float(v) for v in _re.search(r"kFolR = ([0-9.e]+);", _SRC).groups()] + [float(v) for v in _re.search(r"kOdBRg = ([0-9.e]+), kStopB = ([0-9.e]+), kStopEnd = ([0-9.e]+),\s*kTrimA = ([0-9.e]+), kTrimC = ([0-9.e]+);", _SRC).groups()]
def stopB(x):
    t = clamp(x / STOP[3], 0, 1); return STOP[2] * (1 - t * t * (3 - 2 * t))
def stopGain(x):
    rs = 10e3 + STOP[0]; r = stopB(x) / STOP[2]; trim = STOP[4] * r + STOP[5] * r ** 3 * (1 - r)
    return (rs + stopB(x) + STOP[1]) / (rs + STOP[1]) * 10 ** (-trim / 20)

BUFTRIM = 10 ** (float(_re.search(r"kBufTrimDb = (-?[0-9.]+);", _SRC).group(1)) / 20)   # (2.2.2) Rindu.h Pedal::bufTrim

def build_net(drive=5, fuzz=0, level=5, tend=1.0):
    """the netlist (drive.cir.tmpl with this setting's substitutions; the input file in.pwl, the probes to sp.txt)"""
    x = clamp(knob_map("drive", drive) / 10, 0, 1)   # (Rindu.h's knob map, then the law)
    a = 10 ** (divDb(x) / 20); t = (a * (RPOT + RLEG) - RLEG) / RPOT   # the Drive pot's wiper for that divide
    rt, rb = RPOT * (1 - t) + 1e-3, RLEG + RPOT * t
    net = open(os.path.join(SP, "drive.cir.tmpl")).read()
    ar = aRef(x); ksh = (1 - ar) * (1e6 / (115e3 + 1e6)) / ar   # the bass restoration's gain (Rindu.h, the shelf after the stages)
    for k, v in dict(PWL="in.pwl", OUT="sp.txt", TEND=f"{tend:.6f}", RT=rt, RB=rb, RLO2=10e3 * x + 1e-3, KSH=ksh, KOD=odMake(x) * stopGain(x) * BUFTRIM, RSB2=stopB(x) + 1e-3, BLEND=clamp(fuzz / 10, 0, 1) ** FUZZP, RFD2=FZB[0] + FZB[1] * x, KFZ=4.0 * 10 ** (law11(FZMAKE, x) / 20), LEVEL=law11(LEVELLAW, clamp(level / 10, 0, 1))).items():
        net = net.replace(f"__{k}__", str(v))
    net = net.replace(".include j201_ps.lib", f".include {os.path.join(SP, 'j201_ps.lib')}")
    return topology.check(net, "drive")   # (2.2.0) the wiring against its record: hardware/spice/topology.py

def run(mode="bursts", drive=5, fuzz=0, level=5):
    fresh.require(os.path.join(H, "drive_nodes"))   # (before ngspice runs)
    d = tempfile.mkdtemp()
    u, spans = amp_pluck(F0, 0.5, 0.75) if mode == "pluck" else bursts()
    ngrun.table(os.path.join(d, "in.pwl"), np.arange(len(u)) / FS, u); u.astype(np.float64).tofile(os.path.join(d, "in.f64"))
    open(os.path.join(d, "d.cir"), "w").write(build_net(drive, fuzz, level, len(u) / FS))
    sv = ngrun.tran("d.cir", d, timeout=6000)[:, 1::2]
    fresh.require(os.path.join(H, "drive_nodes")); subprocess.run([os.path.join(H, "drive_nodes"), os.path.join(d, "in.f64"), os.path.join(d, "pl.f64"), str(drive), str(fuzz), str(level)], check=True)
    pl = np.fromfile(os.path.join(d, "pl.f64")).reshape(-1, 7)
    n = min(len(sv), len(pl)); sv, pl = sv[:n], pl[:n]
    pre = slice(int(0.05 * FS), int(0.14 * FS)); act = np.arange(n) >= int(0.15 * FS)
    names = ["first stage (follower)", "overdrive out", "fuzz out", "pedal out", "buffer A in", "buffer B in (overdrive)", "gate F (fuzz)"]
    print(f"{mode}: drive {drive} fuzz {fuzz} level {level}")
    for i, k in enumerate(names):
        if (k.startswith("overdrive") or "(overdrive)" in k) and fuzz >= 9.95: continue
        if "fuzz" in k and fuzz <= 0.05: continue
        a = sv[:, i] - sv[pre, i].mean(); b = pl[:, i] - pl[pre, i].mean()
        r = 20 * np.log10(np.sqrt(np.mean((a[act] - b[act]) ** 2)) / (np.sqrt(np.mean(a[act] ** 2)) + 1e-30) + 1e-30)
        print(f"   {k:24s} residual {r:6.1f} dB   (signal rms {np.sqrt(np.mean(a[act] ** 2)):.3g} V)")
    if mode == "bursts":
        # (2.2 fidelity) each node's fundamental in the -40 dBFS burst, the plug-in against ngspice (as verify_rindu.py's per-node line)
        s0, s1, db = spans[0]; seg = slice(s1 - int(0.0561 * FS), s1 - int(0.005 * FS)); tt = np.arange(seg.stop - seg.start) / FS
        f1 = lambda y: abs(np.dot(y[seg] - y[seg].mean(), np.exp(-2j * np.pi * F0 * tt)))
        print(f"   at {db} dBFS, each node's fundamental, the plug-in against ngspice: " + ", ".join(f"{k} {20 * np.log10(f1(pl[:, i]) / f1(sv[:, i])):+.3f} dB" for i, k in enumerate(names)
              if not ((k.startswith("overdrive") or "(overdrive)" in k) and fuzz >= 9.95) and not ("fuzz" in k and fuzz <= 0.05)))
        for s0, s1, db in spans:
            seg = slice(s1 - int(0.0561 * FS), s1 - int(0.005 * FS)); tt = np.arange(seg.stop - seg.start) / FS
            def harm(y):
                h = [2 * abs(np.dot(y[seg] - y[seg].mean(), np.exp(-2j * np.pi * F0 * k * tt))) / len(tt) for k in range(1, 11)]
                return 20 * np.log10(h[0] + 1e-30), 100 * np.sqrt(np.sum(np.square(h[1:]))) / h[0]
            fs_, ts_ = harm(sv[:, 3]); fp_, tp_ = harm(pl[:, 3])
            print(f"   {db:4d} dBFS at the pedal's output: fundamental {fs_:6.2f} / {fp_:6.2f} dB (ngspice / plug-in, {fp_ - fs_:+.2f}), THD {ts_:5.1f}% / {tp_:5.1f}%")

if __name__ == "__main__":
    a = sys.argv[1:]; mode = "bursts"
    if a == ["--topology"]:
        w = topology.wiring(build_net()); print(f"drive netlist wiring as recorded: {len(w)} elements, {len({n for v in w.values() for n in v[1:]})} nodes"); sys.exit(0)
    if a and "=" not in a[0]: mode = a.pop(0)
    run(mode, **{k: float(v) for k, v in (x.split("=") for x in a)})
