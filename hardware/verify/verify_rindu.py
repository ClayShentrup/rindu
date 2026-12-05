"""Rindu: the plugin's circuit against ngspice running the netlist (hardware/spice/rindu.cir.tmpl), node by node.
  verify_rindu.py [key=value ...]          tone bursts at 440 Hz, -40 to -4 dBFS (stepped sines)
  verify_rindu.py pluck [key=value ...]    a plucked string (196 Hz), for Sag's compression in time
Prints the residual of each node (after removing DC) relative to that node's signal, then, at the speaker, the fundamental and
THD of each burst in both simulations, and the Sag rail's droop and recovery."""
import numpy as np, subprocess, os, sys, tempfile
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import fresh   # (the stale-binary guard: plugin_nodes must match the checked-out engine)
H = os.path.dirname(os.path.abspath(__file__)); SP = os.path.join(H, "..", "spice")
FS = 384000.0
# The plug-in's laws and tables, read from Rindu.h itself so the two cannot drift apart
import re
_SRC = open(os.path.join(H, "..", "..", "source", "dsp", "Rindu.h")).read() + open(os.path.join(H, "..", "..", "source", "dsp", "RinduClipTables.h")).read()
def _table(name):
    m = re.search(name + r"\[[^\]]*\](?:\[[^\]]*\])? = \{(.*?)\};", _SRC, re.S); return np.array([float(v) for v in re.findall(r"-?\d+\.?\d*(?:e-?\d+)?", m.group(1))])
SAGCLAW = float(re.search(r"kSagClampLaw = ([0-9.]+);", _SRC).group(1))   # Rindu.h: the Sag pot's clamp gang law
LMPAD = float(re.search(r"kLmPad = ([0-9.]+);", _SRC).group(1))   # Rindu.h kLmPad (2.2, review)
KLM = 0.15 * 0.28 / 0.18 * LMPAD   # the LM3886's gain relative to v2.0 (Rindu.h kLM)
KMIX = 0.18                # the stack -> phase inverter divider (Rindu.h kMix)
def clamp(x, a, b): return max(a, min(b, x))
def expLaw(x, b): return (b ** x - 1) / (b - 1)
def lawVolume(x): return expLaw(law11(VOLMAP, x), 31.049) if x >= 0.3 else 0.06 * 10 ** ((4.9629 * (10 * x - 3) + 0.2271 * (10 * x - 3) ** 2) / 20)   # Rindu.h (2.2: below 3, the slope at 3 carried on)
def taperMaster(x): return 0.1 + 1.8 * (x - 0.5) if x >= 0.7 else 0.46 * 10 ** (2.0 * (x - 0.7)) * min(1.0, x / 0.1)   # Rindu.h
def law11(t, x, flat0=False):   # Rindu.h law11: eleven points joined by a monotone cubic (flat0: slope 0 at the bottom)
    k = clamp(x, 0, 1) * 10; i = min(9, int(k)); u = k - i
    def sl(j):
        dl = t[j] - t[j - 1] if j > 0 else t[1] - t[0]; dr = t[j + 1] - t[j] if j < 10 else t[10] - t[9]
        return (0.0 if flat0 else dr) if j == 0 else dl if j == 10 else (0.0 if dl * dr <= 0 else 2 * dl * dr / (dl + dr))
    m0, m1 = sl(i), sl(i + 1); u2 = u * u; u3 = u2 * u
    return (2 * u3 - 3 * u2 + 1) * t[i] + (u3 - 2 * u2 + u) * m0 + (-2 * u3 + 3 * u2) * t[i + 1] + (u3 - u2) * m1
