import time, json, poscap as P
ctx = dict(P.seed_draw(5151, 16)); ck = ctx["s5151 17"]
t0 = time.time(); C = P.Ctx("../bin/g15/rindu_cli", ck, 0.0); t1 = time.time()
e = C.eval(1.5); t2 = time.time()
print(f"init {t1-t0:.0f}s eval {t2-t1:.0f}s; t {e['t']:.3f} bind {e['bind']} {e['bind_v']:+.3f} R {e['R']:.3f}", e["worst_by_pos"])
for r in e["rows"]: print(r["stim"][:30], {p: round(v, 2) for p, v in r["lu"].items()}, {p: round(v, 2) for p, v in r.get("pdl", {}).items()})
print({p: [round(w[p], 2) for w in C.W if w] for p in P.POS})
