#!/usr/bin/env python3
"""spice_null: each amp's own netlist (its repo's hardware/ generator) run by ngspice on a guitar DI, for amp_sanity's deep tier
(t_spice_null). One function per amp builds the netlist the repo's verify scripts build, with the input replaced by the DI as a
piecewise-linear source in guitar volts (band-limited, at 8x the host rate) (the plug-in's 1.6 V at 0 dBFS) and the transient at a fine fixed step, and returns the
speaker voltage resampled to the host rate. Read-only use of the repo: nothing there is written. A generator the studio venv's Python cannot parse is run in a newer
python3 (_netlist_text).

    render(kind, repo, knobs, x, fs, dt_us=1.3)   kind "hanwell" | "uh20" | "rindu"; x the DI at fs in dBFS units (full scale 1)

The netlists are the builders'. What each adapter takes from its repo:
  hanwell  hardware/netlist.py cir(k, source, analysis, probes): the source "PWL(...)", probe v(spk)
  uh20     hardware/spice/rhythm.py netlist(amp, kn, out): its VIN line replaced by the PWL source, its .tran by ours; the
           fourth probe (v(out)) is the speaker
  rindu    hardware/spice/rindu.cir.tmpl with the substitutions hardware/verify/verify_rindu.py run() makes (every relative .include made absolute) (its laws imported
           from that module, which reads them from Rindu.h), the DI through the template's own filesource; v(spx) the speaker (the only probe written)
"""
import os, re, sys, subprocess, tempfile, importlib.util
import numpy as np

INVOLTS = 1.6
_DRY = [False]

def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec)
    sys.path.insert(0, os.path.dirname(path)); spec.loader.exec_module(m); return m

def _newer_python():
    """the newest python3.x on PATH or in Homebrew: a netlist generator written for Python 3.12+ (PEP 701 f-strings) cannot be
    parsed by the studio venv's 3.10, which is the one with numpy and scipy"""
    import shutil, glob
    cands = [p for p in glob.glob("/opt/homebrew/bin/python3.1[2-9]") + [shutil.which(f"python3.{v}") or "" for v in range(12, 20)] if p and os.access(p, os.X_OK)]
    return sorted(set(cands), key=lambda p: [int(x) for x in os.path.basename(p)[6:].split(".") if x.isdigit()] or [0])[-1] if cands else None

_GEN = r"""
import sys, json, types, importlib.util, os
try:
    import numpy
except ImportError:
    sys.modules["numpy"] = types.ModuleType("numpy")   # the generator's text needs no numpy (only its own run() does)
path, func, args, out = sys.argv[1], sys.argv[2], json.loads(sys.argv[3]), sys.argv[4]
sys.path.insert(0, os.path.dirname(path)); spec = importlib.util.spec_from_file_location("gen", path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
open(out, "w").write(getattr(m, func)(*args))
"""

def _netlist_text(path, func, args, d):
    """the generator's netlist text: in this interpreter, or, if it cannot parse the generator (SyntaxError), in a newer
    python3 (numpy stubbed when that interpreter has none)"""
    try:
        return getattr(_load(path, "gen_" + func), func)(*args)
    except SyntaxError as e:
        py = _newer_python()
        if not py: raise RuntimeError(f"{path} needs a newer Python than {sys.version.split()[0]} ({e}) and none is installed")
        g = os.path.join(d, "gen.py"); open(g, "w").write(_GEN); o = os.path.join(d, "gen.cir")
        r = subprocess.run([py, g, path, func, __import__("json").dumps(args), o], capture_output=True, text=True)
        if r.returncode: raise RuntimeError(f"{path} under {py}: {r.stderr[-1500:]}")
        return open(o).read()

def _abs_includes(net, base):
    """every relative .include (and .lib) made absolute against the netlist generator's own folder: the netlist runs from a
    temporary folder (j201.lib, j201_ps.lib, whatever a template includes)"""
    def fix(m):
        kw, q, p = m.group(1), m.group(2) or "", m.group(3)
        return m.group(0) if os.path.isabs(p) else f"{kw} {q}{os.path.join(base, p)}{q}"
    return re.sub(r'^(\.include|\.lib)\s+(["\']?)([^"\'\s]+)\2', fix, net, flags=re.M | re.I)

