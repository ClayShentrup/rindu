#!/usr/bin/env python3
"""pedal_ladder.py: the onset ladder with the pedal on. Does the amp get quieter the harder the pedal is picked into it?

The pedal's fuzz changes its waveform's shape as it is picked harder (it squares further, its duty and its harmonics move), and an
amp driven hard by it reads that as a level change: real high-gain amps fed this pedal's own output lose up to 3.5 dB over the
ladder. This renders the onset ladder (onset_ladder.py: the sanity suite's 24 picks at 0 to +12 dB in 1 dB steps)
through the whole plug-in, pedal and amp, over a region of settings, and judges each against limits taken from captures of real
amps fed the same pedal's own output.

    python3 tools/pedal_ladder.py --cli build/rindu_cli                  the region, judged (the release gate)
    python3 tools/pedal_ladder.py --limits                               the limits and where each comes from
    python3 tools/pedal_ladder.py --covers-onset                         the onset ladder's pedal-on setting is a cell here
    python3 tools/pedal_ladder.py --make-ref --cli build/rindu_cli --tonex DIR
                                                                         re-render the reference (local; needs TONEX)

The region: Drive 10 with Fuzz 10, 5 and 0, Level 2.5 to 10 and Clip 0 to 10 (steps of 2.5), the amp at its defaults and hot (Volume,
Master, Glass, Treble and Bass at 10); and at Level 5, Clip 0, 5 and 10, the lead amp (Volume 6.5, Master 8) with each of them, and
Drive 5, Fuzz 0 into all three amps. Sag 0 (Sag is judged by its own checks). 13 renders a cell. (Fuzz 0, Drive 5 and the lead amp since
2.2.2: 2.2.1's overdrive lost up to 3.2 dB there and no check looked.)

The reference (pedal_ladder_ref.json, beside this file), one for each pedal setting: the pedal alone at the Level whose +12 dB step
peaks at the input's calibrated level (1.6 V, 0 dBFS), or at Level 10 if it peaks lower, its own output at each step rendered through
five TONEX captures of real amps (astra5, recto, be100hg, jcm800_ten, superbass_trouble; one capture per process, as tonex_offline.py
renders them), measured the same way, every window. The file keeps each pick's level curve in each window, so the limits can be
recomputed under any rule.

Limits (the coordinator's rule, 2026-12-25; one rule for every pedal setting): the amp loses no more than the SECOND-WORST of the five
captured amps does when it is given the same pedal signal, and the limit is never tighter than 0.3 dB; the steepest step likewise (dB
per 1 dB step, never tighter than -0.3). No margin is added. The limit is printed beside each figure. (Until 2.2.2 one limit stood
for every setting, 4.00 dB: the largest loss of any capture plus 0.5 dB. It was the Astra's alone, the other four losing 1.05 dB at
most, and it passed settings where a harder pick came out 3.5 dB quieter.)
"""
import argparse, hashlib, json, os, shutil, subprocess, sys, tempfile
import numpy as np, soundfile as sf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import onset_ladder as OL

H = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(H, "pedal_ladder_ref.json")
SR = OL.SR
CAPTURES = ["astra5", "recto", "be100hg", "jcm800_ten", "superbass_trouble"]
AMPS = {"defaults": [], "hot": ["volume=10", "master=10", "glass=10", "treble=10", "bass=10"], "lead": ["volume=6.5", "master=8"]}
PEDALS = [(10, 10), (10, 5), (10, 0), (5, 0)]   # (Drive, Fuzz): one reference each
REGION = ([(10, fz, amp, lv, cl) for fz in (10, 5, 0) for amp in ("defaults", "hot") for lv in (2.5, 5, 7.5, 10) for cl in (0, 2.5, 5, 7.5, 10)]
          + [(10, fz, "lead", 5, cl) for fz in (10, 5, 0) for cl in (0, 5, 10)] + [(5, 0, amp, 5, cl) for amp in ("defaults", "lead", "hot") for cl in (0, 5, 10)])
