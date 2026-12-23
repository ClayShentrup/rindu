#!/usr/bin/env python3
"""The tone stack's response, exact (the networks of Rindu.h's update(), solved by nodal analysis), for 2.1.1's stack and
2.2's: response(version, treble, bass, body, f) in dB, and bass_db(...) = the response at 100 Hz relative to 1 kHz, the quantity
a 2.1.1 session's Bass and Body are matched on when it opens in 2.2 (Treble is matched first, on its own circuit value tt).

2.1.1: Top Boost stack, 100k log treble (tt = taperA(treble/10)), 100k log bass pot from the treble's bottom to ground (its
wiper bb = taperA(bass/10)), Body (330R + 10k audio) from the bass wiper to ground.
2.2: the same stack with 124k from the treble's bottom to the bass cap's node, then Bass then Body (rheostats) to ground, the
laws read from source/dsp/Rindu.h (Pots::trebleT, bassR, bodyR).

    python3 tools/stack_response.py 2.1.1 TREBLE BASS BODY    # prints the 100 Hz re 1 kHz response
    python3 tools/stack_response.py 2.2 TREBLE BASS BODY
"""
import os, re, sys
import numpy as np

_SRC = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "source", "dsp", "Rindu.h")).read()


def _table(name):
    m = re.search(r"\b" + name + r"\[[^\]]*\] = \{(.*?)\};", _SRC, re.S)
    return np.array([float(v) for v in re.findall(r"-?\d+\.?\d*(?:e-?\d+)?", m.group(1))])


def clamp(x, a, b): return max(a, min(b, x))


def law11(t, x, flat0=False):   # Rindu.h law11: eleven points joined by a monotone cubic (Fritsch-Carlson)
    k = clamp(x, 0, 1) * 10; i = min(9, int(k)); u = k - i
    def sl(j):
        dl = t[j] - t[j - 1] if j > 0 else t[1] - t[0]; dr = t[j + 1] - t[j] if j < 10 else t[10] - t[9]
        return (0.0 if flat0 else dr) if j == 0 else dl if j == 10 else (0.0 if dl * dr <= 0 else 2 * dl * dr / (dl + dr))
    m0, m1 = sl(i), sl(i + 1); u2 = u * u; u3 = u2 * u
    return (2 * u3 - 3 * u2 + 1) * t[i] + (u3 - 2 * u2 + u) * m0 + (-2 * u3 + 3 * u2) * t[i + 1] + (u3 - u2) * m1


TREBLE, BASS, BASSK, BODYK = _table("kTrebleLaw"), _table("kBassLaw"), _table("kBassKnob"), _table("kBodyKnob")


def taperA(x): return 0.2 * x if x <= 0.5 else 0.1 + 1.8 * (x - 0.5)   # 2.1.1's 10% log pot


def knob_map(t, k): return 10 * law11(t, clamp(k / 10, 0, 1))


def treble_t(k): return clamp(np.exp(np.log(0.005) * (1 - law11(TREBLE, clamp(k / 10, 0, 1)))), 0.001, 0.999)   # Pots::trebleT
def bass_r(k): return 7.5e3 * np.exp(5.743 * (law11(BASS, clamp(knob_map(BASSK, k) / 10, 0, 1)) - 1))       # Pots::bassR
def body_r(k): return np.exp(3.4587 + 4.2709 * clamp(knob_map(BODYK, k) / 10, 0, 1) ** 0.4962)                # Pots::bodyR


def _solve(parts, n, out, f, rs=100.0):
    """parts: (a, b, kind, value), node -1 ground; the source through rs into node 0; returns V(out) / V(source)"""
    s = 2j * np.pi * f; Y = np.zeros((n, n), complex); I = np.zeros(n, complex)
    Y[0, 0] += 1 / rs; I[0] = 1 / rs
    for a, b, kind, v in parts:
        y = 1 / v if kind == "R" else s * v
        for p, q in ((a, b), (b, a)):
            if p >= 0:
                Y[p, p] += y
                if q >= 0: Y[p, q] -= y
    return np.linalg.solve(Y, I)[out]


def network(version, treble, bass, body):
    if version == "2.1.1":
        tt = clamp(taperA(clamp(treble / 10, 0.002, 0.998)), 0.001, 0.999); bb = clamp(taperA(clamp(bass / 10, 0.002, 0.998)), 0.001, 0.999)
        rbody = 330 + 10e3 * taperA(clamp(body / 10, 0, 1))
        return [(0, 1, "C", 500e-12), (1, 5, "R", 100e3 * (1 - tt)), (5, 2, "R", 100e3 * tt), (2, 4, "R", 100e3 * (1 - bb)),
                (4, -1, "R", 100e3 * bb + 1), (2, 3, "C", 220e-9), (3, 4, "C", 220e-9), (4, -1, "R", rbody), (3, 0, "R", 10e3),
                (5, -1, "R", 40e3)], 6
    tt = treble_t(treble)
    return [(0, 1, "C", 500e-12), (1, 5, "R", 100e3 * (1 - tt)), (5, 2, "R", 100e3 * tt), (2, 4, "R", 124e3),
            (4, 6, "R", bass_r(bass)), (6, -1, "R", body_r(body)), (2, 3, "C", 220e-9), (3, 4, "C", 220e-9), (3, 0, "R", 10e3),
            (5, -1, "R", 40e3)], 7


def response(version, treble, bass, body, f):
    parts, n = network(version, treble, bass, body)
    return 20 * np.log10(abs(_solve(parts, n, 5, f)))


def bass_db(version, treble, bass, body):
    """the stack's response at 100 Hz relative to 1 kHz, dB"""
    return response(version, treble, bass, body, 100.0) - response(version, treble, bass, body, 1000.0)


if __name__ == "__main__":
    v, t, b, d = sys.argv[1], *map(float, sys.argv[2:5])
    print(f"{bass_db(v, t, b, d):.4f}")