VOLMAP = _table("kVolMap")
GLMAKE = _table("kGlMakeDb")   # Rindu.h: Glass's makeup (2.2 voicing)
GLSHARE = _table("kGlMkShare")   # Rindu.h: its share at the stack-to-PI divider by Volume, the rest at the V1 buffer (KVOL)
GLRS1, GLFROM = (float(v) for v in re.search(r"kGlRs1 = ([0-9.e]+), kGlRs1From = ([0-9.e]+);", _SRC).groups())   # Rindu.h: V1's source resistance at Glass 10, from where
GLRSLAW = _table("kGlRsLaw"); GLV1DB = _table("kGlV1Db"); V1TRIM = float(re.search(r"kV1Trim = ([0-9.e-]+);", _SRC).group(1))   # Rindu.h: the gang's law, and the bias trim's (V per ohm)
def glRs1(gl): t = clamp((gl - GLFROM) / (1 - GLFROM), 0, 1); return GLRS1 * law11(GLRSLAW, t, True)   # Rindu.h glRs1   # Rindu.h: Volume's law above 3 read through this map (2.2 voicing)
BASSLAW, CUTLAW, TREBLELAW = _table("kBassLaw"), _table("kCutLaw"), _table("kTrebleLaw")
CLIPCOLS = _table("kClipCols")   # Rindu.h: the Clip tables' columns (whole units, and the onset's own between 0 and 1)
ATTEN, DRIVE, MAKEUP = (_table(n).reshape(11, -1) for n in ("kClipAttenDb", "kClipDriveDb", "kClipMakeupDb"))
def _t11(t, volume, clip):   # Rindu.h tableVC: bilinear over [Volume unit][Clip column]
    x, y = clamp(volume, 0, 10), clamp(clip, 0, 10); i = min(9, int(x)); j = 0
    while j < len(CLIPCOLS) - 2 and y >= CLIPCOLS[j + 1]: j += 1
    u, w = x - i, (y - CLIPCOLS[j]) / (CLIPCOLS[j + 1] - CLIPCOLS[j])
    return (1 - u) * ((1 - w) * t[i, j] + w * t[i, j + 1]) + u * ((1 - w) * t[i + 1, j] + w * t[i + 1, j + 1])
U5 = _table("kClipU5")
def clip_column(volume, clip):   # Rindu.h clipColumn: the knob's law over the tables' columns
    x = clamp(volume, 0, 10); i = min(9, int(x)); u5 = U5[i] + (x - i) * (U5[i + 1] - U5[i])
    return 10 * (clamp(clip, 0, 10) / 10) ** np.log2(10 / u5)
def _outcorr(master, volume, col):   # Rindu.h clipOutCorr: the output makeup's correction by Master, a C1 Hermite law
    src = open(os.path.join(H, "..", "..", "source", "dsp", "RinduClipTables.h")).read()
    xm = [float(v) for v in re.findall(r"-?[0-9.]+", src[src.index("kClipOutM"):].split(";")[0].split("=")[1])]
    T = np.array([float(v) for v in re.findall(r"-?[0-9]+\.[0-9]+", src[src.index("kClipOutCorrDb"):].split(";")[0])]).reshape(len(xm), 11, -1)
    y = [_t11(T[k], volume, col) for k in range(len(xm))]; n = len(xm); m = clamp(master, xm[0], xm[-1])
    s = [(y[k + 1] - y[k]) / (xm[k + 1] - xm[k]) for k in range(n - 1)]
    d = [0.0] + [0.0 if s[k - 1] * s[k] <= 0 else 2 * s[k - 1] * s[k] / (s[k - 1] + s[k]) for k in range(1, n - 1)] + [0.0]
    k = 0
    while k < n - 2 and m > xm[k + 1]: k += 1
    h = xm[k + 1] - xm[k]; t = (m - xm[k]) / h
    return (2*t**3 - 3*t**2 + 1) * y[k] + (t**3 - 2*t**2 + t) * h * d[k] + (-2*t**3 + 3*t**2) * y[k + 1] + (t**3 - t**2) * h * d[k + 1]
