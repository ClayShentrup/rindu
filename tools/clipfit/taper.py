"""(builder 11) the taper as poscap.py --taper reads it: {"off": {"feature", "par"}, "on": {...}} (taperfit.py --write), or a
constant ("par": [c, c, 0, 1]); a 7-entry par is taperfit2's law (lo, hA, hB, f0, f1, s0, s1: the top a smoothstep in Sag, Rindu.h
CapLaw); returns per state a function of the knobs (the local cap, as Rindu.h computes it)"""
import json
import taperfit as TF, taperfit2 as T2
def one(e):
    if len(e["par"]) == 10:   # taperfit3's law: (lA, lB, l0, l1, hA, hB, f0, f1, s0, s1), the low plateau over lo_feature
        import taperfit3 as T3; lg = e.get("lo_feature", "none")
        return lambda ck: float(T3.law(e["par"], [TF.feats(ck)[e["feature"]]], [dict(TF.BASE, **ck)["sag"]], [dict(TF.BASE, **ck)[lg] if lg != "none" else 0.0])[0])
    if len(e["par"]) == 7: return lambda ck: float(T2.cap(e["par"], [TF.feats(ck)[e["feature"]]], [dict(TF.BASE, **ck)["sag"]])[0])
    return lambda ck: float(TF.taper(e["par"], TF.feats(ck)[e["feature"]]))
def load(path):
    return {st: one(e) for st, e in json.load(open(path)).items()}
