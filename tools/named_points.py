#!/usr/bin/env python3
"""named_points: the brief's named sounds (tests/sanity/rindu.json gain_map points), against the values recorded when they were set.

A circuit change that moves what a knob does must re-read every named setting that uses it in the same change (the coordinator's
rule, 2026-12-16: the kMix restore of 2026-12-15 moved the power section's drive 3.8 dB and the brief's points, placed under the
old drive, read 12 % and 20 % where they were placed at 5 % and 10 %; nothing failed until a full suite batch). This makes it
mechanical and fast (about a minute): for every gain_map point, the suite's own stepped THD (spec gain_map_measure: 220 Hz,
H2-H5, cab on) at -36 and -18 dBFS, through the renderer, against tests/presets/named_points.json; the check passes when every
figure is within 0.3 dB of its record. The brief's target bands stay the suite's job; this guards the points themselves.

Beside the brief's points (written at Master 6.04 since 2026-12-16: the brief was placed while kMix was 0.18), the same Volume
points at the default (Master 7, the released amp's) are recorded too: records under the guard, not targets. `record --cli211`
also reads 2.1.1 at its own default with its Volume through the from211 map (the knob that opens as the 2.2 number) and prints the
two side by side (the coordinator's ruling: more than the brief's own 1 dB at any point is a migration question).

    python3 tools/named_points.py check  [--cli build/rindu_cli]     (ctest, and the release gate)
    python3 tools/named_points.py record [--cli build/rindu_cli] [--cli211 PATH]
                                                     (only when a point is placed or moved on purpose; say so in the commit)
"""
import argparse, json, os, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import amp_sanity as A  # noqa: E402  (Amp, stepped_thd: the brief's own measure)
import numpy as np  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = os.path.join(ROOT, "tests", "sanity", "rindu.json")
REC = os.path.join(ROOT, "tests", "presets", "named_points.json")
TOL = 0.3
LEVELS = (-36.0, -18.0)


def default_rows(spec):
    """the brief's Volume points (those that set Volume, or none: the default's 3) at the default Master 7, each knob set once"""
    rows, seen = [], set()
    for p in spec["gain_map"]["points"]:
        k = dict(p.get("knobs", {}))
        if any(a in k for a in ("drive", "fuzz")): continue
        k["master"] = 7; key = json.dumps(k, sort_keys=True)
        if key in seen: continue
        seen.add(key); rows.append((f"at the default: volume {k.get('volume', 3):g}" + ("".join(f", {a} {b:g}" for a, b in sorted(k.items()) if a not in ("volume", "master", "clip"))), k))
    return rows


def migrate_print(cli211_unused, cli, knobs211, tiny):
    import subprocess
    r = subprocess.run([cli, tiny, tiny + ".out.wav"] + [f"{a}={b}" for a, b in knobs211.items()] + ["--from211"], capture_output=True, text=True,
                       env=dict(os.environ, RINDU_CLI_TAIL="0"))
    line = [l for l in r.stderr.splitlines() if l.startswith("from211:")][0]
    return {a: float(b) for a, b in (t.split("=") for t in line.split()[1:])}


def inverse211(cli, want, tiny):
    """the 2.1.1 setting that opens as the 2.2 knobs in want (each named knob bisected through the renderer's own --from211, two
    rounds, since Bass and Body are solved together); 2.1.1's defaults for the rest"""
    u = {a: 5.0 for a in want}
    for _ in range(2):
        for a in want:
            lo, hi = 0.0, 10.0
            for _ in range(18):
                m = 0.5 * (lo + hi); got = migrate_print(None, cli, dict(u, **{a: m}), tiny)[a]
                if got < want[a]: lo = m
                else: hi = m
            u[a] = round(0.5 * (lo + hi), 4)
    return u


