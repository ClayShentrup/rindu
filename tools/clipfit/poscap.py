"""(builder 11, the lead's procedure 2026-12-04) Clip's per-context ceiling at every output position.
For each pooled context: the largest internal Clip c (on a 0.05 grid, at most the state's ceiling: 2.0 pedal out, 1.0 pedal in) at
which the strict hold passes at c AND c/2 (t <= 0.9; as heldcap.py) with the existing rules applied per position (Line, Cab,
Mic (classic), Mic (SM57)): each stimulus's loudness change <= 1 LU, its pdl change <= max(W, 0.4) (not the soft picks), the mean
pdl change <= max(mean W, 0.2); W the one-gain-unit window (Volume +/- 0.5 at Clip 0) at that position. One Mic (classic) render
and one Line render per stimulus; Cab and SM57 are micfilt's filters on the classic render (nulled against the engine, -142 dB).
Laws: the tables (R.point) + the hold law's offsets (pedal out; zero pedal in) + a pedal-in makeup slope (--kon, dB per unit of c).
  poscap.py CLI --set pool|s6262 [--kon S] [--jobs N] [--out F] [--fixed C_OFF,C_ON | --taper taper.json]
  --fixed / --taper: certification mode, no search: each context at its cap c* and c*/2 only."""
import sys, os, json, argparse, numpy as np
from concurrent.futures import ProcessPoolExecutor, as_completed
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_refit3 as R, clip_eval as CE, holdlaw as H, micfilt as M
import amp_sanity as A
POS = ("line", "cab", "classic", "sm57")
# (the lead's ruling 2026-12-05) pdl is judged at Cab, Mic (classic) and Mic (SM57) only (Line feeds the player's own IR: the distortion
# heard depends on it; Cab..SM57 span dark to bright); loudness at all four
PDL_POS = ("cab", "classic", "sm57")
CMAX = {"off": 2.0, "on": 1.0}
def lu_sig(P_, p): return M.lineband(P_[p]) if p == "line" else P_[p]   # (the ruling 2026-12-05: Line's loudness through the bright band)
def is_on(ck): return ck.get("drive", 0) >= 0.05

def pooled(cli):
    from diag import load
    D = load(); rows = {r[0]: r for r in json.load(open("caprows3.json"))}; cs = json.load(open("capsample.json")); ctx = {}
    for f in ("front_wide.json", "front_fit.json", "front_hot.json"): ctx.update(json.load(open(f)))
    out = [(n, cs[n]["knobs"] if n in cs else ctx[n]["knobs"]) for n in D]
    spec = json.load(open(CE.SPEC)); amp = A.Amp(spec, cli)
    out += [(f"s4242 {n.split()[-1]}", ck) for n, ck, _ in CE.contexts(amp, "heldout")]
    out += seed_draw(5151, 16)
    return out
def seed_draw(seed, per):
    pool = CE.random_contexts(seed, 40 * per); ctx = []; cnt = {False: 0, True: 0}
    for n, ck, v in pool:
        on = is_on(ck)
        if cnt[on] < per: cnt[on] += 1; ctx.append((f"s{seed} {n.split()[-1]}", ck))
    assert cnt[False] == cnt[True] == per
    return ctx

