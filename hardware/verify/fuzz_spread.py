"""fuzz_spread.py: the fuzz stage across the J201's data-sheet spread (2.2.1), in ngspice.

The pedal's fuzz stage has its source grounded, so its drain rests where the part's Idss puts it: 9 V - Idss x Rd. On the typical card
(Idss 0.46 mA, Vgs(off) -0.60 V) 14.3k rests it at 2.35 V. On a part at the sheet's 1 mA the same 14.3k would hold it nearly shut, as
2.2.0's 33k did to the typical one: soft notes gate and tails crackle. So the drain resistor is a fixed 4.99k and a 50k multi-turn
trimmer, set to TRIM volts at the drain (the test point), Fuzz's one bench setting. For the typical card and the sheet's corners (Idss 0.2
and 1.0 mA by Vgs(off) -0.3 and -1.5 V), each trimmed so, this prints and judges:
  rest     the drain at rest, and the drain resistance the trimmer has to reach (4.99k to 54.99k)
  gain     the stage's gain at rest through its follower (small signal, 1 kHz): at least MIN_GAIN
  slope    the pedal's output against its input at Fuzz 10 (the whole netlist, 196 Hz tones, -60 to 0 dBFS in 3 dB steps): the steepest
           rise, dB per dB; over MAX_SLOPE the stage gates. The inverter ahead of the stage must stay inside its rails there
each at 25 C, where it is trimmed, and with that trim at 0 and 50 C (the card's Betatce, -0.5 %/C exponential, and Vtotc, -2.5 mV/C, as
jfet_rest.py applies them; that script lists every other stage). For the record it also prints the untrimmed 14.3k on
each part, and 2.2.0's 33k on the typical one, which have to fail (the check can see the fault).

    fuzz_spread.py [--jobs 2]
"""
import argparse, os, re, sys, tempfile
import numpy as np
from concurrent.futures import ThreadPoolExecutor
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
import ngrun
import verify_drive as VD

TRIM, RFIX, RTRIM, MIN_GAIN, MAX_SLOPE = 2.35, 4.99e3, 50e3, 5.0, 1.1
TYP = (0.4634e-3, -0.5961); FS = VD.FS; F0 = VD.F0
CORNERS = [(i, v) for i in (0.2e-3, 1.0e-3) for v in (-0.3, -1.5)]
LV = list(range(-60, 1, 3)); SEG = 0.08   # dBFS peak, to the input's full scale (1.6 V)
SWING = 17.58 - 0.11   # the inverter's OPA2192 half on the op-amps' rails at the tolerance's bottom
CARD = open(os.path.join(VD.SP, "j201_ps.lib")).read()

def card(idss, vto, T=25):
    """J201MX with this part's Idss and Vgs(off) (Beta = Idss / Vto^2; everything else the typical card's) at T, as J201FZ"""
    beta = idss / vto ** 2 * 1.01 ** (-0.5 * (T - 27)); vto = vto - 2.5e-3 * (T - 27)
    s = re.search(r"\.subckt J201MX.*?\.ends J201MX", CARD, flags=re.S).group(0)
    return s.replace("J201MX", "J201FZ").replace("Beta=1.304m", f"Beta={beta:.6g}").replace("Vto=-0.5961", f"Vto={vto}")

def op_gain(idss, vto, rd, T=25):
    d = tempfile.mkdtemp(prefix="fzspread_")
    open(os.path.join(d, "a.cir"), "w").write(f"* the fuzz stage alone\n.include {os.path.join(VD.SP, 'j201_ps.lib')}\n{card(idss, vto, T)}\n.options temp={T}\nVDD vdd 0 9\nVG g 0 DC 0 AC 1\n"
        f"XJF df g 0 J201FZ\nRDF vdd df {rd}\nXJFF vdd df ff J201MX\nRFF ff 0 10k\n.options gmin=1e-12\n.control\nop\nwrdata op.txt v(df)\nac lin 1 1k 1k\nwrdata ac.txt vm(ff)\n.endc\n.end\n")
    ngrun.run("a.cir", d)
    return float(np.atleast_1d(np.loadtxt(os.path.join(d, "op.txt")))[1]), float(np.atleast_1d(np.loadtxt(os.path.join(d, "ac.txt")))[1])

