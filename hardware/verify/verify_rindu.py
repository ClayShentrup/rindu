"""Rindu: the plugin's circuit against ngspice running the netlist (hardware/spice/rindu.cir.tmpl), node by node.
  verify_rindu.py [key=value ...]          tone bursts at 440 Hz, -40 to -4 dBFS (stepped sines)
  verify_rindu.py pluck [key=value ...]    a plucked string (196 Hz), for Sag's compression in time
  verify_rindu.py fid                      (2.2 fidelity) the device, the operating point, the power stage's limiter, the rails'
                                           law and the netlist's options against ngspice, and a slow sweep's spectrum; exits 1 on a FAIL
Prints the residual of each node (after removing DC) relative to that node's signal, then, at the speaker, the fundamental and
THD of each burst in both simulations, and the Sag rail's droop and recovery."""
import numpy as np, subprocess, os, sys, tempfile
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import fresh   # (the stale-binary guard: plugin_nodes must match the checked-out engine)
import ngrun   # (2026-12-16) every ngspice run checked: exit status, no errors, reached its end, not zero or constant
H = os.path.dirname(os.path.abspath(__file__)); SP = os.path.join(H, "..", "spice")
sys.path.insert(0, SP); import topology   # (the netlist's wiring self-check)
FS = 384000.0
VT27 = 0.0258649170   # kT/q at 27 C, ngspice's temperature (JfetKit.h jk::VT)
# The plug-in's laws and tables, read from Rindu.h itself so the two cannot drift apart
import re
_SRC = open(os.path.join(H, "..", "..", "source", "dsp", "Rindu.h")).read()
def _table(name):
    m = re.search(name + r"\[[^\]]*\](?:\[[^\]]*\])? = \{(.*?)\};", _SRC, re.S); return np.array([float(v) for v in re.findall(r"-?\d+\.?\d*(?:e-?\d+)?", m.group(1))])
SAGCLAW = float(re.search(r"kSagClampLaw = ([0-9.]+);", _SRC).group(1))   # Rindu.h: the Sag pot's clamp gang law
LMPAD = float(re.search(r"kLmPad = ([0-9.]+);", _SRC).group(1))   # Rindu.h kLmPad (2.2, review)
KLM = 0.15 * LMPAD   # the LM3886's gain relative to v2.0 (Rindu.h kLM)
KMIX = 0.28                # the stack -> phase inverter divider (Rindu.h kMix)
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
GLSHARE = float(re.search(r"kGlShare = ([0-9.]+);", _SRC).group(1))   # Rindu.h: its fixed share (in dB) at the stack-to-PI divider, the rest at the V1 buffer (KVOL)
BOOTKG, BOOTWC = _table("kBootKG"), _table("kBootWC")   # Rindu.h: the strings' bootstrapped return, k = kG(Glass) x wC(Clip) (bootstrap())
GLRS1, GLFROM = (float(v) for v in re.search(r"kGlRs1 = ([0-9.e]+), kGlRs1From = ([0-9.e]+);", _SRC).groups())   # Rindu.h: V1's source resistance at Glass 10, from where
GLRSLAW = _table("kGlRsLaw"); GLV1DB = _table("kGlV1Db"); V1TRIM = float(re.search(r"kV1Trim = ([0-9.e-]+);", _SRC).group(1))   # Rindu.h: the gang's law, and the bias trim's (V per ohm)
R0V1 = 390.0   # (2.2, DC on the controls) V1's fixed DC source resistor (Rindu.h kV1R0): Glass's rheostat (RGLP) and 220u run from the source to the servo's node
VBV1 = V1TRIM * R0V1 * 1.000745   # its fixed bias divider (0.16267 V): kV1Trim x R0, and 0.07% more for the 0.16 V R0 takes off V1's Vds
                                  # (the J201's output conductance), so V1 rests at the engine's 0.4168 mA (fid's operating point)
def glRs1(gl): t = clamp((gl - GLFROM) / (1 - GLFROM), 0, 1); return GLRS1 * law11(GLRSLAW, t, True)   # Rindu.h glRs1   # Rindu.h: Volume's law above 3 read through this map (2.2 voicing)
BASSLAW, CUTLAW, TREBLELAW = _table("kBassLaw"), _table("kCutLaw"), _table("kTrebleLaw")
# Clip (2.1.1's circuit, kept in 2.2): the pot (a 1M specific-taper track, 220R at its end; Rindu.h kClipLawK/R, straight in
# log R between its points) in series with the strings, from node X to ground
CLIP_K = [float(v) for v in re.search(r"kClipLawK\[kClipLawN\] = \{([^}]*)\}", _SRC).group(1).split(",")]
CLIP_R = [float(v) for v in re.search(r"kClipLawR\[kClipLawN\] = \{([^}]*)\}", _SRC).group(1).split(",")]
def clip_r(clip):   # Rindu.h Pots::clipR
    c = clamp(clip, CLIP_K[0], CLIP_K[-1]); i = 0
    while i < len(CLIP_K) - 2 and c > CLIP_K[i + 1]: i += 1
    return CLIP_R[i] * (CLIP_R[i + 1] / CLIP_R[i]) ** ((c - CLIP_K[i]) / (CLIP_K[i + 1] - CLIP_K[i]))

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

BOOT_RG, BOOT_RIN = 10e3, 100e3
BOOT_GK = float(BOOTKG[-1])   # kG at Glass 10, the wiper at its end: the inverter's gain (two 1 % resistors)
BOOT_RC = 10e3   # the Clip module (a divider from the inverter's output; its wiper buffered by the spare OPA2192 half)


