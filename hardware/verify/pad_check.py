"""pad_check.py: the input pad's Thevenin resistance at its hottest input: does V1's gate conduct, and does a buffered low-impedance
pad (OPA1641-class buffer, 1 M in, then 6.8k over 1.33k: Thevenin 1.14k) differ from the 82k pad at V1's drain and the speaker in
level, THD or attack? (2.2.0, the lead's ruling on the noise audit: the 82k pad was 95% of the idle hiss.)

The input is the pedal's output at its hottest settings (the plug-in's pedal_tap, volts = full scale x 1.6 as verify_rindu's bursts),
on the hottest 1.2 s of two of Clay's DIs (the puzzle lead's picking, the Red Rocks riff's power chords), and the same DIs dry, through
the netlist (rindu.cir.tmpl) with RPAD 82k and with RPAD 1.14k, at Volume 0, 5 and 10 (Master 7, the rest at the spec's base).
Reported: the gate's largest forward bias against its source and the gate current's peak (82k), and per run the drain's and the
speaker's level difference (dB, rms), THD difference (of a held segment: the residual's level against the 82k run's), and the
attack (the first 30 ms after the loudest onset, rms difference).
    python3 hardware/verify/pad_check.py --cli build/rindu_cli [--jobs N]      (any other argument is an error)
SPDX-License-Identifier: AGPL-3.0-or-later"""
import os, sys, re, json, argparse, subprocess, tempfile
import numpy as np, soundfile as sf
from concurrent.futures import ProcessPoolExecutor
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(H, "..", ".."); sys.path.insert(0, H); sys.path.insert(0, os.path.join(ROOT, "tools"))
import ngrun   # (2026-12-16) every ngspice run checked: exit status, no errors, reached its end, not zero or constant
import verify_rindu as VR
SR = 48000
DIS = [("puzzle lead", "~/Documents/REAPER Media/studio-tools/web-recordings/the-puzzle-remains-lead.wav"),
       ("Red Rocks riff", "~/Documents/REAPER Media/studio-tools/web-recordings/red-rocks-riff.wav")]
PEDALS = [("dry", {}), ("fuzz 10, level 10", {"drive": 10, "fuzz": 10, "level": 10}), ("drive 10, level 10", {"drive": 10, "fuzz": 0, "level": 10}),
          ("drive 0.5, fuzz 10, level 10", {"drive": 0.5, "fuzz": 10, "level": 10})]
VOLS = [0, 5, 10]

def hottest(x, secs=1.2):
    n = int(secs * SR); hop = SR // 10; best = max(range(0, len(x) - n, hop), key=lambda i: float(np.max(np.abs(x[i:i + n])))); return x[best:best + n]

def tap(cli, x, pedal):
    d = tempfile.mkdtemp(); i, o, t = (os.path.join(d, f) for f in ("i.wav", "o.wav", "t.wav"))
    sf.write(i, x.astype(np.float32), SR, subtype="FLOAT")
    args = [cli, i, o, "cab=0", "chorus=0", "echo=0", "reverb=0", "swell=0"] + [f"{k}={v}" for k, v in pedal.items()] + [f"pedal_tap={t}"]
    subprocess.run(args, check=True, capture_output=True, env=dict(os.environ, RINDU_CLI_TAIL="0"))
    y, _ = sf.read(t); y = y if y.ndim == 1 else y[:, 0]; return y[:len(x)]

def spice(args):
    u, vol, rpad, tag = args
    from scipy.signal import resample_poly
    v = resample_poly(u, VR.FS // SR, 1) * 1.6; d = tempfile.mkdtemp(prefix="padchk_")
    v = np.concatenate([np.zeros(int(0.1 * VR.FS)), v])
    ngrun.table(os.path.join(d, "in.pwl"), np.arange(len(v)) / VR.FS, v)
    net = VR.build_net(volume=vol, tend=len(v) / VR.FS).replace("RPAD g1p g1 82k", f"RPAD g1p g1 {rpad}")
    net = re.sub(r"wrdata \S+ .*", "wrdata sp.txt v(d1) v(g1) v(s1) v(spk)", net)
    open(os.path.join(d, "r.cir"), "w").write(net); sp = ngrun.tran("r.cir", d, timeout=20000, nice=True); return tag, {"d1": sp[:, 1], "g1": sp[:, 3], "s1": sp[:, 5], "spk": sp[:, 7], "in": v}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--cli", required=True); ap.add_argument("--jobs", type=int, default=6); a = ap.parse_args()
    jobs = []
    for dn, p in DIS:
        x, _ = sf.read(os.path.expanduser(p)); x = x.mean(1) if x.ndim == 2 else x; x = hottest(x)
        for pn, pk in PEDALS:
            u = tap(a.cli, x, pk) if pk else x
            print(f"{dn}, {pn}: the amp's input peaks {1.6 * np.max(np.abs(u)):.2f} V", flush=True)
            for vol in VOLS:
                for rp in ("82k", "1.14k"): jobs.append((u, vol, rp, (dn, pn, vol, rp)))
    with ProcessPoolExecutor(a.jobs) as pp: res = dict(pp.map(spice, jobs))
    worst = 0.0
    for dn, _ in DIS:
        for pn, _ in PEDALS:
            for vol in VOLS:
                r0, r1 = res[(dn, pn, vol, "82k")], res[(dn, pn, vol, "1.14k")]
                vgs = float(np.max(r0["g1"] - r0["s1"])); n = len(r0["in"]); ig = (r0["in"][:n] * (0.175 * 1e6 / 1.068e6) - r0["g1"][:n]) / 82e3
                line = f"{dn}, {pn}, volume {vol}: gate-source peak {vgs:+.3f} V, gate current peak {1e6 * float(np.max(ig[int(0.1 * VR.FS):])):.2f} uA;"
                for k in ("d1", "spk"):
                    a0 = r0[k][int(0.1 * VR.FS):]; a1 = r1[k][int(0.1 * VR.FS):]; m = min(len(a0), len(a1)); a0, a1 = a0[:m] - a0[:m].mean(), a1[:m] - a1[:m].mean()
                    lv = 20 * np.log10(np.sqrt(np.mean(a1 ** 2)) / np.sqrt(np.mean(a0 ** 2)))
                    res_db = 20 * np.log10(np.sqrt(np.mean((a1 - a0) ** 2)) / np.sqrt(np.mean(a0 ** 2)) + 1e-30)
                    on = int(np.argmax(np.abs(a0))); w = slice(max(0, on - int(0.005 * VR.FS)), on + int(0.03 * VR.FS))
                    att = 20 * np.log10(np.sqrt(np.mean((a1[w] - a0[w]) ** 2)) / np.sqrt(np.mean(a0[w] ** 2)) + 1e-30)
                    worst = max(worst, res_db, att) if k == "spk" else worst
                    line += f" {k} level {lv:+.3f} dB, difference {res_db:6.1f} dB, attack difference {att:6.1f} dB;"
                print(line, flush=True)
    print(f"worst speaker difference (whole or attack) {worst:.1f} dB re the 82k run")

if __name__ == "__main__": main()
