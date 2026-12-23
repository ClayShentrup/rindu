#!/usr/bin/env python3
"""spice_null: each amp's own netlist (its repo's hardware/ generator) run by ngspice on a guitar DI, for amp_sanity's deep tier
(t_spice_null). One function per amp builds the netlist the repo's verify scripts build, with the input replaced by the DI as a
piecewise-linear source in guitar volts (band-limited, at 8x the host rate) (the plug-in's 1.6 V at 0 dBFS) and the transient at a fine fixed step, and returns the
speaker voltage resampled to the host rate. The engine side (amp_sanity's t_spice_null) is the engine at UP x the host rate with
its oversampling at 1, fed engine_input() (the same samples), its output decimated by engine_output(): circuit to circuit, no
converters on either side (2026-12-01; OS1 below says per amp how). Read-only use of the repo: nothing there is written. A generator the studio venv's Python cannot parse is run in a newer
python3 (_netlist_text).

    render(kind, repo, knobs, x, fs, dt_us=1.3)   kind "hanwell" | "uh20" | "rindu"; x the DI at fs in dBFS units (full scale 1)

The netlists are the builders'. What each adapter takes from its repo:
  hanwell  hardware/netlist.py cir(k, source, analysis, probes): the source "PWL(...)", probe v(spk)
  uh20     hardware/spice/rhythm.py netlist(amp, kn, out): its VIN line replaced by the PWL source, its .tran by ours; the
           fourth probe (v(out)) is the speaker
  rindu    hardware/verify/verify_rindu.py build_net(**knobs, tend): the repo's own netlist builder, called, not copied
           (every relative .include made absolute), the DI through the template's own filesource; v(spx) the speaker (the only
           probe written). A repo without build_net() is an error.
Any __PLACEHOLDER__ left in a generated netlist is an error (render) and a self-test FAIL.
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

PLACEHOLDER = re.compile(r"__[A-Za-z0-9_]+?__")

def _ngspice(net, d, timeout, dry=False):
    # (2026-11-29) a template slot no adapter filled is an error, in a real run as in the self-test: never a netlist with a
    # literal __NAME__ in it (ngspice may read it as a node name and run a different circuit)
    left = sorted(set(PLACEHOLDER.findall(net)))
    if left and not _DRY[0]: raise RuntimeError(f"unfilled netlist placeholders {left[:8]}: the generator has a slot its builder did not fill")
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
        # (2026-11-29) the repo's own verify_rindu.build_net(): no copy of its laws or substitutions here (two drifts: the
        # Glass law, then RS1 and the Glass makeup). Only the knobs build_net takes are passed; the rest are its defaults.
        import inspect
        vr = _load(os.path.join(repo, "hardware", "verify", "verify_rindu.py"), "rindu_verify")
        if not hasattr(vr, "build_net"): raise RuntimeError(f"{repo}/hardware/verify/verify_rindu.py has no build_net(): spice_null keeps no copy of it")
        prm = inspect.signature(vr.build_net).parameters
        np.savetxt(os.path.join(d, "in.pwl"), np.c_[t, x], fmt="%.9e")
        net = vr.build_net(**{a: b for a, b in knobs.items() if a in prm and a != "tend"}, **({"tend": T} if "tend" in prm else {}))
        net = _abs_includes(net, vr.SP)   # (j201.lib, j201_ps.lib: any relative include; the PWL and output files stay relative, in d)
        # (only the speaker is written, and the run stops two samples short of the file's end: ngspice 47 crashed (SIGSEGV) at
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

# (2026-12-01, the lead's ruling) circuit to circuit: the engine side runs each amp's engine at UP x the host rate with its
# oversampling factor 1 (no up- or down-sampling converters, which a netlist has not; they are judged by convergence against
# 32x and by the tone rule), fed engine_input(): the same band-limited samples ngspice integrates (in dBFS units). Per kind,
# how the converters are bypassed at that rate (OS1): a kind whose shipping build already runs OS 1 there needs nothing; one
# whose build cannot (the UH-20 keeps 2x at 176.4 kHz and above) needs a build with its factor fixed at 1 (spec
# spice_null.engine.cli; the UH-20: -DUH20_OS=1), else t_spice_null FAILs, never silently comparing through converters.
OS1 = {"hanwell": "the shipping build: prepare() halves the factor while fs x OS > 1.5 x 8 x 48 kHz, so 384 kHz runs OS 1",
       "rindu": "the shipping build: the smallest factor keeping the inner rate at 352.8 kHz or above, so 384 kHz runs OS 1",
       "uh20": None}

def engine_input(x, fs):
    """the engine's input for the circuit-to-circuit comparison: x (dBFS units, at fs) as ngspice gets it (render's _upsample,
    fades included), at UP x fs; feed it to the engine at that rate with OS 1, and decimate its output with engine_output"""
    return _upsample(np.asarray(x, float), fs)

def engine_output(y, n):
    """the OS-1 engine's output (UP x the host rate) onto the host rate as render() treats ngspice's: ideal (FFT) decimation"""
    from scipy.signal import resample
    return resample(np.asarray(y, float)[:n * UP], n)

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
            left = PLACEHOLDER.findall(net) + _re.findall(r"\{[a-z_]+\}", net)   # any __PLACEHOLDER__ surviving fails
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
