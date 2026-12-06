"""clip_noise.py: Rindu's idle noise at the speaker in ngspice (.noise), Clip 0 against Clip 10, at the controller's current tables
(RinduClipTables.h, read by verify_rindu). Measure only: it changes nothing in the design.

The method is the UH-20's (unterholz-uh20 hardware/verify/clip_noise.py): the netlist is verify_rindu.build_net's (rindu.cir.tmpl), its
input replaced by a guitar, 10k + 3 H in series (a humbucker-class pickup; its 10k's thermal noise is the input's). ngspice models every
resistor's thermal noise, the J201s' channel (thermal, and flicker from the card's Kf / Af) and the junctions' shot noise. The netlist's
op-amps and gain blocks are behavioural (noiseless), so each gets its data sheet's input voltage noise (1 kHz typical) as a resistor's
thermal noise in series with its input, scaled to where that op-amp sits:
  TL072 18 nV/rtHz, OPA2134 8, OPA445 15, LM3886 17 (as the UH-20's: its 2 uV A-weighted input noise).
The digital pots (MCP41HV51 class, taken as 10k parts) add their wiper's Thevenin resistance (Rab a (1 - a), plus 75 R of wiper) at the
stages they set. Current noise and op-amp flicker are left out. At Clip 10 gang B holds the signal back ahead of the Top Boost stage
(up to 24 dB), the LED drive's attenuator takes more (2.2.0: a digital pot ahead of a fixed x4.76; until then 39k / 470R, x 0.0119, ahead of up to x 400, whose op-amp noise rose with the drive), and the drive and the two makeups give it all back: every noise
source between gang B and the makeups rises against the signal.

Output: the speaker, as 8 ohm x its current (default; --out spk the coil's voltage), 20 Hz - 20 kHz, unweighted and A-weighted (IEC 61672), at the crunch, lead and hot contexts (the spec's
roles), and the top contributors, grouped by stage.
The gate (2.2.0, the lead's ruling (b)): at every clip_wide context and every Clip step, the floor no louder than that context's Clip 0
floor in the circuit before the noise fixes (82k pad, 39k / 470R drive), stored with its provenance in clip_noise_ref.json.
    python3 hardware/verify/clip_noise.py [--contexts wide|crunch,lead,hot] [--clips 0,...,10] [--out current|spk] [--quiet-pad]
                                          [--contributors] [--vca-noise] [--ref FILE] [--jobs N] [--write-ref]      (any other argument, or an abbreviation, is an error)
SPDX-License-Identifier: AGPL-3.0-or-later"""
import os, re, sys, argparse, subprocess, tempfile
import numpy as np
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
import verify_rindu as VR
W = tempfile.mkdtemp(prefix="rindu_clip_noise_")
KT4 = 4 * 1.380649e-23 * 300.15   # ngspice's 27 C
def rn(en): return en * en / KT4   # the resistor whose open-circuit thermal noise is en (V/rtHz)
EN = {"TL072": 18e-9, "OPA2134": 8e-9, "OPA445": 15e-9, "LM3886": 17e-9}
RPOT = 10e3
VCA_EN = 0.0   # (what-if, --vca-noise) a THAT2180-class VCA cell at node K ahead of the makeup: -98 dBu (20 Hz - 20 kHz) at its output, 69 nV/rtHz
def pot_en(a): a = min(max(a, 0.0), 1.0); return np.sqrt(KT4 * (RPOT * a * (1 - a) + 75.0))   # a digital pot's wiper noise at divide a
def rss(*v): return float(np.sqrt(sum(x * x for x in v)))

