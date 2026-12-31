#!/usr/bin/env python3
"""opnoise.py: the hiss at the speaker with the op-amps' own voltage noise in (the coordinator's ruling 2026-12-15, condition 2).

The netlist (hardware/spice/rindu.cir.tmpl via verify_rindu.build_net) has every op-amp as a noiseless controlled source, and the
plug-in has no noise at all. Here each position's output gets its part's sheet voltage noise times the stage's noise gain, as a
noise resistor rebuffered into its output (Rn = (en NG)^2 / 4kT). ngspice .noise at the speaker (v(spx)), input shorted (the
pad's 1.11k source as built), 20 Hz-20 kHz, A-weighted; Volume 3/7/10 x Glass 0/10, the other knobs at build_net's defaults.
Printed per cell: the noiseless hiss, every position an OPA2192 (5.5 nV/rtHz, SBOS620E), the servo's share, the SNR re a 100 mV
rms 1 kHz input, and the same without V1's servo filter (100R into 1000u), with the filter's effect on the response. Current
noise (1.5 fA/rtHz into at most 1M: 1.5 nV/rtHz) is left out.

    python3 hardware/verify/opnoise.py [--per-position] [--part TL072H]
    git archive v2.1.1 hardware | tar -x -C /tmp/r211 && python3 hardware/verify/opnoise.py --audit /tmp/r211 [--per-position] [--rails]

--audit (2026-12-16) is the hiss gate: every behavioral and ideal element of both versions' netlists listed against what it stands
for and whether its noise is counted (a missing element, or a gap 2.2 added that 2.1.1 did not have, fails), then 2.2 against 2.1.1
on the same counting at the same knob numbers: 2.2 at or below 2.1.1 (on the TL07xM's white 18 nV, the reading most favorable to
2.1.1), A-weighted, with the LM3886 typical and again at its maximum. What is counted and what is not is printed with every run; the
figures are not a hiss figure for the hardware beyond what is counted. --rails: each ideal supply's requirement (not a gate).
"""
import argparse, os, re, subprocess, sys, tempfile
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ngrun   # (2026-12-16) every ngspice run checked: exit status, no errors, reached its end, not zero or constant
import verify_rindu as V
from servo_check import unfilter

KT4 = 4 * 1.380649e-23 * 300.0
EN = {"OPA2192": 5.5e-9, "OPA1641": 5.1e-9, "TL072H": 37e-9, "TL072": 18e-9}   # nV/rtHz at 1 kHz: SBOS620E, SBOS484, SLOS080W 5.7 / 5.8


def subs(net):
    kv = float(re.search(r"^EBUF1 b1 0 d1a 0 (\S+)$", net, flags=re.M).group(1))
    kmix = float(re.search(r"^EMX mx 0 s5 0 \{(\S+)\*(\S+)\}$", net, flags=re.M).group(2))
    kfb = float(re.search(r"^EG2 \S+ \S+ \S+ 0 -(\S+)$", net, flags=re.M).group(1))
    return dict(KVOL=kv, MK=kmix / 0.28, KFB=kfb)


# (position, the netlist element, its noise gain from the net's values)
POS = [("input buffer", "EPAD", lambda s: 0.168), ("V1 servo", "EBUF", lambda s: 1.0), ("volume buffer", "EBUF1", lambda s: s["KVOL"]),
       ("G", "EG", lambda s: 1.0), ("Clip-in buffer", "EBUF3", lambda s: 1.0), ("stack buffer", "EBUF2", lambda s: 1.0),
       ("master stage", "EMX", lambda s: s["MK"]), ("Glass buffer", "EG2", lambda s: 1 + abs(s["KFB"])),
       ("PI stage A", "EA", lambda s: 1.6), ("PI stage B", "EB", lambda s: 1.6), ("Cut buffer A", "BA2", lambda s: 1.0),
       ("Cut buffer B", "BB2", lambda s: 1.0), ("bias follower", "BB4S", lambda s: 1.0)]


def add_noise(net, el, en_out):
    """the element's output node renamed, then rebuffered through a noise resistor (en_out at the output)"""
    m = re.search(rf"^({el}) (\S+) (\S+)(.*)$", net, flags=re.M); assert m, el
    out, ref, rn = m.group(2), m.group(3), en_out ** 2 / KT4
    return net.replace(m.group(0), f"{el} {el}_q {ref}{m.group(4)}\nR{el}_n {el}_q {el}_r {rn:.6g}\nR{el}_b {el}_r {ref} 1e15\nE{el}_o {out} {ref} {el}_r {ref} 1")


def run(net, ctl):
    net = re.sub(r"^AIN .*$", "VIN in 0 DC 0 AC 1", net, flags=re.M); net = re.sub(r"^\.model insrc .*$", "", net, flags=re.M)
    net = re.sub(r"^\.tran .*$", "", net, flags=re.M); a = net.index(".control"); b = net.index(".endc") + 5
    net = net[:a] + ".control\n" + ctl + "\n.endc" + net[b:]
    d = tempfile.mkdtemp(prefix="opnoise_"); open(os.path.join(d, "a.cir"), "w").write(net)
    ngrun.run("a.cir", d); return d


def aw(f):
    f2 = f * f
    return 12194 ** 2 * f2 * f2 / ((f2 + 20.6 ** 2) * np.sqrt((f2 + 107.7 ** 2) * (f2 + 737.9 ** 2)) * (f2 + 12194 ** 2)) / 0.79434639580


