# Rindu hardware

Rindu is designed as a circuit you could build. The plug-in ([`source/dsp/Rindu.h`](../source/dsp/Rindu.h)) simulates this netlist sample by sample, using the vendor J201 model solved by [`JfetKit.h`](../source/dsp/JfetKit.h). This folder holds the netlist, the searches that chose each stage's values, and the script that checks the plug-in against ngspice.

## The schematic

The signal runs from left to right. The valve stage that each JFET stage replaces is in brackets.

1. **Input.** A 0.168 pad into a J201 common-source stage: 22k drain, 100R source bypassed by 470u, 24 V. [The bright channel's first 12AX7 triode.]
2. **Volume.** A buffer (×1.066), then 5.1k, then 5n into a 47k log pot with 1n across its top. [500p into 470k log, scaled ÷10.] The wiper drives the next gate directly, so when that gate conducts, it loads the wiper, as a valve grid does.
3. **Top Boost stage.** A J201 with an 82k drain and 3.3k source bypassed by 10u, DC-coupled into a J201 source follower (100k). [The Top Boost gain triode and cathode follower.]
4. **Clip.** A TL072 buffer, then 1u and 22k to a node with red LEDs to ground (two one way, one the other) in series with a 100k reverse-log pot. At 0 the string is switched out. The buffer is needed because a J201 follower can only pull down through its 100k, so it cannot sink the LED current.
5. **Tone stack.** A buffer, then the Top Boost treble/bass stack scaled ÷10: 100R source, 500p, a 100k log treble pot, a 100k log bass pot, two 220n caps, a 10k slope resistor, and a 40k load. **Body** is the stack's middle resistor (330R plus a 10k audio pot).
6. **Master.** A 100k log pot, then a 0.395 divider, then 0.53u into the first gate of the phase inverter, with 100k to the 4 V bias.
7. **Phase inverter.** A J201 long-tailed pair: 47k drains, 47R per side, 47k tail, gates at 4 V. [The AC30's long-tailed pair.]
8. **Cut.** A TL072 gain stage on each side, then 22k per side into a 100k pot plus 16.9n across the two sides (rc runs from 1k to 101k).
9. **Power pair.** On each side, 4.7k then 0.39u into a gate, with a 100k leak to 4 V. The pair itself is a J201 pair with 4.7k drains, 1k per side and a 6.8k tail. Across its drains is a limiter: four J201 gate junctions in series each way, through 4.7k. The degenerated pair gives a straight middle, and the limiter gives the soft knee. [Four EL84s in push-pull.]
10. **Power amp.** An LM3886 per speaker, in current drive (about 70 Ω equivalent output impedance), on ±35 V rails.
11. **Glass.** Global feedback from the speaker, through 91k plus a 1M reverse-audio pot, into 4.7k ‖ 10n at the phase inverter's second gate.

**The effects.** In hardware, the chorus (an MN3004 bucket brigade with a triangle LFO, dry on the left speaker and wet on the right) and the swell (an envelope follower opening a JFET attenuator) are analog. The two echoes and the hall run on a DSP chip.

## Parts

| Part | Count | Where |
|---|---|---|
| J201 N-channel JFET | 7 | V1, Top Boost stage, follower, phase-inverter pair (2), power pair (2) |
| J201 used as a gate-junction diode | 8 | the power-stage limiter, four each way |
| TL072 dual op-amp | 4 | the volume, Clip and stack buffers, the two phase-inverter gain stages, the two Cut buffers |
| Red LED | 3 | Clip (two one way, one the other) |
| LM3886 | 2 | one per speaker |
| Pots | 8 | Volume 47k log, Treble 100k log, Bass 100k log, Body 10k audio, Clip 100k reverse-log, Master 100k log, Cut 100k, Glass 1M reverse-audio |
| Supplies | | 24 V and 4 V bias for the JFETs; ±35 V for the LM3886s |

The other resistors and capacitors are the values given in the schematic above. Every pot except Glass is 100k or less, so a production amp could recall presets with digital pots. Glass's network can be scaled by ten (9.1k plus a 100k pot, into 470R ‖ 100n) with the same response, and that is the next change.

## How the stages were chosen

Each stage is the J201 circuit whose DC transfer curve best matches the valve stage it replaces. The search swept the resistor values in ngspice (or in the same vendor J201 equations, for the larger searches) and fitted an input scale and an output scale. The error is RMS over the stage's whole input range, as a share of its output swing.

| Stage | Search | Result | Shape error |
|---|---|---|---|
| V1 | [`match_stages.py`](spice/match_stages.py) | [`stage_matches_24V.json`](spice/stage_matches_24V.json) | 0.92% |
| Top Boost gain stage | [`match_stages.py`](spice/match_stages.py) | [`stage_matches_24V.json`](spice/stage_matches_24V.json) | 1.18% |
| Phase inverter | [`match_ltp2.py`](spice/match_ltp2.py) | [`pair_matches_ltp2.json`](spice/pair_matches_ltp2.json) | 0.68% |
| Four EL84s, push-pull | [`match_pp4.py`](spice/match_pp4.py) | [`pair_matches_pp4.json`](spice/pair_matches_pp4.json) | 0.80% shape, 3.1% middle slope |

The other `match_*.py` scripts and `pair_matches*.json` files are earlier rounds of the search, kept as the record. `stage_matches_18V.json` is the same search at 18 V.

The valve curves come from the valve engine of Kintsugi 1.x (Koren 12AX7, Munro EL84). That engine is kept here as [`valve_reference.h`](spice/valve_reference.h). [`valve_curves.cpp`](spice/valve_curves.cpp) writes `ltp_valve.txt` and `pp_valve.txt` from it, and the match scripts read them. [`jfet_check.cpp`](spice/jfet_check.cpp) checks the C++ J201 equations against ngspice.

## Running the verification

You need [ngspice](https://ngspice.sourceforge.io/) with XSPICE code models (`brew install ngspice` on a Mac), Python 3 with numpy, and a C++20 compiler.

```
cd hardware/verify
clang++ -std=c++20 -O3 plugin_nodes.cpp -o plugin_nodes
python3 verify_rindu.py volume=3
python3 verify_rindu.py volume=5 clip=6
python3 verify_rindu.py volume=8 master=9
python3 verify_rindu.py volume=10 treble=10 bass=10 body=10 master=10 clip=10
```

Each run feeds 440 Hz tone bursts (-40, -22, -10 and -4 dBFS) through ngspice running [`spice/rindu.cir.tmpl`](spice/rindu.cir.tmpl), and through the plug-in's circuit at its internal 384 kHz rate. It then prints the residual at seven nodes: the V1 drain, the follower, the Clip node, the stack output, both phase-inverter drains, and the power pair across its limiter. Glass is at 0, because the speaker stage isn't in the netlist.

| Setting | Residual across the seven nodes |
|---|---|
| volume 3 | -40 to -47 dB |
| volume 5, clip 6 | -42 to -51 dB |
| volume 8, master 9 | -26 to -34 dB |
| everything on 10, clip 10 | -17 to -32 dB |

Everything on 10 is the loosest. With every stage clipping at once, small timing differences between the two solvers add up. The plug-in is close there, not exact.

The netlist uses ideal voltage sources for the op-amp buffers and gain stages. It is solved with `.options method=gear reltol=1e-4 abstol=1e-11 vntol=1e-6 gmin=1e-12 rshunt=1e12`, and reads its input through the XSPICE `filesource` model. ngspice lowercases file paths, so the script runs it from a temporary folder with relative names.
