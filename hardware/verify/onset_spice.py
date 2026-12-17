"""The netlists' own onset dips, for the sanity suite's onset_duck reference (spec onset_duck.reference.spice.grid).

The suite's full onset stimulus (amp_sanity.py --write-onset-stimulus) and its 40 dB-down twin go through the pedal's netlist
(spice/drive.cir.tmpl, verify_drive.build_net) into the amp's (spice/rindu.cir.tmpl, verify_rindu.build_net), in ngspice, at the
spec's base plus each setting; with Drive 0 the pedal's relay is open and the amp's netlist alone runs. The stimulus is rendered
part by part: each onset with the 0.6 s of silence before it (every part follows silence in the stimulus too), from the
circuit's DC point; the parts are put back in place. The speaker voltage goes through the engine's cab (linear, after the last
nonlinearity: its impulse response, the engine's cab on over cab off, as drive_floor.cab_ir measures it), since the suite renders
with the cab on. Each render is written as <out>/<tag>.wav and <tag>_low.wav (the twin scaled back up), float, 48 kHz, with
<tag>.json (the settings and the SHA-1 of the generated netlists). Parts are cached under <out>/cache by netlist hash, so a run
resumes, and a netlist change re-renders only what it touches.

Then the suite measures them into the JSON the spec reads (`measured:<json>#grid/<point>`):
  amp_sanity.py --measure-onset-refs SPEC -o tests/sanity/rindu_onset_spice.json --source "netlist <commit>"

  onset_spice.py --out DIR --stimulus STIM.wav --cli build/rindu_cli [--jobs 4] fuzz=5,drive=10,sag=0 ...
"""
import argparse, hashlib, json, os, subprocess, sys, tempfile
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import fresh   # (the stale-binary guard)
import ngrun   # (2026-12-16) every ngspice run checked: exit status, no errors, reached its end, not zero or constant
import numpy as np
from concurrent.futures import ThreadPoolExecutor
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(H, "..", "..")
sys.path.insert(0, H); sys.path.insert(0, os.path.join(ROOT, "tools"))
import verify_drive as VD
import verify_rindu as VR
import drive_floor as D
import amp_sanity as A

SR, FS = 48000, 384000
AMPK = ("volume", "treble", "bass", "body", "cut", "master", "clip", "glass", "sag")

def parts(x, ons):
    """[(name, a, b)]: each onset's part, from the start of the 0.6 s of silence before it to the next part's start (the
    stimulus's real-DI windows carry 1 s of playing before their onset, less the 5 ms the suite places the onset early)"""
    st = [o - int(0.6 * SR) - (SR - int(0.005 * SR) if nm.endswith(" s") else 0) for nm, o in ons]
    return [(nm, st[k], st[k + 1] if k + 1 < len(st) else len(x)) for k, (nm, o) in enumerate(ons)]

def tag_of(kn): return "_".join(f"{k}{v:g}" for k, v in sorted(kn.items())) or "base"

def nets(spec, kn):
    full = dict(spec["base"], **kn); ak = {k: full[k] for k in AMPK if k in full}
    t = VR.build_net(tend=1.0, **ak)
    if kn.get("drive", 0) > 0: t += VD.build_net(kn["drive"], kn.get("fuzz", 0), kn.get("level", 5), 1.0)
    return ak, hashlib.sha1(t.encode()).hexdigest()

def pedal(u, kn):
    """the pedal netlist's output (volts at FS) for its input u (guitar volts at FS)"""
    d = tempfile.mkdtemp(prefix="onset_spice_"); n = len(u)
    ngrun.table(os.path.join(d, "in.pwl"), np.arange(n) / FS, u)
    net = VD.build_net(kn["drive"], kn.get("fuzz", 0), kn.get("level", 5), (n - 2) / FS)
    net = net.replace("wrdata sp.txt v(fa) v(lo) v(lf) v(out) v(ga) v(gb) v(gf)", "wrdata sp.txt v(out)")
    open(os.path.join(d, "d.cir"), "w").write(net)
    ngrun.run("d.cir", d, timeout=12 * 3600)
    o = ngrun.load(os.path.join(d, "sp.txt"), tend=(n - 2) / FS); subprocess.run(["rm", "-rf", d])
    return np.interp(np.arange(n) / FS, o[:, 0], o[:, 1])