def noise_a(net):
    d = run(net, "noise v(spx) VIN dec 40 20 20k\nsetplot noise1\nwrdata nz.txt onoise_spectrum\n")
    z = np.loadtxt(os.path.join(d, "nz.txt")); f, s = z[:, 0], z[:, 1]
    return 20 * np.log10(np.sqrt(np.trapezoid((s * aw(f)) ** 2, f)))


def gains(net, fs=(20, 40, 82, 200, 1000)):
    d = run(net, "ac dec 200 20 1k\nwrdata ac.txt v(spx)\n"); z = np.loadtxt(os.path.join(d, "ac.txt"))
    g = 20 * np.log10(np.hypot(z[:, 1], z[:, 2])); return {f: float(np.interp(np.log10(f), np.log10(z[:, 0]), g)) for f in fs}


def add_boot(net, en):
    """(2026-12-16) the strings' bootstrap inverter (EBOOT, Glass above 3 and Clip above 0 only) and the Clip module's follower (ERET):
    the inverter's noise at its own + input, so the loop applies its
    noise gain (1 + Rf / (Rin + the divider's source)); at rest the strings do not conduct, so it reaches the speaker only through them"""
    if "\nEBOOT 0 xro nb 0 1e6" not in net: return net
    net = net.replace("\nEBOOT 0 xro nb 0 1e6", f"\nEBOOT 0 xro nb nbq 1e6\nRBOOT_n nbq 0 {en ** 2 / KT4:.6g}")
    return add_noise(net, "ERET", en)   # (the Clip module's follower, unity)


def all_parts(net, s, part):
    for nm, el, ngf in POS: net = add_noise(net, el, EN[part] * ngf(s))
    return add_boot(net, EN[part])


# ------------------------------------------------------------------------------------------------------------------------------
# The audit (2026-12-16, the family's after UH-20's hiss model omitted a stage it carried as a behavioral element). Every
# behavioral or ideal element (B, E, G, F, H sources, ideal op-amps, and every ideal V / I source, zero-valued ones included) of
# each version's netlist is listed with what real part it stands for and whether that part's noise, and its resistors', are in
# the figure. An element missing from its version's table fails; the uncounted ones in the signal path are printed every run;
# one that 2.2 added (not in 2.1.1's netlist) or changed and left uncounted fails the gate. The comparison with 2.1.1 is like for
# like: both netlists through the same counting at the same knob numbers. Counted, beyond the netlist's own resistors and JFETs
# (their thermal, shot and the vendor card's flicker noise, by .noise):
#   - each op-amp position's voltage noise from its sheet's two densities (white plus 1/f, en^2 = w^2 (1 + fc/f)) times the
#     stage's noise gain, by its transfer to the speaker; its input current noise into the impedance its + input sees, where that
#     input's network is in the netlist;
#   - the LM3886's sheet input noise (IHF-A, input-referred) at the netlist's own gain, which rests on one assumption: the pad
#     (0.15 x 0.75 in 2.2, 0.15 in 2.1.1) sits at its input and it then gains |KPWR| / pad (10.8 into 8 ohms in both); typical
#     scored, maximum beside it; the 0.1R sense resistor's thermal noise folded in at its input;
#   - 2.2's V1 bias (an LM4040-2.5, 35 uVrms typical 10 Hz-10 kHz, SNOS633N, through 14.0k / 975R into 470u) and 2.1.1's passive
#     pad (Thevenin 82k), as noise-only sources: the transfer is unchanged;
#   - the model-only resistors (the LM3886's coupling, bandwidth and 70R equivalent: RHP, RK1, RK2, RS70) made noiseless
#     (each a G element of the same conductance).
LM3886 = dict(typ=2.0e-6, max=10e-6, src="SNAS091: input noise 2.0 uV typical, 10 uV maximum, IHF-A, RIN 600R, input-referred")
LM4040_EN = 35e-6 / np.sqrt(9990.0)          # SNOS633N: 35 uVrms, 10 Hz-10 kHz, typical only (white assumed)
LM337_EN = 0.003e-2 * 17.75 / np.sqrt(9990.0)  # SLVS047L: 0.003 % of VO rms, 10 Hz-10 kHz, typical only (white assumed): 532 uVrms
# (the coordinator's ruling, 2026-12-16) the -17.75 V rail reaches the speaker only through the power pair's imbalance, so its transfer
# is measured with the pair mismatched: the drain resistors and the source resistors opposite at 5 % (the BOM states no tolerance for
# them: the widest common one), and the two J201s at the sheet's Idss extremes (0.2 and 1.0 mA, ON Semi J201: Beta scaled at the
# card's Vp), an unselected pair, the most a build can be off
MISMATCH = dict(r=0.05, idss=(0.2e-3, 1.0e-3))