def bootstrap(gl, cl=None):
    """(kG, w, wC): the bootstrap at Glass gl and Clip cl (0-1), Rindu.h's laws: kG, the Glass divider's wiper ratio that gives it with
    the inverter's 100k loading the 10k track (kG = w GK Rin / (Rin + RG w (1 - w))), and the Clip module's ratio wC (k = kG wC)"""
    k = 0.0 if gl <= 0 else float(law11(BOOTKG, gl, True)); wc = 1.0 if cl is None else (0.0 if cl <= 0 else float(law11(BOOTWC, cl, True)))
    if k <= 0: return 0.0, 0.0, wc
    f = lambda w: w * BOOT_GK * BOOT_RIN / (BOOT_RIN + BOOT_RG * w * (1 - w)) - k
    lo, hi = 0.0, 1.0
    for _ in range(80):
        m = 0.5 * (lo + hi)
        if f(m) < 0: lo = m
        else: hi = m
    return k, 0.5 * (lo + hi), wc


def build_net(volume=3, treble=7, bass=2, body=3, cut=2, master=7, clip=0, glass=0, sag=0, tend=1.0, strings_cap=True, servo=True):
    """the netlist (rindu.cir.tmpl with this setting's substitutions; the input file in.pwl, the probes to sp.txt); the knobs as the
    plug-in's, read through its knob maps"""
    vknob, sknob = volume, sag; volume, bass, body, sag = knob_map("volume", volume), knob_map("bass", bass), knob_map("body", body), knob_map("sag", sag)
    va = clamp(lawVolume(clamp(volume / 10, 0, 1)), 0.001, 0.999)
    tt_ = clamp(np.exp(np.log(0.005) * (1 - law11(TREBLELAW, treble / 10))) * 99.9 / 50, 0.001, 0.9995)   # Rindu.h trebleT: the 50k track's fraction, 49.9k above it
    rbass = 7.5e3 * np.exp(5.743 * (law11(BASSLAW, bass / 10) - 1))   # Rindu.h bassLaw, bodyLaw: the network's resistance
    rbody = np.exp(3.4587 + 4.2709 * clamp(body / 10, 0, 1) ** 0.4962)
    # Clip (Rindu.h clipNl): the buffer -> 0.22u -> 22k -> node X, 1M from X to ground, and the pot and the strings from X to ground,
    # always (2.2: no switch; at Clip 0 the pot is at its 1M end), the parts themselves (a TLHR5400 and two 1N4007; a TLHR5400 and
    # one 1N4007 the other way)
    clipin = ["CCLP fb fc 0.22u", "RCLP fc x 22k", "RCLX x 0 1Meg"]
    gl_ = clamp(glass / 10, 0, 1); kb, wb, wc = bootstrap(gl_, clamp(clip / 10, 0, 1)); ret = "xr" if kb * wc > 0 else "0"
    clipin += [f"RPOT x xl {clip_r(clip):.9g}", "DCLU1 xl clu1 TLHR5400", "DCLU2 clu1 clu2 D1N4007", f"DCLU3 clu2 {ret} D1N4007",
               f"DCLD1 {ret} cld1 TLHR5400", "DCLD2 cld1 xl D1N4007"]
    if kb * wc > 0:   # (2026-12-16) the strings' return: the stack buffer (sb = X) -> the 10k Glass divider -> 100k -> the inverter (100k x GK || 22p) -> the 10k Clip divider -> a follower
        clipin += ["* the strings' bootstrapped return (Rindu.h kBootKG, kBootWC): X buffered, a Glass divider, an inverter, a Clip divider, a follower; R = -kG wC X",
                   f"RGW1 sb gw {max(BOOT_RG * (1 - wb), 1e-3):.9g}", f"RGW2 gw 0 {max(BOOT_RG * wb, 1e-3):.9g}", f"RBI gw nb {BOOT_RIN:g}",
                   f"RBF nb xro {BOOT_RIN * BOOT_GK:.9g}", "CBF nb xro 22p", "EBOOT 0 xro nb 0 1e6",
                   f"RCW1 xro xcw {max(BOOT_RC * (1 - wc), 1e-3):.9g}", f"RCW2 xcw 0 {max(BOOT_RC * wc, 1e-3):.9g}", "ERET xr 0 xcw 0 1"]
    clipin = "\n".join(clipin)
    mas = clamp(taperMaster(master / 10), 0.001, 1); rcut = 101e3 * np.exp(-np.log(101.0) * law11(CUTLAW, cut / 10))
    gl = clamp(glass / 10, 0, 1); tau = ((1 + 5.35) ** gl - 1) / 5.35; rglass = clamp((1470 + 100) / max(tau, 1e-6) - 100, 1470, 101470) if gl > 0.01 else 1e12   # Rindu.h glassR
    gsag = 1 - (1 - clamp(sag / 10, 0, 1)) ** 2 if sknob >= 0.05 else 0   # the Sag pot (2.2: a specific-taper pot on the law 1 - (1 - x)^2, Rindu.h sagLaw)
    spkn = (70 + 8.0) / 8.0 / 70 * KLM
    mk, sh = law11(GLMAKE, gl), GLSHARE   # Glass's makeup gangs (Rindu.h glMkA, glMkB)
    net = open(os.path.join(SP, "rindu.cir.tmpl")).read()
    for k, v in dict(PWL="in.pwl", OUT="sp.txt", TEND=f"{tend:.6f}", VA=va, TT=tt_, RBASS=rbass, RBODY=rbody, CLIPIN=clipin,
                     MAS=mas, RCUT=rcut, KPAD=0.175 * 1e6 / 1.068e6, KVOL=1.066 * 10 ** (((1 - sh) * mk - law11(GLV1DB, gl)) / 20), KMIX=KMIX * 10 ** (sh * mk / 20), KPP=0.6, KPWR=-242.5,
                     RGLASS=rglass, RGLP=max(glRs1(gl) * R0V1 / (R0V1 - glRs1(gl)), 1e-3), VB=VBV1, CLP="10u" if servo else "1e6", KFB=0.0756 / KLM * (2.137 / 0.6), GSAG=gsag, GCLAMP=clamp(sag / 10, 0, 1) ** SAGCLAW if sknob >= 0.05 else 0, KAMPA=3.125 * spkn, KREC=5.0 / LMPAD, SPKN=spkn, KRAIL=32.0 / 3.125).items():
        net = net.replace(f"__{k}__", str(v))
    if not strings_cap:   # (2.2, the coordinator's ruling) the Clip strings' junction capacitances out, as the engine has them (fid's first gain row)
        for mdl in ("TLHR5400", "D1N4007"):
            m = re.search(rf"^\.model {mdl} D\((.*)\)$", net, flags=re.M)
            net = net.replace(m.group(0), m.group(0) + f"\n.model {mdl}NC D(" + re.sub(r"\bCJO=[0-9.eE+-]+[a-zA-Z]?", "CJO=0", m.group(1)) + ")")
            net = re.sub(rf"^(DCL[UD]\d \S+ \S+) {mdl}$", rf"\1 {mdl}NC", net, flags=re.M)
    net = net.replace(".include j201_ps.lib", f".include {os.path.join(SP, 'j201_ps.lib')}")
    return topology.check(net, "rindu")   # (2.2.0) the wiring against its record: hardware/spice/topology.py