def _pwl_inline(t, v):
    return "PWL(\n" + "\n".join(f"+ {a:.9e} {b:.9e}" for a, b in zip(t, v)) + "\n+ )"

UP = 8   # the input is given to ngspice at UP x the host rate, band-limited (see _upsample)

def _upsample(x, fs):
    """the DI at UP x the host rate by ideal (FFT) interpolation, so the piecewise-linear source ngspice integrates is the
    band-limited signal the engine's own upsampler makes (a PWL through the 48 kHz samples would droop 3.3 dB at 16 kHz and
    put images of every partial above 24 kHz into the circuit); 5 ms fades at the ends keep the FFT's wrap-around quiet"""
    from scipy.signal import resample
    f = int(0.005 * fs); w = np.ones(len(x)); w[:f] = np.linspace(0, 1, f); w[-f:] = np.linspace(1, 0, f)
    return resample(x * w, len(x) * UP)

def _resample(t, y, fs, n):
    """ngspice's output (its own time points) onto the host rate: linear interpolation onto UP x the rate (ngspice's steps
    are at most dt_us apart, so the interpolation's own droop is under 0.01 dB at 20 kHz), then an ideal (FFT) low-pass
    decimation, flat to the host's Nyquist (a polyphase FIR droops 1-2 dB above 16 kHz)"""
    from scipy.signal import resample
    tt = np.arange(n * UP) / (UP * fs); u = np.interp(tt, t, y); return resample(u, n)

class _Dry(Exception):
    def __init__(self, net): self.net = net

def _ngspice(net, d, timeout, dry=False):
    if _DRY[0]: raise _Dry(net)
    f = os.path.join(d, "c.cir"); open(f, "w").write(net)
    r = subprocess.run(["ngspice", "-b", f], capture_output=True, text=True, timeout=timeout, cwd=d)
    if not any(n.endswith(".txt") and n not in ("in.pwl",) for n in os.listdir(d)):
        raise RuntimeError("ngspice wrote no output:\n" + r.stdout[-2000:] + r.stderr[-2000:])
    return r

