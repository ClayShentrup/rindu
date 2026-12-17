"""DC on Rindu's controls (2.2, 2026-12-14; the method Rickhouse's builder used, adapted: a control with DC across it crackles or
pops when it moves).
From the netlist's operating point (hardware/spice/rindu.cir.tmpl via verify_rindu.build_net, the input 1M to ground), every
op-amp the netlist has as an ideal VCVS gets a series offset source on its input and a bias-current source into its input
node (0 for the operating point). One .op per source gives its DC sensitivity; the worst case by superposition:
  worst = |op| + sum |dV/dVos_i| Vos_i,max + sum |dV/dIb_i| Ib_i,max
Gain stages: the offset is input-referred and the stage's noise gain carries it (EA/EB, x0.6: an inverting 0.6 has noise gain
1.6, so the VCVS-input offset is Vos x 1.6 / 0.6). The Sag chain (rectifier x50, ideal diode, V-to-I) is non-linear (abs, max)
and is run directly with its offsets at their maxima (separately: sag.py).
Data sheets: TI SLOS080W (Jul 2025) TL072 (C grade, the BOM's plain part): Vos 10 mV max at 25 C, 13 mV full range (0-70 C);
Ib 200 pA max at 25 C, 7 nA full range. TI SBOS484D (Apr 2016) OPA1641: Vos 3.5 mV max, Ib 20 pA max at 25 C (no hot maximum
in the table: 1.3 nA by the JFET doubling per 10 C to 85 C, an estimate).
    potdc.py OUT.json          the pots, every control at 0 / 5 / 10 and Clip over its travel
    potdc.py --sag             the Sag rail at rest against the Sag chain's op-amps' offsets"""
import sys, os, re, json, subprocess, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ngrun   # (2026-12-16) every ngspice run checked: exit status, no errors, reached its end, not zero or constant
import verify_rindu as V

TL = dict(vos25=10e-3, voshot=13e-3, ib25=200e-12, ibhot=7e-9)
OPA1641 = dict(vos25=3.5e-3, voshot=3.5e-3, ib25=20e-12, ibhot=1.3e-9)
# (2.2, Glass's V1 servo) OPA2192: Vos 25 uV max at 25 C, 50 uV over 0-85 C (its drift bound); Ib 20 pA max at 25 C, 5 nA taken at
# 85 C (conservative: its own table's hot maximum is lower)
OPA2192 = dict(vos25=25e-6, voshot=50e-6, ib25=20e-12, ibhot=5e-9)
# (name, the VCVS line's regex, its input node, part, offset scale at the VCVS input (noise gain / signal gain))
# (2.2.0, the op-amp ruling 2026-12-15) one part, OPA2192, at every position (TL and OPA1641 above are kept for the record)
AMPS = [("pad", r"^EPAD g1p vbg in 0 ", "in", OPA2192, 1.0),
        ("volbuf", r"^EBUF1 b1 0 d1a 0 ", "d1a", OPA2192, 1.0),
        ("clipin", r"^EBUF3 fb 0 clc 0 ", "clc", OPA2192, 1.0),
        ("stackbuf", r"^EBUF2 sb 0 x 0 ", "x", OPA2192, 1.0),
        ("masterstage", r"^EMX mx 0 s5 0 ", "s5", OPA2192, 1.0),
        ("cutA", r"^EA oa 0 pa 0 ", "pa", OPA2192, 1.6 / 0.6),
        ("cutB", r"^EB ob 0 pb 0 ", "pb", OPA2192, 1.6 / 0.6),
        ("v1servo", r"^EBUF ms 0 lp 0 ", "lp", OPA2192, 1.0)]