LEVEL_LAW = [0, 0.006898, 0.017603, 0.034215, 0.059994, 0.1, 0.130, 0.156, 0.181, 0.205, 0.228]   # Rindu.h kLevelLaw
CAL_V = 1.6   # the input's calibrated level: 0 dBFS at the amp's input is 1.6 V
FLOOR = 0.3   # the rule: the second-worst capture, never tighter than this (dB; and dB per 1 dB step)


def wkey(w): return f"{int(round(w[0] * 1000))}-{int(round(w[1] * 1000))}"


def rows_of(x, ons, Y):
    """per window: the measure's rows (pick, slope, at, loss, L)"""
    return {wkey(w): OL.measure(x, ons, Y, *w)[1] for w in OL.WINDOWS}


def pkey(p): return f"drive={p[0]:g} fuzz={p[1]:g}"


def limits(ref, pedal):
    """the rule for one pedal setting: the second-worst capture's loss and steepest step over every window, never tighter than FLOOR"""
    caps = ref["pedals"][pkey(pedal)]["captures"]
    loss = sorted(((max(r["loss"] for rows in c.values() for r in rows), tag) for tag, c in caps.items()), reverse=True)
    slope = sorted((min(r["slope"] for rows in c.values() for r in rows), tag) for tag, c in caps.items())
    return dict(loss=max(FLOOR, loss[1][0]), slope=min(-FLOOR, slope[1][0]), losses=loss, slopes=slope)


def limits_text(ref, p):
    L = limits(ref, p)
    return (f"Drive {p[0]:g}, Fuzz {p[1]:g}: loss at most {L['loss']:.2f} dB (the captures lose {', '.join(f'{t} {v:.2f}' for v, t in L['losses'])}), "
            f"step at least {L['slope']:+.3f} ({', '.join(f'{t} {v:+.3f}' for v, t in L['slopes'])})")


def render_ladder(cli, x, knobs, tap=False, levels=OL.LEVELS):
    """the steps through the plug-in: {g: amp output} (and {g: the pedal's output, volts} with tap)"""
    d = tempfile.mkdtemp(prefix="pedal_ladder_"); Y, T = {}, {}
    try:
        for g in levels:
            fi, fo, ft = (os.path.join(d, n) for n in ("in.wav", "out.wav", "tap.wav"))
            sf.write(fi, (x * 10 ** (g / 20)).astype(np.float32), SR, subtype="FLOAT")
            args = [cli, fi, fo] + knobs + ([f"pedal_tap={ft}"] if tap else [])
            pr = subprocess.run(args, check=True, capture_output=True); OL.check_applied(pr.stderr, knobs)
            y, _ = sf.read(fo); Y[g] = y[:, 0] if y.ndim == 2 else y
            if tap: t, _ = sf.read(ft); T[g] = (t[:, 0] if t.ndim == 2 else t) * CAL_V
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return (Y, T) if tap else Y


def judge(a, x, ons):
    ref = json.load(open(a.ref)); LIM = {p: limits(ref, p) for p in PEDALS}
    for p in PEDALS: print("limit, " + limits_text(ref, p))
    print(f"(the second-worst of {len(CAPTURES)} captures given the same pedal signal, never under {FLOOR} dB; reference made {ref['made']})")
    from multiprocessing import Pool
    cells = [(a.cli, x, ons, c) for c in REGION if not a.only or a.only in cell_name(c)]
    fails, out = 0, []
    with Pool(a.jobs) as p:
        for c, res in p.imap(cell, cells):
            dr, fz, amp, lv, cl = c; L = LIM[(dr, fz)]
            sl = min((r["slope"], w, r["pick"], r["at"]) for w, rows in res.items() for r in rows)
            lo = max((r["loss"], w, r["pick"]) for w, rows in res.items() for r in rows)
            ok = sl[0] >= L["slope"] and lo[0] <= L["loss"]; fails += not ok
            out.append(dict(drive=dr, fuzz=fz, amp=amp, level=lv, clip=cl, slope=sl, loss=lo, limit=L["loss"], ok=ok))
            print(f"{'PASS' if ok else 'FAIL'}  {cell_name(c)}: worst loss {lo[0]:.2f} dB (limit {L['loss']:.2f}; {lo[1]} ms, {lo[2]}), "
                  f"steepest {sl[0]:+.3f} (limit {L['slope']:+.3f}; {sl[1]} ms, {sl[2]}, at {sl[3]:+d})", flush=True)
    w = max(out, key=lambda r: r["loss"][0] - r["limit"])
    print(f"furthest from its limit: {w['loss'][0]:.2f} dB (limit {w['limit']:.2f}) at Drive {w['drive']:g} Fuzz {w['fuzz']:g}, amp {w['amp']}, Level {w['level']:g}, Clip {w['clip']:g}")
    if a.json: json.dump(out, open(a.json, "w"), indent=1)
    print(f"pedal ladder: {f'all {len(out)} PASS' if not fails else f'{fails} of {len(out)} FAILED'}" + (f" (only the cells named '{a.only}')" if a.only else ""))
    return 1 if fails else 0