def thd211(cli211, knobs, lv):
    import subprocess, soundfile as sf, tempfile
    d = tempfile.mkdtemp(); t = np.arange(A.SR) / A.SR; i = os.path.join(d, "s.wav")
    sf.write(i, (10 ** (lv / 20) * np.sin(2 * np.pi * 220 * t)).astype(np.float32), A.SR, subtype="FLOAT")
    subprocess.run([cli211, i, i + ".o.wav"] + [f"{a}={b}" for a, b in knobs.items()], check=True, capture_output=True, env=dict(os.environ, RINDU_CLI_TAIL="0"))
    y, _ = sf.read(i + ".o.wav", always_2d=True); y = y[:A.SR, 0]; s = y[A.SR // 2:]; tt = t[A.SR // 2:]
    h = {k: 2 * np.hypot(np.mean(s * np.cos(2 * np.pi * 220 * k * tt)), np.mean(s * np.sin(2 * np.pi * 220 * k * tt))) for k in (1, 2, 3, 4, 5)}
    return A._pct_db(100 * float(np.sqrt(sum(v * v for k, v in h.items() if k > 1)) / h[1]))


def measure(cli):
    spec = json.load(open(SPEC)); amp = A.Amp(spec, cli); ms = spec.get("gain_map_measure", {})
    hr = tuple(ms.get("harmonics", (2, 5))); cab = ms.get("cab", True)
    pts = [(p["name"], p.get("knobs", {})) for p in spec["gain_map"]["points"]] + default_rows(spec)
    jobs = [(n, json.dumps(k, sort_keys=True), lv) for n, k in pts for lv in LEVELS]
    def run(j):
        return j, A._pct_db(A.stepped_thd(amp, json.loads(j[1]), j[2], harmonics=hr, cab=cab))
    with ThreadPoolExecutor(1) as p: res = dict(p.map(run, jobs))
    out = {}
    for (name, kn, lv), v in res.items():
        out.setdefault(f"{name} | {kn}", {})[f"{lv:g}"] = round(float(v), 3)
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("mode", choices=["check", "record"])
    ap.add_argument("--cli", default=os.path.join(ROOT, "build", "rindu_cli")); ap.add_argument("--cli211"); a = ap.parse_args()
    got = measure(a.cli)
    if a.mode == "record" and a.cli211:
        import soundfile as sf, tempfile
        tiny = os.path.join(tempfile.mkdtemp(), "tiny.wav"); sf.write(tiny, np.zeros(16, np.float32), A.SR, subtype="FLOAT")
        spec = json.load(open(SPEC)); base = dict(spec.get("base", {}))
        print("the default's rows, 2.2 against 2.1.1 at its default (its knobs through the from211 map), stepped THD (dB re 100 %), H2-H5:")
        for name, k in default_rows(spec):
            want = {a: float(b) for a, b in k.items() if a in ("volume", "treble", "bass", "body", "cut", "glass") and float(b) != float(base.get(a, -1))}
            want.setdefault("volume", float(k.get("volume", base.get("volume", 3))))
            u = inverse211(a.cli, want, tiny); u["master"] = 7
            row = got[f"{name} | {json.dumps(k, sort_keys=True)}"]
            r211 = {f"{lv:g}": round(thd211(a.cli211, u, lv), 3) for lv in LEVELS}
            print(f"  {name:48s} 2.1.1 {', '.join(f'{x} {y:g}' for x, y in u.items())}: " + "  ".join(
                f"{lv} dBFS 2.2 {row[lv]:7.2f} 2.1.1 {r211[lv]:7.2f} ({row[lv] - r211[lv]:+5.2f}){'  OVER 1 dB' if abs(row[lv] - r211[lv]) > 1 else ''}" for lv in r211))
    if a.mode == "record":
        os.makedirs(os.path.dirname(REC), exist_ok=True)
        json.dump({"_note": "tools/named_points.py record: the brief's points' stepped THD (dB re 100 %), H2-H5, cab on, at -36 / -18 dBFS",
                   "points": got}, open(REC, "w"), indent=1, sort_keys=True)
        print(f"recorded {len(got)} points in {os.path.relpath(REC, ROOT)}"); return 0
    rec = json.load(open(REC))["points"]; fails = 0
    for k in sorted(set(rec) | set(got)):
        if k not in got: print(f"  FAIL  {k}: recorded but no longer in the spec (a point removed or its knobs changed: record on purpose)"); fails += 1; continue
        if k not in rec: print(f"  FAIL  {k}: in the spec but not recorded (a new or moved point: record on purpose)"); fails += 1; continue
        for lv, v in got[k].items():
            d = v - rec[k][lv]; ok = abs(d) <= TOL; fails += not ok
            print(f"  {'pass' if ok else 'FAIL'}  {k} at {lv} dBFS: {v:7.2f} dB, recorded {rec[k][lv]:7.2f} ({d:+.2f}, limit {TOL})")
    print("named points: " + ("all within 0.3 dB of their record" if not fails else f"{fails} FAILED")); return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
