"""jfet_rest.py: where every J201 stage of the pedal and the amp rests, and what it amplifies there (2.2.1), in ngspice.

2.2.0's fuzz stage rested in its triode region, nearly shut, and no check read a stage's resting point. This lists, for every J201 in
drive.cir.tmpl and rindu.cir.tmpl, at 0, 25 and 50 C: the drain-to-source voltage, the gate-to-source voltage over the part's cutoff
(how far on it is), the current, and the small-signal gain at 1 kHz (drain over gate; source over gate for a follower; differential for
the pairs). A stage is flagged where it rests in triode (Vds under Vgs - Vgs(off)) or near cutoff (less than NEAR of the way from
cutoff to Vgs = 0), and with the typical part a flag fails.
Temperature: the card's own Betatce (-0.5 %/C, exponential) and Vtotc (-2.5 mV/C) (j201.lib; the Parker-Skellern form has none, so
they are applied to Beta and Vto here), and ngspice's own scaling of the gate junctions.
--spread: the same for parts at the sheet's corners (Idss 0.2 and 1.0 mA by Vgs(off) -0.3 and -1.5 V), every J201 of the netlist at
the same corner with the netlist's typical resistors, except the fuzz stage's drain, trimmed at 25 C as fuzz_spread.py does. Reported, not judged:
the other stages are designed on the typical card, and a build selects or trims its J201s (hardware/README.md, Known gaps).

    jfet_rest.py [--spread]"""
import argparse, os, re, sys, tempfile
import numpy as np
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
import ngrun, verify_drive as VD, verify_rindu as V
import fuzz_spread as FS_
NEAR = 0.15; TEMPS = (0, 25, 50); LIB = open(os.path.join(VD.SP, "j201_ps.lib")).read()
# (stage, J201, its drain, gate, source, the gain's output and input as ngspice AC expressions)
PED = [("pedal input follower", "s0", "vdd", "g0", "s0"), ("overdrive, first stage", "da", "da", "ga", "sa"), ("its follower", "fa", "vdd", "da", "fa"),
       ("overdrive, second stage", "db", "db", "gb", "sb"), ("its follower", "fb", "vdd", "db", "fb"), ("fuzz, first stage", "da2", "da2", "ga2", "sa2"),
       ("its follower", "fa2", "vdd", "da2", "fa2"), ("FUZZ STAGE", "df", "df", "gf", "0"), ("its follower", "ff", "vdd", "df", "ff"),
       ("overdrive output follower", "oo", "vdd", "lo", "oo"), ("fuzz output follower", "of", "vdd", "lf", "of")]
AMP = [("V1", "d1", "d1", "g1", "s1"), ("Top Boost stage", "d2", "d2", "tbg", "s2"), ("Top Boost follower", "f", "dd", "d2", "f"),
       ("phase inverter A", "pd1-pd2", "pd1", "gpi", "ps1"), ("phase inverter B", "pd1-pd2", "pd2", "g2", "ps2"),
       ("power pair A", "qd1-qd2", "qd1", "ga", "qs1"), ("power pair B", "qd1-qd2", "qd2", "gb", "qs2")]
DIFF = {"pd1-pd2": "gpi-g2", "qd1-qd2": "ga-gb"}

def lib(idss, vto0, T):
    """j201_ps.lib with this part's J201MX at T (Beta and Vto by the card's Betatce and Vtotc)"""
    dt = T - 27.0; beta = idss / vto0 ** 2 * 1.01 ** (-0.5 * dt); vto = vto0 - 2.5e-3 * dt
    a = LIB.index(".subckt J201MX"); return LIB[:a] + LIB[a:].replace("Beta=1.304m", f"Beta={beta:.7g}").replace("Vto=-0.5961", f"Vto={vto:.6g}"), vto