def cell_knobs(c):
    dr, fz, amp, lv, cl = c
    return [f"drive={dr:g}", f"fuzz={fz:g}", f"level={lv:g}", f"clip={cl:g}", "sag=0"] + AMPS[amp]


def cell_name(c):
    dr, fz, amp, lv, cl = c
    return f"Drive {dr:g}, Fuzz {fz:g}, amp {amp}, Level {lv:g}, Clip {cl:g}"


def cell(args):
    cli, x, ons, c = args
    return c, rows_of(x, ons, render_ladder(cli, x, cell_knobs(c)))


def covers_onset():
    """the onset ladder's given-up pedal-on setting (onset_ladder.PEDAL_ON_GIVEN_UP) is a cell of this region, knob for knob"""
    nm, kn = OL.PEDAL_ON_GIVEN_UP; want = {k.split("=")[0]: float(k.split("=")[1]) for k in kn}
    for c in REGION:
        have = {k.split("=")[0]: float(k.split("=")[1]) for k in cell_knobs(c)}
        if have == want:
            print(f"the onset ladder's \"{nm}\" is this region's cell \"{cell_name(c)}\""); return 0
    print(f"FAIL: the onset ladder's \"{nm}\" ({' '.join(kn)}) is in no cell of the pedal ladder's region: it is judged nowhere"); return 1


def law(k): return float(np.interp(k, np.arange(11), LEVEL_LAW))
def inv(v): return float(np.interp(v, LEVEL_LAW, np.arange(11)))


def make_one(a, x, ons, pedal):
    """one pedal setting's own output at the calibrated Level, through each capture"""
    kn = lambda lv: pkey(pedal).split() + [f"level={lv:.6f}"]
    def peak12(lv): return float(np.max(np.abs(render_ladder(a.cli, x, kn(lv), tap=True, levels=[12])[1][12])))
    p5 = peak12(5); lv = inv(law(5) * CAL_V / p5)
    for _ in range(3): lv = inv(law(lv) * CAL_V / peak12(lv))   # (the output stage's soft swing and the glide aren't exactly linear)
    _, T = render_ladder(a.cli, x, kn(lv), tap=True)
    d = tempfile.mkdtemp(prefix="pedal_ref_"); caps = {}
    try:
        for g in OL.LEVELS: sf.write(os.path.join(d, f"tap_g{g:+d}.wav"), (T[g] / CAL_V).astype(np.float32), SR, subtype="FLOAT")
        for tag in a.captures:   # one capture per process (TONEX keeps state between captures)
            subprocess.run([sys.executable, os.path.abspath(__file__), "--capture-one", tag, "--tonex", a.tonex, "--dir", d], check=True)
            Y = {}
            for g in OL.LEVELS:
                y, _ = sf.read(os.path.join(d, f"cap_{tag}_g{g:+d}.wav")); Y[g] = y.mean(1) if y.ndim == 2 else y
            caps[tag] = rows_of(x, ons, Y); print(f"{tag}: measured", flush=True)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print(f"{pkey(pedal)}: Level {lv:.3f}", flush=True)
    return dict(knobs=kn(lv), peaks_V=[round(float(np.max(np.abs(T[g]))), 4) for g in OL.LEVELS], captures=caps)


