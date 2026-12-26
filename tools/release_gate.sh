#!/bin/bash
# release_gate.sh: the local gates a Rindu release must pass, all of them, every time (none can be skipped by forgetting it).
#
#   RINDU_CLI211=/path/to/rindu_cli-at-v2.1.1 RINDU_DIS=/path/to/the/guitar/DIs tools/release_gate.sh
#
# RINDU_CLI211: tools/rindu_cli.cpp built at tag v2.1.1 (for the 2.1 session checks). RINDU_DIS: a folder holding the real guitar
# DIs (the-puzzle-remains-lead.wav, shape-of-the-almost-rhythm.wav; the suite finds its own four). Expects build/ built with the
# rindu_cli, rindu_cli_ref32 and test targets (cmake, as CI does). Runs, in turn, and reports each:
#   1. ctest (the unit tests and goldens)
#   2. the sanity suite's full tier, strict, against the 32x engine
#   3. the onset ladder at its four settings (the pedal out at every one: the item-4 ruling, 2026-12-15)
#   4. the pedal-on ladder over its region, against the pedal-fed captures (pedal_ladder.py; the gate until the suite has one)
#   5. the pedal ladder's region holds, by name, the pedal-on setting the onset ladder gave up (pedal_ladder.py --covers-onset)
#   6. the brief's named points against their record (named_points.py; 0.3 dB: a change that moves one fails here at once)
#   7. every shipped preset's knob effects against their record (preset_effects.py; 0.3 dB)
#   8. migrate_check all: every mode for a 2.1 session (session, volume, master, glass, clipsag, tone, fx, random), four DIs, one invocation so
#      no mode is left out; its last line (modes run of total, each knob's worst cell against its limit) is the result to quote
#   9. the plug-in against the netlist on hard picks into the amp turned up (hardware/verify/pick_level.py; 0.3 dB; needs ngspice
#      and hardware/verify/plugin_nodes built from this tree)
#  10. every op-amp stage's loop: 45 degrees and 20 dB at 10 kHz (hardware/verify/op_margin.py), after its own self-test
# and, as a hardware check that does not gate the plug-in but is reported in the summary every time (so it can't rot), the
# op-amp audit (hardware/verify/opaudit.py, through rindu_cli_optrack): every op-amp position against its part on its rails,
# the swing check (hardware/verify/swing_check.py: the modeled op-amp limits at the rails' tolerance bottom) and the netlists'
# wiring against its record (hardware/spice/topology.py), and the DC on the pedal's Fuzz and Level pots (hardware/verify/leveldc.py).
# Exit status 1 if any gate failed.
set -u
cd "$(dirname "$0")/.."
: "${RINDU_CLI211:?set RINDU_CLI211 to the renderer built at v2.1.1}"; : "${RINDU_DIS:?set RINDU_DIS to the folder of guitar DIs}"
PY=${PYTHON:-python3}; fails=(); ran=(); TOTAL=10   # TOTAL: the gates below; the summary says how many of them ran
gate() { local name=$1; shift; ran+=("$name"); echo "=== $name"; if "$@"; then echo "=== $name: passed"; else echo "=== $name: FAILED"; fails+=("$name"); fi; }
gate "ctest" ctest --test-dir build --output-on-failure
gate "sanity suite (full, strict)" "$PY" tools/amp_sanity.py tests/sanity/rindu.json --cli build/rindu_cli --cli32 build/rindu_cli_ref32 --tier full --strict
gate "onset ladder" "$PY" tools/onset_ladder.py --cli build/rindu_cli
gate "pedal-on ladder" "$PY" tools/pedal_ladder.py --cli build/rindu_cli
gate "the onset ladder's pedal-on setting is a pedal-ladder cell" "$PY" tools/pedal_ladder.py --covers-onset
gate "named points (the brief's, against their record)" "$PY" tools/named_points.py check --cli build/rindu_cli
gate "preset effects (every shipped preset's knobs, against their record)" "$PY" tools/preset_effects.py check --cli build/rindu_cli --dis "$RINDU_DIS"
gate "2.1 sessions (session, volume, master, glass, clipsag, tone, fx, random)" "$PY" tools/migrate_check.py all --cli211 "$RINDU_CLI211" --cli build/rindu_cli \
    --di "$RINDU_DIS/the-puzzle-remains-lead.wav" --di "$RINDU_DIS/shape-of-the-almost-rhythm.wav" \
    --di "$RINDU_DIS/shape-of-the-almost-chorus-lead.wav" --di "$RINDU_DIS/red-rocks-riff.wav" --jobs "${MIGRATE_JOBS:-2}"
gate "hard picks against the netlist" "$PY" hardware/verify/pick_level.py
gate "op-amp loops" bash -c '"$0" hardware/verify/op_margin.py --selftest && "$0" hardware/verify/op_margin.py' "$PY"
echo "=== hardware checks: the netlists' wiring, the op-amp audit, the rails' tolerance on the modeled swings"
hw1=$("$PY" hardware/verify/verify_rindu.py --topology 2>&1 | tail -1; "$PY" hardware/verify/verify_drive.py --topology 2>&1 | tail -1)
hw2=$("$PY" hardware/verify/opaudit.py --cli build/rindu_cli_optrack --di "$RINDU_DIS/the-puzzle-remains-lead.wav" | tee /dev/stderr | tail -1)
hw3=$("$PY" hardware/verify/swing_check.py --dis "$RINDU_DIS" | tee /dev/stderr | tail -1)
hw4=$("$PY" hardware/verify/leveldc.py | tee /dev/stderr | tail -1)
echo "hardware checks (not gates):"; printf '  %s\n' "${hw1:-the wiring check did not run}" "${hw2:-the op-amp audit did not run}" "${hw3:-the swing check did not run}" "${hw4:-the DC check on the pedal pots did not run}"
echo "release gate: ran ${#ran[@]} of $TOTAL steps ($(IFS=,; echo "${ran[*]}" | sed 's/,/, /g'))"
if [ ${#ran[@]} -ne $TOTAL ]; then echo "release gate: FAILED: only ${#ran[@]} of $TOTAL steps ran"; exit 1; fi
if [ ${#fails[@]} -eq 0 ]; then echo "release gate: all $TOTAL passed"; exit 0; fi
echo "release gate: FAILED: ${fails[*]}"; exit 1