def mismatched(net):
    for a, b, sg in (("RQD1", "4.7k", 1), ("RQD2", "4.7k", -1), ("RQS1", "1k", 1), ("RQS2", "1k", -1)):
        v = float(b.rstrip("k")) * 1e3 * (1 + sg * MISMATCH["r"])
        net, n = re.subn(rf"^({a} \S+ \S+) {b}$", rf"\g<1> {v:.6g}", net, flags=re.M); assert n == 1, a
    idss0 = 1.304e-3 * 0.5961 ** 2; lib = None
    m = re.search(r"^\.include (\S*j201_ps\.lib)$", net, flags=re.M); assert m
    lib = open(m.group(1)).read(); sub = lib[lib.index(".subckt J201MX "):]; sub = sub[:sub.index(".ends J201MX") + len(".ends J201MX")]
    extra = ""
    for tag, idss in zip(("A", "B"), MISMATCH["idss"]):
        t = sub.replace("J201MX ", f"J201MM{tag} ", 1).replace("J201MXC", f"J201MM{tag}C").replace(".ends J201MX", f".ends J201MM{tag}")
        t = t.replace("Beta=1.304m", f"Beta={1.304e-3 * idss / idss0:.6g}"); assert t.count("Beta=") == 1
        extra += "\n" + t + "\n"
    net = re.sub(r"^(XJ6 \S+ \S+ \S+) J201MX$", r"\1 J201MMA", net, flags=re.M); net = re.sub(r"^(XJ7 \S+ \S+ \S+) J201MX$", r"\1 J201MMB", net, flags=re.M)
    return net.replace(m.group(0), m.group(0) + extra)


def fit2(e1, f1, e2, f2):
    """white density and 1/f corner through a sheet's two densities: en^2 = w^2 (1 + fc / f)"""
    r = (e1 / e2) ** 2; fc = (r - 1) / (1 / f1 - r / f2); return e1 / np.sqrt(1 + fc / f1), fc


PARTS = {"OPA2192": dict(zip(("w", "fc"), fit2(10.5e-9, 100, 5.5e-9, 1000)), i=1.5e-15,
                         src="SBOS620E: 5.5 nV/rtHz at 1 kHz, 10.5 at 100 Hz (VCM < V+ - 3 V); 1.5 fA/rtHz"),
         "TL072": dict(zip(("w", "fc"), fit2(37e-9, 1000, 21e-9, 10e3)), i=80e-15,
                       src="SLOS080 (current, all but TL07xM): 37 nV/rtHz at 1 kHz, 21 at 10 kHz; 80 fA/rtHz"),
         "TL072M": dict(w=18e-9, fc=0.0, i=10e-15,
                        src="SLOS080 TL07xM: 18 nV/rtHz at 1 kHz, white (no 1/f figure): the most favorable reading of 2.1.1's TL072")}