def run(mode="bursts", volume=3, treble=7, bass=2, body=3, cut=2, master=7, clip=0, glass=0, sag=0, strings_cap=True):
    fresh.require(os.path.join(H, "plugin_nodes"))   # (before ngspice runs)
    d = tempfile.mkdtemp()
    u, spans = pluck() if mode == "pluck" else bursts()
    tv = np.arange(len(u)) / FS
    ngrun.table(os.path.join(d, "in.pwl"), tv, u)
    u.astype(np.float64).tofile(os.path.join(d, "in.f64"))
    net = build_net(volume, treble, bass, body, cut, master, clip, glass, sag, len(u) / FS, strings_cap=strings_cap)
    open(os.path.join(d, "r.cir"), "w").write(net)
    sp = ngrun.tran("r.cir", d, timeout=6000); sv = sp[:, 1::2]
    exe = os.path.join(H, "plugin_nodes"); fresh.require(exe); subprocess.run([exe, os.path.join(d, "in.f64"), os.path.join(d, "pl.f64")] + [str(x) for x in (volume, treble, bass, body, cut, master, clip, glass, sag)], check=True)
    pl = np.fromfile(os.path.join(d, "pl.f64")).reshape(-1, 11)
    n = min(len(sv), len(pl)); sv = sv[:n]; pl = pl[:n]
    pre = slice(int(0.05 * FS), int(0.14 * FS)); act = np.arange(n) >= int(0.15 * FS)
    spice = {"V1 drain": sv[:, 0], "follower": sv[:, 1], "Clip node": sv[:, 2], "stack out": sv[:, 3], "phase inverter d1": sv[:, 4], "phase inverter d2": sv[:, 5],
             "power stage (across limiter)": sv[:, 6] - sv[:, 7], "speaker": sv[:, 9]}
    plug = {"V1 drain": pl[:, 0], "follower": pl[:, 1], "Clip node": pl[:, 2], "stack out": pl[:, 3], "phase inverter d1": pl[:, 4], "phase inverter d2": pl[:, 5],
            "power stage (across limiter)": pl[:, 6], "speaker": pl[:, 8]}
    print(f"{mode}: volume {volume} treble {treble} bass {bass} body {body} cut {cut} master {master} clip {clip} glass {glass} sag {sag}")
    print(f"   (Clip: the pot at {clip_r(clip) / 1e3:.2f}k in series with the strings)")
    # (2.2) the plug-in runs the Clip stage at twice the inner rate (two linear-phase half-bands, in and out, at every Clip, so
    # the path's delay never jumps), a fixed latency the netlist's stage doesn't have: everything from the Clip
    # node on is aligned by it (measured on the Clip node, a fraction of a sample by the cross-spectrum's phase), and the
    # alignment printed. Unaligned, a 3-sample delay alone reads as a -33 dB residual at 440 Hz
    lag = _lag(spice["Clip node"][act] - spice["Clip node"][pre].mean(), plug["Clip node"][act] - plug["Clip node"][pre].mean())
    for k in ("Clip node", "stack out", "phase inverter d1", "phase inverter d2", "power stage (across limiter)", "speaker"): plug[k] = _shift(plug[k], -lag)
    print(f"   (the plug-in's Clip-stage half-bands delay it {lag:.2f} inner samples: aligned from the Clip node on)")
    for k in spice:
        a = spice[k] - spice[k][pre].mean(); b = plug[k] - plug[k][pre].mean()
        r = 20 * np.log10(np.sqrt(np.mean((a[act] - b[act]) ** 2)) / np.sqrt(np.mean(a[act] ** 2)) + 1e-30)
        print(f"   {k:30s} residual {r:6.1f} dB   (signal rms {np.sqrt(np.mean(a[act]**2)):.3g} V)")
    if mode == "bursts":   # (2.2 fidelity, item 2) each node's small-signal gain: its fundamental in the -40 dBFS burst, the plug-in against ngspice
        s0, s1, db = spans[0]; seg = slice(s1 - int(0.055 * FS), s1 - int(0.005 * FS)); t = np.arange(seg.stop - seg.start) / FS
        fu = lambda y: 2 * abs(np.dot(y[seg] - y[seg].mean(), np.exp(-2j * np.pi * 440 * t))) / len(t)
        gains = {k: 20 * np.log10(fu(plug[k]) / fu(spice[k])) for k in spice}
        print("   at -40 dBFS, each node's fundamental, the plug-in against ngspice: " + ", ".join(f"{k} {v:+.3f} dB" for k, v in gains.items()))
    print(f"   speaker before the rails: peak {np.abs(sv[:, 8]).max():.2f} / {np.abs(pl[:, 7]).max():.2f} (rails at {32 / 3.125:.2f})")
    if mode == "bursts":   # the speaker: fundamental and THD over the last 50 ms of each burst (22 cycles of 440 Hz)
        for s0, s1, db in spans:
            seg = slice(s1 - int(0.055 * FS), s1 - int(0.005 * FS)); t = np.arange(seg.stop - seg.start) / FS
            def harm(y):
                h = [2 * abs(np.dot(y[seg] - y[seg].mean(), np.exp(-2j * np.pi * 440 * k * t))) / len(t) for k in range(1, 11)]
                return 20 * np.log10(h[0] + 1e-30), 100 * np.sqrt(np.sum(np.square(h[1:]))) / h[0]
            fs_, ts_ = harm(spice["speaker"]); fp_, tp_ = harm(plug["speaker"])
            print(f"   {db:4d} dBFS at the speaker: fundamental {fs_:6.2f} / {fp_:6.2f} dB (ngspice / plug-in, {fp_ - fs_:+.2f}), THD {ts_:5.1f}% / {tp_:5.1f}%")
    if mode == "bursts": run.gains = gains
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