def noisy(net, cb):
    """the netlist with each behavioural op-amp's (and digital pot's) noise as a resistor at its input. cb: gang B's divide (1 at Clip 0)"""
    extra = []; out = []
    def nz(name, en):
        extra.append(f"RNZ_{name} nz_{name} 0 {rn(en):.6g}"); return f"nz_{name}"
    for line in net.splitlines():
        t = line.split()
        if t and t[0] == "EPAD":      # (2.2.0) the input buffer (OPA1641 class, 5.1 nV/rtHz) ahead of the pad: its noise through the pad's ratio
            line = f"EPAD {t[1]} {t[2]} {t[3]} {nz('PAD', 5.1e-9)} {t[5]}"
        elif t and t[0] == "EBUF1":     # V1's buffer (TL072, x1.066 and Glass's gang A) with gang B, a digital pot, at its input: both at the op-amp's input
            line = f"EBUF1 {t[1]} {t[2]} {t[3]} {nz('BUF1', rss(EN['TL072'], pot_en(cb) if cb < 1 else 0.0) / max(cb, 1e-9))} {t[5]}"
            # (the netlist folds gang B into the buffer's gain; the op-amp and the pot's noise come after the divide, so referred to the
            # control input they are divided by cb)
        elif t and t[0] in ("EBUF3", "ECLX", "EBUF2"):   # unity TL072 buffers (the follower's, Clip's output, the stack's)
            line = f"{t[0]} {t[1]} {t[2]} {t[3]} {nz(t[0], EN['TL072'])} {t[5]}"
        elif t and t[0] == "EG2":      # Glass's feedback buffer into the phase inverter's second gate (TL072)
            line = f"EG2 {t[1]} {t[2]} {t[3]} {nz('G2', EN['TL072'])} {t[5]}"
        elif t and t[0] in ("EA", "EB"):   # the Cut stages (TL072, x0.6: a noise gain of 1.6, referred to the input / 0.6)
            line = f"{t[0]} {t[1]} {t[2]} {t[3]} {nz(t[0], EN['TL072'] * 1.6 / 0.6)} {t[5]}"
        elif t and t[0] == "EMX":      # Master (100k pot), the 0.18 divider and the TL072 stage after it (Glass's gang B, Clip's share and
            # loudness makeup: one digital pot); its noise referred to the stage's input is the op-amp's and the divider's (taken as 18k / 82k,
            # 14.8k), and the Master pot's wiper (its Thevenin, at most 25k) times the divider; referred back through x0.18 for the control input
            m_ = re.search(r"\{([0-9.eE+-]+)\*([0-9.eE+-]+)\}", line); mas, kmix = float(m_.group(1)), float(m_.group(2))
            stage = kmix / 0.18   # the TL072 stage's gain after the divider (its noise gain at least 1)
            e_in = rss(EN["TL072"] * max(stage, 1.0) / stage, np.sqrt(KT4 * 14.8e3), 0.18 * np.sqrt(KT4 * 100e3 * mas * (1 - mas)))   # at the stage's input
            line = re.sub(r"^EMX mx 0 s5 0 ", f"EMX mx 0 s5 {nz('MX', e_in / (0.18 * mas))} ", line)   # (EMX's gain is mas x kmix)
        elif t and t[0] == "BCLO":     # Clip's LED drive (OPA445, non-inverting, a fixed x4.76: 3.76k over 1k, 0.79k at its input; 2.2.0: the
            # digital-pot attenuator ahead of it is in the netlist as two resistors, so ngspice counts its noise)
            line = line.replace("*V(cli)", f"*(V(cli)+V({nz('CLO', rss(EN['OPA445'], np.sqrt(KT4 * 790.0)))}))", 1)
        elif t and t[0] == "BCLM":     # Clip's makeup (OPA2134, its share a digital pot)
            line = line.replace("*V(clk)", f"*(V(clk)+V({nz('CLM', rss(EN['OPA2134'], pot_en(0.5), VCA_EN))}))", 1)
        elif t and t[0] == "BPR":      # the LM3886 (its input after the 0.15 pad): referred back to the pair's drains through the pad
            line = line.replace("*(V(qd1)-V(qd2))", f"*(V(qd1)-V(qd2)+V({nz('LM', EN['LM3886'] / VR.LMPAD)}))", 1)
        elif t and t[0] == "BB4S":     # the power pair's bias follower (TL072)
            line = line.replace("V=V(b4n)", f"V=V(b4n)+V({nz('B4S', EN['TL072'])})", 1)
        out.append(line)
    i = next(k for k, l in enumerate(out) if l.startswith(".tran"))
    return "\n".join(out[:i] + extra + out[i:]) + "\n"