DIV_CLIP = 470.0 / (39e3 + 470)       # Rindu.h kClipDiv: the drive's x1 at G = 1 (the transfer's constant)
CLIP_GF = DIV_CLIP * 400.0            # (2.2.0) the drive op-amp's fixed gain (Rindu.h kClipGmax x kClipDiv: x 4.76), the attenuator then at most 1
CLIP_POT = 20e3                       # the attenuator: a 20k digital pot (AD5292 class: 1024 taps, +/-16.5 V terminals)
CAP_OFF = float(re.search(r"kClipCapOff = ([0-9.]+)", _SRC).group(1)); CAP_ON = float(re.search(r"kClipCapOn = ([0-9.]+)", _SRC).group(1))   # Rindu.h: the tapers' tops
# (2.2.0, builder 11) Rindu.h's cap tapers: each state's cap a C1 smoothstep in one feature (kCapFeat); this netlist has no pedal, so
# the pedal-out law is mirrored here and the pedal-in cap (kClipCapOnT) is engine-verified only
_CT = {k: [float(v) for v in re.search(r"\b" + k + r" = \{([^}]*)\}", _SRC).group(1).split(",")] for k in ("kClipCapOffT", "kClipCapOnT")}
CAP_FEAT = {"kCapMaster": 0, "kCapVolume": 1, "kCapPDrive": 2}[re.search(r"kCapFeatOff = (\w+)", _SRC).group(1)]
def _taper_master(x): return 0.1 + 1.8 * (x - 0.5) if x >= 0.7 else 0.46 * 10 ** (2.0 * (x - 0.7)) * min(1.0, x / 0.1)
def cap_off_at(volume, master, volume_knob=None):
    """Rindu.h capFeature / capTaper with the pedal out: volume is the law's position (as clip_gains takes it), volume_knob the knob"""
    if CAP_FEAT == 0: f = master
    elif CAP_FEAT == 1: f = volume_knob if volume_knob is not None else volume
    else: f = 20 * np.log10(max(lawVolume(clamp(volume / 10, 0, 1)), 1e-6)) + 20 * np.log10(max(_taper_master(clamp(master / 10, 0, 1)), 1e-6))
    lo, hi, f0, f1 = _CT["kClipCapOffT"]; u = clamp((f - f0) / (f1 - f0), 0, 1); return lo + (hi - lo) * u * u * (3 - 2 * u)
_HSRC = open(os.path.join(H, "..", "..", "source", "dsp", "RinduClipTables.h")).read()
HOLD_C = [float(v) for v in re.search(r"kClipHoldC\[kClipHoldN\] = \{([^}]*)\}", _HSRC).group(1).split(",")]
def _hold_tab(name):
    body = re.search(name + r"\[kClipHoldN\]\[kClipHoldNF\] = \{(.*?)\};", _HSRC, re.S).group(1)
    return np.array([float(v) for v in re.findall(r"-?[0-9.]+(?:e-?[0-9]+)?", body)]).reshape(len(HOLD_C), -1)
HOLD_G, HOLD_M = _hold_tab("kClipHoldG"), _hold_tab("kClipHoldM")
def _pchip0(xs, v, c):   # Rindu.h clipHoldTerm: a monotone cubic over the nodes, nil at 0
    n = len(xs); c = clamp(c, xs[0], xs[-1]); i = 0
    while i < n - 2 and c > xs[i + 1]: i += 1
    def m(k):
        if k == 0: return (v[1] - v[0]) / (xs[1] - xs[0])
        if k == n - 1: return (v[-1] - v[-2]) / (xs[-1] - xs[-2])
        dl = (v[k] - v[k - 1]) / (xs[k] - xs[k - 1]); dr = (v[k + 1] - v[k]) / (xs[k + 1] - xs[k]); return 0.0 if dl * dr <= 0 else 2 * dl * dr / (dl + dr)
    h = xs[i + 1] - xs[i]; t = (c - xs[i]) / h; t2 = t * t; t3 = t2 * t
    return (2 * t3 - 3 * t2 + 1) * v[i] + (t3 - 2 * t2 + t) * h * m(i) + (-2 * t3 + 3 * t2) * v[i + 1] + (t3 - t2) * h * m(i + 1)