# (status, in the signal path, what it stands for and why). status: counted / partly (some of it uncounted) / uncounted / model
# (a modeling element with no part) / measure (a probe) / off (not in the audio path)
T22 = {
    "VDD": ("uncounted", True, "the 24 V JFET supply (V1, Top Boost, follower and PI drains through their loads): no supply designed yet"),
    "VB4": ("uncounted", True, "the 4 V bias at the PI's first gate (through 100k): no supply designed yet"),
    "VB4G": ("uncounted", True, "the 4 V bias under the Glass buffer (the PI's second gate): no supply designed yet"),
    "VVB": ("counted", True, "V1's bias: LM4040-2.5 through 14.0k / 975R into 470u (noise-only source)"),
    "VM15": ("counted", True, "the -17.75 V rail (an LM337, 0.003 % rms typical) into the pair's bias divider (127k): through the pair mismatched (MISMATCH)"),
    "ISET": ("uncounted", True, "the LM317's R1 current (its reference over 249R) and adjust current: the pair's rail, common-mode at the pair"),
    "VSNS": ("counted", True, "zero-valued: the 0.1R sense resistor in the speaker's return (its noise at the LM3886's input)"),
    "EPAD": ("counted", True, "input buffer: OPA2192 half driving 6.8k / 1.33k (its Thevenin 1.11k is RPAD)"),
    "EBUF": ("counted", True, "V1's servo: OPA2192 half (its 1M / 10u and 100R / 1000u are in the net)"),
    "EBUF1": ("partly", True, "volume buffer: OPA2192 half (counted); its gain network with Glass's gang A is behavioral (uncounted)"),
    "EG": ("counted", True, "G, the Volume wiper's buffer: OPA2192 half, unity"),
    "EBUF3": ("counted", True, "Clip-in buffer: OPA2192 half, unity"),
    "EBOOT": ("counted", True, "the strings' return inverter: OPA2192 half (RBI, RBF and the Glass module are in the net)"),
    "ERET": ("counted", True, "the strings' return follower: OPA2192 half (the Clip module is in the net)"),
    "EBUF2": ("counted", True, "stack buffer: OPA2192 half, unity"),
    "EMX": ("partly", True, "master stage: OPA2192 half (counted); the Master pot, the 0.28 divider and the stage's network with Glass's gang B are behavioral"),
    "EG2": ("partly", True, "Glass buffer: OPA2192 half (counted); its inverting network is behavioral"),
    "EA": ("partly", True, "PI stage A: OPA2192 half (counted); its x0.6 inverting network is behavioral"),
    "EB": ("partly", True, "PI stage B: OPA2192 half (counted); its x0.6 inverting network is behavioral"),
    "BA2": ("counted", True, "Cut buffer A: OPA2192 half, unity on the pair's bias"),
    "BB2": ("counted", True, "Cut buffer B: OPA2192 half, unity on the pair's bias"),
    "BREG": ("uncounted", True, "the LM317's output (the pair's 24 V rail): its noise, common-mode at the pair"),
    "BB4S": ("counted", True, "bias follower: OPA2192 half (113k / 127k / 698k are in the net); common-mode at the pair"),
    "BREC": ("off", False, "Sag sense: precision rectifier (the envelope)"),
    "BCHG": ("off", False, "Sag droop: ideal diode into 1u through 2.2k (the envelope)"),
    "BSINK": ("off", False, "Sag converter into the LM317's adjust node (the envelope; at Sag above 0 its noise is on the rail)"),
    "BPR": ("partly", True, "the pad and the LM3886: its sheet noise counted at the netlist's gain (an assumption); its network is behavioral"),
    "EBF": ("model", True, "the LM3886's input coupling (no part; RHP noiseless)"),
    "EK": ("model", True, "the LM3886's bandwidth (no part; RK1, RK2 noiseless)"),
    "EBS": ("model", True, "the LM3886's output behind its 70R equivalent (no part; RS70 noiseless)"),
    "BX": ("measure", False, "the speaker volts in the amp's scale"),
    "BRAILF": ("measure", False, "the rails' soft limit (never reached)"),
    "BVS": ("measure", False, "the speaker after the rails' limit (Glass's pickoff)"),
}
T211 = {
    "VDD": T22["VDD"], "VB4": T22["VB4"], "VB4G": T22["VB4G"], "ISET": T22["ISET"], "VSNS": T22["VSNS"],
    "EPAD": ("counted", True, "the passive pad (0.168, Thevenin 82k; noise-only source)"),
    "EBUF1": ("partly", True, "volume buffer: TL072 half (counted); its x1.066 network is behavioral"),
    "EBUF3": ("counted", True, "Clip buffer: TL072 half, unity"), "EBUF2": ("counted", True, "stack buffer: TL072 half, unity"),
    "EMX": ("uncounted", True, "the Master pot and the 0.28 divider (passive), behavioral"),
    "EG2": ("partly", True, "Glass buffer: TL072 half (counted); its network is behavioral"),
    "EA": ("partly", True, "PI stage A: TL072 half (counted); its x0.6 network is behavioral"),
    "EB": ("partly", True, "PI stage B: TL072 half (counted); its x0.6 network is behavioral"),
    "BA2": ("counted", True, "Cut buffer A: TL072 half"), "BB2": ("counted", True, "Cut buffer B: TL072 half"),
    "BREG": T22["BREG"],
    "BB4S": ("uncounted", True, "bias follower: TL072 half off the rail x 20/120 (the divider is behavioral); common-mode at the pair"),
    "BISE": ("off", False, "Sag sense (the envelope)"), "BSINK": T22["BSINK"],
    "BPR": T22["BPR"], "EBF": T22["EBF"], "EK": T22["EK"], "EBS": T22["EBS"], "BX": T22["BX"], "BRAILF": T22["BRAILF"], "BVS": T22["BVS"],
}
CHANGED22 = {"EBUF1": "its gain now carries Glass's gang A", "EMX": "an op-amp stage with Glass's gang B after the divider",
             "EPAD": "buffered, not passive", "BB4S": "a resistor divider off the rail and -17.75 V"}
# limits of the models themselves, common to both versions (printed with the inventory)
MODEL_LIMITS = [
    ("op-amp PSRR", "uncounted", "the op-amps' rails are not in either netlist (each op-amp an ideal source): infinite rejection"),
    ("op-amp current noise at gain networks", "uncounted", "where the stage's network is behavioral (EBUF1, EMX, EG2, EA, EB), the impedance its input sees is not known"),
    ("op-amp common-mode region", "assumed", "the OPA2192's 5.5 nV holds for VCM < V+ - 3 V (12.5 nV near V+): the op-amps' rails are not in the netlist"),
    ("LM3886 PSRR and ripple", "uncounted", "the +-35 V rails are ideal; SNAS091 gives 85 dB minimum"),
    ("op-amp 1/f", "counted", "the sheet's two densities, en^2 = w^2 (1 + fc/f)"),
    ("JFET noise", "counted", "the J201 cards' thermal, gate shot and flicker (Kf 60.54e-18, Af 0.5) by .noise"),
]
FICTITIOUS = ("RHP", "RK1", "RK2", "RS70")


def inventory(net, table):
    """(rows, missing, uncounted in the path): every B, E, G, F, H, V and I element of net against table"""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "spice")); import topology
    rows, missing, unc = [], [], []
    for el, v in topology.wiring(net).items():
        if v[0] not in "EBGFHVI" or el in ("VIN",): continue
        ent = table.get(el)
        if ent is None: missing.append(el); rows.append((el, "MISSING", True, "not in the inventory")); continue
        rows.append((el,) + ent)
        if ent[1] and ent[0] in ("partly", "uncounted"): unc.append(el)
    return rows, missing, unc


def noiseless_r(net, name):
    m = re.search(rf"^{name} (\S+) (\S+) (\S+)$", net, flags=re.M); assert m, name
    v = m.group(3).lower(); sc = {"k": 1e3, "meg": 1e6, "m": 1e-3}; mm = re.fullmatch(r"([0-9.e+-]+)(meg|k|m)?", v); assert mm, v
    r = float(mm.group(1)) * sc.get(mm.group(2), 1.0)
    return net.replace(m.group(0), f"G{name}_nl {m.group(1)} {m.group(2)} {m.group(1)} {m.group(2)} {1 / r:.12g}")


