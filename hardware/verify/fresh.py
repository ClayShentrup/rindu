"""The stale-binary guard for the verify scripts (2026-12-02, the lead's ruling): every binary built from the engine's sources
(plugin_nodes, drive_nodes, the rindu_cli a script renders with) must carry a build stamp (<binary>.stamp, written by
`python3 tools/amp_sanity.py --stamp BINARY ... --spec tests/sanity/rindu.json` from the repo root) whose digest of the spec's
engine_sources equals the checkout's, the same check amp_sanity and reference_check make before a render. A stale or unstamped
binary stops the script with a FAIL before it measures anything (a stale plugin_nodes once compared the netlist with an old
Volume taper and read a 0.88 dB mismatch that was not there). SPDX-License-Identifier: AGPL-3.0-or-later"""
import json, os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
_OK = set()

def require(*binaries):
    """stop (exit 1, a FAIL line) unless every binary exists and its stamp matches the checked-out engine sources"""
    todo = [os.path.abspath(b) for b in binaries if os.path.abspath(b) not in _OK]
    if not todo: return
    sys.path.insert(0, os.path.join(ROOT, "tools")); import amp_sanity as A
    class _Amp: pass
    amp = _Amp(); amp.s = json.load(open(os.path.join(ROOT, "tests", "sanity", "rindu.json"))); amp.cli = todo[0]; amp.cli32 = None
    cwd = os.getcwd(); os.chdir(ROOT)   # (engine_sources are globs from the repo root)
    try: bad = A.stale_binaries(amp, todo[1:], os1=False)
    finally: os.chdir(cwd)
    if bad:
        print("FAIL  binaries: " + "; ".join(f"{os.path.relpath(p, ROOT) if os.path.isabs(p) else p}: {m}" for p, m in bad)
              + " (stopped before measuring; rebuild, then stamp from the repo root: python3 tools/amp_sanity.py --stamp <binary> --spec tests/sanity/rindu.json)", flush=True)
        sys.exit(1)
    _OK.update(todo)