def run(name, kn, clip, out="current", quiet_pad=False):
    """out "current": 8 ohm x the speaker's current (a CCVS on VSNS; the cone follows the current, and the UH-20's tool reads its voltage-
    driven LM3886's output into its speaker); "spk": the voltage across the current-driven coil (it rises with the coil's inductance).
    quiet_pad: (what-if) the input pad's 82k Thevenin resistance noiseless, as a buffered low-impedance pad would nearly be"""
    net = VR.build_net(clip=clip, **kn)
    cb = 1.0
    if clip >= 0.05: cb = VR.clip_gains(VR.knob_map("volume", kn.get("volume", 3)), clip, kn.get("master", 7), kn)[0]
    net = re.sub(r"^AIN .*$", "* the guitar: 10k + 3 H\nVIN pk 0 DC 0 AC 1\nRPU pk pk1 10k\nLPU pk1 in 3", net, flags=re.M)
    net = re.sub(r"^\.model insrc .*$", "", net, flags=re.M)
    net = net.replace("VSNS p4 spk 0", "VSNS p4 spk 0\nHI8 ni8 0 VSNS 8")
    if quiet_pad: net = re.sub(r"^(RPAD g1p g1 \S+)$", r"\1 noisy=0", net, flags=re.M)
    net = noisy(net, cb)
    raw = os.path.join(W, name + ".raw")
    net = re.sub(r"\.tran .*\n", f".noise v({'ni8' if out == 'current' else 'spk'}) VIN dec 40 20 20k 1\n", net)
    net = re.sub(r"\.control\n.*?\.endc", f".control\nrun\nset filetype=ascii\nsetplot noise1\nwrite {raw}\n.endc", net, flags=re.S)
    cir = os.path.join(W, name + ".cir"); open(cir, "w").write(net)
    r = subprocess.run(["nice", "-n", "19", "ngspice", "-b", cir], capture_output=True, text=True, cwd=W)
    if not os.path.exists(raw): raise SystemExit(f"ngspice failed: {cir}\n{r.stdout[-3000:]}\n{r.stderr[-2000:]}")
    return parse_raw(raw), cb

def parse_raw(path):
    lines = open(path).read().splitlines(); nv = int(next(l for l in lines if l.startswith("No. Variables")).split(":")[1]); npnt = int(next(l for l in lines if l.startswith("No. Points")).split(":")[1])
    i = lines.index("Variables:"); names = [lines[i + 1 + k].split()[1] for k in range(nv)]
    tok = " ".join(lines[lines.index("Values:") + 1:]).split(); vals = []; k = 0
    for p in range(npnt):
        k += 1; vals.append([float(tok[k + q].split(",")[0]) for q in range(nv)]); k += nv
    a = np.array(vals); return {n: a[:, q] for q, n in enumerate(names)}
def aweight(f):
    f2 = f * f; ra = 12194.0 ** 2 * f2 * f2 / ((f2 + 20.6 ** 2) * np.sqrt((f2 + 107.7 ** 2) * (f2 + 737.9 ** 2)) * (f2 + 12194.0 ** 2))
    return ra * 10 ** (2.0 / 20)
def integ(f, s, w=None): p = s * s * (w * w if w is not None else 1); return float(np.sqrt(np.trapezoid(p, f)))
def dbv(x): return 20 * np.log10(x)
STAGE = [("rnz_buf1", "V1's buffer + gang B (TL072, pot)"), ("rnz_buf3", "the follower's buffer (TL072)"), ("rnz_clo", "Clip's LED drive (OPA445, x4.76)"),
         ("rnz_clm", "Clip's makeup (OPA2134 + pot)"), ("rnz_eclx", "Clip's output buffer (TL072)"), ("rnz_ebuf2", "the stack buffer (TL072)"),
         ("rnz_mx", "Master / divider / makeup stage (TL072)"), ("rnz_g2", "Glass buffer (TL072)"), ("rnz_ea", "the Cut stages (TL072)"), ("rnz_eb", "the Cut stages (TL072)"),
         ("rnz_lm", "the LM3886"), ("rnz_pad", "the input buffer (OPA1641)"), ("cpad", "the pad's 2.7n"), ("rnz_b4s", "the pair's bias follower"), ("rpu", "the guitar (10k)"), ("rpad", "the input pad (its Thevenin resistance)"),
         ("rcl2", "Clip's drive attenuator (20k pot)"), ("rcl1", "Clip's drive attenuator (20k pot)"), ("rcls", "Clip's 4.7k into the strings"), ("rclo", "Clip's output coupling 8.2k"),
         ("rvt", "the Volume network"), ("rvb", "the Volume network"), ("r51", "the Volume network"), ("rd1", "V1 (22k drain)"), ("rd2", "the Top Boost stage (82k drain)"),
         ("rs2", "the Top Boost stage (3.3k source)"), ("rf", "the follower (100k)"), ("rclb", "the follower's coupling (3.947M)")]
JF = {"xj1": "V1 (J201)", "xj2": "the Top Boost stage (J201)", "xj3": "the follower (J201)", "xj4": "the phase inverter (J201)", "xj5": "the phase inverter (J201)",
      "xj6": "the power pair (J201)", "xj7": "the power pair (J201)"}
