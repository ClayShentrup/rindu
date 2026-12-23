#!/usr/bin/env python3
"""knob_table: the per-knob effect table from an amp_sanity report (--json), for the release gate's artifact (2026-12-01).

    knob_table.py report.json [-o knob_table]   writes knob_table.md and knob_table.csv

One row per knob and context: each quarter's (or half's, for a character Clip judged by halves) effect as the quarters check
measured it: shape / THD / attack-or-decay in dB (and LU for a level knob), the row's status, and any dead quarter. The rows come
straight from the report's quarters, switch_dead and clip_character rows; nothing is re-measured. A report with no quarters rows
is an error (exit 1), never an empty table."""
import json, re, sys, csv, os

def rows(report):
    out = []
    for r in report["results"]:
        t, case, st, d = r["test"], r["case"], r["status"], r["detail"]
        if t not in ("quarters", "switch_dead"): continue
        m = re.match(r"(.+?) \((.+)\)$", case)
        knob, ctx = (m.group(1), m.group(2)) if m else (case, "")
        q = re.search(r"by quarter \(dB\): (.+?)(?:; | \(extra|$)", d)
        cells = [c.strip() for c in q.group(1).split(", ")] if q else []
        if not cells and "skipped" in d:
            cells = ["skipped: " + d.split("skipped: ", 1)[1].split(";")[0].split("(")[0].strip()]
        elif not cells:   # a character Clip: the difference R over 0-10 (by halves) and per half, as the row lists them
            h = re.findall(r"R ([0-9.]+)", d); lab = ["0-10", "0-5", "5-10"] if len(h) == 3 else [f"part {i + 1}" for i in range(len(h))]
            cells = [f"{a}: R {x}" for a, x in zip(lab, h)]
        dead = re.search(r"dead(?: after the switch)?: ([^;]+)", d); half = re.findall(r"((?:PDL|in-band shape|soft THD|sustain) by half [0-9]+%/[0-9]+% of [0-9.]+)", d)
        bun = re.findall(r"(bunched: [^;]+)", d); att = re.search(r"att to 0.5 dB of max \(ms\): ([0-9/]+)", d)
        out.append({"check": t, "knob": knob, "context": ctx, "status": st, "segments": cells, "dead": "; ".join(([dead.group(1).strip()] if dead else []) + bun),
                    "halves": "; ".join(half), "att_ms": att.group(1) if att else "",
                    "detail": d if not cells else ""})
    return out

def main():
    if len(sys.argv) < 2: print(__doc__); sys.exit(2)
    rep = json.load(open(sys.argv[1])); base = sys.argv[sys.argv.index("-o") + 1] if "-o" in sys.argv else "knob_table"
    rs = rows(rep)
    if not any(r["check"] == "quarters" for r in rs):
        print(f"{sys.argv[1]}: no quarters rows: the report is not a tier that measures every knob"); sys.exit(1)
    with open(base + ".csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["check", "knob", "context", "status", "q1", "q2", "q3", "q4", "halves", "att_ms", "dead or bunched", "detail"])
        for r in rs: w.writerow([r["check"], r["knob"], r["context"], r["status"]] + (r["segments"] + [""] * 4)[:4] + [r["halves"], r["att_ms"], r["dead"], r["detail"]])
    with open(base + ".md", "w") as f:
        f.write(f"# {rep.get('amp', '')}: per-knob effect by quarter (tier {rep.get('tier', '')})\n\n")
        f.write("Each cell: in-band shape / THD (soft, medium or hard, the largest) / attack-or-decay / PDL in dB (/ LU for a level knob), "
                "or the difference R for a character Clip. Floors: shape 1, THD 2, attack 1, PDL 1 dB, level 1 LU (or the spec's quarter_floors). "
                "Halves: the share of the knob's main measure in 0-5 / 5-10 (at most 60 % where it moves 2 dB or more). att: the held chord's "
                "time to within 0.5 dB of its maximum, at 0 / 2.5 / 5 / 7.5 / 10.\n\n")
        f.write("| knob | context | status | 0-2.5 | 2.5-5 | 5-7.5 | 7.5-10 | halves | att ms | dead or bunched |\n|---|---|---|---|---|---|---|---|---|---|\n")
        for r in sorted([r for r in rs if r["check"] == "quarters"], key=lambda r: (r["knob"], r["context"])):
            c = (r["segments"] + [""] * 4)[:4]
            f.write(f"| {r['knob']} | {r['context']} | {r['status']} | " + " | ".join(c) + f" | {r['halves']} | {r['att_ms']} | {r['dead']} |\n")
        sd = [r for r in rs if r["check"] == "switch_dead"]
        if sd:
            f.write("\n## After each switch (switch_dead)\n\n| knob and stretch | context | status | dead |\n|---|---|---|---|\n")
            for r in sd: f.write(f"| {r['knob']} | {r['context']} | {r['status']} | {r['dead']} |\n")
    print(f"wrote {base}.md and {base}.csv: {sum(r['check'] == 'quarters' for r in rs)} knob x context rows")

if __name__ == "__main__":
    main()
