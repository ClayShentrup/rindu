#!/usr/bin/env python3
"""op_margin.py: every op-amp stage's own loop, against the family's rule (the coordinator, 2026-12-25).
SPDX-License-Identifier: AGPL-3.0-or-later

The rule: 45 degrees of phase margin or more and 20 dB of loop gain or more at 10 kHz, with the part's own input capacitance (its
current data sheet) and 5 pF of board at every - input, 20 pF more where a pot's or a switch's wires reach it, and 100 pF at every output.

The method is that of the family's stageloop.py (Rickhouse's): the loop is broken at the - input of one op-amp at a time and read
between its two inputs, so what comes back to the + input counts too (Clip's stack buffer: the strings' return feeds its input), and
every unity crossing counts, the least margin judged. That tool scans the op-amps of a built netlist. This amp's netlists have ideal
buffers in their place, so the stages stand here as parts, each deck with what hangs on it, solved as a linear network.

The part (OPA2192, TI SBOS620E, November 2015, the current sheet, typical figures: it bounds none of them): gain-bandwidth 10 MHz; 6.4 pF
common-mode + 1.6 pF differential; open-loop output impedance 375 ohms, falling above 2 MHz to about 70 at 10 MHz (Figure 31); and an
excess delay set so that a follower into 100 pF has the 52 degrees its measured 15 % overshoot stands for (Figure 33). The check on that
fit is Figure 32, not used in it: a gain of -1 with 1k and 1k into 100 pF, 7 %, about 65 degrees. The sheet's Table 3 is less kind
than its Figure 33 (47 ohms in series for 45 degrees at that load). --selftest runs both and a stage known to be bad, which must fail.

Stages marked * are given in hardware/README.md only as a gain: the values here are their design from 2.2.2 on."""
import sys, numpy as np

GBW, ZO, FZ, CIN, CB, CW, CL = 10e6, 375.0, 2e6, 8e-12, 5e-12, 20e-12, 100e-12
F = np.logspace(3, np.log10(6e7), 6001); W = 2j * np.pi * F


class Net:
    """nodes by name ("0" ground); r, c, and op-amps; gm: a transconductance (from out to in, controlled by a pair)"""
    def __init__(s): s.e = []; s.ops = {}; s.n = {}
    def k(s, a): return None if a == "0" else s.n.setdefault(a, len(s.n))
    def r(s, a, b, v): s.e.append((a, b, lambda: np.full(len(F), 1 / v, complex))); return s
    def c(s, a, b, v): s.e.append((a, b, lambda: W * v)); return s
    def gm(s, a, b, cp, cn, g): s.e.append((a, b, (cp, cn, g))); return s
    def op(s, name, p, n, o, wires=False): s.ops[name] = (p, n, o, wires); return s

    def loop(s, name, td):
        """T(f) of op-amp `name`: its amplifier replaced by a source, the other op-amps running"""
        N = {}; idx = lambda a: None if a == "0" else N.setdefault(a, len(N))
        for a, b, y in s.e:
            idx(a); idx(b)
            if isinstance(y, tuple): idx(y[0]); idx(y[1])
        for p, n, o, w in s.ops.values(): idx(p); idx(n); idx(o)
        m = len(N); Y = np.zeros((len(F), m, m), complex); I = np.zeros((len(F), m, 1), complex)
        def adm(a, b, y):
            i, j = idx(a), idx(b)
            if i is not None: Y[:, i, i] += y
            if j is not None: Y[:, j, j] += y
            if i is not None and j is not None: Y[:, i, j] -= y; Y[:, j, i] -= y
        def vccs(a, b, cp, cn, g):   # g (V(cp) - V(cn)) flowing from a to b through the source
            for nd, sg in ((a, 1), (b, -1)):
                for ct, sc in ((cp, 1), (cn, -1)):
                    if idx(nd) is not None and idx(ct) is not None: Y[:, idx(nd), idx(ct)] += sg * sc * g
        for a, b, y in s.e:
            if isinstance(y, tuple): vccs(a, b, *y)
            else: adm(a, b, y())
        A = GBW / (1j * F) * np.exp(-W * td); yo = (1 + 1j * F / FZ) / ZO
        for nm, (p, n, o, w) in s.ops.items():
            adm(n, "0", W * (CIN + CB + (CW if w else 0))); adm(o, "0", W * CL); adm(o, "0", yo)
            if nm == name: I[:, idx(o), 0] = yo   # one volt behind its output impedance
            else: vccs("0", o, p, n, yo * A)
        V = np.linalg.solve(Y + 1e-12 * np.eye(m), I)[:, :, 0]; v = lambda a: 0 if a == "0" else V[:, idx(a)]
        p, n, o, w = s.ops[name]; return A * (v(n) - v(p))


