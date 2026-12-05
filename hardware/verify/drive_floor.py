"""Drive's quarters at Volume 10 (or the context --knobs gives), from the netlists: the pedal (hardware/spice/drive.cir.tmpl, verify_drive.build_net) into the
amp (hardware/spice/rindu.cir.tmpl, verify_rindu.build_net, run as tools/spice_null.py runs it), both in ngspice, at the sanity spec's base with Volume 10 (tests/sanity/rindu.json; the pedal's Fuzz 0 and Level 5, the engine's
defaults there). Drive 0 is the relay's bypass: the amp alone.

The measures are amp_sanity's quarters check's (t_quarters), on its own signals: the level-matched third-octave shape of the
guitar DI's first 9 s with the cab on, medium-picking THD (196 Hz at 0.1, cab off) and a held chord's attack and decay (cab off).
The cab is the engine's (linear, after the last nonlinearity): its impulse response is measured from the engine (cab on over
cab off, the same render) and applied to the netlist's speaker. The netlist's absolute level does not enter (every measure is
level-matched or a ratio).

The quarters check's floor for a knob at a context comes from what the reference does there (the reference-derived limits rule,
tools/amp_sanity.py quarter_floor): this prints, per quarter, shape / THD / attack-or-decay in dB, as the check prints them.

  drive_floor.py [--cli build/rindu_cli] [--jobs N] [--json out.json]
"""
import argparse, json, os, subprocess, sys, tempfile
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import fresh   # (the stale-binary guard)
import numpy as np
from concurrent.futures import ThreadPoolExecutor
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(H, "..", "..")
sys.path.insert(0, H); sys.path.insert(0, os.path.join(ROOT, "tools"))
import verify_drive as VD
import verify_rindu as VR
import spice_null as SN
import amp_sanity as A

SR = 48000; FS = 384000; PRE = 0.3           # the netlists' rate (the pedal's linearize step) and a pre-roll (each starts from its DC point)
DRIVES = [0, 2.5, 5, 7.5, 10]