def trimmed(idss, vto):
    lo, hi = RFIX, RFIX + RTRIM
    for _ in range(18):
        m = 0.5 * (lo + hi)
        if op_gain(idss, vto, m)[0] > TRIM: lo = m
        else: hi = m
    return 0.5 * (lo + hi)

def slope(idss, vto, rd, drive, T=25):
    seg = int(SEG * FS); t = np.arange(seg) / FS; env = np.minimum(1, t / 0.005)
    u = np.concatenate([1.6 * 10 ** (l / 20) * np.sin(2 * np.pi * F0 * t) * env for l in LV]); d = tempfile.mkdtemp(prefix="fzspread_")
    ngrun.table(os.path.join(d, "in.pwl"), np.arange(len(u)) / FS, u)
    net = VD.build_net(drive, 10, 5, len(u) / FS)   # (the wiring check runs on the netlist as built; only this part's card and drain change)
    net, n = re.subn(r"^XJF df gf 0 J201MX\nRDF vdd df 14\.3k$", f"XJF df gf 0 J201FZ\nRDF vdd df {rd}\n" + card(idss, vto, T).replace("\\", "\\\\"), net, flags=re.M); assert n == 1
    net, n = re.subn(r"^(wrdata .*)$", r"\1 v(fi)", net, flags=re.M); assert n == 1
    open(os.path.join(d, "d.cir"), "w").write(net); Y = ngrun.tran("d.cir", d, timeout=6000); y = Y[:, 7]
    p = int(round(FS / F0)); k = (seg - int(0.02 * FS)) // p * p
    L = [10 * np.log10(np.mean((z - z.mean()) ** 2)) for z in (y[min(len(y), (i + 1) * seg) - k - 8:min(len(y), (i + 1) * seg) - 8] for i in range(len(LV)))]
    return float(np.max(np.diff(L)) / 3), float(np.abs(Y[:, 15]).max())

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--jobs", type=int, default=2); a = ap.parse_args(); rows = []
    nm = lambda p: f"Idss {p[0] * 1e3:.2f} mA, Vgs(off) {p[1]:.2f} V"
    for p in [TYP] + CORNERS:
        rd = trimmed(*p)
        for T in (25, 0, 50): rows.append((f"{nm(p)}, trimmed" + (f", at {T} C" if T != 25 else ""), p, rd, True, T))
        if p != TYP: rows.append((f"{nm(p)}, 14.3k untrimmed", p, 14.3e3, None, 25))
    rows.append((f"{nm(TYP)}, 2.2.0's 33k", TYP, 33e3, False, 25))
    def one(r):
        v, g = op_gain(*r[1], r[2], r[4]); q = [slope(*r[1], r[2], d, r[4]) for d in (4.7, 10)]; return v, g, max(a for a, _ in q), max(b for _, b in q)
    with ThreadPoolExecutor(a.jobs) as pp: res = list(pp.map(one, rows))
    bad = []
    for (name, p, rd, want, T), (v, g, s, w) in zip(rows, res):
        reach = RFIX <= rd <= RFIX + RTRIM; ok = g >= MIN_GAIN and s <= MAX_SLOPE and w <= SWING and (reach or want is not True)
        if want is not None and ok != want: bad.append(name)
        print(f"{'PASS' if ok else 'gates'}  {name:58s} drain {v:5.2f} V through {rd / 1e3:5.2f}k, gain at rest {g:5.1f}, steepest rise {s:.2f} dB per dB, inverter peak {w:4.1f} V" + ("" if want is not None else "   (for the record)"), flush=True)
    print(f"fuzz_spread: {'all as they should be' if not bad else 'FAILED: ' + '; '.join(bad)} (trim {TRIM:g} V at the drain; gain at least {MIN_GAIN:g}, rise at most {MAX_SLOPE:g} dB per dB, the inverter within {SWING:.2f} V)")
    sys.exit(1 if bad else 0)

if __name__ == "__main__":
    main()