NODES = "in g1 s1 s1b sx m lp vbg d1 d1a b1 v1 vw f clc fb fc x xl sb s1t s5 s2t s4 s6b mx gpi g2 pa pb oa ob ca cak cb cbk ca2 cb2 ga gb b4s qd1 qd2 p1 spk vs gfb vsg env".split()
PARTS = [("Volume", "top (v1-vw)", "v1", "vw"), ("Volume", "bottom (vw-0)", "vw", "0"),
         ("Treble", "top (s1t-s5)", "s1t", "s5"), ("Treble", "bottom (s5-s2t)", "s5", "s2t"),
         ("Bass", "rheostat (s4-s6b)", "s4", "s6b"), ("Body", "rheostat (s6b-0)", "s6b", "0"),
         ("Master", "track top (s5, the stack's output)", "s5", "0"),
         ("Clip", "pot (x-xl)", "x", "xl"), ("Clip", "top (x)", "x", "0"),
         ("Cut", "side A (ca-cak)", "ca", "cak"), ("Cut", "side B (cb-cbk)", "cb", "cbk"), ("Cut", "track (ca)", "ca", "0"),
         ("Glass", "feedback pot (vs-gfb)", "vs", "gfb"), ("Glass", "V1 source rheostat (s1-sx, then 220u to the servo)", "s1", "sx"), ("Glass", "V1's 220u (sx-m)", "sx", "m"), ("Glass", "V1's fixed R0 (s1-s1b)", "s1", "s1b"),
         ("Glass", "V1 bias divider (vbg, fixed)", "vbg", "0"),
         ("Power amp", "LM3886 input (p1)", "p1", "0"), ("Power amp", "pair's differential (qd1-qd2)", "qd1", "qd2")]

# (variant, as Rickhouse's work/potdc) the electrolytics' leakage as a resistor across each: 0.03 CV uA after 1 min at rated voltage,
# 20 C (Nichicon's catalog form), taken as ohmic down to millivolts (conservative: real leakage at a few mV is far lower):
# R = 1 / (0.03e-6 C[uF]) ohm, divided by POTDC_LEAKX (10 for a hot, aged part). Which: CX (Glass's V1 branch, 220u) and POTDC_ELYT_EXTRA
LEAKX = float(os.environ.get("POTDC_LEAKX", "0"))
ELYT = ("CX",) + tuple(os.environ.get("POTDC_ELYT_EXTRA", "").split())
def leak(net):
    if not LEAKX: return net
    out = []
    for ln in net.splitlines():
        out.append(ln); p = ln.split()
        if p and p[0] in ELYT:
            c = float(p[3].lower().replace("u", "e-6").replace("n", "e-9")); out.append(f"RLK{p[0]} {p[1]} {p[2]} {1 / (0.03e-6 * c * 1e6) / LEAKX:.6g}")
    return "\n".join(out)

def instrument(net):
    srcs = []; net = leak(net)
    net = re.sub(r"^AIN .*$", "RIN in 0 1Meg", net, flags=re.M)
    for nm, pat, node, part, sc in AMPS:
        m = re.search(pat + ".*$", net, flags=re.M); assert m, nm
        ln = m.group(0); new = ln.replace(f" {node} 0 ", f" os_{nm} 0 ", 1)
        net = net.replace(ln, f"VOS_{nm} os_{nm} {node} DC 0\nIB_{nm} {node} 0 DC 0\n{new}")
        srcs += [("vos", nm, part, sc), ("ib", nm, part, 1.0)]
    # the two Cut buffers that drive the gates (behavioral: out = in + bias - 4 V) and the bias follower: an output offset
    for nm, pat, rep in (("gbufA", r"^BA2 ca2 0 V=V\(ca\)\+V\(b4s\)-4$", "BA2 ca2 0 V=V(ca)+V(b4s)-4+V(vo_gbufA)"),
                         ("gbufB", r"^BB2 cb2 0 V=V\(cb\)\+V\(b4s\)-4$", "BB2 cb2 0 V=V(cb)+V(b4s)-4+V(vo_gbufB)"),
                         ("biasfol", r"^BB4S b4s 0 V=V\(b4n\)$", "BB4S b4s 0 V=V(b4n)+V(vo_biasfol)")):
        net, n = re.subn(pat, f"VOS_{nm} vo_{nm} 0 DC 0\n" + rep, net, flags=re.M); assert n == 1, nm
        srcs.append(("vos", nm, OPA2192, 1.0))
    # G (the wiper's buffer, behavioral: its swing) and the Glass buffer: output offsets (Vos x noise gain: 1, and 1 + KFB)
    net, n = re.subn(r"^EG gbo 0 VALUE=\{gswing\(V\(vw\)\)\}$", "VOS_gbuf vo_gbuf 0 DC 0\nEG gbo 0 VALUE={gswing(V(vw))+V(vo_gbuf)}", net, flags=re.M); assert n == 1
    srcs.append(("vos", "gbuf", OPA2192, 1.0))
    m = re.search(r"^EG2 g2 b4g gfb 0 -(\S+)$", net, flags=re.M); assert m
    net = net.replace(m.group(0), f"VOS_glassbuf vo_glassbuf 0 DC 0\nEG2 g2q b4g gfb 0 -{m.group(1)}\nEGQ g2 g2q vo_glassbuf 0 1")
    srcs.append(("vos", "glassbuf", OPA2192, 1 + float(m.group(1))))
    net, n = re.subn(r"^RBB m15 b4n 127k$", "RBB m15 b4n 127k\nIB_biasfol b4n 0 DC 0", net, flags=re.M); assert n == 1
    srcs.append(("ib", "biasfol", OPA2192, 1.0))
    net = re.sub(r"^\.tran .*$", "", net, flags=re.M)
    net = net.replace("reltol=1e-4 abstol=1e-8 vntol=1e-6", "reltol=1e-9 abstol=1e-12 vntol=1e-10")
    net = re.sub(r"\.control.*?\.endc", "", net, flags=re.S)
    return net, srcs