def up(x):
    """x at SR onto FS, band-limited, as spice_null hands its input to ngspice (its _upsample at UP = 8, with its 5 ms fades)"""
    from scipy.signal import resample
    f = int(0.005 * SR); w = np.ones(len(x)); w[:f] = np.linspace(0, 1, f); w[-f:] = np.linspace(1, 0, f)
    return resample(x * w, len(x) * (FS // SR))

def pedal(x, fuzz=0):
    """the pedal's output (volts) at FS, for x in dBFS units at SR"""
    d = tempfile.mkdtemp(prefix="drivefloor_"); u = up(x * SN.INVOLTS); t = np.arange(len(u)) / FS
    np.savetxt(os.path.join(d, "in.pwl"), np.c_[t, u], fmt="%.9e")
    return lambda drive: _pedal_run(d, drive, len(u), fuzz)

def _pedal_run(d, drive, n, fuzz=0):
    dd = tempfile.mkdtemp(prefix="drivefloor_", dir=d)
    os.symlink(os.path.join(d, "in.pwl"), os.path.join(dd, "in.pwl"))
    net = VD.build_net(drive, fuzz, 5, (n - 2) / FS)
    net = net.replace("wrdata sp.txt v(fa) v(lo) v(lf) v(out) v(ga) v(gb) v(gf)", "wrdata sp.txt v(out)")
    open(os.path.join(dd, "d.cir"), "w").write(net)
    subprocess.run(["ngspice", "-b", "d.cir"], capture_output=True, timeout=6 * 3600, cwd=dd)
    o = np.loadtxt(os.path.join(dd, "sp.txt")); return np.interp(np.arange(n) / FS, o[:, 0], o[:, 1])

def amp(v_in, knobs=None):
    """the amp's speaker at SR, for its input in volts at FS: verify_rindu.build_net at the base + knobs (default Volume 10),
    run as spice_null runs it (a 1.3 us step, only the speaker written, the run a sample short of the input's end)"""
    import re
    from scipy.signal import resample
    d = tempfile.mkdtemp(prefix="drivefloor_"); n = len(v_in); T = n / FS
    np.savetxt(os.path.join(d, "in.pwl"), np.c_[np.arange(n) / FS, v_in], fmt="%.9e")
    kn = {k: v for k, v in dict(A_SPEC["base"], **(knobs if knobs is not None else {"volume": 10})).items() if k in ("volume", "treble", "bass", "body", "cut", "master", "clip", "glass", "sag")}
    net = VR.build_net(tend=T, **kn)
    net = re.sub(r"^\.tran .*$", f".tran 1.3e-06 {T - 2 / FS:.6f} 0 1.3e-06", net, count=1, flags=re.M)
    net = re.sub(r"^wrdata sp\.txt .*$", "wrdata sp.txt v(spx)", net, count=1, flags=re.M)
    open(os.path.join(d, "r.cir"), "w").write(net)
    subprocess.run(["ngspice", "-b", "r.cir"], capture_output=True, timeout=6 * 3600, cwd=d)
    o = np.loadtxt(os.path.join(d, "sp.txt")); y = np.interp(np.arange(n) / FS, o[:, 0], o[:, 1])
    return resample(y, n // (FS // SR))

def cab_ir(cli):
    """the engine's cab: its impulse response at SR, from a render with the cab on over the same render with it off"""
    a = A.Amp(A_SPEC, cli); x = np.random.default_rng(3).standard_normal(4 * SR) * 0.003
    yo, yf = a.render(x, {}, cab=True), a.render(x, {}, cab=False)
    Hc = np.fft.rfft(yo[SR // 2:]) / (np.fft.rfft(yf[SR // 2:]) + 1e-12)
    h = np.fft.irfft(Hc, len(yo) - SR // 2)[:SR // 2]; return h * np.hanning(2 * len(h))[len(h):]

def main():
    global A_SPEC
    ap = argparse.ArgumentParser(); ap.add_argument("--cli", default=os.path.join(ROOT, "build/rindu_cli")); ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--json"); ap.add_argument("--knobs", default="volume=10", help="the amp's context, k=v,... over the spec's base (default Volume 10)"); a = ap.parse_args()
    KN = {k: float(v) for k, v in (kv.split("=") for kv in a.knobs.split(","))}
    A_SPEC = json.load(open(os.path.join(ROOT, "tests/sanity/rindu.json")))
    fresh.require(a.cli)
    h = cab_ir(a.cli)
    pre = np.zeros(int(PRE * SR)); np0 = len(pre)
    sigs = {"clip": A.guitar_di()[:int(9 * SR)], "sine": A.sine(196, 0.1), "chord": A.held_chord()}
    P = {k: pedal(np.concatenate([pre, v])) for k, v in sigs.items()}
    def job(j):
        k, dr = j; x = np.concatenate([pre, sigs[k]])
        y = amp(up(x * SN.INVOLTS), KN) if dr == 0 else amp(P[k](dr), KN)
        return j, y[np0:np0 + len(sigs[k])]
    with ThreadPoolExecutor(a.jobs) as pp: out = dict(pp.map(job, [(k, dr) for dr in DRIVES for k in sigs]))
    from scipy.signal import fftconvolve
    r = {}
    for dr in DRIVES:
        yc = fftconvolve(out[("clip", dr)], h)[:len(sigs["clip"])]
        r[dr] = (A.shape_of(yc), A.harmonic_shares(out[("sine", dr)], 196)[0], A.attack_db(out[("chord", dr)], sigs["chord"]))
    q = []
    for i in range(4):
        x0, x1 = r[DRIVES[i]], r[DRIVES[i + 1]]
        s = float(np.max(np.abs(x1[0] - x0[0]))); t = abs(x1[1] - x0[1]); at = max(abs(x1[2][0] - x0[2][0]), abs(x1[2][1] - x0[2][1]))
        q.append((f"{DRIVES[i]:g}-{DRIVES[i + 1]:g}", s, t, at))
    print(f"Drive at {a.knobs}, the netlists (pedal into amp): shape/THD/attack-or-decay by quarter (dB): " + ", ".join(f"{s:.1f}/{t:.1f}/{at:.1f}" for _, s, t, at in q))
    for n, s, t, at in q: print(f"   {n:8s} shape {s:.2f}  THD {t:.2f}  attack/decay {at:.2f}")
    print("   THD at each Drive: " + ", ".join(f"{dr:g}: {r[dr][1]:.1f} dB" for dr in DRIVES))
    if a.json: json.dump({"quarters": q, "thd": {str(k): v[1] for k, v in r.items()}, "attack": {str(k): v[2] for k, v in r.items()}}, open(a.json, "w"), indent=1)

if __name__ == "__main__":
    main()
