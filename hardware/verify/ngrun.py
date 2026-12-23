"""ngrun: every ngspice run in hardware/verify goes through here, so a dead run can never be read as a measurement.

(2026-12-16, the coordinator's rule after UH-20's headroom tool read dead runs, every node at zero, as results.) A run counts only if
ngspice exited with status 0, printed no error (an "Error" line, a fatal, a "Timestep too small" or an aborted analysis), and, for a
transient, its written data reaches the requested end. Data that is non-finite, or whose every measured value is exactly zero or
constant, is a failure, never a result. Each failure raises SpiceRunError with the deck, the reason and ngspice's last lines.

    r = ngrun.run("r.cir", d, timeout=6000)             # runs ngspice -b r.cir in d; checks status and output; returns the CompletedProcess
    o = ngrun.load(os.path.join(d, "sp.txt"), tend=T)   # np.loadtxt, then: finite, reaches T (within two output steps), not zero or constant
    ngrun.popen("r.cir", d) / ngrun.wait(pr, "r.cir", d) # the same, for runs started in parallel
    ngrun.table(os.path.join(d, "in.pwl"), t, v)          # a filesource table, held past its end (run and popen refuse a deck whose
                                                          # table ends at or before its .tran end, or that uses timerelative=true)

Set NGRUN_VERBOSE=1 to print one line per run (deck, status, time reached).
"""
import os, re, subprocess
import numpy as np

BAD = re.compile(r"^\s*Error\b|\bfatal\b|[Tt]imestep too small|simulation\(s\) aborted|\baborted\b|Too many iterations without convergence|"
                 r"no such vector|unknown subckt|could not find", re.M | re.I)


class SpiceRunError(RuntimeError):
    pass


def _check(deck, cwd, rc, out):
    tail = "\n".join(out.strip().splitlines()[-12:])
    if rc != 0: raise SpiceRunError(f"ngspice {deck} in {cwd}: exit status {rc}\n{tail}")
    m = BAD.search(out)
    if m: raise SpiceRunError(f"ngspice {deck} in {cwd}: '{m.group(0).strip()}' in its output\n{tail}")
    if os.environ.get("NGRUN_VERBOSE"): print(f"ngrun: {deck}: exit 0, no errors", flush=True)


HOLD = 4   # rows past the data's end, holding its last value


def table(path, t, v):
    """write an XSPICE filesource table (time, value), with HOLD rows past its end holding the last value: filesource restarts from
    its first row once time passes the last, so a table that ends at or before the .tran's end steps back to its t = 0 value in the
    last sample (UH-20, 2026-12-16)"""
    t = np.asarray(t, float); v = np.asarray(v, float); dt = t[1] - t[0] if len(t) > 1 else 1e-6
    np.savetxt(path, np.c_[np.r_[t, t[-1] + dt * np.arange(1, HOLD + 1)], np.r_[v, np.full(HOLD, v[-1])]], fmt="%.9e")


def _last_time(path):
    with open(path, "rb") as f:
        f.seek(0, 2); n = f.tell(); f.seek(max(0, n - 4096)); lines = f.read().decode().strip().splitlines()
    return float(lines[-1].split()[0])


def check_sources(deck, cwd):
    """refuse a deck whose filesource uses timerelative=true, or whose table ends at or before the .tran's end"""
    net = open(os.path.join(cwd, deck)).read(); te = tran_end(net)
    for m in re.finditer(r"filesource\s*\(([^)]*)\)", net, re.I):
        body = m.group(1)
        if re.search(r"timerelative\s*=\s*true", body, re.I): raise SpiceRunError(f"{deck}: a filesource with timerelative=true")
        fm = re.search(r'file\s*=\s*"([^"]+)"', body)
        if fm and te is not None:
            fp = fm.group(1) if os.path.isabs(fm.group(1)) else os.path.join(cwd, fm.group(1))
            if not os.path.exists(fp): raise SpiceRunError(f"{deck}: its filesource table {fp} is missing")
            lt = _last_time(fp)
            if lt <= te: raise SpiceRunError(f"{deck}: its filesource table ends at {lt:.9g} s, at or before the .tran's end {te:.9g} s "
                                             "(filesource would wrap to its first row): write it with ngrun.table")


def run(deck, cwd, timeout=None, nice=False):
    check_sources(deck, cwd)
    cmd = (["nice"] if nice else []) + ["ngspice", "-b", deck]
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    _check(deck, cwd, r.returncode, (r.stdout or "") + (r.stderr or ""))
    return r


def popen(deck, cwd):
    check_sources(deck, cwd)
    return subprocess.Popen(["ngspice", "-b", deck], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def wait(pr, deck, cwd, timeout=None):
    out, _ = pr.communicate(timeout=timeout)
    _check(deck, cwd, pr.returncode, out or "")
    return out


def load(path, tend=None):
    """np.loadtxt of a wrdata file, checked. tend: the transient's requested end (s); the first column must reach it within two of its
    own steps. The data must be finite, and not every value column (wrdata's: time, value pairs) may be constant."""
    if not os.path.exists(path): raise SpiceRunError(f"{path}: ngspice wrote no data")
    o = np.loadtxt(path, ndmin=2)
    if o.shape[0] < 2: raise SpiceRunError(f"{path}: {o.shape[0]} row(s) of data")
    if not np.all(np.isfinite(o)): raise SpiceRunError(f"{path}: non-finite values")
    if tend is not None:
        t = o[:, 0]; step = float(np.max(np.diff(t[-8:]))) if len(t) > 8 else float(t[-1] - t[0])
        if t[-1] < tend - 2 * step - 1e-12: raise SpiceRunError(f"{path}: the run stopped at {t[-1]:.6g} s of {tend:.6g} s")
    vals = list(range(1, o.shape[1], 2)) if o.shape[1] > 2 else [1]
    # a run whose every measured value is exactly zero or constant is a failure (one node held still by design, a rail at Sag 0, is not)
    if all(np.ptp(o[:, c]) == 0 for c in vals): raise SpiceRunError(f"{path}: every value column is constant over the whole run (" +
                                                                    ", ".join(f"{o[0, c]:.6g}" for c in vals[:6]) + ")")
    if os.environ.get("NGRUN_VERBOSE"): print(f"ngrun: {os.path.basename(path)}: {o.shape[0]} rows to {o[-1, 0]:.6g} s", flush=True)
    return o


def tran_end(net):
    """the requested end of a netlist's .tran (its second field), in seconds"""
    m = re.search(r"^\.tran\s+\S+\s+(\S+)", net, re.M | re.I)
    if not m: return None
    v = m.group(1).lower(); mult = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "meg": 1e6}
    for s, f in sorted(mult.items(), key=lambda kv: -len(kv[0])):
        if v.endswith(s) and re.match(r"^[0-9.e+-]+$", v[:-len(s)]): return float(v[:-len(s)]) * f
    return float(v)


def tran(deck, cwd, data="sp.txt", timeout=None, nice=False):
    """run a transient deck and load its wrdata file, checked to the deck's own .tran end"""
    run(deck, cwd, timeout=timeout, nice=nice)
    return load(os.path.join(cwd, data), tend=tran_end(open(os.path.join(cwd, deck)).read()))


def tran_wait(pr, deck, cwd, data="sp.txt", timeout=None):
    """the same for a run started with popen()"""
    wait(pr, deck, cwd, timeout=timeout)
    return load(os.path.join(cwd, data), tend=tran_end(open(os.path.join(cwd, deck)).read()))