def hold_terms(volume, clip_int, knobs):
    """Rindu.h clipHoldFeatures / clipHoldTerm with the pedal out (the netlist's case: severity 0, the law's whole share): (dG, dM) in dB"""
    k = dict(treble=5, bass=2, body=3, cut=2, glass=2, master=7, sag=0, fuzz=0, level=5); k.update({a: b for a, b in (knobs or {}).items() if a in k})
    x = np.array([volume / 10, 0.0, k["treble"] / 10, k["bass"] / 10, k["body"] / 10, k["cut"] / 10, k["glass"] / 10, k["master"] / 10, k["sag"] / 10, 0.0, k["fuzz"] / 10, k["level"] / 10])
    f = np.r_[1.0, x, x ** 2, x[0] * x[1:]]; xs = [0.0] + HOLD_C
    return _pchip0(xs, [0.0] + list(HOLD_G @ f), clip_int), _pchip0(xs, [0.0] + list(HOLD_M @ f), clip_int)
def clip_gains(volume, clip, master=7.0, knobs=None):   # Rindu.h update(): gang B (the stage gain), the LED drive's gain and the makeup's
    """volume: the law's position; clip: the KNOB (2.2.0: its travel 0..10 runs over the tables' 0..CAP_OFF, the hold law's offsets added)"""
    div = 470.0 / (39e3 + 470); ci = clamp(clip, 0, 10) * cap_off_at(volume, master, (knobs or {}).get("volume_knob")) / 10; hg, hm = hold_terms(volume, ci, dict(knobs or {}, master=master))
    clip = clip_column(volume, max(ci, 0.05))
    bdb = min(0.0, _t11(ATTEN, volume, clip)); b = 10 ** (bdb / 20); g = clamp(10 ** ((_t11(DRIVE, volume, clip) + hg) / 20), 1, 400)
    # (2.2) the OPA2134's makeup gives back gang B and the divider only (small-signal unity); the rest of the table's makeup
    # (Rindu.h clipO) is returned fourth: (2.2.0) a digital pot on the TL072 stage after the stack's divider (EMX, with KMIX)
    return b, g, 10 ** (-bdb / 20) / (div * g), 10 ** ((_t11(MAKEUP, volume, clip) + hm + bdb + _outcorr(master, volume, clip)) / 20)

def clip_split(b, g, m):   # Rindu.h clipSplit: the share of the makeup the OPA2134 gives back (the rest after the divider)
    kmax = min(3.3, 16.5 * (470.0 / (39e3 + 470)) * g); return min(1.0, max(b, 15.0 / (m * kmax)))

def _lag(a, b):
    """b's delay behind a in samples (fractional): the cross-spectrum's phase slope over the bins carrying the signal"""
    A, B = np.fft.rfft(a), np.fft.rfft(b); X = B * np.conj(A); w = np.abs(X); k = np.arange(len(X)); m = w > 1e-3 * w.max()
    i0 = int(np.argmax(np.abs(np.fft.irfft(X, len(a)))[:64])); ph = np.angle(X * np.exp(2j * np.pi * k * i0 / len(a)))
    return i0 - float(np.sum(w[m] * ph[m] * k[m]) / np.sum(w[m] * k[m] ** 2)) * len(a) / (2 * np.pi)
def _shift(y, d):
    """y delayed by d samples (fractional, circular FFT shift: the runs start and end in silence)"""
    Y = np.fft.rfft(y); k = np.arange(len(Y)); return np.fft.irfft(Y * np.exp(-2j * np.pi * k * d / len(y)), len(y))

