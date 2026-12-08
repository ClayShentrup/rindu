"""The MCU's pedal law for Clip's tables (2.2.0, the lead's rulings 2026-12-03), in Python, mirrored by Rindu.h (clipIndex):
  s     the pedal's severity: its output peak (the 99.9th percentile of |x| on Clay's four DIs, the mean in dB) over the dry DIs', from
        the knob positions alone: P[drive][fuzz] (the peak per unit of Level's gain, a measured table, a monotone cubic in both knobs: C1)
        plus 20 log10(Level's law), softly held under the output stage's swing (a C-infinity soft minimum); 0 with the pedal out
  Veff  the Volume position the tables are read at: lawVolume(Veff / 10) = lawVolume(V / 10) x 10^(s / 20), softly held under the
        law's top (a soft minimum at 1)
"""
import os, sys, json, numpy as np
sys.path.insert(0, os.path.expanduser('~/rindu-v22/hardware/verify')); import verify_rindu as VR
H = os.path.dirname(os.path.abspath(__file__))
_T = None
def table():
    global _T
    if _T is None: _T = json.load(open(os.path.join(H, "pedal_peak.json")))
    return _T
SWING_FS = 8.0 / 1.6      # the pedal's output stage swing (Rindu.h kPedalSwing, 8 V) in full-scale units (1.6 V)
K_DB = 1.0                # the soft minimum's knee, dB

def cr(p, x):   # (2.2.0) a monotone cubic through p[0..n-1] at x in [0, n-1] (Fritsch-Butland slopes, one-sided ends), as Rindu.h pchip: C1, no overshoot
    n = len(p); x = min(max(x, 0.0), n - 1.0); i = min(int(x), n - 2); u = x - i
    def m(k):
        dl = p[k] - p[k - 1] if k > 0 else p[1] - p[0]; dr = p[k + 1] - p[k] if k < n - 1 else p[n - 1] - p[n - 2]
        return dr if k == 0 else dl if k == n - 1 else (0.0 if dl * dr <= 0 else 2 * dl * dr / (dl + dr))
    m0, m1 = m(i), m(i + 1); u2 = u * u; u3 = u2 * u
    return (2 * u3 - 3 * u2 + 1) * p[i] + (u3 - 2 * u2 + u) * m0 + (-2 * u3 + 3 * u2) * p[i + 1] + (u3 - u2) * m1

def softmin(a, b, k): return b - k * np.log1p(np.exp((b - a) / k)) if (b - a) / k < 50 else a

def severity(drive, fuzz, level):
    if drive <= 0: return 0.0
    t = table(); dr = t["drive"]; P = t["pre_level_peak_db"]
    # the drive axis: nodes at 0.01, 1, ..., 10 -> index (0.01 maps to 0)
    xd = 0.0 if drive <= dr[0] else (drive if drive >= 1 else (drive - dr[0]) / (1 - dr[0]))
    col = [cr([P[i][j] for i in range(len(dr))], xd) for j in range(len(t["fuzz"]))]
    pre = cr(col, fuzz)
    lv = VR.law11(LEVEL_LAW, level / 10)
    out = softmin(pre + 20 * np.log10(max(lv, 1e-9)), 20 * np.log10(SWING_FS), K_DB)
    return float(out - t["dry_peak_db_mean"])

def law_inv(y):
    lo, hi = 0.0, 1.0
    for _ in range(60):
        m = 0.5 * (lo + hi)
        if VR.lawVolume(m) < y: lo = m
        else: hi = m
    return 0.5 * (lo + hi)

def veff(volume, drive=0.0, fuzz=0.0, level=5.0):
    kv = VR.knob_map("volume", float(volume)); s = severity(drive, fuzz, level)
    if s == 0.0: return kv, 0.0
    y = VR.lawVolume(kv / 10) * 10 ** (s / 20)
    y = softmin(np.log(y), 0.0, 0.02)   # (held under the law's top, softly: in log, a 2% knee)
    return 10 * law_inv(float(np.exp(y))), s

import re as _re
LEVEL_LAW = [float(x) for x in _re.search(r"kLevelLaw\[11\] = \{([^}]*)\}", open(os.path.expanduser('~/rindu-v22/source/dsp/Rindu.h')).read()).group(1).split(",")]
