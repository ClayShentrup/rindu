"""(builder 11, the lead's rulings 2026-12-06) diagnostic runs of single suite checks outside the gate (no stale guard): the ceiling-
travel build (r25/ceil_tree: Clip to the pooled ceiling, 2.0 pedal out / 1.0 pedal in, outside the repo), 2.1.1, the cap-2.0 engine.
  ceilaud.py CLI OUT.json [check,check...]   (SPEC_PATCH='{json}' patches the spec)"""
import sys, os, json
sys.path.insert(0, os.path.expanduser('~/rindu-v22/tools')); import amp_sanity as A
from concurrent.futures import ThreadPoolExecutor
def main():
    cli, out = sys.argv[1], sys.argv[2]; checks = (sys.argv[3] if len(sys.argv) > 3 else "clip_character,clip_wide").split(",")
    A.TIER["name"] = "full"; spec = json.load(open(os.path.expanduser('~/rindu-v22/tests/sanity/rindu.json'))); spec.update(json.loads(os.environ.get("SPEC_PATCH", "{}")))
    amp = A.Amp(spec, cli); R = A.Report(); di = A.guitar_di()
    with ThreadPoolExecutor(4) as pool:
        for c in checks:
            fn = A.TESTS[c]; fn(amp, R, pool, False, di) if c in A.NEEDS_DI else fn(amp, R, pool, False)
    json.dump(R.rows, open(out, "w"), indent=1); print("CEILDONE", flush=True)
if __name__ == "__main__": main()