def _ng(net, d):
    open(os.path.join(d, "f.cir"), "w").write(net)
    r = ngrun.run("f.cir", d, timeout=6000); return r.stdout + r.stderr

def fid():
    """(2.2 fidelity) ngspice against the engine, item by item; each line PASS or FAIL against its limit"""
    exe = os.path.join(H, "plugin_nodes"); fresh.require(exe); d = tempfile.mkdtemp(); lib = os.path.join(SP, "j201_ps.lib"); bad = []
    pn = lambda what: subprocess.run([exe, "--fid", what], check=True, capture_output=True, text=True).stdout
    def verdict(name, ok, msg): print(f"   {'PASS' if ok else 'FAIL'}  {name}: {msg}"); (None if ok else bad.append(name))
    # 1. the J201 (items 2 and 4): the channel of J201MX behind its Rd and Rs (1 ohm; the knee run on past a = 46) on a 21 x 601 grid of
    # terminal voltages (its gate junctions apart: the engine's stages carry them separately, and ngspice's gmin across them reads 6e-11 A at 30 V)
    chmodel = re.search(r"\.model J201MXC NJF.*?\n(?:\+.*\n)*", open(lib).read()).group(0).strip()   # (the lib's channel card, scoped inside J201MX)
    _ng(f"""* J201 terminal I-V, the channel
.include {lib}
VD d 0 0
VG g 0 0
XJ d g 0 J201CH
.subckt J201CH d g s
Rd d di 1
Rs s si 1
J1 di g si J201MXC
{chmodel}
.ends J201CH
.options gmin=1e-20 reltol=1e-9 abstol=1e-18 vntol=1e-12
.control
set numdgt=15
dc VD 0 30.01 0.05 VG -0.8 0.21 0.05
wrdata iv.txt -i(VD)
.endc
.end
""", d)
    ng = np.loadtxt(os.path.join(d, "iv.txt"))[:, 1]; pl = np.loadtxt(pn("j201").splitlines())[:, 2]
    m = np.abs(ng) > 1e-9; rel = np.max(np.abs(pl[m] - ng[m]) / np.abs(ng[m])); ab = np.max(np.abs(pl - ng))
    verdict("J201 channel at its terminals (21 Vgs x 601 Vds)", rel < 1e-5 and ab < 1e-11, f"{rel:.2g} relative above 1 nA (limit 1e-5), {ab:.2g} A at most (limit 1e-11)")
    g_ng = np.diff(ng.reshape(21, 601), axis=1); g_pl = np.diff(pl.reshape(21, 601), axis=1); sel = np.abs(g_ng) > 1e-10
    gr = np.max(np.abs(g_pl[sel] - g_ng[sel]) / np.abs(g_ng[sel]))
    verdict("J201 output conductance (the grid's differences in Vds: the knee's tail)", gr < 1e-3, f"{gr:.2g} relative (limit 1e-3)")
    # its gate junction (item 2's VT): J201XGS from -5 V to 0.8 V against jk::J201::ig
    _ng(f"""* J201 gate junction
.include {lib}
VG g 0 0
DG g 0 J201XGS
.options gmin=0 reltol=1e-9 abstol=1e-18
.control
set numdgt=15
dc VG -5 0.8001 0.002
wrdata ig.txt -i(VG)
.endc
.end
""", d)
    G = np.loadtxt(os.path.join(d, "ig.txt")); ng = G[:, 1]; pl = np.loadtxt(pn("gate").splitlines())[:, 1]; fw = G[:, 0] > 0.05
    gj = np.max(np.abs(pl[fw] - ng[fw]) / np.abs(ng[fw])); gr = np.max(np.abs(pl[~fw] - ng[~fw]))
    verdict("J201 gate junction conducting, 0.05 to 0.8 V (27 C)", gj < 1e-5, f"{gj:.2g} relative (limit 1e-5)")
    # (reverse, ngspice takes SPICE's reverse-region form for the recombination term, the engine the junction law throughout:
    # both a pA or so, under 3 uV across the largest gate resistance in the amp)
    verdict("J201 gate junction reverse, -5 to 0.05 V", gr < 3e-12, f"{gr:.2g} A apart at most (limit 3 pA)")
    # 2. the operating point (items 2 and 6): ngspice's .op of the whole amp (the README's default setting) against the engine's rest
    net = build_net(tend=1e-3).replace("in.pwl", os.path.join(d, "z.pwl"))
    open(os.path.join(d, "z.pwl"), "w").write("0 0\n1 0\n")
    net = re.sub(r"\.tran .*\n", "", net); net = net.replace("reltol=1e-4 abstol=1e-8 vntol=1e-6", "reltol=1e-9 abstol=1e-12 vntol=1e-10")   # (the transient's tolerances leave .op ~2 mV loose; abstol 1e-15 no longer converged once the TLHR5400 card, IS 2.5e-16, went in: 1e-12 gives the same op point to 1e-12 V)
    net = re.sub(r"\.control.*?\.endc", ".control\nset numdgt=15\nop\nprint v(d1) v(s1) v(d2) v(s2) v(f) v(pd1) v(pd2) v(pt) v(qd1) v(qd2) v(qt) v(vsg) v(b4s)\n.endc", net, flags=re.S)
    out = _ng(net, d); ngv = {k: float(v) for k, v in re.findall(r"v\((\w+)\) = ([-0-9.e+]+)", out)}
    plv = {k: float(v) for k, v in (l.split() for l in pn("rest").splitlines())}
    worst = max(abs(plv[k] - ngv[k]) for k in plv)
    print("      " + ", ".join(f"{k} {ngv[k]:.4f} / {plv[k]:.4f}" for k in plv) + " V (ngspice / engine)")
    verdict("operating point, 13 nodes", worst < 1e-4, f"{worst * 1e6:.1f} uV at most (limit 100 uV)")
    # each stage's small-signal gain (item 2): the -40 dBFS burst's fundamental at every node of the default setting
    # (2.2, the coordinator's ruling) against the netlist with the Clip strings' junction capacitances out: the engine leaves junction
    # capacitances out by design (as the slow sweep's J201s); the second row (clip_caps) bounds that omission against the real parts
    run("bursts", strings_cap=False); g = run.gains; worst = max(abs(v) for v in g.values())
    verdict("each node's gain at -40 dBFS, the default setting (the Clip strings' junction capacitances out, as the engine)", worst < 0.01, f"{worst:.3f} dB at most (limit 0.01 dB)")
    clip_caps(verdict)
    servo_row(verdict)
    verdict("the pair's rail at rest (item 6)", abs(ngv["vsg"] - 24) < 1e-9 and abs(plv["vsg"] - 24) < 1e-9, f"{ngv['vsg']:.6f} / {plv['vsg']:.6f} V")
    # 3. the power stage's limiter (item 3): the pair at its 4 V bias driven differentially, the 4.7k + 4 + 4 junctions across its drains
    _ng(f"""* power pair and limiter, DC
.include {lib}
.model JJ D(IS=114.5f N=1)
VDD vsg 0 24
VX x 0 0
BG1 ga 0 V=4+V(x)/2
BG2 gb 0 V=4-V(x)/2
XJ6 qd1 ga qs1 J201MX
XJ7 qd2 gb qs2 J201MX
RQD1 vsg qd1 4.7k
RQD2 vsg qd2 4.7k
RQS1 qs1 qt 1k
RQS2 qs2 qt 1k
RQT qt 0 6.8k
RL qd1 l0 4.7k
DL1 l0 l1 JJ
DL2 l1 l2 JJ
DL3 l2 l3 JJ
DL4 l3 qd2 JJ
DM1 qd2 m1 JJ
DM2 m1 m2 JJ
DM3 m2 m3 JJ
DM4 m3 l0 JJ
.options gmin=1e-12 reltol=1e-6 abstol=1e-15 vntol=1e-9
.control
set numdgt=15
dc VX -6 6.001 0.01
wrdata pw.txt v(qd1)-v(qd2)
.endc
.end
""", d)
    ngp = np.loadtxt(os.path.join(d, "pw.txt"))[:, 1]; ngp = ngp - ngp[600]; P = np.loadtxt(pn("power").splitlines())
    ex, tb = np.max(np.abs(P[:, 1] - ngp)), np.max(np.abs(P[:, 2] - ngp)); pk = np.max(np.abs(ngp))
    verdict("power stage through the limiter, DC sweep +/-6 V", tb < 1e-3 * pk, f"exact Thevenin solve {ex * 1000:.2f} mV, the engine's table {tb * 1000:.2f} mV off at most, of {pk:.2f} V (limit 0.1%)")
    # the rails' soft limit (the LM3886's): the netlist's Brailf law in ngspice against Rindu.h rail()
    _ng(f"""* rail law
VX x 0 0
B1 y 0 V=V(x)/pow(1+pow(abs(V(x))/{32.0 / 3.125},8),0.125)
R1 y 0 1
.options reltol=1e-12 vntol=1e-15
.control
set numdgt=15
dc VX -20 20.001 0.01
wrdata rl.txt v(y)
.endc
.end
""", d)
    rl = np.max(np.abs(np.loadtxt(os.path.join(d, "rl.txt"))[:, 1] - np.loadtxt(pn("rail").splitlines())[:, 1]))
    verdict("the rails' soft limit, +/-20 (model units)", rl < 1e-9, f"{rl:.2g} apart (limit 1e-9)")
    # 4. the netlists' options (item 7): gmin at most 1e-12
    for f in sorted(os.listdir(SP)):
        if f.endswith(".tmpl") or f.endswith(".cir"):
            g = re.findall(r"gmin=([0-9.e+-]+)", open(os.path.join(SP, f)).read(), re.I)
            if g: verdict(f"{f}: .options gmin", all(float(x) <= 1e-12 for x in g), ", ".join(g))
    # 5. a slow sweep (item 1): the tables' cells read as false harmonics on a sweep; the speaker's spectrum above the sweep's
    # harmonics, the plug-in against ngspice (Volume 8: V1 and Top Boost deep in their curves)
    sweep(d, verdict)
    print("fid: " + ("all PASS" if not bad else "FAIL: " + "; ".join(bad))); return not bad

