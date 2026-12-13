"""clip_smoke.py (2026-12-08, the lead's ruling): the real-amp smoke gate for every suite cut that touches the Clip path.
clip_character and clip_wide run end to end, through the real renderer, on a short subset of contexts (2-3, the edge of breakup
among them), so a crash on the real render path (99209810: a 0-d array into render in the second context's ceiling search) is
caught before a cut. Self-tests on mocks are not enough for Clip-path changes.

  clip_smoke.py SPEC --cli CLI --contexts "edge,crunch" [--wide 2] [--jobs 4] [--need-ceiling 2] [--json OUT]

--contexts: substrings of clip_character context names (each must match exactly one); --wide: clip_wide keeps its first N contexts;
--need-ceiling: the hold-legal ceiling search must have run in at least this many clip_character contexts (the path that crashed:
two or more exercise the state one context's search leaves for the next). Exit 0 = PASS (no exception, a verdict row for every
selected context in both checks, the ceiling path exercised as asked); 1 = the gate failed; the rows themselves (PASS/WARN/FAIL)
are the amp's business, not the gate's. The stale-binary guard is skipped (trial CLIs)."""
import sys, os, json, argparse, traceback, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import amp_sanity as A
from concurrent.futures import ThreadPoolExecutor

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("spec"); ap.add_argument("--cli", required=True); ap.add_argument("--contexts", required=True)
    ap.add_argument("--wide", type=int, default=2); ap.add_argument("--jobs", type=int, default=4); ap.add_argument("--need-ceiling", type=int, default=0); ap.add_argument("--json")
    a = ap.parse_args()
    spec = json.load(open(a.spec)); cc = spec.get("clip_character")
    if not cc: sys.exit("clip_smoke: the spec has no clip_character")
    want = [w.strip() for w in a.contexts.split(",") if w.strip()]; sel = []
    for w in want:
        m = [c for c in cc["contexts"] if w in c.get("name", "")]
        if len(m) != 1: sys.exit(f"clip_smoke: '{w}' matches {len(m)} clip_character contexts (need exactly one): {[c.get('name') for c in cc['contexts']]}")
        sel.append(m[0])
    cc["contexts"] = sel
    orig = A.clip_wide_contexts
    def wide(amp, cc_):
        out, g, miss = orig(amp, cc_); return out[:a.wide], g, miss
    A.clip_wide_contexts = wide
    A.TIER["name"] = "full"; amp = A.Amp(spec, a.cli); R = A.Report(); di = A.guitar_di(); errs = []; t0 = time.time()
    print(f"clip_smoke: {spec.get('name')} {amp.cli}; suite {A.__file__}; clip_character at {[c['name'] for c in sel]}, clip_wide at its first {a.wide}")
    with ThreadPoolExecutor(a.jobs) as pool:
        for nm in ("clip_character", "clip_wide"):
            try: A.TESTS[nm](amp, R, pool, False, di)
            except Exception: errs.append(f"{nm}: " + traceback.format_exc())
    rows = R.rows; gate = []
    if errs: gate += [f"exception in {e}" for e in errs]
    cn = [c["name"] for c in sel]; wn = [c_[0] for c_ in orig(amp, cc)[0][:a.wide]]
    miss = [f"clip_character: {n_}" for n_ in cn if not any(r["test"] == "clip_character" and r["case"] == n_ for r in rows)] + \
           [f"clip_wide: {n_}" for n_ in wn if not any(r["test"] == "clip_wide" and r["case"] == n_ for r in rows)]
    if miss and not errs: gate.append("no verdict row for " + "; ".join(miss))
    ceil = sum(1 for r in rows if r["test"] == "clip_character" and r["case"] in cn and "hold-legal ceiling" in r["detail"])
    if ceil < a.need_ceiling: gate.append(f"the ceiling search ran in {ceil} clip_character context(s), {a.need_ceiling} asked: pick contexts that fail audibility at the shipped cap")
    cnt = {s_: sum(r["status"] == s_ for r in rows) for s_ in ("PASS", "WARN", "FAIL")}
    print(f"\nclip_smoke {'PASS' if not gate else 'FAIL'} ({time.time() - t0:.0f} s): rows {cnt}; ceiling search at {ceil} clip_character context(s)")
    for g_ in gate: print("  GATE: " + g_)
    if a.json: json.dump({"gate": gate, "rows": rows, "suite_sha256": __import__("hashlib").sha256(open(A.__file__, "rb").read()).hexdigest()}, open(a.json, "w"), indent=1)
    sys.exit(1 if gate else 0)

if __name__ == "__main__": main()