def group(name):
    n = name.replace("onoise_", "").lower()
    for pre, st in STAGE:
        if n == pre or n.startswith(pre + "_") or (pre.startswith("rnz") and n.startswith(pre)): return st
    m = re.match(r"^[a-z]+\.(xj\d)\.", n)
    if m and m.group(1) in JF: return JF[m.group(1)]
    if n.startswith("r"): return "other resistors"
    if n.startswith("d"): return "diodes (LEDs, limiter)"
    return n.upper()
def devices(v):
    ns = set(k for k in v if k.startswith("onoise_") and k != "onoise_spectrum")
    return [k for k in ns if not any(k.startswith(o + "_") for o in ns if o != k)]

def floors(job):
    """(context name, Clip) -> (unweighted, A-weighted, input-referred A-weighted, input-referred density at 1 kHz), volts"""
    name, kn, clip, out, quiet = job
    v, cb = run(re.sub(r"\W+", "_", name) + f"_c{clip:g}_{os.getpid()}", kn, clip, out, quiet); f = v["frequency"]; A = aweight(f)
    i1k = int(np.argmin(np.abs(f - 1000)))
    return (name, clip), (integ(f, v["onoise_spectrum"]), integ(f, v["onoise_spectrum"], A), integ(f, v["inoise_spectrum"], A), float(v["inoise_spectrum"][i1k]))

def contexts(which):
    import json
    spec = json.load(open(os.path.join(H, "..", "..", "tests", "sanity", "rindu.json")))
    if which == "wide":   # clip_wide's own contexts (amp_sanity.clip_wide_contexts: crunch and lead with each tone knob at its ends, low Master, mid gain, hot)
        sys.path.insert(0, os.path.join(H, "..", "..", "tools")); import amp_sanity as A
        class _Amp: pass
        amp = _Amp(); amp.s = spec; ctx = A.clip_wide_contexts(amp, spec["clip_character"])[0]
        return [(n, dict({k: v for k, v in spec["base"].items() if k != "clip"}, **ck)) for n, ck, _ in ctx]
    roles = {c.get("role"): c for c in spec["contexts"] if c.get("role")}; base = {k: v for k, v in spec["base"].items() if k != "clip"}
    return [(roles[r]["name"], dict(base, **roles[r]["knobs"])) for r in which.split(",")]

