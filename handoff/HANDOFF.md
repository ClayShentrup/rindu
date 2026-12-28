# Rindu: handoff (2026-12-27)

For someone new to this, on a machine that is not the original Mac. "REPO" is a clone of github.com/ClayShentrup/rindu on branch **handoff/2.3.0** (source as of commit c6a19d1; the notes also call it wip-2.3.0). Every other path is inside this pack, the folder `handoff/`.

## What it is
A guitar-amp plug-in (JUCE: VST3, AU, CLAP; also a web player) that simulates a real circuit part by part: J201 transistors, an LM3886 class AB power amp, and a pedal in front (Drive, Fuzz, Level). The same circuit exists as ngspice netlists (REPO/hardware/spice), and plug-in and netlist must agree. Released: 2.2.1. Someone should be able to build it from the parts list, so every change to the sound is a change to ordinary parts: no controller, no digital pots, no hidden compensation in the plug-in.

## Goal: release 2.3.0
In 2.2.1 a harder pick can come out QUIETER. The rule for a setting, over -12..+12 dB of picking in 2 dB steps:
- the loudness (ISO 532-1, 80 and 100 dB SPL) may fall at most **.7 phon** in each window after the onset (0-20 ms, 20-100 ms, the rest), at every speaker output;
- a fall in level of more than .3 dB must also be at most .15 dB beyond the same amp with its slow capacitors held still (needs the study engine, study/engine; the rows below were read for the first part only unless they say otherwise);
- both banks count: 16 picks and 12 synthetic ones. Nothing has passed on one of them.

## Words
"New" = the 2.3.0 circuit. V M G T B C = Volume, Master, Glass, Treble, Bass, Clip. "Pedal map" = Drive 10, Fuzz as said, Level 5, into Master, Glass, Treble and Bass at 10. "Turned" = the same picks times -1. **Treble numbers changed**: new 10 is old 6.78, new 7 is old 5. In the result tables, rows marked R (new circuit, study engine) and 221 use OLD numbers; rows marked Z (the wip-2.3.0 source) use NEW ones.

## Decided (reopen only with a reason)
- Op-amp buffers at the overdrive's two gates; the Top Boost gate's current modeled in the plug-in.
- 47n/100k ahead of the phase inverter and on Glass's return; 4.7u into the LM3886; Clip's strings .22u; Clip-in 4.7n. Milder values were tried and fail elsewhere (results/vals.txt).
- Treble: 49.9k at the pot's top lug and a 50k pot on its own law. Old 5 is new 7, the identical network. A 2.2 session or preset is converted once on loading; above old 6.78 it opens at 10. The price: at full Treble the top is 5 to 7 dB lower above 6 kHz than 2.2.1's 10 (results/treb68.txt).
- Treble's pot is made to order: measure it end to end before soldering, use only 90 to 110 %.
- Glass's pickoff 127R beside a 10k trimmer, 390n + 10R. Top Boost trimmer 680R + 20k, set to 15.95 V at the drain. Filters on the amp's and the pedal's supplies.
- The .7 phon limit stays. Volume's and Clip's tops stay. Level tip for players and the notes: "With the amp all the way up and Fuzz all the way up, keep Clip at 5 or lower and turn the pedal's Level down to about 2."
- A pedal-map row over .7 may be listed as "known" if it is no more than .03 worse than 2.2.1 at the same treble; it still prints FAIL, with the word "known", and the notes say where.
- The public page tells builders not to build until 2.3.0 is out; the 2.3.0 release removes that note once the Glass loop meets its limits in the final netlist.

## Proven
| What | Where | Commit |
|---|---|---|
| Buffered overdrive gates; Top Boost gate current; a gate for op-amp loops | branch fix-hard-picks | 21b08f8, 7932f07, 61480cc |
| Conversion of 2.1 and 2.2 knob values: tests/migrate_tests "all passed" | results/migt.txt | c6a19d1 |
| Netlist = engine at the speaker within .02 dB: 3 amp settings; at the pedal's output within .04 dB: 1 pedal setting (Drive 5) | results/null1.txt; the pedal row was read again on the commit | source of c6a19d1 |
| Amp alone turned up, Bass 0: every setting passes, turned picks too; worst -.58 | results/am7.txt, turn1.txt | study engine |
| The study's figures hold for the wip-2.3.0 source: 9 pedal-map cells within .02 phon | results/zrun.txt | source of c6a19d1 |
| Presets' amps on the new source: Swell and Cathedral, Tape and Embers pass both banks | results/zpre.txt | source of c6a19d1 |
| Treble knob: default halves 49/51 %, worst half 59.9 %, smallest quarter 1.15 dB | results/trk.txt | study engine |