def amp(v_in, ak, dt):
    """the amp's speaker at SR for its input in volts at FS (drive_floor.amp, with the transient's step dt)"""
    import re
    from scipy.signal import resample
    d = tempfile.mkdtemp(prefix="onset_spice_"); n = len(v_in); T = n / FS
    ngrun.table(os.path.join(d, "in.pwl"), np.arange(n) / FS, v_in)
    net = VR.build_net(tend=T, **ak)
    net = re.sub(r"^\.tran .*$", f".tran {dt:.4g} {T - 2 / FS:.6f} 0 {dt:.4g}", net, count=1, flags=re.M)
    net = re.sub(r"^wrdata sp\.txt .*$", "wrdata sp.txt v(spx)", net, count=1, flags=re.M)
    open(os.path.join(d, "r.cir"), "w").write(net)
    ngrun.run("r.cir", d, timeout=12 * 3600)
    o = ngrun.load(os.path.join(d, "sp.txt"), tend=T - 2 / FS); y = np.interp(np.arange(n) / FS, o[:, 0], o[:, 1]); subprocess.run(["rm", "-rf", d])
    return resample(y, n // (FS // SR))

DT = [1.3e-6]
def chain(xc, kn, ak):
    u = D.up(xc) * 1.6
    v = pedal(u, kn) if kn.get("drive", 0) > 0 else u
    return amp(v, ak, DT[0])[:len(xc)]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("settings", nargs="+"); ap.add_argument("--out", required=True)
    ap.add_argument("--stimulus", required=True); ap.add_argument("--cli", required=True); ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--dt", type=float, default=1.3e-6, help="the amp netlist's transient step (s)"); ap.add_argument("--only", help="onset names to render (substrings, comma-separated)")
    a = ap.parse_args(); DT[0] = a.dt
    import soundfile as sf
    spec = json.load(open(os.path.join(ROOT, "tests/sanity/rindu.json"))); D.A_SPEC = spec
    x, sr = sf.read(a.stimulus); assert sr == SR
    ons = [tuple(o) for o in json.load(open(os.path.splitext(a.stimulus)[0] + "_onsets.json"))]
    xs, ons_s = A.onset_stimulus(False)
    if len(xs) != len(x) or np.max(np.abs(xs - x)) > 1e-4: sys.exit(f"{a.stimulus} is not the suite's onset stimulus")
    sets = [{k: float(v) for k, v in (kv.split("=") for kv in s.split(","))} for s in a.settings]
    info = [nets(spec, kn) for kn in sets]; pt = parts(x, ons); os.makedirs(os.path.join(a.out, "cache"), exist_ok=True)
    dts = "" if a.dt == 1.3e-6 else f"_dt{a.dt * 1e6:g}"
    cpath = lambda si, k, lv: os.path.join(a.out, "cache", f"{tag_of(sets[si])}_{info[si][1][:10]}{dts}_{k}_{'low' if lv < 1 else 'full'}.npy")
    keep = [k for k, (nm, _, _) in enumerate(pt) if not a.only or any(q in nm for q in a.only.split(","))]
    jobs = sorted(((si, k, lv) for si in range(len(sets)) for k in keep for lv in (1.0, 0.01) if not os.path.exists(cpath(si, k, lv))),
                  key=lambda j: -(pt[j[1]][2] - pt[j[1]][1]))
    print(f"{len(jobs)} parts to render for {len(sets)} settings", flush=True)
    def run(j):
        si, k, lv = j; nm, s0, s1 = pt[k]; y = np.asarray(chain(x[s0:s1] * lv, sets[si], info[si][0]), float) / lv
        if not np.all(np.isfinite(y)): raise RuntimeError(f"non-finite: {sets[si]} {nm}")
        np.save(cpath(si, k, lv), y); return j
    with ThreadPoolExecutor(a.jobs) as p:
        for i, _ in enumerate(p.map(run, jobs)):
            if (i + 1) % 8 == 0: print(f"  {i + 1}/{len(jobs)}", flush=True)
    if a.only: return
    from scipy.signal import fftconvolve
    fresh.require(a.cli)
    h = D.cab_ir(a.cli)
    for si, kn in enumerate(sets):
        for lv, suf in ((1.0, ""), (0.01, "_low")):
            y = np.zeros(len(x))
            for k, (nm, s0, s1) in enumerate(pt):
                yk = np.load(cpath(si, k, lv)); y[s0:s0 + len(yk)] = yk
            sf.write(os.path.join(a.out, tag_of(kn) + suf + ".wav"), fftconvolve(y, h)[:len(x)].astype(np.float32), SR, subtype="FLOAT")
        json.dump({"knobs": kn, "netlists_sha1": info[si][1]}, open(os.path.join(a.out, tag_of(kn) + ".json"), "w"), indent=1)
        print(f"wrote {tag_of(kn)}", flush=True)

if __name__ == "__main__":
    main()