def one(kn):
    net, srcs = instrument(V.build_net(**kn))
    pr = "print " + " ".join(f"v({n})" for n in NODES)
    ctl = [".control", "op", "echo @@base", pr]
    for kind, nm, part, sc in srcs:
        el = f"{kind}_{nm}".lower(); unit = 1e-3 if kind == "vos" else 1e-9
        ctl += [f"alter {el} dc = {unit:g}", "op", f"echo @@{kind}:{nm}", pr, f"alter {el} dc = 0"]
    ctl += [".endc", ".end"]
    d = tempfile.mkdtemp(); open(os.path.join(d, "f.cir"), "w").write(net.replace(".end\n", "") + "\n" + "\n".join(ctl) + "\n")
    out = ngrun.run("f.cir", d, timeout=3000).stdout
    blocks, cur = {}, None
    for ln in out.splitlines():
        if ln.startswith("@@"): cur = ln[2:].strip(); blocks[cur] = {}
        m = re.match(r"^v\((\w+)\) = ([-\d\.e\+]+)", ln.strip())
        if m and cur: blocks[cur][m.group(1)] = float(m.group(2))
    if "base" not in blocks or len(blocks) != 1 + len(srcs) or any(len(b) < len(NODES) for b in blocks.values()): raise RuntimeError(out[-3000:])
    base = blocks["base"]; g = lambda b, n: 0.0 if n == "0" else b[n]
    res = {}
    for ctl_, part_, a, b in PARTS:
        v0 = g(base, a) - g(base, b); w = {"25": 0.0, "hot": 0.0}; contrib = []
        for kind, nm, part, sc in srcs:
            s = (g(blocks[f"{kind}:{nm}"], a) - g(blocks[f"{kind}:{nm}"], b)) - v0
            for t in ("25", "hot"):
                c = abs(s) / (1e-3 if kind == "vos" else 1e-9) * part[("vos" if kind == "vos" else "ib") + t] * (sc if kind == "vos" else 1.0)
                w[t] += c
                if t == "hot": contrib.append((c, f"{kind} {nm}"))
        contrib.sort(reverse=True)
        res[f"{ctl_} | {part_}"] = dict(op=v0, worst25=abs(v0) + w["25"], worsthot=abs(v0) + w["hot"], top=[f"{n} {c * 1e3:.3g} mV" for c, n in contrib[:3] if c > 1e-7])
    res["_base"] = base
    return res

