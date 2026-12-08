"""The dynamics gates' windows from Clip 0 itself (the lead, 2026-12-04: reference over generic): at each context, Clip 0 at the gain knob -0.5
and +0.5 (the pdl window's one gain unit), per DI: the crest factor (99.9th percentile over rms), PSR (true peak over integrated loudness) and,
on the soft picks, the 99.9th-percentile level and rms; the window for each metric = the four DIs' largest |change| over that unit (the soft
picks' own). A cell solution fails a gate if its change from Clip 0 exceeds the window (or 0.5 dB, whichever is larger: a floor where one unit
moves nothing). Pumping keeps the suite's rule (pump_db over Clip 0's own rise).
  dynwin.py CLI "ctx1|..." """
import sys, os, json, numpy as np
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_eval as CE
import amp_sanity as A
def met(amp, PM, x, kn):
    y = amp.render(x, kn); r = np.sqrt(np.mean(y ** 2)); return (float(20 * np.log10(np.percentile(np.abs(y), 99.9) / r)), float(20 * np.log10(np.abs(y).max()) - PM.loudness(y)[0]), float(20 * np.log10(np.percentile(np.abs(y), 99.9))), float(20 * np.log10(r)))
def one(args):
    cli, n, ck = args
    spec = json.load(open(CE.SPEC)); amp = A.Amp(spec, cli); PM = A._perceptual(); cc = spec["clip_character"]; st = CE.stimuli(cc)
    v = float(ck.get("volume", 3)); a, b = (v - 0.5, v + 0.5) if 0.5 <= v <= 9.5 else ((0, 1) if v < 0.5 else (9, 10))
    dis = [x for _, x, _ in st[:4]]; soft = [x for sn, x, _ in st if "soft" in sn][0]
    lo = [met(amp, PM, x, dict(ck, clip=0, volume=a)) for x in dis + [soft]]; hi = [met(amp, PM, x, dict(ck, clip=0, volume=b)) for x in dis + [soft]]
    w = {"crest": max(abs(h[0] - l[0]) for h, l in zip(hi[:4], lo[:4])), "psr": max(abs(h[1] - l[1]) for h, l in zip(hi[:4], lo[:4])),
         "soft_peak": abs(hi[4][2] - lo[4][2]), "soft_crest": abs((hi[4][2] - hi[4][3]) - (lo[4][2] - lo[4][3]))}
    return n, w
if __name__ == "__main__":
    cli = sys.argv[1]; names = sys.argv[2].split("|"); ctx = {}
    for f in ("front_wide.json", "front_fit.json", "front_hot.json"): ctx.update(json.load(open(f)))
    with ProcessPoolExecutor(4) as pp: res = dict(pp.map(one, [(cli, n, ctx[n]["knobs"]) for n in names]))
    json.dump(res, open("dynwin.json", "w"), indent=1)
    for n, w in res.items(): print(f"{n}: one gain unit at Clip 0 moves crest {w['crest']:.2f} dB, PSR {w['psr']:.2f}, soft-pick peak {w['soft_peak']:.2f} and crest {w['soft_crest']:.2f}", flush=True)
