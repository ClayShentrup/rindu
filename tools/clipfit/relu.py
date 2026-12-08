"""(builder 11) the pool's Line loudness rows re-measured through the bright band (micfilt.lineband): Line renders at Clip 0 and at
every stored evaluation; every other row kept. -> the input for poscap.py --reuse
  relu.py CLI IN.json OUT.json [--jobs N]"""
import sys, json, os, numpy as np
from concurrent.futures import ProcessPoolExecutor, as_completed
import poscap as P, micfilt as M, clip_refit3 as R, clip_eval as CE, amp_sanity as A
def one(a):
    cli, n, o = a
    spec = json.load(open(R.SPEC)); spec['render_args'] = list(spec['render_args']) + ['cal_b', 'cal_g', 'cal_m']; amp = A.Amp(spec, cli); PM = A._perceptual()
    st = CE.stimuli(spec["clip_character"]); C = P.Ctx.__new__(P.Ctx); C.ck = o["knobs"]; C.on = P.is_on(C.ck); C.kon = 0.0; C.W_ = json.load(open("holdlaw.json"))
    l0 = [PM.loudness(M.lineband(amp.render(x, dict(C.ck, clip=0), cab=False))) for _, x, _ in st]
    for c, ev in o["evals"].items():
        kn = C.laws(float(c))
        for i, (sn, x, _) in enumerate(st):
            assert ev["rows"][i]["stim"] == sn
            ev["rows"][i]["lu"]["line"] = PM.loud_delta(PM.loudness(M.lineband(amp.render(x, kn, cab=False))), l0[i])
    return n, o
if __name__ == "__main__":
    cli, inp, out = sys.argv[1:4]; jobs = int(sys.argv[5]) if len(sys.argv) > 5 else 4
    res = json.load(open(inp)); done = json.load(open(out)) if os.path.exists(out) else {}
    todo = [(cli, n, o) for n, o in res.items() if n not in done]; print(f"{len(todo)} to re-measure", flush=True)
    with ProcessPoolExecutor(jobs) as pp:
        for f in as_completed([pp.submit(one, a) for a in todo]):
            n, o = f.result(); done[n] = o; json.dump(done, open(out + ".tmp", "w")); os.replace(out + ".tmp", out); print(n, flush=True)