def make_ref(a, x, ons):
    """every pedal setting's reference; writes the file"""
    if not (a.cli and a.tonex): sys.exit("--make-ref needs --cli and --tonex (the folder holding tonex_offline.py)")
    ped = {pkey(p): make_one(a, x, ons, p) for p in PEDALS}
    stim = hashlib.sha256(np.ascontiguousarray(x, dtype=np.float32).tobytes()).hexdigest()
    rev = subprocess.run(["git", "-C", H, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    ref = dict(made=f"{__import__('datetime').date.today()} at {rev}{' (dirty tree)' if subprocess.run(['git', '-C', H, 'diff', '--quiet']).returncode else ''}",
               stimulus_sha256=stim, picks=len(ons), windows=[wkey(w) for w in OL.WINDOWS], pedals=ped)
    json.dump(ref, open(a.ref, "w"), indent=0); print(f"wrote {os.path.basename(a.ref)}")
    for p in PEDALS: print(limits_text(ref, p))
    return 0


def capture_one(a):
    """(a subprocess of --make-ref) the pedal's output through one capture, at gain 0 as tonex_offline.py renders it"""
    sys.path.insert(0, a.tonex); import tonex_offline as TX
    from pedalboard import load_plugin
    tag = a.capture_one; pad_db, cid, comp, ctrl = TX.read_chain(tag)
    pre = os.path.join(a.dir, f".tonex_{tag}.vstpreset"); TX.write_vstpreset(pre, cid, comp, ctrl)
    try:
        for g in OL.LEVELS:
            x, sr = sf.read(os.path.join(a.dir, f"tap_g{g:+d}.wav"), dtype="float32", always_2d=True); x = np.repeat(x[:, :1], 2, axis=1)
            plug = load_plugin(TX.VST3); plug.load_preset(pre)
            xin = np.concatenate([x * 10 ** (pad_db / 20), np.zeros((sr, 2), np.float32)]).astype(np.float32)
            y = (plug.process(xin.T, sr, buffer_size=512, reset=True).T[: len(x)] * 10 ** (TX.MASTER_DB / 20)).astype(np.float32)
            sf.write(os.path.join(a.dir, f"cap_{tag}_g{g:+d}.wav"), y, sr, subtype="FLOAT")
    finally:
        os.remove(pre)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cli"); ap.add_argument("--ref", default=REF); ap.add_argument("--stim"); ap.add_argument("--onsets")
    ap.add_argument("--jobs", type=int, default=2); ap.add_argument("--json"); ap.add_argument("--only", help="only the cells whose name holds this text (a study; the gate runs them all)")
    ap.add_argument("--limits", action="store_true"); ap.add_argument("--make-ref", action="store_true")
    ap.add_argument("--tonex"); ap.add_argument("--captures", nargs="+", default=CAPTURES)
    ap.add_argument("--capture-one", help=argparse.SUPPRESS); ap.add_argument("--dir", help=argparse.SUPPRESS)
    ap.add_argument("--covers-onset", action="store_true", help="assert the onset ladder's given-up pedal-on setting is a cell here")
    a = ap.parse_args()
    if a.covers_onset: return covers_onset()
    if a.capture_one: return capture_one(a)
    if a.limits:
        ref = json.load(open(a.ref)); print(f"reference made {ref['made']}")
        for p in PEDALS: print(limits_text(ref, p))
        return 0
    x, ons = OL.stimulus(a)
    if a.make_ref: return make_ref(a, x, ons)
    if not a.cli: ap.error("--cli, --limits or --make-ref")
    ref = json.load(open(a.ref))
    stim = hashlib.sha256(np.ascontiguousarray(x, dtype=np.float32).tobytes()).hexdigest()
    if stim != ref["stimulus_sha256"] or len(ons) != ref["picks"]:
        sys.exit("the stimulus differs from the one the reference was made with (are all the DIs present?): its limits don't apply")
    return judge(a, x, ons)


if __name__ == "__main__":
    sys.exit(main())