def bursts(levels=(-40, -22, -10, -4), f0=440.0):
    seg = [np.zeros(int(0.15 * FS))]; spans = []
    for db in levels:
        n = int(0.12 * FS); tt = np.arange(n) / FS; env = np.minimum(1, np.minimum(tt, tt[::-1]) / 0.005)
        start = sum(len(s) for s in seg); spans.append((start, start + n, db))
        seg.append(1.6 * 10 ** (db / 20) * np.sin(2 * np.pi * f0 * tt) * env); seg.append(np.zeros(int(0.05 * FS)))
    return np.concatenate(seg), spans

def pluck(f0=196.0, peak=0.5, seconds=0.75):
    n = int(seconds * FS); y = np.zeros(n); rng = np.random.default_rng(7); L = int(round(FS / f0))
    buf = rng.uniform(-0.5, 0.5, L); buf /= np.abs(buf).max(); s0 = int(0.15 * FS); p = 0
    for i in range(s0, n):   # Karplus-Strong at the 384 kHz rate
        q = (p + 1) % L; v = buf[p]; buf[p] = 0.49993 * (buf[p] + buf[q]); p = q; y[i] = v
    return 1.6 * peak * y, [(s0, n, 0)]

# Rindu.h's knob maps (2.2, review): the knob -> the position on the 2.2 law, and back (the calibration tools index by the latter)
KNOBMAP = {k: _table(n) for k, n in (("volume", "kVolKnob"), ("drive", "kDriveKnob"), ("bass", "kBassKnob"), ("body", "kBodyKnob"), ("sag", "kSagKnob"))}
def knob_map(k, v): return 10 * law11(KNOBMAP[k], clamp(v / 10, 0, 1))
def knob_inv(k, w):   # the knob that sits at position w of the 2.2 law (bisection on the monotone map)
    lo, hi = 0.0, 10.0
    for _ in range(60):
        m = 0.5 * (lo + hi)
        if knob_map(k, m) < w: lo = m
        else: hi = m
    return 0.5 * (lo + hi)