def render(kind, repo, knobs, x, fs, dt_us=1.3, timeout=6 * 3600):
    repo = os.path.abspath(os.path.expanduser(repo)); x = np.asarray(x, float) * INVOLTS; n = len(x); T = n / fs
    xu = _upsample(x, fs); t = np.arange(len(xu)) / (UP * fs); x = xu; d = tempfile.mkdtemp(prefix="spicenull_"); dt = dt_us * 1e-6
    if kind == "hanwell":
        k = {("jubilee" if a == "clip" else a): b for a, b in knobs.items()}
        out = os.path.join(d, "o.txt")
        net = _netlist_text(os.path.join(repo, "hardware", "netlist.py"), "cir", [k, _pwl_inline(t, x), f".tran {dt:.4g} {T:.6f} 0 {dt:.4g}", ["v(spk)"]], d).replace("OUT", out)
        net = _abs_includes(net, os.path.join(repo, "hardware"))
        _ngspice(net, d, timeout); o = np.loadtxt(out); ts, ys = o[:, 0], o[:, 1]
    elif kind == "uh20":
        kn = dict(volume=5, treble=3, middle=7, bass=5, presence=5, jubilee=0, master=6.5, drive=0, sag=0)
        kn.update({("jubilee" if a == "clip" else a): b for a, b in knobs.items() if a not in ("bright", "shift", "output")})
        out = os.path.join(d, "o.txt"); net = _netlist_text(os.path.join(repo, "hardware", "spice", "rhythm.py"), "netlist", [0.1, kn, out], d)
        net = re.sub(r"^(VIN|BIN) in 0 .*$", "VIN in 0 " + _pwl_inline(t, x).replace("\\", "\\\\"), net, count=1, flags=re.M)
        net = re.sub(r"^\.tran .*$", f".tran {dt:.4g} {T:.6f} 0 {dt:.4g}", net, count=1, flags=re.M)
        net = _abs_includes(net, os.path.join(repo, "hardware", "spice"))
        _ngspice(net, d, timeout); o = np.loadtxt(out); ts, ys = o[:, 6], o[:, 7]
    elif kind == "rindu":
        vr = _load(os.path.join(repo, "hardware", "verify", "verify_rindu.py"), "rindu_verify"); SP = vr.SP
        k = dict(volume=3, treble=5, bass=2, body=3, cut=2, master=7, clip=0, glass=0, sag=0); k.update({a: b for a, b in knobs.items() if a in k})
        np.savetxt(os.path.join(d, "in.pwl"), np.c_[t, x], fmt="%.9e")
        c = vr.clamp; volume, treble, bass, body, cut, master, clip, glass, sag = (k[a] for a in ("volume", "treble", "bass", "body", "cut", "master", "clip", "glass", "sag"))
        # (mirrors verify_rindu.run's substitutions; keep in step with it)
        va = c(vr.lawVolume(c(volume / 10, 0, 1)), 0.001, 0.999)   # verify_rindu's lawVolume, the repo's copy of Rindu.h's: 2026-11-29, below 0.3 0.06 * 10 ** ((4.6392 u + 0.173 u^2) / 20), u = 10 x - 3
        tt_ = c(np.exp(np.log(0.005) * (1 - vr.law11(vr.TREBLELAW, treble / 10))), 0.001, 0.999)
        rbass = 7.5e3 * np.exp(5.743 * (vr.law11(vr.BASSLAW, bass / 10) - 1)); rbody = np.exp(3.4587 + 4.2709 * c(body / 10, 0, 1) ** 0.4962)
        sclamp = lambda u, kk=0.02: f"(({u})-{kk}*ln(1+exp((({u})-16.5)/{kk}))+{kk}*ln(1+exp((-({u})-16.5)/{kk})))"
        cb = 1.0
        if clip >= 0.05:
            cb, g, m = vr.clip_gains(volume, clip)
            clipin = "\n".join(["CCL fb clc 1u", "RCL1 clc cli 39k", "RCL2 cli 0 4.7k", f"BCLO clo 0 V={sclamp(f'{g:.9g}*V(cli)')}",
                                "RCLS clo clk 4.7k", "DCLU clk 0 LEDU", "DCLD 0 clk LEDD", f"BCLM x 0 V={sclamp(f'{m:.9g}*V(clk)')}"])
        else: clipin = "EBX x 0 fb 0 1"
        mas = c(vr.taperMaster(master / 10), 0.001, 1); rcut = 101e3 * np.exp(-np.log(101.0) * vr.law11(vr.CUTLAW, cut / 10))
        gl = c(glass / 10, 0, 1); tau = ((1 + 5.35) ** gl - 1) / 5.35   # (2026-11-29) Rindu's Glass law, as Rindu.h glassR now; Glass 10 unchanged
        rglass = c((1470 + 100) / max(tau, 1e-6) - 100, 1470, 101470) if gl > 0.01 else 1e12
        gsag = 1 - (1 - c(sag / 10, 0, 1)) ** 2 if sag >= 0.05 else 0
        nU, nD = 0.12 / 0.025852, 0.13 / 0.025852; isU, isD = 1e-3 / np.exp(2.15 / 0.12), 1e-3 / np.exp(2.75 / 0.13)
        spkn = (70 + 8.0) / 8.0 / 70 * vr.KLM
        net = open(os.path.join(SP, "rindu.cir.tmpl")).read()
        for a, b in dict(PWL="in.pwl", OUT="sp.txt", TEND=f"{T:.6f}", VA=va, TT=tt_, RBASS=rbass, RBODY=rbody, CLIPIN=clipin,
                         MAS=mas, RCUT=rcut, KPAD=0.175 * 1e6 / 1.068e6, KVOL=1.066 * cb, KMIX=vr.KMIX, KPP=0.6, KPWR=-242.5, ISU=f"{isU:.6e}", ISD=f"{isD:.6e}", NU=nU, ND=nD,
                         RGLASS=rglass, KFB=0.0756 / vr.KLM * (2.137 / 0.6), GSAG=gsag, GCLAMP=c(sag / 10, 0, 1) ** 0.6 if sag >= 0.05 else 0, KAMPA=3.125 * spkn, SPKN=spkn, KRAIL=32.0 / 3.125).items():
            net = net.replace(f"__{a}__", str(b))
        net = _abs_includes(net, SP)   # (j201.lib, j201_ps.lib: any relative include)
        # (only the speaker is written, and the run stops a sample short of the file's end: ngspice 47 crashed (SIGSEGV) at
        # the end of a 1 s run writing all eleven of the template's probes)
        net = re.sub(r"^\.tran .*$", f".tran {dt:.4g} {T - 2 / fs:.6f} 0 {dt:.4g}", net, count=1, flags=re.M)
        net = re.sub(r"^wrdata sp\.txt .*$", "wrdata sp.txt v(spx)", net, count=1, flags=re.M)
        _ngspice(net, d, timeout); o = np.loadtxt(os.path.join(d, "sp.txt")); ts, ys = o[:, 0], o[:, 1]
    else:
        raise ValueError(f"unknown spice_null kind {kind!r}")
    return _resample(ts, ys, fs, n)