def servo_row(verdict, glasses=(0.0, 4.0, 10.0)):
    """(2.2, DC on the controls) the plug-in returns V1's rheostat-and-220u branch to a fixed node at the source's rest; the hardware
    to a servo (an OPA2192 follower of the source through 1M into 10u, 10 s) that tracks the source's DC. This row bounds that
    omission in the netlist itself, servo against a fixed node (CLP 1e6 F: the node held at its rest), on V1's drain: (a) a hot note
    train (16 notes of 110 Hz every 0.15 s, saturated to 6.7 V peak, 2.1 V rms, at the amp's input as the hottest pedal settings drive
    it, then a 0.3 s burst at 4 V peak, 3.6 V rms, and three notes), level per note; (b) the clip row's multitone, 20 Hz - 20 kHz at -50 dBFS, the drain's
    response per tone. Glass 0, 4 and 10; limit 0.01 dB."""
    rng = np.random.default_rng(7); f0 = 110.0; L = int(round(FS / f0)); n1 = int(0.15 * FS)
    buf = rng.uniform(-1, 1, L); nt_ = np.zeros(n1)
    for i in range(n1): nt_[i] = buf[i % L]; buf[i % L] = 0.9996 * 0.5 * (buf[i % L] + buf[(i + 1) % L])
    note = 6.7 * np.tanh(4 * nt_ / np.abs(nt_).max()) / np.tanh(4); tb = np.arange(int(0.3 * FS)) / FS
    burst = 4.0 * np.tanh(3 * np.sin(2 * np.pi * 82.4 * tb)) / np.tanh(3)
    u = np.r_[np.zeros(int(0.05 * FS)), np.tile(note, 16), burst, np.zeros(int(0.1 * FS)), np.tile(note, 3)]
    st = [int(0.05 * FS) + i * n1 for i in range(16)] + [int(0.05 * FS) + 16 * n1 + len(tb) + int(0.1 * FS) + i * n1 for i in range(3)]
    T0, T1 = 0.3, 0.5; df = 1 / T1; fc = np.round(20 * 2 ** (np.arange(31) / 3) / df) * df; ph = np.random.default_rng(3).uniform(0, 2 * np.pi, len(fc))
    tt = np.arange(int((T0 + T1) * FS)) / FS
    m = np.r_[np.zeros(int(0.05 * FS)), 1.6 * 10 ** (-50 / 20) * np.sum([np.sin(2 * np.pi * f * tt + p) for f, p in zip(fc, ph)], axis=0) * np.minimum(1, tt / 0.02)]
    a0 = int((0.05 + T0) * FS); a1 = a0 + int(T1 * FS); E = np.exp(-2j * np.pi * np.outer(fc, np.arange(a1 - a0) / FS))
    def one(arg):
        g, sv, kind = arg; x = u if kind == "train" else m; d = tempfile.mkdtemp()
        ngrun.table(os.path.join(d, "in.pwl"), np.arange(len(x)) / FS, x)
        # (only V1's drain saved and written: every node of a 3.3 s run at this step held 3.8 GB)
        net = re.sub(r"^wrdata .*$", "wrdata sp.txt v(d1)", build_net(glass=g, tend=len(x) / FS, servo=sv), flags=re.M).replace("\n.tran ", "\n.save v(d1)\n.tran ", 1)
        open(os.path.join(d, "r.cir"), "w").write(net)
        y = ngrun.tran("r.cir", d, timeout=12000)[:, 1]; y = y - y[0]
        if kind == "train": return arg, np.array([10 * np.log10(np.mean(y[s0:s0 + n1] ** 2)) for s0 in st])
        return arg, 20 * np.log10(np.abs(E @ y[a0:a1]))
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(3) as ex: res = dict(ex.map(one, [(g, sv, k) for g in glasses for sv in (True, False) for k in ("train", "tones")]))
    worst = 0.0
    for g in glasses:
        dt = res[(g, True, "train")] - res[(g, False, "train")]; dm = res[(g, True, "tones")] - res[(g, False, "tones")]
        print(f"      Glass {g:g}: V1's drain, servo less the fixed node: note train per note {np.min(dt):+.4f} .. {np.max(dt):+.4f} dB; multitone {np.min(dm):+.4f} .. {np.max(dm):+.4f} dB")
        worst = max(worst, float(np.max(np.abs(dt))), float(np.max(np.abs(dm))))
    verdict("V1's servo (left out of the engine: a fixed node there) against the fixed node, in the netlist: hot note train and multitone, Glass 0 / 4 / 10", worst < 0.01, f"{worst:.4f} dB at most (limit 0.01 dB)")