def margin(T):
    m = 20 * np.log10(abs(T)); ph = np.degrees(np.unwrap(np.angle(T))); i = np.flatnonzero((m[:-1] >= 0) & (m[1:] < 0)); assert len(i), "no crossing"
    pm, fc = min(((ph[k] + 180 + 180) % 360 - 180, F[k]) for k in i); return pm, fc / 1e6, float(np.interp(1e4, F, m))


def foll(rl=1e4, wires=False, rs=1e3): return Net().r("p", "0", rs).op("x", "p", "o", "o", wires).r("o", "0", rl)
def inv(rf, rg, cf, wires=False, rl=1e4):
    q = Net().r("n", "o", rf).r("n", "0", rg).r("o", "0", rl).op("x", "0", "n", "o", wires); return q.c("n", "o", cf) if cf else q


def fit():
    lo, hi = 0.0, 60e-9
    for _ in range(30):
        td = (lo + hi) / 2
        if margin(foll().loop("x", td))[0] > 52: lo = td
        else: hi = td
    return td


def strings(rd, k, buf="stack"):
    """X -> the stack buffer -> Glass's 10k divider -> 100k / 75k with 22p -> Clip's 10k divider -> a follower -> the strings (rd) -> X (22k || 1M
    from Clip-in). k: both dividers' settings"""
    q = Net().r("x", "0", 21.6e3).op("stack", "x", "sb", "sb").r("sb", "0", 1e4)
    q.r("sb", "gw", max(1e4 * (1 - k), 1)).r("gw", "0", 1e4 * k).r("gw", "nb", 100e3).r("nb", "ro", 75e3).c("nb", "ro", 22e-12).op("inv", "0", "nb", "ro")
    return q.r("ro", "cw", max(1e4 * (1 - k), 1)).r("cw", "0", 1e4 * k).op("ret", "cw", "xr", "xr").r("xr", "x", rd)


def converter(ic):
    """the Sag converter: the op-amp drives a BC550's base, its emitter (1k) comes back. ic: the current; fT 100 MHz from 1 mA, falling with it"""
    gm = ic / 25.85e-3; ft = 100e6 * min(1, ic / 1e-3); q = Net().r("p", "0", 1e3).op("x", "p", "e", "b")
    return q.r("b", "e", 300 / gm).c("b", "e", gm / (2 * np.pi * ft)).gm("0", "e", "b", "e", gm).c("b", "0", 3.5e-12).r("e", "0", 1e3)


def droop(i):
    """the droop diode: the op-amp through a 1N4148 (4 pF, 25.85 mV x 1.8 / i) to its cathode, which comes back and feeds 2.2k into 1u"""
    return Net().r("p", "0", 1e3).op("x", "p", "k", "o").r("o", "k", 0.0465 / i).c("o", "k", 4e-12).r("k", "e", 2.2e3).c("e", "0", 1e-6)