def build_net(volume=3, treble=5, bass=2, body=3, cut=2, master=7, clip=0, glass=0, sag=0, tend=1.0):
    """the netlist (rindu.cir.tmpl with this setting's substitutions; the input file in.pwl, the probes to sp.txt); the knobs as the
    plug-in's, read through its knob maps"""
    vknob = volume; volume, bass, body, sag = knob_map("volume", volume), knob_map("bass", bass), knob_map("body", body), knob_map("sag", sag)
    va = clamp(lawVolume(clamp(volume / 10, 0, 1)), 0.001, 0.999)
    tt_ = clamp(np.exp(np.log(0.005) * (1 - law11(TREBLELAW, treble / 10))), 0.001, 0.999)
    rbass = 7.5e3 * np.exp(5.743 * (law11(BASSLAW, bass / 10) - 1))   # Rindu.h bassLaw, bodyLaw: the network's resistance
    rbody = np.exp(3.4587 + 4.2709 * clamp(body / 10, 0, 1) ** 0.4962)
    # The Clip stage (Rindu.h clipStage): gang B scales the V1 buffer (KVOL); the drive (gain G from the controller's table) as an ideal op-amp with a soft clamp at
    # its +/-16.5 V swing (rounded within 20 mV; a hard clamp leaves ngspice at a too-small timestep), 4.7k into node K and the
    # strings (two red LEDs up, one 1N4007 down: Rindu.h ledIsU/ledNvtU, ledIsD/ledNvtD), the makeup (M) clamped the same way
    sclamp = lambda u, k=0.02, L=16.5: f"(({u})-{k}*ln(1+exp((({u})-{L})/{k}))+{k}*ln(1+exp((-({u})-{L})/{k})))"
    cb = 1.0; kout = 1.0; ksp = 1.0
    if clip >= 0.05:
        cb, g, m, kout = clip_gains(volume, clip, master, dict(treble=treble, bass=bass, body=body, cut=cut, glass=glass, sag=sag, volume_knob=vknob)); ksp = clip_split(cb, g, m)
        # (2.2, review) the makeup split (Rindu.h clipSplit): the OPA2134 gives back k of it, the stage after the divider the rest (EMX)
        # (2.2.0, the noise audit: the lead's ruling) the drive is a digital-pot attenuator (CLIP_POT, a = div x G / CLIP_GF) ahead of a
        # fixed-gain high-voltage op-amp (x CLIP_GF), not 39k / 470R (x 0.0119) and then up to x 400: the same transfer (a x CLIP_GF =
        # 0.0119 G), and the op-amp's own noise is amplified x 4.76 instead of x G
        att = DIV_CLIP * g / CLIP_GF; rt, rb = CLIP_POT * (1 - att), CLIP_POT * att
        clipin = "\n".join([f"RCL1 fb cli {max(rt, 1e-3):.9g}", f"RCL2 cli 0 {max(rb, 1e-3):.9g}", f"BCLO clo 0 V={sclamp(f'{CLIP_GF:.9g}*V(cli)', L=32.0)}",   # (the LED drive: a high-voltage op-amp on the +/-35 V rails, Rindu.h kDriveSwing)
                            "RCLS clo clk 4.7k", "DCLU clk 0 LEDU", "DCLD 0 clk LEDD", f"BCLM clm 0 V={sclamp(f'{m * ksp:.9g}*V(clk)')}",
                            "CCLO clm clx 1u", "RCLO clx 0 8.2k", "ECLX x 0 clx 0 1"])   # (2.2) the output AC-coupled, 19.4 Hz
    else:   # the pot's switch: the stage bypassed, between the same couplings (2.2, review: the input's 100n into 3.947M ahead of the buffer, in the template; 1u into 8.2k)
        clipin = "\n".join(["ECLB clm 0 fb 0 1", "CCLO clm clx 1u", "RCLO clx 0 8.2k", "ECLX x 0 clx 0 1"])
    mas = clamp(taperMaster(master / 10), 0.001, 1); rcut = 101e3 * np.exp(-np.log(101.0) * law11(CUTLAW, cut / 10))
    gl = clamp(glass / 10, 0, 1); tau = ((1 + 5.35) ** gl - 1) / 5.35; rglass = clamp((1470 + 100) / max(tau, 1e-6) - 100, 1470, 101470) if gl > 0.01 else 1e12   # Rindu.h glassR
    gsag = 1 - (1 - clamp(sag / 10, 0, 1)) ** 2 if sag >= 0.05 else 0   # the Sag pot (2.2: a digital pot on the law 1 - (1 - x)^2, Rindu.h sagLaw)
    nU, nD = 0.1878 / 0.025852, 0.04677 / 0.025852; isU, isD = 1e-3 / np.exp(3.04 / 0.1878), 1e-3 / np.exp(0.555 / 0.04677)   # Rindu.h's strings
    spkn = (70 + 8.0) / 8.0 / 70 * KLM
    mk, sh = law11(GLMAKE, gl), law11(GLSHARE, clamp(volume / 10, 0, 1))   # Glass's two makeup gangs (Rindu.h glMkA, glMkB)
    net = open(os.path.join(SP, "rindu.cir.tmpl")).read()
    for k, v in dict(PWL="in.pwl", OUT="sp.txt", TEND=f"{tend:.6f}", VA=va, TT=tt_, RBASS=rbass, RBODY=rbody, CLIPIN=clipin,
                     MAS=mas, RCUT=rcut, KPAD=0.175 * 1e6 / 1.068e6, KVOL=1.066 * cb * 10 ** (((1 - sh) * mk - law11(GLV1DB, gl)) / 20), KMIX=KMIX * 10 ** (sh * mk / 20) * kout / ksp, KPP=0.6, KPWR=-242.5, ISU=f"{isU:.6e}", ISD=f"{isD:.6e}", NU=nU, ND=nD,
                     RGLASS=rglass, RS1=max(glRs1(gl), 1e-3), VB=V1TRIM * glRs1(gl), KFB=0.0756 / KLM * (2.137 / 0.6), GSAG=gsag, GCLAMP=clamp(sag / 10, 0, 1) ** SAGCLAW if sag >= 0.05 else 0, KAMPA=3.125 * spkn, KREC=5.0 / LMPAD, SPKN=spkn, KRAIL=32.0 / 3.125).items():
        net = net.replace(f"__{k}__", str(v))
    return net.replace(".include j201_ps.lib", f".include {os.path.join(SP, 'j201_ps.lib')}")