class Ctx:
    def __init__(s, cli, ck, kon):
        spec = json.load(open(R.SPEC)); spec['render_args'] = list(spec['render_args']) + ['cal_b', 'cal_g', 'cal_m']
        s.amp = A.Amp(spec, cli); s.PM = A._perceptual(); cc = spec["clip_character"]; s.alin = 10 ** (cc.get("linear_db", -40.0) / 20)
        s.st = CE.stimuli(cc); s.ck = ck; s.on = is_on(ck); s.kon = kon; s.W_ = json.load(open("holdlaw.json"))
        # Clip 0: each position's signal, its linear reference (not the soft picks), and the one-gain-unit window
        s.ref = [s.sig(x, dict(ck, clip=0), "soft" not in sn) for sn, x, _ in s.st]
        s.l0 = [{p: s.PM.loudness(lu_sig(r[0], p)) for p in POS} for r in s.ref]
        s.p0 = [{p: s.PM.pdl_of(r[0][p], r[1][p]) for p in PDL_POS} if r[1] else None for r in s.ref]
        g0 = float(ck["volume"]); a_, b_ = g0 - 0.5, g0 + 0.5; gp = (0.0, 1.0) if a_ < 0 else (9.0, 10.0) if b_ > 10 else (a_, b_)
        s.W = []
        for sn, x, _ in s.st:
            if "soft" in sn: s.W.append(None); continue
            pw = [s.sig(x, dict(ck, clip=0, volume=g), True) for g in gp]
            s.W.append({p: abs(s.PM.pdl_of(pw[1][0][p], pw[1][1][p]) - s.PM.pdl_of(pw[0][0][p], pw[0][1][p])) for p in PDL_POS})
    def sig(s, x, kn, lin):
        y = s.amp.render(x, kn); yn = s.amp.render(x, kn, cab=False); P = M.positions(y, yn)
        if not lin: return P, None
        yl = s.amp.render(x * s.alin, kn) / s.alin
        return P, {p: v for p, v in M.positions(yl, yl).items() if p in PDL_POS}
    def laws(s, c):
        p = R.point(s.ck, c); dg, dm = (0.0, 0.0) if s.on else H.offsets(s.W_, s.ck, c)
        km = s.kon * c if s.on else 0.0
        return dict(s.ck, clip=c, cal_b=round(p["b"], 6), cal_g=round(p["g"] + dg, 6), cal_m=round(p["m"] + dm + km, 6))
    def eval(s, c):
        kn = s.laws(c); rows = []; Rs = []
        for i, (sn, x, _) in enumerate(s.st):
            P, PL = s.sig(x, kn, s.p0[i] is not None)
            r = {"stim": sn, "lu": {p: s.PM.loud_delta(s.PM.loudness(lu_sig(P, p)), s.l0[i][p]) for p in POS}}
            if PL is not None: r["pdl"] = {p: s.PM.pdl_of(P[p], PL[p]) - s.p0[i][p] for p in PDL_POS}
            rows.append(r)
            if i < 4: Rs.append(s.PM.difference_R(s.ref[i][0]["classic"], P["classic"]))
        rr = rules(rows, s.W); t = max(abs(v) / L for _, v, L in rr); b = max(rr, key=lambda q: abs(q[1]) / q[2])
        return {"t": t, "bind": b[0], "bind_v": b[1], "bind_L": b[2], "R": float(np.mean(Rs)), "rows": rows,
                "worst_by_pos": {p: max(abs(v) / L for lb, v, L in rr if lb.endswith("@" + p)) for p in POS}}
def rules(rows, W):
    r = []
    for p in POS:
        pj = []
        for x, w in zip(rows, W):
            r.append((f"{x['stim']}|lu@{p}", x["lu"][p], 1.0))
            if "pdl" in x and p in PDL_POS: r.append((f"{x['stim']}|pdl@{p}", x["pdl"][p], max(w[p], 0.4))); pj.append((x["pdl"][p], w[p]))
        if p in PDL_POS: r.append((f"mean pdl@{p}", float(np.mean([q for q, _ in pj])), max(float(np.mean([w for _, w in pj])), 0.2)))
    lab = [q[0] for q in r]
    if len(lab) != len(set(lab)): raise SystemExit(f"poscap: duplicate rule labels (a stimulus-name collision): {sorted({x for x in lab if lab.count(x) > 1})}")   # (keyguard)
    return r

class Lazy:
    def __init__(s, cli, ck, kon): s.a = (cli, ck, kon); s.c = None; s.on = is_on(ck)
    def get(s):
        if s.c is None: s.c = Ctx(*s.a)
        return s.c
