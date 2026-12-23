"""DC on the pedal's Fuzz (blend) and Level pots (2.2.0, the coordinator's ruling 2026-12-15: the blend's follower is the pedal's
sixth OPA2192 half, DC-coupled into the Level track; potdc.py's method, on the pedal, which rindu.cir.tmpl leaves out).

The circuit (hardware/README.md, pedal steps 6 and 7): each side's op-amp output (the overdrive's summer, the fuzz's re-inverter)
through 1u, returned to ground by 100k (drive.cir.tmpl RDO, RDF2), into the ends A and B of the Fuzz pot (100k lin, the wiper W at
the knob's fraction); W into the follower (an OPA2192 half, unity), its output into the top of the Level track (100k, the wiper at
Rindu.h kLevelLaw of it), the wiper into the output stage (an OPA2192 half, non-inverting). A linear resistor network, solved
exactly at every Fuzz and Level number, with every source at its hot bound and all of them adding:
  - the follower's offset (50 uV at 85 C) and bias current (5 nA at 85 C) into W;
  - the output stage's bias current (5 nA) into Level's wiper;
  - each 1u's leakage as a resistor at the ruled bound, across the op-amp output's DC on its far side, bounded at 12 mV (the summer's
    6 mV, the hardware README's step 4, doubled for 85 C), the 100k return on its near side. THE BASIS (the coordinator's ruling
    2026-12-15, for all four amps): "A film capacitor's leakage is bounded by its data sheet's guaranteed insulation-resistance minimum
    at 25 C, times the guaranteed fraction remaining after endurance (0.5), times the guaranteed factor from 25 to 85 C for its
    dielectric (PET 1/25 from the Dearborn sheet; each other dielectric from a sheet that states one), unless its own sheet guarantees
    a figure at temperature." The two 1u are PET film, KEMET R82 (data sheet F3101_R82, 2026-10-29): 5,000 MOhm.uF guaranteed at
    25 C for 0.33-1 uF, so 5,000 MOhm; x 0.5 (R82's endurance test: IR at least 50 % of the initial limit); x 1/25 (Dearborn,
    Section B, metalized polyester 430P / 431P / 442P: 25,000 -> 1,000 MOhm.uF guaranteed from 25 to 85 C): 100 MOhm each.
Prints the worst DC across each pot's two segments and at its wiper, and where.
    python3 hardware/verify/leveldc.py"""
import numpy as np

VOS, IB = 50e-6, 5e-9            # OPA2192 at 85 C (potdc.py's bound)
P, RET, RLV = 100e3, 100e3, 100e3
RLEAK = 5000e6 / 1.0 * 0.5 / 25     # KEMET R82, 1 uF: 5,000 MOhm.uF at 25 C, x 0.5 after endurance, x 1/25 to 85 C: 100 M
VSRC = 12e-3                     # the side's op-amp output DC behind each 1u (bound)
LEVEL_LAW = [0, 0.006898, 0.017603, 0.034215, 0.059994, 0.1, 0.130, 0.156, 0.181, 0.205, 0.228]   # Rindu.h kLevelLaw


def solve(x, lw, sa, sb, sf, so):
    """nodes A, B, W (the Fuzz pot) and L (Level's wiper); the follower's output is a source: V(W) + sf VOS.
    sa, sb: the leak sources' signs; sf: the follower's offset and bias current's sign; so: the output stage's bias current's."""
    ra, rb = max(x * P, 1e-3), max((1 - x) * P, 1e-3)
    G = np.zeros((3, 3)); I = np.zeros(3)
    def g(i, j, r):
        G[i, i] += 1 / r
        if j is not None: G[j, j] += 1 / r; G[i, j] -= 1 / r; G[j, i] -= 1 / r
    g(0, None, RET); g(1, None, RET); g(0, 2, ra); g(2, 1, rb)
    g(0, None, RLEAK); I[0] += sa * VSRC / RLEAK
    g(1, None, RLEAK); I[1] += sb * VSRC / RLEAK
    I[2] -= sf * IB                                       # the follower's bias current out of W
    va, vb, vw = np.linalg.solve(G, I)
    vt = vw + sf * VOS                                    # the follower's output: Level's top
    rt, rbot = max((1 - lw) * RLV, 1e-3), max(lw * RLV, 1e-3)
    vl = (vt / rt - so * IB) / (1 / rt + 1 / rbot)        # Level's wiper, the output stage's bias current out of it
    return va, vb, vw, vt, vl


def main():
    worst = {}
    def keep(k, v, where):
        if abs(v) > worst.get(k, (0, ""))[0]: worst[k] = (abs(v), where)
    for fz in range(11):
        for lv in range(11):
            x, lw = fz / 10, LEVEL_LAW[lv]
            for sa in (-1, 1):
                for sb in (-1, 1):
                    for sf in (-1, 1):
                        for so in (-1, 1):
                            va, vb, vw, vt, vl = solve(x, lw, sa, sb, sf, so)
                            w = f"Fuzz {fz}, Level {lv}"
                            keep("Fuzz pot: A to wiper", va - vw, w); keep("Fuzz pot: wiper to B", vw - vb, w)
                            keep("Fuzz pot: wiper", vw, w)
                            keep("Level track: top to wiper", vt - vl, w); keep("Level track: wiper to ground", vl, w)
    for k, (v, w) in worst.items():
        print(f"{k:32s} {v * 1e3:7.3f} mV at most ({w})")
    k, (v, w) = max(worst.items(), key=lambda kv: kv[1][0])
    print(f"leveldc: the Fuzz and Level pots carry {v * 1e3:.2f} mV of DC at most, hot ({k}, {w})")


if __name__ == "__main__":
    main()
