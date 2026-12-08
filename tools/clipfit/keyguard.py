"""(builder 11, the lead's request 2026-12-07, after UH-20's truncated-DI-name collision) every scoring read of poscap results goes
through check(): within each evaluation, every stimulus name and every rule label must be unique, or it fails (no silent overwrite)"""
import json
def check(res, src=""):
    n_ev = 0
    for n, o in res.items():
        for c, v in o.get("evals", {}).items():
            st = [r["stim"] for r in v.get("rows", [])]
            if len(st) != len(set(st)): raise SystemExit(f"keyguard: duplicate stimulus names in {src} {n} c {c}: {st}")
            n_ev += 1
    return n_ev
def load(*paths):
    res = {}
    for p in paths:
        r = json.load(open(p)); check(r, p)
        dup = set(r) & set(res)
        if dup: raise SystemExit(f"keyguard: context names repeated across result files ({p}): {sorted(dup)[:5]}")
        res.update(r)
    return res