def op(net, stages, idss, vto0, T, rd=None):
    text, vto = lib(idss, vto0, T); d = tempfile.mkdtemp(prefix="jrest_"); open(os.path.join(d, "part.lib"), "w").write(text)
    net = re.sub(r"^\.include .*j201_ps\.lib.*$", ".include part.lib", net, flags=re.M)
    net = re.sub(r"^AIN .*$", "VIN in 0 DC 0 AC 1", net, flags=re.M); net = re.sub(r"^\.model insrc .*$", "", net, flags=re.M); net = re.sub(r"^\.tran .*$", "", net, flags=re.M)
    if rd: net, n = re.subn(r"^RDF vdd df \S+$", f"RDF vdd df {rd:.6g}", net, flags=re.M); assert n == 1
    nodes = sorted({x for s in stages for x in s[2:] if x != "0"}); a = net.index(".control"); b = net.index(".endc") + 5
    net = net[:a] + f".options temp={T}\n.control\nop\nwrdata op.txt " + " ".join(f"v({n})" for n in nodes) + "\nac lin 1 1k 1k\nwrdata ac.txt " + " ".join(f"v({n})" for n in nodes) + "\n.endc" + net[b:]
    open(os.path.join(d, "a.cir"), "w").write(net); ngrun.run("a.cir", d)
    o = np.atleast_1d(np.loadtxt(os.path.join(d, "op.txt"))).ravel()[1::2]; c = np.atleast_1d(np.loadtxt(os.path.join(d, "ac.txt"))).ravel().reshape(-1, 3)
    dc = dict(zip(nodes, o)); dc["0"] = 0.0; ac = dict(zip(nodes, c[:, 1] + 1j * c[:, 2])); ac["0"] = 0j; rows = []
    val = lambda e: ac[e.split("-")[0]] - (ac[e.split("-")[1]] if "-" in e else 0)
    beta = idss / vto0 ** 2 * 1.01 ** (-0.5 * (T - 27.0))
    for nm, out, dn, g, s in stages:
        vds, vgs = dc[dn] - dc[s], dc[g] - dc[s]; on = vgs - vto; gain = abs(val(out) / val(DIFF.get(out, g)))
        flag = "triode" if vds < on else "near cutoff" if on < NEAR * abs(vto) else ""
        i = beta * (on ** 2 if vds >= on else on ** 2 - (on - vds) ** 2) * (1 + 2.8e-3 * vds)
        rows.append((nm, vds, vgs, on / abs(vto), i * 1e3, gain, flag))
    return rows

def table(idss, vto, title, rd=None):
    nets = (("pedal (Drive 4.7, Fuzz 5)", VD.build_net(4.7, 5, 5, 1.0), PED, rd), ("amp (the defaults)", V.build_net(), AMP, None)); n = 0
    print(title)
    for nm, net, st, r in nets:
        R = {T: op(net, st, idss, vto, T, r) for T in TEMPS}; print(f"  {nm:28s}" + "".join(f"| {T:2d} C: Vds   Vgs   on    mA    gain " for T in TEMPS))
        for k in range(len(st)):
            print(f"    {st[k][0]:26s}" + "".join(f"|     {R[T][k][1]:6.2f} {R[T][k][2]:5.2f} {100 * R[T][k][3]:3.0f}% {R[T][k][4]:5.3f} {R[T][k][5]:6.2f} " for T in TEMPS)
                  + ("  <- " + ", ".join(f"{R[T][k][6]} at {T} C" for T in TEMPS if R[T][k][6]) if any(R[T][k][6] for T in TEMPS) else "")); n += any(R[T][k][6] for T in TEMPS)
    return n

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--spread", action="store_true"); a = ap.parse_args()
    n = table(*FS_.TYP, "The typical card (Idss 0.46 mA, Vgs(off) -0.60 V):")
    if a.spread:
        for p in FS_.CORNERS:
            rd = FS_.trimmed(*p); table(*p, f"Every J201 at Idss {p[0] * 1e3:.1f} mA, Vgs(off) {p[1]:.1f} V, the fuzz stage's drain trimmed to {rd / 1e3:.2f}k (reported, not judged):", rd)
    print(f"jfet_rest: {n} stage(s) of {len(PED) + len(AMP)} in triode or near cutoff with the typical part, 0-50 C: {'FAILED' if n else 'passed'}"); sys.exit(1 if n else 0)

if __name__ == "__main__":
    main()