def netlist(kind, repo, knobs, x, fs, dt_us=1.3):
    """the netlist render() would run, without running ngspice (the self-test's dry run)"""
    _DRY[0] = True
    try:
        render(kind, repo, knobs, x, fs, dt_us)
    except _Dry as e:
        return e.net
    finally:
        _DRY[0] = False
    raise RuntimeError("render() returned without building a netlist")

REPOS = {"hanwell": ("~/hanwell", "."), "uh20": ("~/unterholz-uh20", "."), "rindu": ("~/rindu-v22", ".")}
MARK = {"hanwell": "hardware/netlist.py", "uh20": "hardware/spice/rhythm.py", "rindu": "hardware/spice/rindu.cir.tmpl"}

def selftest(verbose=True, knobs=None):
    """each adapter on one setting (its defaults, 20 ms of a 220 Hz tone) without ngspice: the netlist must build, hold the
    analysis, the input source and the probe, and keep no unfilled template slot (__X__) or unformatted {name}. Catches a
    syntax or name slip in an adapter, or a generator change it no longer fits, at landing. A kind whose repo is not on this
    machine (CI holds one repo) is skipped and said so. Returns the number of failures."""
    import re as _re
    fails = 0; fs = 48000; x = 0.1 * np.sin(2 * np.pi * 220 * np.arange(int(0.02 * fs)) / fs)
    for kind, cands in REPOS.items():
        repo = next((os.path.expanduser(p) for p in cands if os.path.exists(os.path.join(os.path.expanduser(p), MARK[kind]))), None)
        if not repo:
            if verbose: print(f"  SKIP  spice_null adapter {kind}: no repo here ({', '.join(cands)})")
            continue
        try:
            net = netlist(kind, repo, dict(knobs or {}), x, fs)
            probs = [p for p, ok in ((".tran", ".tran" in net.lower()), ("input", "pwl" in net.lower() or "filesource" in net.lower()),
                                      ("wrdata", "wrdata" in net.lower())) if not ok]
            left = _re.findall(r"__[A-Z0-9]+__|\{[a-z_]+\}", net)
            if kind == "rindu":   # (2026-11-29) Rindu's Volume law: continuous in value and slope at 0.3, as Rindu.h's
                vr = _load(os.path.join(repo, "hardware", "verify", "verify_rindu.py"), "rindu_verify"); e = 1e-4
                lv = lambda u: np.log10(vr.lawVolume(u)); d1, d0 = (lv(0.3 + 2 * e) - lv(0.3 + e)) / e, (lv(0.3 - e) - lv(0.3 - 2 * e)) / e
                jump = lv(0.3 + e) - lv(0.3 - e) - e * (d0 + d1)   # what the two one-sided slopes do not explain
                if abs(jump) > 1e-4 or abs(d1 - d0) > 0.02 * abs(d1): probs.append(f"Volume law not continuous at 0.3 (slopes {d0:.4f} / {d1:.4f} per unit, log10)")
            ok = not probs and not left; detail = f"{len(net.splitlines())} lines" + (f"; missing {', '.join(probs)}" if probs else "") + (f"; unfilled {sorted(set(left))[:5]}" if left else "")
        except Exception as e:
            ok = False; detail = f"{type(e).__name__}: {e}"[:300]
        fails += not ok
        if verbose: print(f"  {'PASS' if ok else 'FAIL'}  spice_null adapter {kind} ({repo}): {detail}")
    return fails

if __name__ == "__main__":
    if "--selftest" in sys.argv:
        f = selftest(); print(f"spice_null selftest: {f} failed"); sys.exit(f)
    print(__doc__)