## NOT proven, not done
- Netlist against engine: 5 amp settings and 3 pedal settings (netlist/null.sh).
- tests/state_tests.cpp was edited (2.2 sessions) and never compiled.
- Goldens (tests/golden), references, the web build (docs/play) and the samples are still the OLD circuit's. The sanity suite, the onset ladder and the release gate have not been run on the new source. Expect failures until the goldens are regenerated on purpose.
- Glass's loop margins were read on the study netlist, not on the final one (study/glw.py; REPO/hardware/verify/op_margin.py covers the op-amp loops).
- **The amp up with Treble 0 (the fault 2.3.0 is mainly for) was read with TWO picks only** (A2 medium, E4 hard, all outputs; results/f12.txt): the new circuit fails 3 of 7 settings (-.88, -1.68, -1.97 phon), 2.2.1 fails all 7 (down to -6.81). The full banks are owed before anything is claimed.
- README, hardware/README, the parts list and the release notes still describe 2.2.1.

## The five rows that got worse
Fuzz 10 pedal map at the new top, phon, against 2.2.1 at the same treble. "From" = the pick's peak voltage where a fall first passes .7.

| Setting | New | 2.2.1 | Worse by | From, new / 2.2.1 |
|---|---|---|---|---|
| V8 C5 | -.99 | -.85 | .14 | .25 V / 1.30 V |
| V6 C5 | -.79 | -.69 (passed) | .10 | 3.37 V / none |
| V5 C10 | -.92 | -.82 | .10 | 1.30 V / 1.64 V |
| V6 C0, synthetic bank | -.75 | -.69 (passed) | .06 | 3.18 V / none |
| V10 C10 | -1.22 | -1.18 | .04 | .23 V / .23 V |

Also, read with turned picks: V8 C5 -.94 against -.65, V10 C5 -.86 against -.65. The other way: with Fuzz 0 turned picks fall 1.98 to 2.34 phon in 2.2.1 and .39 to .71 in the new circuit; V10 C0 and C5 with Fuzz 10 are .03 to .04 better unturned. V5 C0, V5 C5 and all of V4 pass both ways. (results/map68.txt, map68g.txt, turn2.txt, turn3.txt)

**RULED (previous coordinator, 2026-12-27): accepted as "known", on two conditions.** (1) The full banks confirm that the amp up with Treble 0 is no worse than 2.2.1 anywhere; that is the gain this price is paid for, and only two picks have been read. (2) The release notes name V8 C5 and give the Level tip. If (1) fails, the ruling is void. The builder's reasons: **accept and go on.** The cost comes from the new corner ahead of the inverter and the Clip capacitors (about .07 and .04 each). Those cure the amp's own faults, which cost up to 5 phon and happen without a pedal. No milder value brings the rows within .03; only taking both out does. The rows need the amp and Fuzz nearly all the way up. Be plain about V8 C5: there the fall now starts at a normal pick (.25 V), so the notes must name it with the Level tip. It is a real exception to the .03 rule, which is why it needed a ruling.