def stages():
    ff = [("NEW: the overdrive's gate buffer A, into 4.7k", 4.7e3), ("NEW: the overdrive's gate buffer B, into 2.2k", 2.2e3), ("input buffer", 1e4), ("G, the Volume wiper's buffer, into 10k", 1e4),
          ("Clip-in, into 22k", 22e3), ("bias follower", 1e4), ("V1's servo, into 100R and 1000u", 100.0), ("pedal: the bass restoration's buffer, into 10k", 1e4), ("pedal: the blend's follower, into Level", 1e5)]
    for nm, rl in ff: yield nm, [("", foll(rl), "x")], None
    for nm, u in (("Clip's stack buffer, with the strings' return at its + input", "stack"), ("the strings' return: inverter, 100k / 75k, 22 pF", "inv"), ("the strings' return: follower", "ret")):
        yield nm, [(f"strings {rd:g} ohms, dividers {k:g}", strings(rd, k), u) for rd in (100, 220, 1e3, 1e4, 1e6) for k in (0.1, 0.5, 1)], None
    yield "pedal: fuzz inverter, 332k / 100k, 4.7 pF", [("", inv(332e3, 100e3, 4.7e-12), "x")], inv(332e3, 100e3, 0)
    yield "pedal: fuzz re-inverter, 20k / 100k, 10 pF", [("", inv(20e3, 100e3, 10e-12), "x")], inv(20e3, 100e3, 0)
    for nm, rf, rg, w in (("* volume buffer, x1.066 up with Glass's gang, 10k", 10e3, None, True), ("* master stage, Glass's gang, 10k", 10e3, None, True), ("* phase-inverter stages (2), x0.6: 10k / 16.7k", 10e3, 16.7e3, False),
                          ("* Glass buffer, x1.6: 6.2k / 10k", 6.2e3, 10e3, False), ("* pedal: summer, x1 to x5, a gang, 10k", 10e3, None, True), ("* pedal: output stage, x1 to x4, a gang, 10k", 10e3, None, True)):
        cf = 22e-12 if w else 10e-12   # (the gangs' wires want the larger one)
        yield nm + f", {cf * 1e12:.0f} pF", [(f"gain leg {g:g}", inv(rf, g, cf, w), "x") for g in ((rg,) if rg else (2.5e3, 1e4, 1e6))], inv(rf, rg or 1e4, 0, w)
    def cut(cf):   # out = in + bias - 4 V: 10k from the signal and 10k from the bias at the + input, 10k and 10k at the - input
        q = Net().r("p", "0", 5e3).r("n", "0", 1e4).r("n", "o", 1e4).op("x", "p", "n", "o").r("o", "0", 4.7e3); return q.c("n", "o", cf) if cf else q
    yield "* Cut buffers (2), + bias - 4 V: 10k, 10k, 10 pF", [("", cut(10e-12), "x")], cut(0)
    yield "* Sag rectifier, x50: 49.9k / 1k", [("", inv(49.9e3, 1e3, 0), "x")], None
    yield "Sag droop diode, 1N4148 in the loop", [(f"{i * 1e6:g} uA", droop(i), "x") for i in (1e-6, 1e-5, 1e-4, 1e-3)], None
    yield "Sag converter, a BC550 in the loop", [(f"{i * 1e6:g} uA", converter(i), "x") for i in (1e-5, 1e-4, 1.25e-3)], None


def selftest(td):
    pf = margin(foll().loop("x", td))[0]; pi = margin(inv(1e3, 1e3, 0).loop("x", td))[0]; bad = margin(inv(332e3, 100e3, 0).loop("x", td))[0]
    # the + input counts: a divider that returns 0.4 of the output to it leaves 0.6 of the loop, so the crossing comes down by that
    fb = margin(Net().r("o", "p", 600).r("p", "0", 400).op("x", "p", "o", "o").loop("x", td)); f0 = margin(foll(1e3).loop("x", td))   # (the same load)
    ok = abs(pf - 52) < 0.5 and abs(pi - 65) < 8 and bad < 45 and abs(f0[2] - fb[2] - 4.44) < 0.1
    print(f"model: excess delay {td * 1e9:.1f} ns; follower into 100 pF {pf:.0f} deg (fitted, 52); gain -1 {pi:.0f} deg (Figure 32: about 65); 100k + 332k bare {bad:.0f} deg (must fail); "
          f"0.4 of the output back to the + input takes {f0[2] - fb[2]:.1f} dB of loop (4.4): {'PASS' if ok else 'FAIL'}"); return not ok


def main():
    td = fit(); fails = int(selftest(td)); n = 0
    if "--selftest" in sys.argv: return fails
    for nm, cases, bare in stages():
        r = [(margin(q.loop(u, td)), c) for c, q, u in cases]; (pm, fc, _), c = min(r, key=lambda z: z[0][0]); g = min(z[0][2] for z in r); ok = pm >= 45 and g >= 20; fails += not ok; n += 1
        print(f"{'PASS' if ok else 'FAIL'}  {nm}: {pm:.0f} deg at {fc:.2f} MHz, {g:.0f} dB at 10 kHz" + (f" ({c})" if c else "") + (f"; without its capacitor {margin(bare.loop('x', td))[0]:.0f} deg" if bare else ""))
    print(f"op-amp loops: {'PASS' if not fails else 'FAIL'}, {fails} of {n} under 45 degrees or 20 dB"); return 1 if fails else 0


if __name__ == "__main__": sys.exit(main())
