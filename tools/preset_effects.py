#!/usr/bin/env python3
"""preset_effects: every shipped preset's knob effects, against the values recorded when it was voiced.

When a circuit change moves what a knob does, every shipped preset that uses that knob must be re-read on the new circuit in the
same change (the coordinator's rule, 2026-12-16: Tape and Embers' Sag 1.67 had been voiced on the supply of 2026-11-28 and passed
under two supply changes unread). This makes that mechanical. For each preset (rindu_cli --presets), with its effects off (Chorus,
Echo, Hall, Shimmer, Swell at 0: they are linear and would only blur the measure), and for each knob it uses that has an off
position (Glass, Clip, Sag at 0; the pedal's Drive at 0, which takes the pedal out; Fuzz at 0), the knob's effect on each DI:
the loudness change (LU) and the perceived distortion level change (PDL, dB) from that knob at its off position to the preset's
setting, everything else as saved. The recorded values live in tests/presets/preset_effects.json; the check passes when every
effect is within 0.3 dB of its record.

    python3 tools/preset_effects.py check  --cli build/rindu_cli --dis DIR     (the release gate)
    python3 tools/preset_effects.py record --cli build/rindu_cli --dis DIR [--preset NAME ...]
                                                     re-record (only when a preset is re-voiced on purpose; say so in the commit)
DIR holds the four guitar DIs (the-puzzle-remains-lead.wav, shape-of-the-almost-rhythm.wav, shape-of-the-almost-chorus-lead.wav,
red-rocks-riff.wav). Each DI is cut to its first 15 s from the first note, as migrate_check does.
"""
import argparse, json, os, subprocess, sys, tempfile
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import migrate_check as M  # noqa: E402  (excerpt, lufs)
import perceptual  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REC = os.path.join(ROOT, "tests", "presets", "preset_effects.json")
DIS = ["the-puzzle-remains-lead", "shape-of-the-almost-rhythm", "shape-of-the-almost-chorus-lead", "red-rocks-riff"]
EFFECTS_OFF = {"chorus": 0, "echo": 0, "reverb": 0, "shimmer": 0, "swell": 0}
OFF = {"glass": 0, "clip": 0, "sag": 0, "drive": 0, "fuzz": 0}
TOL = 0.3


def presets(cli):
    return json.loads(subprocess.run([cli, "--presets"], capture_output=True, text=True, check=True).stdout)


def render(cli, di, out, d):
    r = subprocess.run(["nice", "-n", "5", cli, di, out] + [f"{k}={v:g}" for k, v in d.items()], capture_output=True, text=True,
                       env=dict(os.environ, RINDU_CLI_TAIL="0"))
    if r.returncode: sys.exit(f"render failed: {d}\n{r.stderr}")
    import soundfile as sf
    y, _ = sf.read(out, dtype="float64", always_2d=True); os.remove(out); return y


def measure(cli, dis_dir, names=None):
    work = tempfile.mkdtemp(prefix="preset_effects_"); out = {}
    xs = {di: M.excerpt(os.path.join(dis_dir, di + ".wav"), 15.0, work) for di in DIS}
    for p in presets(cli):
        if names and p["name"] not in names: continue
        kn = {k: float(v) for k, v in p["knobs"].items() if k != "output"}; kn.update(EFFECTS_OFF)
        used = [k for k in OFF if kn.get(k, 0) != OFF[k] and not (k == "fuzz" and kn.get("drive", 0) == 0)]
        if not used: continue
        out[p["name"]] = {}
        for di, (dx, x) in xs.items():
            def m(d):
                y = render(cli, dx, os.path.join(work, "r.wav"), d)[:len(x)]
                return M.lufs(y), perceptual.pdl_db(perceptual.rnonlin(x, y[:, 0]))
            L, P = m(kn); row = {}
            for k in used:
                L0, P0 = m(dict(kn, **{k: OFF[k]})); row[k] = {"loudness": round(L - L0, 3), "pdl": round(P - P0, 3)}
            out[p["name"]][di] = row
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("mode", choices=["check", "record"]); ap.add_argument("--cli", required=True)
    ap.add_argument("--dis", required=True); ap.add_argument("--preset", action="append"); a = ap.parse_args()
    got = measure(a.cli, a.dis, a.preset)
    if a.mode == "record":
        rec = json.load(open(REC)) if os.path.exists(REC) else {}
        rec.update(got); os.makedirs(os.path.dirname(REC), exist_ok=True); json.dump(rec, open(REC, "w"), indent=1, sort_keys=True)
        print(f"recorded {', '.join(got)} in {os.path.relpath(REC, ROOT)}"); return
    rec = json.load(open(REC)); fails = 0
    for name in sorted(set(rec) | set(got)):
        if name not in got or name not in rec:
            fails += 1; print(f"FAIL  {name}: {'no record' if name not in rec else 'no longer uses a knob with an off position, or is gone'}"); continue
        for di, row in got[name].items():
            for k, v in row.items():
                r = rec[name].get(di, {}).get(k)
                if r is None: fails += 1; print(f"FAIL  {name} {k} on {di}: no record"); continue
                dl, dp = v["loudness"] - r["loudness"], v["pdl"] - r["pdl"]; ok = abs(dl) <= TOL and abs(dp) <= TOL; fails += not ok
                print(f"{'pass' if ok else 'FAIL'}  {name} {k} on {di}: loudness {v['loudness']:+.2f} (recorded {r['loudness']:+.2f}), "
                      f"PDL {v['pdl']:+.2f} (recorded {r['pdl']:+.2f})")
    print(f"preset_effects: {fails} failed (tolerance {TOL} dB)"); sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