## Next three steps
1. Build, run netlist/null.sh for all settings, compile and run state_tests (ctest).
2. Read Treble 0 / Bass 0 to 3 with the full banks (picks/), the other presets, and the cut rows below. Then regenerate goldens and references, the web build and samples; run the sanity suite and tools/release_gate.sh.
3. Texts: README and hardware/README (say what was wrong before: earlier build files lacked the supply filters and the pedal's, which costs hiss), parts list, release notes with exact figures and both presets named (Swell and Cathedral, Tape and Embers; study/LOG.md says what). Then the release. Run the onset ladder only after asking: its pedal rows and limits were ruled on one by one (study/LOG.md).

## Runs cut on 2026-12-27, and how to repeat them
None is needed to decide the open question. With picks/picks.py (below), add --synthetic for the second bank:
- V10 M5 G5 T10 B0 "drive=0 fuzz=0": the synthetic bank and turned; V6.5 M6 G10 T10 B0 and V6.5 M5 G10 T10 B0, both banks. (The study engine already passed all of these.)
- Presets, both banks: Honey and Fuzz, Kintsugi Station (the default), Underwater Glass, Bare Chime (knobs in REPO/source/Presets.h; study/zpre.sh has them ready).
- Two older paused jobs, ended: one compared other amps (not Rindu), one a Clip capacitor value since dropped.

## Setting up plain Linux
The original work was done on macOS arm64 (Apple clang 21, Python 3.10). **Nothing here has been run on Linux yet**; REPO's CI builds macOS and Windows only. Expect small build fixes and last-digit differences.
1. `git clone --recurse-submodules -b handoff/2.3.0 https://github.com/ClayShentrup/rindu`.
2. Ubuntu packages: build-essential clang cmake git python3-venv libsndfile1, and for the plug-in and state_tests JUCE's own list for Linux (REPO/JUCE/docs/Linux Dependencies.md). Use clang first; any C++20 compiler should do.
3. ngspice **47** was used. Older packaged versions are untried: if one gives other figures than results/null1.txt, build 47 from source.
4. Python: `pip install numpy==2.2.6 scipy==1.14.1 soundfile==0.14.0 pyloudnorm mosqito==1.2.1` in a venv (Python 3.10 was used). soundfile must read Opus (libsndfile 1.1 or newer).
5. Web build: Emscripten 7.0.1 (what CI uses), tools/build_web.sh; Node for tools/web_parity.mjs.

Commands:
```
# renderer (also: rindu_cli --from22 / --from211 to read old knob numbers)
clang++ -O3 -DNDEBUG -std=gnu++20 -include cstring -include cstdlib REPO/tools/rindu_cli.cpp -o rindu_cli
# conversion tests (from REPO, 2 minutes)
clang++ -O3 -std=gnu++20 -include cstring -include cstdlib -I. tests/migrate_tests.cpp -o migrate_tests && ./migrate_tests
# netlist against engine; ONLY="drive=5" for one setting
PYTHON=python3 bash netlist/null.sh REPO
# hard picks: build the tool against any version of the source
clang++ -O3 -DNDEBUG -std=gnu++20 -include cstring -include cstdlib -I REPO picks/pk.cpp -o pk_new
python3 picks/picks.py --repo REPO --bin ./pk_new --knobs "volume=8 master=10 glass=10 treble=10 bass=10 fuzz=10 clip=5"
```
For 2.2.1, check out tag v2.2.1 next to it (a branch of that name exists too: use refs/tags/v2.2.1), build pk_221 from it, and give it OLD Treble numbers (treble=6.781).

The pick tool was tried from this pack on the Mac, using only REPO and the pack (no private folders): V8 C5 new -.97 and 2.2.1 -.85, V6 C0 synthetic -.74, against -.98, -.85 and -.74 in the tables. The published recordings are Opus, so recorded picks can differ by a few hundredths, and the "from" voltage by a step (.31 V here, .25 V in the table). One of those three runs takes 3 to 5 minutes.

**What can't be done on Linux:** the AU and the Mac installer, the Windows build, signing (CI makes the Mac and Windows builds); listening, which only the owner can do; REAPER. tools/amp_sanity.py looks for the four full recordings as WAV in a folder on the Mac: decode REPO/docs/play/recordings/*.opus to WAV, set ALIAS_MUSIC_DIS to them in your copy, and expect its measured references to be refused as "another stimulus". tools/release_gate.sh wants the same WAVs (RINDU_DIS) and a renderer built at v2.1.1 (RINDU_CLI211).

## In this pack
- picks/: the hard-pick reading, self-contained (cuts its picks from REPO's published recordings; outputs.npy = the three speaker filters).
- netlist/null.sh. results/: the tables named above; results/older/: every earlier table, as referred to in the log.
- study/: scripts as they were, NOT ported (they expect ~/rindu-work/r29, ~/rindu-222 and a Mac Python). Useful to read: glw.py, gltrim.py (Glass loop), tbtrim.py, supply2.py, ampnoise.py, trk.py, trlaw.py, held.py. study/engine: the engine with study switches (rule's second part: switches X57 to X59, X78).
- study/LOG.md: the full log, oldest first below its opening block; the newest entries are at the end. Where it and this file differ, this file is right.

## Only on the owner's Mac
- ~/rindu-work/r29 (7.4 GB): study engines, cached renders, about 200 more scripts. Superseded or rebuildable.
- The four recordings as WAV: the repo has them as Opus at full length, and only those are published.
- The other amps' folders and renderers, used in side comparisons; not needed for 2.3.0.
- Speaker data sheets: linked, never copied (20 kHz impedance per 8 ohm in brackets):
  Eminence Legend 1258 (57) https://r2.gear4music.com/media/40/408227/download_408227.pdf, Texas Heat (55) https://r2.gear4music.com/media/42/426020/download_426020.pdf,
  Cannabis Rex (54) https://www.fullcompass.com/common/files/22129-CANNABISREXSpecSheet.pdf, Celestion G12H(55) (41) https://celestion.com/wp-content/uploads/2019/10/141.pdf.