CLIPS_CAPS = (0.0, 0.5, 1.0, 2.5, 5.0, 7.5, 10.0)
def clip_caps(verdict, clips=CLIPS_CAPS, db=-50.0):
    """(2.2, the coordinator's ruling) the engine leaves the Clip strings' junction capacitances out (the TLHR5400's 50 pF, the
    1N4007s' 10 pF, with the 1N4007s' zero-bias conductance: at Clip 0 they load node X through the 1M pot, 0.1 dB at 13 kHz).
    This row bounds the omission: the Clip stage's small-signal response (node X over the follower that drives it), the plug-in
    against the full netlist with the real capacitances, at every Clip, on a multitone of 31 tones at the third-octave centers
    20 Hz - 20 kHz (each -50 dBFS: the strings stay well under their knees), 0.3 s settled then 0.5 s read; limit 0.2 dB."""
    T0, T1 = 0.3, 0.5; df = 1 / T1; fc = np.round(20 * 2 ** (np.arange(31) / 3) / df) * df; rng = np.random.default_rng(3)
    n = int((T0 + T1) * FS); tt = np.arange(n) / FS; ph = rng.uniform(0, 2 * np.pi, len(fc))
    u = 1.6 * 10 ** (db / 20) * np.sum([np.sin(2 * np.pi * f * tt + p) for f, p in zip(fc, ph)], axis=0) * np.minimum(1, tt / 0.02)
    u = np.r_[np.zeros(int(0.05 * FS)), u]; a0 = int((0.05 + T0) * FS); a1 = a0 + int(T1 * FS)
    def one(clip):
        d = tempfile.mkdtemp(); ngrun.table(os.path.join(d, "in.pwl"), np.arange(len(u)) / FS, u); u.tofile(os.path.join(d, "in.f64"))
        open(os.path.join(d, "r.cir"), "w").write(build_net(clip=clip, tend=len(u) / FS))
        pr = ngrun.popen("r.cir", d)
        subprocess.run([os.path.join(H, "plugin_nodes"), os.path.join(d, "in.f64"), os.path.join(d, "pl.f64")] + [str(x) for x in (3, 5, 2, 3, 2, 7, clip, 0, 0)], check=True)
        sv = ngrun.tran_wait(pr, "r.cir", d, timeout=6000)[:, 1::2]; pl = np.fromfile(os.path.join(d, "pl.f64")).reshape(-1, 11)
        tw = np.arange(a1 - a0) / FS; E = np.exp(-2j * np.pi * np.outer(fc, tw))
        H_ = lambda y: (E @ (y[a0:a1, 2] - y[a0:a1, 2].mean())) / (E @ (y[a0:a1, 1] - y[a0:a1, 1].mean()))
        return clip, 20 * np.log10(np.abs(H_(pl)) / np.abs(H_(sv)))
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(3) as ex: res = dict(ex.map(one, clips))
    for c in clips: print(f"      Clip {c:4.1f}: node X / follower, plug-in against the netlist with the strings' capacitances, dB: " + ", ".join(f"{f:.0f} {v:+.3f}" for f, v in zip(fc, res[c]) if f in (20, 100, 1000, 5000, 10000) or f == fc[-1] or abs(v) == np.max(np.abs(res[c]))))
    worst = max(float(np.max(np.abs(v))) for v in res.values()); wc = max(res, key=lambda c: np.max(np.abs(res[c])))
    verdict("the Clip strings' junction capacitances (left out of the engine): node X over the follower, 20 Hz - 20 kHz, every Clip, against the real parts", worst < 0.2, f"{worst:.3f} dB at most (Clip {wc:g}; limit 0.2 dB)")