# the Sag chain: non-linear (abs, max), so run directly with its offsets at their maxima, all adding: the rectifier (x50, noise gain
# 51, then the full-wave stage: bound 51 Vos + 2 Vos), the ideal diode (+Vos), the V-to-I converter (+Vos)
def rail(sag, vos):
    net = V.build_net(sag=sag)
    net = re.sub(r"^AIN .*$", "RIN in 0 1Meg", net, flags=re.M)
    net, n1 = re.subn(r"^(BREC rec 0 V=.*)$", lambda m: m.group(1) + f"+{53 * vos:g}", net, flags=re.M)
    net, n2 = re.subn(r"^BCHG 0 env I=max\(V\(rec\)-V\(env\),0\)/2.2k$", f"BCHG 0 env I=max(V(rec)-V(env)+{vos:g},0)/2.2k", net, flags=re.M)
    net, n3 = re.subn(r"^BSINK adj 0 I=min\((.*)\)/1000$", lambda m: f"BSINK adj 0 I=max(min({m.group(1).split(',')[0]}+{vos:g},{m.group(1).split(',')[1]}),0)/1000", net, flags=re.M)
    assert n1 == n2 == n3 == 1, (n1, n2, n3)
    net = re.sub(r"^\.tran .*$", "", net, flags=re.M); net = re.sub(r"\.control.*?\.endc", "", net, flags=re.S)
    net = net.replace("reltol=1e-4 abstol=1e-8 vntol=1e-6", "reltol=1e-9 abstol=1e-12 vntol=1e-10").replace("CADJ adj 0 22u IC=22.75", "CADJ adj 0 22u")
    d = tempfile.mkdtemp(); open(os.path.join(d, "f.cir"), "w").write(net.replace(".end\n", "") + "\n.control\nop\nprint v(vsg) v(env) v(rec) v(b4s) v(adj)\n.endc\n.end\n")
    out = ngrun.run("f.cir", d).stdout
    return {m.group(1): float(m.group(2)) for m in re.finditer(r"v\((\w+)\) = ([-\d\.e\+]+)", out)}
def sag_table():
  for nm, vos in (("ideal", 0.0), ("OPA2192 25 C (25 uV)", 25e-6), ("OPA2192 0-85 C (50 uV)", 50e-6), ("TL072B 25 C (3 mV)", 3e-3), ("TL072 25 C (10 mV)", 10e-3), ("TL072 0-70 C (13 mV)", 13e-3)):
      row = []
      for s in (0, 2.5, 5, 7.5, 10):
          r = rail(s, vos); row.append(f"Sag {s:g}: rail {r['vsg']:.3f} V (env {r['env'] * 1e3:.1f} mV, bias {r['b4s']:.3f})")
      print(f"{nm:24s} " + "; ".join(row), flush=True)

if __name__ == "__main__":
    if sys.argv[1:] == ["--sag"]: sag_table(); sys.exit(0)
    out = sys.argv[1]
    sets = [("defaults", {})]
    for k in ("volume", "treble", "bass", "body", "master", "cut", "glass", "sag"):
        sets += [(f"{k} {v:g}", {k: v}) for v in (0.0, 5.0, 10.0)]
    sets += [(f"clip {s:g}", {"clip": float(s)}) for s in (0, 0.1, 0.5, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10)]
    allr = {}
    for nm, kn in sets:
        allr[nm] = one(kn); print(nm, "done", flush=True)
        json.dump(allr, open(out, "w"), indent=1)
    for p in [k for k in allr["defaults"] if k != "_base"]:
        w25 = max((v[p]["worst25"], s) for s, v in allr.items()); wh = max((v[p]["worsthot"], s, v[p]["top"]) for s, v in allr.items())
        op = max((abs(v[p]["op"]), s) for s, v in allr.items())
        print(f"{p:48s} at rest {op[0] * 1e3:8.3f} mV ({op[1]}); worst 25 C {w25[0] * 1e3:8.3f} mV ({w25[1]}); hot {wh[0] * 1e3:8.3f} mV ({wh[1]}) {wh[2]}")
    st = [allr[s]["_base"] for s in allr if s.startswith("clip")]
    print("Clip 0 to 10: the LM3886's input moves %.3g uV, the pair's differential %.3g uV (at rest)" % (1e6 * (max(b["p1"] for b in st) - min(b["p1"] for b in st)), 1e6 * (max(b["qd1"] - b["qd2"] for b in st) - min(b["qd1"] - b["qd2"] for b in st))))