def mirror_in(net, node, tag, i_n):
    """a noise current i_n into node, loading nothing: a resistor's short-circuit noise current through a 0 V source, copied by F"""
    r = KT4 / i_n ** 2
    return net + f"\nVIN_{tag} in_{tag} 0 DC 0\nRIN_{tag} in_{tag} 0 {r:.6g}\nFIN_{tag} 0 {node} VIN_{tag} 1\n"


def prep(net, ver, part):
    """the noise-only additions: model-only resistors noiseless, the noise-only sources, the op-amps' current noise at + inputs"""
    for r in FICTITIOUS: net = noiseless_r(net, r)
    if ver == "2.2":
        m = re.search(r"^VVB vbg 0 DC (\S+)$", net, flags=re.M); assert m
        vb = float(m.group(1)); lo = 14.0e3 * vb / (2.5 - vb); rth = 14.0e3 * lo / (14.0e3 + lo)
        req = rth + (LM4040_EN * vb / 2.5) ** 2 / KT4; ceq = rth * 470e-6 / req     # the same density and the same 0.37 Hz pole
        net = net.replace(m.group(0), f"VVB vbgq 0 DC {vb}\nEVBN vbg vbgq nvb 0 1\nRVBN nvb 0 {req:.6g}\nCVBN nvb 0 {ceq:.6g}")
    else:
        m = re.search(r"^EPAD g1 0 in 0 (\S+)$", net, flags=re.M); assert m
        net = net.replace(m.group(0), f"EPAD g1q 0 in 0 {m.group(1)}\nEPADN g1 g1q npad 0 1\nRPADN npad 0 82k")
    for nm, el, ng, inp in POSV[ver]:
        if inp: net = mirror_in(net, inp, el, PARTS[part]["i"])
    if ver == "2.2" and "\nEBOOT 0 xro nb 0 1e6" in net: net = mirror_in(net, "nb", "EBOOT", PARTS[part]["i"])
    if ver == "2.2" and "\nERET xr 0 xcw 0 1" in net: net = mirror_in(net, "xcw", "ERET", PARTS[part]["i"])
    return net


# (position, element, noise gain, its + input where the netlist has that input's network)
POSV = {"2.2": [(nm, el, ng, inp) for (nm, el, ng), inp in zip(POS, (None, "lp", "d1a", "vw", "clc", "x", None, None, None, None, "ca", "cb", "b4n"))],
        "2.1.1": [("volume buffer", "EBUF1", lambda s: 1.066, "d1a"), ("Clip buffer", "EBUF3", lambda s: 1.0, "f"),
                  ("stack buffer", "EBUF2", lambda s: 1.0, "x"), ("Glass buffer", "EG2", lambda s: 1 + abs(s["KFB"]), None),
                  ("PI stage A", "EA", lambda s: 1.6, None), ("PI stage B", "EB", lambda s: 1.6, None),
                  ("Cut buffer A", "BA2", lambda s: 1.0, "ca"), ("Cut buffer B", "BB2", lambda s: 1.0, "cb"),
                  ("bias follower", "BB4S", lambda s: 1.0, None)]}
GRID = "dec 40 20 20k"


def series_ac(net, el):
    """a unit AC source in series with the element's output (its first node)"""
    m = re.search(rf"^({el}) (\S+) (\S+)(.*)$", net, flags=re.M); assert m, el
    return net.replace(m.group(0), f"{el} {el}_q {m.group(3)}{m.group(4)}\nVAC_{el} {m.group(2)} {el}_q DC 0 AC 1")


def h2(net):
    net = re.sub(r"^AIN .*$", "VIN in 0 DC 0", net, flags=re.M)   # (the input shorted, no AC on it: only the injected source drives)
    d = run(net, f"ac {GRID}\nwrdata ac.txt v(spx)\n"); z = np.loadtxt(os.path.join(d, "ac.txt")); return z[:, 0], z[:, 1] ** 2 + z[:, 2] ** 2


def psd0(net):
    d = run(net, f"noise v(spx) VIN {GRID}\nsetplot noise1\nwrdata nz.txt onoise_spectrum\n"); z = np.loadtxt(os.path.join(d, "nz.txt"))
    return z[:, 0], z[:, 1] ** 2


def a_db(f, p):
    return 10 * np.log10(np.trapezoid(p * aw(f) ** 2, f))