def search(n, cli, ck, kon, cfix, prior=None, cmax=None):
    LC = Lazy(cli, ck, kon); st = "on" if LC.on else "off"; T = {}
    Wp = prior["W"] if prior else None
    if prior:   # (the stored rows rejudged under the current rules: no render)
        for k, v in prior["evals"].items():
            rr = rules(v["rows"], Wp); b = max(rr, key=lambda q: abs(q[1]) / q[2])
            T[round(float(k), 6)] = dict(v, t=max(abs(q[1]) / q[2] for q in rr), bind=b[0], bind_v=b[1], bind_L=b[2], reused=True)
    def t(c):
        c = round(c, 6)
        if c not in T: T[c] = LC.get().eval(c)
        return T[c]["t"]
    if cfix is not None:   # certification: c* and c*/2 only
        cs = cfix[st] if isinstance(cfix[st], float) else cfix[st](ck); t(cs); t(cs / 2)
        return n, {"state": st, "knobs": ck, "cap": cs, "evals": {str(k): v for k, v in T.items()}, "W": LC.get().W if LC.c or not Wp else Wp}
    cm = (cmax or CMAX)[st]; G = 0.05
    def passes(c): return c <= 0 or (t(c) <= 0.9 and t(c / 2) <= 0.9)
    if passes(cm): maxc = cm
    else:
        lo, hi = 0.0, (cm / 2 if t(cm / 2) > 0.9 else cm); it = 0
        if hi == cm: lo = cm / 2
        while True:
            while True:
                k0 = int(np.floor(lo / G + 1e-9)) + 1; k1 = int(np.ceil(hi / G - 1e-9)) - 1
                if k1 < k0: break
                tl = t(lo) if lo > 0 else 0.0; th = t(hi)
                if it % 2 == 0 and th > tl: g = lo + (0.9 - tl) / (th - tl) * (hi - lo)
                else: g = 0.5 * (lo + hi)
                k = min(max(int(round(g / G)), k0), k1); g = round(k * G, 6); it += 1
                if t(g) <= 0.9: lo = g
                else: hi = g
            if lo <= 0 or t(lo / 2) <= 0.9: break
            hi = lo / 2; lo = 0.0   # (not monotone: the half fails; search under it)
        maxc = lo
    ev = {str(k): v for k, v in T.items()}
    binding = None
    fails = [(float(k), v) for k, v in T.items() if v["t"] > 0.9]
    if fails: c_, v_ = min(fails, key=lambda q: q[0]); binding = {"c": c_, "t": v_["t"], "row": v_["bind"], "v": v_["bind_v"], "L": v_["bind_L"]}
    return n, {"state": st, "knobs": ck, "maxc": maxc, "binding": binding, "evals": ev, "W": LC.c.W if LC.c else Wp, "rendered": LC.c is not None}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cli"); ap.add_argument("--set", default="pool"); ap.add_argument("--kon", type=float, default=0.0)
    ap.add_argument("--jobs", type=int, default=4); ap.add_argument("--out"); ap.add_argument("--only", default=None)
    ap.add_argument("--fixed", default=None); ap.add_argument("--cmax", default=None, help="OFF,ON: the search bounds (default 2.0,1.0)"); ap.add_argument("--reuse", default=None); ap.add_argument("--taper", default=None); ap.add_argument("--per", type=int, default=32)
    a = ap.parse_args()
    ctx = pooled(a.cli) if a.set == "pool" else list(json.load(open(a.set[5:])).items()) if a.set.startswith("file:") else seed_draw(int(a.set[1:]), a.per)
    if a.only == "on": ctx = [q for q in ctx if is_on(q[1])]
    elif a.only == "off": ctx = [q for q in ctx if not is_on(q[1])]
    cfix = None
    if a.cmax: CMAX["off"], CMAX["on"] = (float(v) for v in a.cmax.split(","))
    if a.fixed: f = [float(v) for v in a.fixed.split(",")]; cfix = {"off": f[0], "on": f[1]}
    if a.taper:
        import taper as TP; cfix = TP.load(a.taper)
    out = a.out or f"poscap_{a.set}_k{a.kon:g}.json"; res = json.load(open(out)) if os.path.exists(out) else {}
    jobs = [(n, ck) for n, ck in ctx if n not in res]
    print(f"{len(ctx)} contexts, {len(res)} done, {len(jobs)} to run -> {out}", flush=True)
    with ProcessPoolExecutor(a.jobs) as pp:
        prior = json.load(open(a.reuse)) if a.reuse else {}
        def cf(ck):   # (the local caps as numbers: the taper's functions don't cross to the workers)
            if cfix is None: return None
            return {k: (f if isinstance(f, float) else float(f(ck))) for k, f in cfix.items()}
        fut = [pp.submit(search, n, a.cli, ck, a.kon, cf(ck), prior.get(n), dict(CMAX)) for n, ck in jobs]
        for f in as_completed(fut):
            n, o = f.result(); res[n] = o; json.dump(res, open(out + ".tmp", "w")); os.replace(out + ".tmp", out)
            if "maxc" in o:
                b = o["binding"]; print(f"{n} [{o['state']}]: max c {o['maxc']:.2f}" + (f"; binds at c {b['c']:.2f}: t {b['t']:.2f} {b['row']} {b['v']:+.2f} (limit {b['L']:.2f})" if b else "") + "; evals " + " ".join(f"{float(k):.2f}:{v['t']:.2f}" for k, v in sorted(o["evals"].items(), key=lambda q: float(q[0]))), flush=True)
            else:
                print(f"{n} [{o['state']}] cap {o['cap']:.3f}: " + "; ".join(f"c {float(k):.3f}: t {v['t']:.2f} R {v['R']:.3f} ({v['bind']})" for k, v in o["evals"].items()), flush=True)