def sweep(d, verdict, volume=8.0, seconds=1.0, db=-10.0):
    """(item 1) a 1 s exponential sweep 80 Hz -> 1.28 kHz at -10 dBFS through the whole amp (Volume 8: V1 and Top Boost deep in their
    curves), the speaker's and the stages' spectra in third-octave bands from 4 kHz (above the sweep's 3rd harmonic: the curves'
    higher harmonics, and any false comb from the tables' cells, which a note sweeping the cells reads as HF).
    Two checks. (a) V1's drain (a nearly linear stage, its true harmonics under -120 dB from 4 kHz): the plug-in's bands at or below
    ngspice's own floor (ngspice's: its adaptive steps interpolated onto the output grid, about -125 dB). (b) the Top Boost follower (the
    tabulated stages' output: the speaker is printed too: after the power pair's tables, its 16 kHz bandwidth and the speaker's model, both bilinear at the inner rate, take their share above 20 kHz) against ngspice running the netlist with the J201s' junction capacitances taken out (the engine has V1's input
    capacitance only: the Top Boost stage's Cgd, a local feedback on its own harmonics, takes up to 1.3 dB off them above 16 kHz in
    the full netlist, printed alongside), within 0.25 dB per band to 64 kHz (above it the plug-in's ADAA mean, a sinc, and the
    inner rate's fold take their share)"""
    n = int(seconds * FS); tt = np.arange(n) / FS; f0, f1 = 80.0, 1280.0; k = np.log(f1 / f0)
    ph = 2 * np.pi * f0 * seconds / k * (np.exp(tt / seconds * k) - 1); env = np.minimum(1, np.minimum(tt, tt[::-1]) / 0.01)
    u = np.r_[np.zeros(int(0.15 * FS)), 1.6 * 10 ** (db / 20) * np.sin(ph) * env, np.zeros(int(0.02 * FS))]
    ngrun.table(os.path.join(d, "in.pwl"), np.arange(len(u)) / FS, u); u.tofile(os.path.join(d, "in.f64"))
    net = build_net(volume=volume, tend=len(u) / FS)
    lib = open(os.path.join(SP, "j201_ps.lib")).read()
    open(os.path.join(d, "j201_nocap.lib"), "w").write(re.sub(r"\b(Cjo|Cgs|Cgd)=[0-9.]+p", r"\1=0", lib))
    open(os.path.join(d, "r.cir"), "w").write(net)
    open(os.path.join(d, "rn.cir"), "w").write(net.replace(os.path.join(SP, "j201_ps.lib"), "j201_nocap.lib").replace("sp.txt", "spn.txt"))
    pr = [ngrun.popen(c, d) for c in ("r.cir", "rn.cir")]   # (two at once)
    subprocess.run([os.path.join(H, "plugin_nodes"), os.path.join(d, "in.f64"), os.path.join(d, "pl.f64")] + [str(x) for x in (volume, 5, 2, 3, 2, 7, 0, 0, 0)], check=True)
    sv, sn = (ngrun.tran_wait(q, c, d, f, timeout=6000)[:, 1::2] for q, c, f in zip(pr, ("r.cir", "rn.cir"), ("sp.txt", "spn.txt")))
    pl = np.fromfile(os.path.join(d, "pl.f64")).reshape(-1, 11); m = min(len(sv), len(sn), len(pl)); a0 = int(0.15 * FS)
    fcs = 1000 * 2 ** (np.arange(6, 22) / 3)   # 4 kHz to 128 kHz
    def bands(y):
        y = y[a0:m] - y[a0:m].mean(); P = np.abs(np.fft.rfft(y * np.hanning(len(y)))) ** 2; fr = np.fft.rfftfreq(len(y), 1 / FS)
        return np.array([P[(fr >= fc * 2 ** (-1 / 6)) & (fr < fc * 2 ** (1 / 6))].sum() for fc in fcs]), P.sum()
    db_ = lambda x: 10 * np.log10(x + 1e-300)
    # (a) V1's drain
    A, At = bands(sv[:, 0]); B, _ = bands(pl[:, 0])
    print("      V1 drain, third-octave bands 4-128 kHz re the total (ngspice / plug-in): " + ", ".join(f"{fc / 1000:.0f}k {db_(a / At):.0f}/{db_(b / At):.0f}" for fc, a, b in zip(fcs, A, B)) + " dB")
    over = max(db_(b) - db_(a) for a, b in zip(A, B))
    verdict("slow sweep, V1's drain: no false HF over ngspice's floor (item 1)", over <= 0.0, f"the plug-in's bands {-over:.1f} dB under ngspice's at the least (limit: at or under)")
    # (b) the follower and the speaker
    worst = 0.0
    for name, kn, kp in (("follower", 1, 1), ("speaker", 9, 8)):
        A, At = bands(sv[:, kn]); N, Nt = bands(sn[:, kn]); y = pl[:, kp].copy()
        if name == "speaker": y[a0:m] = _shift(y[a0:m], -_lag(sn[a0:m, kn] - sn[a0:m, kn].mean(), y[a0:m] - y[a0:m].mean()))
        B, _ = bands(y); rel = db_(N / Nt)
        print(f"      {name}: plug-in against ngspice without / with the junction capacitances, per band: " + ", ".join(f"{fc / 1000:.0f}k {db_(b) - db_(nn):+.2f}/{db_(b) - db_(a):+.2f}" for fc, a, nn, b in zip(fcs, A, N, B)) + " dB")
        if name == "follower": worst = max(abs(db_(b) - db_(nn)) for fc, nn, b, r in zip(fcs, N, B, rel) if fc < 64e3 and r > -140)
    verdict("slow sweep, the Top Boost follower's bands 4-51 kHz against the netlist without junction capacitances (item 1)", worst < 0.25, f"{worst:.2f} dB at most (limit 0.25 dB)")

if __name__ == "__main__":
    a = sys.argv[1:]; mode = "bursts"
    if a == ["--topology"]:
        w = topology.wiring(build_net()); print(f"rindu netlist wiring as recorded: {len(w)} elements, {len({n for v in w.values() for n in v[1:]})} nodes"); sys.exit(0)
    if a and "=" not in a[0]: mode = a.pop(0)
    if mode == "fid": sys.exit(0 if fid() else 1)
    args = dict(x.split("=") for x in a); run(mode, **{k: float(v) for k, v in args.items()})