def count(net, ver, part, klm, s):
    """{contributor: PSD at the speaker (V^2/Hz, the amp's scale)} and the frequency grid"""
    pn = prep(net, ver, part); f, p0 = psd0(pn); out = {"resistors, JFETs, noise-only sources": p0}
    P = PARTS[part]; en2 = P["w"] ** 2 * (1 + P["fc"] / f)
    for nm, el, ng, inp in POSV[ver]:
        f1, h = h2(series_ac(pn, el)); assert np.allclose(f1, f); out[nm] = h * en2 * ng(s) ** 2
    if ver == "2.2" and "\nEBOOT 0 xro nb 0 1e6" in pn:
        f1, h = h2(pn.replace("\nEBOOT 0 xro nb 0 1e6", "\nEBOOT 0 xro nb nbq 1e6\nVAC_BOOT nbq 0 DC 0 AC 1")); out["return inverter"] = h * en2
        f1, h = h2(series_ac(pn, "ERET")); out["return follower"] = h * en2
    if re.search(r"^VM15 m15 0 DC \S+$", pn, flags=re.M):   # (2.2) the -17.75 V rail through the mismatched pair
        f1, h = h2(re.sub(r"^(VM15 m15 0 DC \S+)$", r"\1 AC 1", mismatched(pn), flags=re.M)); out["-17.75 V rail (LM337, mismatched pair)"] = h * LM337_EN ** 2
    kpwr = abs(float(re.search(r"^BPR p0 0 V=(\S+?)\*", pn, flags=re.M).group(1)))
    f1, h = h2(series_ac(pn, "BPR")); band = np.trapezoid(aw(f) ** 2, f)
    for k in ("typ", "max"):
        e2 = LM3886[k] ** 2 / band + KT4 * 0.1    # (white within the IHF-A figure) + the sense resistor
        out[f"LM3886 ({k})"] = h * (kpwr / klm) ** 2 * e2
    return f, out


def total(f, out, lm="typ"):
    return a_db(f, sum(v for k, v in out.items() if not k.startswith("LM3886") or k == f"LM3886 ({lm})"))


def third_octaves(f, p):
    c = 1000 * 2 ** (np.arange(-17, 14) / 3); r = []
    for fc in c:
        m = (f >= fc / 2 ** (1 / 6)) & (f < fc * 2 ** (1 / 6))
        if m.sum() >= 2: r.append((fc, 10 * np.log10(np.trapezoid(p[m], f[m]))))
    return r


def net211(tree, volume, glass, clip, master, treble=5, bass=2, body=3, cut=2):
    """2.1.1's netlist (its own template and knob maps, from a `git archive v2.1.1 hardware` tree) at these knobs, for .noise"""
    import importlib.util
    sp = importlib.util.spec_from_file_location("vr211", os.path.join(tree, "hardware", "verify", "verify_rindu.py"))
    W = importlib.util.module_from_spec(sp); sp.loader.exec_module(W); c, tA = W.clamp, W.taperA
    va = c(tA(volume / 10), 0.001, 0.999); tt_ = c(tA(c(treble / 10, 0.002, 0.998)), 0.001, 0.999); bb = c(tA(c(bass / 10, 0.002, 0.998)), 0.001, 0.999)
    rbody = 330 + 10e3 * tA(c(body / 10, 0, 1)); rclip = (220 + 100e3 * tA(1 - c(clip / 10, 0, 1))) if clip >= 0.05 else 1e12
    mas = c(W.taperMaster(master / 10), 0.001, 1); rcut = 100e3 * (1 - c(cut / 10, 0, 1)) + 1000
    gl = c(glass / 10, 0, 1); rglass = 9.1e3 + 100e3 * tA(1 - gl) if gl > 0.01 else 1e12
    nU, nD = 0.13 / 0.025852, 0.12 / 0.025852; isU, isD = 1e-3 / np.exp(2.75 / 0.13), 1e-3 / np.exp(2.15 / 0.12); spkn = (70 + 8.0) / 8.0 / 70 * W.KLM
    net = open(os.path.join(tree, "hardware", "spice", "rindu.cir.tmpl")).read()
    for k, v in dict(PWL="in.pwl", OUT="sp.txt", TEND="0.01", VA=va, TT=tt_, BB=bb, RBODY=rbody, RCLIP=rclip, MAS=mas, RCUT=rcut,
                     KPAD=0.175 * 1e6 / 1.068e6, KVOL=1.066, KMIX=0.28, KPP=0.6, KPWR=-242.5, ISU=f"{isU:.6e}", ISD=f"{isD:.6e}", NU=nU, ND=nD,
                     RGLASS=rglass, KFB=0.0756 / W.KLM * (2.137 / 0.6), GSAG=0, KAMPA=3.125 * spkn, SPKN=spkn, KRAIL=32.0 / 3.125).items():
        net = net.replace(f"__{k}__", str(v))
    net = net.replace("rshunt=1e12", "")   # (ngspice caps it at 2^31 - 1: 2.1 G from every node; 2.2's netlist dropped it)
    return net.replace(".include j201.lib", f".include {os.path.join(tree, 'hardware', 'spice', 'j201.lib')}"), W.KLM


RAILS = {"VDD": "the 24 V JFET supply", "VB4": "the 4 V PI bias", "VB4G": "the 4 V under the Glass buffer", "VM15": "the -17.75 V rail (bias divider)",
         "BREG": "the LM317's 24 V (power pair) rail"}


def rails(net, ver, part, klm, s):
    """(the coordinator's ruling (c), 2026-12-16) each ideal supply's transfer to the speaker and its requirement: the most noise
    (white, nV/rtHz, and uVrms over 20 Hz-20 kHz) it may carry for the hiss to rise at most 0.1 dB over the counted figure"""
    f, o = count(net, ver, part, klm, s); ptot = 10 ** (total(f, o) / 10); pn = prep(net, ver, part); r = {}
    for el in RAILS:
        if not re.search(rf"^{el} ", pn, flags=re.M): continue
        if el == "BREG": f1, h = h2(series_ac(pn, el))
        else: f1, h = h2(re.sub(rf"^({el} \S+ \S+ DC \S+)$", r"\1 AC 1", pn, flags=re.M))
        ga = np.trapezoid(h * aw(f1) ** 2, f1)
        e = np.sqrt((10 ** 0.01 - 1) * ptot / ga) if ga > 0 else np.inf
        r[el] = (e, e * np.sqrt(f1[-1] - f1[0]), 10 * np.log10(ga / (f1[-1] - f1[0]) + 1e-300))
    return r