def run(mode="bursts", volume=3, treble=5, bass=2, body=3, cut=2, master=7, clip=0, glass=0, sag=0):
    fresh.require(os.path.join(H, "plugin_nodes"))   # (before ngspice runs)
    d = tempfile.mkdtemp()
    u, spans = pluck() if mode == "pluck" else bursts()
    tv = np.arange(len(u)) / FS
    np.savetxt(os.path.join(d, "in.pwl"), np.c_[tv, u], fmt="%.9e")
    u.astype(np.float64).tofile(os.path.join(d, "in.f64"))
    net = build_net(volume, treble, bass, body, cut, master, clip, glass, sag, len(u) / FS)
    open(os.path.join(d, "r.cir"), "w").write(net)
    subprocess.run(["ngspice", "-b", "r.cir"], capture_output=True, timeout=6000, cwd=d)
    sp = np.loadtxt(os.path.join(d, "sp.txt")); sv = sp[:, 1::2]
    exe = os.path.join(H, "plugin_nodes"); fresh.require(exe); subprocess.run([exe, os.path.join(d, "in.f64"), os.path.join(d, "pl.f64")] + [str(x) for x in (volume, treble, bass, body, cut, master, clip, glass, sag)], check=True)
    pl = np.fromfile(os.path.join(d, "pl.f64")).reshape(-1, 11)
    n = min(len(sv), len(pl)); sv = sv[:n]; pl = pl[:n]
    pre = slice(int(0.05 * FS), int(0.14 * FS)); act = np.arange(n) >= int(0.15 * FS)
    spice = {"V1 drain": sv[:, 0], "follower": sv[:, 1], "Clip node": sv[:, 2], "stack out": sv[:, 3], "phase inverter d1": sv[:, 4], "phase inverter d2": sv[:, 5],
             "power stage (across limiter)": sv[:, 6] - sv[:, 7], "speaker": sv[:, 9]}
    plug = {"V1 drain": pl[:, 0], "follower": pl[:, 1], "Clip node": pl[:, 2], "stack out": pl[:, 3], "phase inverter d1": pl[:, 4], "phase inverter d2": pl[:, 5],
            "power stage (across limiter)": pl[:, 6], "speaker": pl[:, 8]}
    print(f"{mode}: volume {volume} treble {treble} bass {bass} body {body} cut {cut} master {master} clip {clip} glass {glass} sag {sag}")
    if clip >= 0.05: print(f"   (Clip: the knob {clip:g} is the tables' {clip * cap_off_at(knob_map('volume', volume), master, volume) / 10:.2f} with the hold law, mirroring the engine's pedal-out cap taper; the netlist has no pedal, so Clip's pedal-in cap and makeup are engine-verified only)")
    # (2.2) the plug-in runs the Clip stage at twice the inner rate (two linear-phase half-bands, in and out, also when Clip is
    # switched out, so the path's delay never jumps), a fixed latency the netlist's stage doesn't have: everything from the Clip
    # node on is aligned by it (measured on the Clip node, a fraction of a sample by the cross-spectrum's phase), and the
    # alignment printed. Unaligned, a 3-sample delay alone reads as a -33 dB residual at 440 Hz
    lag = _lag(spice["Clip node"][act] - spice["Clip node"][pre].mean(), plug["Clip node"][act] - plug["Clip node"][pre].mean())
    for k in ("Clip node", "stack out", "phase inverter d1", "phase inverter d2", "power stage (across limiter)", "speaker"): plug[k] = _shift(plug[k], -lag)
    print(f"   (the plug-in's Clip-stage half-bands delay it {lag:.2f} inner samples: aligned from the Clip node on)")
    for k in spice:
        a = spice[k] - spice[k][pre].mean(); b = plug[k] - plug[k][pre].mean()
        r = 20 * np.log10(np.sqrt(np.mean((a[act] - b[act]) ** 2)) / np.sqrt(np.mean(a[act] ** 2)) + 1e-30)
        print(f"   {k:30s} residual {r:6.1f} dB   (signal rms {np.sqrt(np.mean(a[act]**2)):.3g} V)")
    print(f"   speaker before the rails: peak {np.abs(sv[:, 8]).max():.2f} / {np.abs(pl[:, 7]).max():.2f} (rails at {32 / 3.125:.2f})")
    if mode == "bursts":   # the speaker: fundamental and THD over the last 50 ms of each burst (22 cycles of 440 Hz)
        for s0, s1, db in spans:
            seg = slice(s1 - int(0.055 * FS), s1 - int(0.005 * FS)); t = np.arange(seg.stop - seg.start) / FS
            def harm(y):
                h = [2 * abs(np.dot(y[seg] - y[seg].mean(), np.exp(-2j * np.pi * 440 * k * t))) / len(t) for k in range(1, 11)]
                return 20 * np.log10(h[0] + 1e-30), 100 * np.sqrt(np.sum(np.square(h[1:]))) / h[0]
            fs_, ts_ = harm(spice["speaker"]); fp_, tp_ = harm(plug["speaker"])
            print(f"   {db:4d} dBFS at the speaker: fundamental {fs_:6.2f} / {fp_:6.2f} dB (ngspice / plug-in, {fp_ - fs_:+.2f}), THD {ts_:5.1f}% / {tp_:5.1f}%")
    vs_, vp_ = sv[:, 10], pl[:, 9]
    if sag >= 0.05:
        print(f"   sag rail: lowest {vs_.min():.2f} V / {vp_.min():.2f} V (ngspice / plug-in), largest difference {np.abs(vs_ - vp_).max() * 1000:.0f} mV")
        for s0, s1, db in spans:
            for name, v in (("ngspice", vs_), ("plug-in", vp_)):
                w = v[s0:s1]; drop = 24 - w.min(); k63 = int(np.argmax(24 - w >= 0.63 * drop)) if drop > 1e-3 else 0
                if mode == "bursts":
                    rec = v[s1:s1 + int(0.05 * FS)]; d0 = 24 - v[s1]; back = 24 - rec <= 0.37 * d0
                    kr = (f"{1000 * int(np.argmax(back)) / FS:5.1f} ms" if back.any() else "> 50 ms") if d0 > 1e-3 else "  0.0 ms"
                    print(f"      {db:4d} dBFS {name}: droop {drop:5.2f} V, 63% of it after {1000 * k63 / FS:5.1f} ms; back to 37% of it {kr} after the note")
                else:
                    print(f"      pluck {name}: droop {drop:5.2f} V, 63% of it after {1000 * k63 / FS:5.1f} ms; rail 0.1 / 0.3 / 0.5 s after the pluck: " + " / ".join(f"{v[s0 + int(T * FS)]:.2f}" for T in (0.1, 0.3, 0.5)) + " V")
if __name__ == "__main__":
    a = sys.argv[1:]; mode = "bursts"
    if a and "=" not in a[0]: mode = a.pop(0)
    args = dict(x.split("=") for x in a); run(mode, **{k: float(v) for k, v in args.items()})