REF = os.path.join(H, "clip_noise_ref.json")
def main():
    """the gate (2.2.0, the lead's ruling (b)): at every clip_wide context and every Clip step, the idle floor (8 ohm x the speaker's
    current, A-weighted) no louder than that context's Clip 0 floor in the circuit before the noise fixes (82k pad, the 39k / 470R drive),
    stored in clip_noise_ref.json (--write-ref writes it: run only on that circuit). The relative Clip 0 -> 10 rise and Clip 0's
    input-referred noise are reported as information. Exit status: the number of failing (context, Clip) points"""
    import json
    from concurrent.futures import ThreadPoolExecutor
    ap = argparse.ArgumentParser(allow_abbrev=False); ap.add_argument("--contexts", default="wide", help="wide (clip_wide's) or roles, e.g. crunch,lead,hot")
    ap.add_argument("--out", choices=["current", "spk"], default="current"); ap.add_argument("--quiet-pad", action="store_true")
    ap.add_argument("--clips", default="0,1,2,3,4,5,6,7,8,9,10"); ap.add_argument("--write-ref", action="store_true"); ap.add_argument("--ref", default=REF)
    ap.add_argument("--vca-noise", action="store_true", help="(what-if) add a THAT2180-class VCA's output noise ahead of Clip's makeup")
    ap.add_argument("--contributors", action="store_true", help="the top contributors at Clip 0 and 10"); ap.add_argument("--jobs", type=int, default=6)
    a = ap.parse_args()
    # (builder 11, review) the reference and the gate are one measure: 8 ohm x the speaker's current, A-weighted, the real pad, no
    # what-if VCA, at every clip_wide context. --write-ref is refused for anything else, and a gate run with a different measure
    # or a subset of contexts is a report, not the gate
    other = a.out != "current" or a.quiet_pad or a.vca_noise
    if a.write_ref and (other or a.contexts != "wide"):
        ap.error("--write-ref writes the gate's reference: only with --contexts wide and the default measure (no --out spk, --quiet-pad, --vca-noise)")
    if a.jobs < 1: ap.error("--jobs must be 1 or more")
    try: clips_in = [float(c) for c in a.clips.split(",")]
    except ValueError: ap.error(f"--clips: numbers separated by commas, not {a.clips!r}")
    try: ctx = contexts(a.contexts)
    except KeyError as e: ap.error(f"--contexts: no context with the role {e}")
    report_only = other or a.contexts != "wide"
    global VCA_EN
    if a.vca_noise: VCA_EN = 0.7746 * 10 ** (-98 / 20) / np.sqrt(20e3)
    clips = [0.0] if a.write_ref else sorted({0.0, *clips_in})
    print(f"== the speaker's idle noise ({'8 ohm x its current' if a.out == 'current' else 'the coil voltage'}{', the pad noiseless (what-if)' if a.quiet_pad else ''}; ngspice .noise; "
          f"the guitar 10k + 3 H; op-amp and digital-pot noise added), 20 Hz - 20 kHz, {len(ctx)} contexts x Clip {', '.join(f'{c:g}' for c in clips)}")
    with ThreadPoolExecutor(a.jobs) as pp: res = dict(pp.map(floors, [(n, kn, c, a.out, a.quiet_pad) for n, kn in ctx for c in clips]))
    if a.write_ref:
        import subprocess as sp_
        head = sp_.run(["git", "-C", os.path.join(H, "..", ".."), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        json.dump({"about": "Rindu's idle noise floors at Clip 0 (8 ohm x the speaker's current, A-weighted, dBV, ngspice .noise, 20 Hz - 20 kHz, "
                            "the guitar 10k + 3 H) in the circuit BEFORE the 2.2.0 noise fixes: the 82k input pad and the 39k / 470R Clip drive. "
                            "The noise gate (clip_noise.py) holds every clip_wide context at every Clip step at or under these (the lead's ruling (b), 2026-12-03)",
                   "provenance": f"hardware/verify/clip_noise.py --write-ref on the tree at {head} plus the uncommitted 2.2.0 work, 2026-12-03 (Clip 0 bypasses the drive, so only the pad matters here)",
                   "floors_dbv_a": {n: round(dbv(res[(n, 0.0)][1]), 2) for n, _ in ctx}}, open(a.ref, "w"), indent=1)
        print(f"wrote {a.ref}"); return 0
    ref = json.load(open(a.ref))["floors_dbv_a"] if os.path.exists(a.ref) else None
    if ref is None: print(f"FAIL  no reference floors ({a.ref}): the gate can't judge"); return 1
    fails = 0
    for n, _ in ctx:
        r0 = res[(n, 0.0)]; top = max(clips); rmax = max(dbv(res[(n, c)][1]) for c in clips); lim = ref.get(n)
        ok = lim is not None and rmax <= lim + 1e-9; fails += sum(1 for c in clips if lim is None or dbv(res[(n, c)][1]) > lim + 1e-9)
        print(f"{'PASS' if ok else 'FAIL'}  {n}: Clip 0 {dbv(r0[1]):6.1f} dBV A ({dbv(r0[0]):6.1f} unweighted), Clip {top:g} {dbv(res[(n, top)][1]):6.1f} A: rise {dbv(res[(n, top)][1] / r0[1]):+.1f} dB A; "
              f"loudest over Clip {rmax:6.1f} A against the pre-fix Clip 0 floor {lim if lim is not None else float('nan'):6.1f}; Clip 0 input-referred {1e6 * r0[2]:.2f} uV A ({1e9 * r0[3]:.0f} nV/rtHz at 1 kHz)")
    if a.contributors:
        for n, kn in ctx:
            for clip in (0.0, max(clips)):
                v, _ = run(re.sub(r"\W+", "_", n) + f"_k{clip:g}", kn, clip, a.out, a.quiet_pad); f = v["frequency"]; A = aweight(f); con = {}; aw = integ(f, v["onoise_spectrum"], A)
                for d_ in devices(v):
                    g = group(d_); con[g] = con.get(g, 0) + integ(f, v[d_], A) ** 2
                print(f"      {n}, Clip {clip:g}, A-weighted contributors: " + "; ".join(f"{g} {dbv(np.sqrt(p)):.1f} dBV ({100 * p / aw ** 2:.0f} %)" for g, p in sorted(con.items(), key=lambda kv: -kv[1])[:6]))
    if report_only:
        print(f"clip_noise: REPORT ONLY (not the gate: {'a different measure' if other else 'a subset of the contexts'}): {fails} point(s) over the pre-fix floor"); return 0
    print(f"clip_noise: {fails} point(s) over the pre-fix floor")
    return min(fails, 100)

if __name__ == "__main__": sys.exit(main())