AUDIT_SETTINGS = [dict(volume=v, glass=g, clip=c, master=7) for v in (3, 7, 10) for g, c in ((0, 0), (10, 0), (10, 10))] + \
                 [dict(volume=7, glass=10, clip=10, master=m) for m in (0, 1)]


def audit(tree, per_position=False):
    """the inventory of both versions, then 2.2 against 2.1.1 at each setting; returns the number of failures"""
    fails = 0; n22 = V.build_net(volume=7, glass=10, clip=10, master=7); n211, _ = net211(tree, 7, 10, 10, 7)
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "spice")); import topology
    names211 = set(topology.wiring(n211))
    for ver, net, tab in (("2.2", n22, T22), ("2.1.1", n211, T211)):
        rows, missing, unc = inventory(net, tab)
        print(f"Inventory, {ver} (Glass 10, Clip 10: every element in):")
        for el, st, path, what in rows:
            new = " [2.2: new]" if ver == "2.2" and el not in names211 else (f" [2.2: changed, {CHANGED22[el]}]" if ver == "2.2" and el in CHANGED22 else "")
            print(f"   {el:6s} {st:9s} {'signal path' if path else 'not in path':11s} {what}{new}")
        print(f"   uncounted in the signal path ({len(unc)}): {', '.join(unc)}")
        if missing: print(f"   FAIL  not in the inventory: {', '.join(missing)}"); fails += 1
        if ver == "2.2":
            added = [el for el in unc if el not in names211 or el in CHANGED22]
            print(f"   uncounted that 2.2 added or changed: {', '.join(added) if added else 'none'}")
            for el in added:
                common = el in names211 and T211.get(el, ("",))[0] in ("partly", "uncounted")
                print(f"      {el}: " + ("the same gap was in 2.1.1 (" + T211[el][2] + ")" if common else "NEW GAP") )
                if not common: fails += 1
    print("Model limits (both versions):")
    for k, st, why in MODEL_LIMITS: print(f"   {k:38s} {st:9s} {why}")
    print("Parts: " + "; ".join(f"{k}: w {v['w']*1e9:.2f} nV/rtHz, fc {v['fc']:.0f} Hz ({v['src']})" for k, v in PARTS.items()))
    print(f"LM3886: {LM3886['src']}; assumed at the netlist's gain, the pad at its input")
    print("\nHiss at the speaker, dBV(A) in the amp's scale, input shorted (2.2 on the OPA2192; 2.1.1 on the TL072 as sold now and on the TL07xM's"
          " white 18 nV, the most favorable to it); LM3886 typical (maximum in brackets)")
    for st in AUDIT_SETTINGS:
        b22 = V.build_net(**st); s22 = subs(b22); f, o22 = count(b22, "2.2", "OPA2192", 0.15 * 0.75, s22)
        b211, klm = net211(tree, **st); s211 = dict(KFB=float(re.search(r"^EG2 g2 b4g gfb 0 -(\S+)$", b211, flags=re.M).group(1)))
        f2, o211 = count(b211, "2.1.1", "TL072", klm, s211); f3, o211m = count(b211, "2.1.1", "TL072M", klm, s211)
        t22, t22x = total(f, o22), total(f, o22, "max"); t1, t1x = total(f2, o211), total(f2, o211, "max"); tm, tmx = total(f3, o211m), total(f3, o211m, "max")
        g22 = gains(b22)[1000]; g211 = gains(b211)[1000]
        ok = t22 <= tm + 1e-9 and t22x <= tmx + 1e-9; fails += 0 if ok else 1
        p22 = sum(v for k, v in o22.items() if k != "LM3886 (max)"); pm = sum(v for k, v in o211m.items() if k != "LM3886 (max)")
        b22, b1m = third_octaves(f, p22), third_octaves(f3, pm); assert [a[0] for a in b22] == [b[0] for b in b1m]
        inb = [(a[0], a[1] - b[1]) for a, b in zip(b22, b1m) if 100 / 2 ** (1 / 6) <= a[0] <= 10e3 * 2 ** (1 / 6)]
        outb = [(a[0], a[1] - b[1]) for a, b in zip(b22, b1m) if not 100 / 2 ** (1 / 6) <= a[0] <= 10e3 * 2 ** (1 / 6)]
        bx = max(d for c_, d in inb); bo = max(d for c_, d in outb)
        vk = "-17.75 V rail (LM337, mismatched pair)"; pt = 10 ** (t22 / 10); pv = 10 ** (a_db(f, o22[vk]) / 10) if vk in o22 else 0.0
        rise = 10 * np.log10(pt / (pt - pv)); fails += 0 if rise < 0.1 else 1
        print(f"   Volume {st['volume']}, Glass {st['glass']}, Clip {st['clip']}, Master {st['master']}: 2.2 {t22:.1f} ({t22x:.1f}); "
              f"2.1.1 TL072 {t1:.1f} ({t1x:.1f}), TL07xM {tm:.1f} ({tmx:.1f}); 2.2 - 2.1.1(TL07xM) {t22 - tm:+.2f} ({t22x - tmx:+.2f}) dB, "
              f"worst third-octave 100 Hz-10 kHz {bx:+.2f} dB (outside it {bo:+.2f}, report only); SNR(A) re 100 mV at 1 kHz {g22 - 20 - t22:.1f} / "
              f"{g211 - 20 - tm:.1f} dB; the -17.75 V rail {rise:+.3f} dB  {'PASS' if ok and rise < 0.1 else 'FAIL'}", flush=True)
        for c_, d in inb:
            if d > 0.5:
                fails += 1; m_ = (f >= c_ / 2 ** (1 / 6)) & (f < c_ * 2 ** (1 / 6))
                top = sorted(((k, np.trapezoid(v[m_], f[m_])) for k, v in o22.items() if k != "LM3886 (max)"), key=lambda kv: -kv[1])[:3]
                print(f"      BRING: the {c_:.0f} Hz third-octave is {d:+.2f} dB over 2.1.1; 2.2's largest there: " + ", ".join(
                    f"{k} {100 * v / sum(np.trapezoid(w[m_], f[m_]) for kk, w in o22.items() if kk != 'LM3886 (max)'):.0f}%" for k, v in top), flush=True)
        if per_position:
            for lab, f_, o in (("2.2", f, o22), ("2.1.1 TL07xM", f3, o211m)):
                tt = 10 ** (total(f_, o) / 10)
                print(f"      {lab}: " + ", ".join(f"{k} {100 * 10 ** (a_db(f_, v) / 10) / tt:.1f}%" for k, v in sorted(o.items(), key=lambda kv: -a_db(f_, kv[1])) if k != "LM3886 (max)" and 10 ** (a_db(f_, v) / 10) / tt > 0.005), flush=True)
    print(f"audit: {fails} FAIL")
    return fails


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--per-position", action="store_true"); ap.add_argument("--part", default="OPA2192", choices=sorted(EN))
    ap.add_argument("--rails", action="store_true", help="with --audit: each supply's requirement at each setting (not a gate)")
    ap.add_argument("--audit", metavar="TREE_211", help="the audit: the inventory and 2.2 against 2.1.1 (TREE_211: `git archive v2.1.1 hardware | tar -x -C TREE_211`)")
    a = ap.parse_args()
    if a.audit and a.rails:
        for st in AUDIT_SETTINGS:
            b22 = V.build_net(**st); b211, klm = net211(a.audit, **st)
            s211 = dict(KFB=float(re.search(r"^EG2 g2 b4g gfb 0 -(\S+)$", b211, flags=re.M).group(1)))
            for ver, b, part, k, sx in (("2.2", b22, "OPA2192", 0.15 * 0.75, subs(b22)), ("2.1.1", b211, "TL072M", klm, s211)):
                rr = rails(b, ver, part, k, sx)
                print(f"{ver} Volume {st['volume']}, Glass {st['glass']}, Clip {st['clip']}, Master {st['master']}: " + "; ".join(
                    f"{RAILS[el]} at most {e * 1e9:.3g} nV/rtHz ({u * 1e6:.3g} uVrms; transfer {g:+.1f} dB A-wtd)" for el, (e, u, g) in rr.items()), flush=True)
        sys.exit(0)
    if a.audit: sys.exit(1 if audit(a.audit, a.per_position) else 0)
    for vol in (3, 7, 10):
        for gl, cl in ((0, 0), (10, 0), (10, 10)):   # (Clip 10 at Glass 10: the strings' bootstrap in, 2026-12-16)
            base = V.build_net(volume=vol, glass=gl, clip=cl); s = subs(base); g1 = gains(base)[1000] + 20 * np.log10(0.1)
            print(f"Volume {vol}, Glass {gl}, Clip {cl}:", flush=True)
            for lab, net0 in (("servo filter fitted", base), ("no servo filter", unfilter(base))):
                n0 = noise_a(net0); na = noise_a(all_parts(net0, s, a.part)); sv = noise_a(add_noise(net0, "EBUF", EN["OPA2192"]))
                print(f"   {lab}: op-amps noiseless {n0:.1f} dBV(A); all {a.part} {na:.1f} dBV(A) ({na - n0:+.2f} dB; the servo alone "
                      f"{sv - n0:+.2f} dB), SNR(A) {g1 - na:.1f} dB", flush=True)
                if a.per_position and net0 is base:
                    for nm, el, ngf in POS:
                        n1 = noise_a(add_noise(net0, el, EN[a.part] * ngf(s)))
                        print(f"      {nm:15s} noise gain {ngf(s):5.3f}: {n1 - n0:+.2f} dB", flush=True)
                    if "EBOOT" in net0: print(f"      {'bootstrap inverter':15s} (at its input):  {noise_a(add_boot(net0, EN[a.part])) - n0:+.2f} dB", flush=True)
            ga, gb = gains(base), gains(unfilter(base))
            print("   the servo filter's effect on the response (dB): " + ", ".join(f"{f} Hz {ga[f] - gb[f]:+.4f}" for f in ga), flush=True)


if __name__ == "__main__":
    main()
