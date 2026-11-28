# Rindu hardware

Rindu is designed as a circuit you could build. The plug-in ([`source/dsp/Rindu.h`](../source/dsp/Rindu.h)) simulates this netlist sample by sample, using the vendor J201 model solved by [`JfetKit.h`](../source/dsp/JfetKit.h). This folder holds the netlist, the searches that chose each stage's values, and the script that checks the plug-in against ngspice.

## The schematic

The signal runs from left to right. The valve stage that each JFET stage replaces is in brackets.

1. **Input.** A 0.168 pad into a J201 common-source stage: 22k drain, 100R source bypassed by 470u, 24 V. [The bright channel's first 12AX7 triode.]
2. **Volume.** A buffer (×1.066), then 5.1k, then 5n into a 47k log pot with 1n across its top. [500p into 470k log, scaled ÷10.] The wiper drives the next gate directly, so when that gate conducts, it loads the wiper, as a valve grid does.
3. **Top Boost stage.** A J201 with an 82k drain and 3.3k source bypassed by 10u, DC-coupled into a J201 source follower (100k). [The Top Boost gain triode and cathode follower.]
4. **Clip.** A TL072 buffer, then 1u and 22k to a node with red LEDs to ground (two one way, one the other) in series with a 100k reverse-log pot. At 0 the string is switched out. The buffer is needed because a J201 follower can only pull down through its 100k, so it cannot sink the LED current.
5. **Tone stack.** A buffer, then the Top Boost treble/bass stack scaled ÷10: 100R source, 500p, a 100k log treble pot, a 100k log bass pot, two 220n caps, a 10k slope resistor, and a 40k load. **Body** is the stack's middle resistor (330R plus a 10k audio pot).
6. **Master.** A 100k pot with a custom law (the usual 10% log law from 7 up; below 7, an even 5 dB per number, fading to off at 0; in a production run the digital pot follows it), then a 0.28 divider (0.395 in v2.0), then 0.53u into the first gate of the phase inverter, with 100k to the 4 V bias.
7. **Phase inverter.** A J201 long-tailed pair: 47k drains, 47R per side, 47k tail, gates at 4 V. [The AC30's long-tailed pair.]
8. **Cut.** A TL072 stage on each side that attenuates by 0.6 (it gained 2.14 in v2.0, which drove the power pair ten times past its knee, so even soft picking was torn), then 22k per side into a 100k pot plus 16.9n across the two sides (rc runs from 1k to 101k).
9. **Power pair.** On each side, the TL072 output (referenced to the pair's bias), 4.7k, then 0.39u into a gate, with a 100k leak to the pair's bias (4 V at rest; see Sag). The pair itself is a J201 pair with 4.7k drains, 1k per side and a 6.8k tail. Across its drains is a limiter: four J201 gate junctions in series each way, through 4.7k. The degenerated pair gives a straight middle, and the limiter gives the soft knee. [Four EL84s in push-pull.]
10. **Power amp.** An LM3886 per speaker, in current drive (about 70 Ω equivalent output impedance, sensed by a 0.1 Ω resistor in the speaker's return), on ±35 V rails. Its input is padded by 0.15 (−16.5 dB, v2.1), so the power pair's full swing stays inside the rails even at the speaker's resonance, where the impedance rises to 42 Ω and current drive raises the voltage with it. In v2.0 the rails clipped the peaks of every setting, and at the hot settings by up to 14 dB. The price is about 2 W at the speaker's nominal 8 Ω; the rest of the swing is headroom for the resonance.
11. **Glass.** Global feedback from the speaker, through 9.1k plus a 100k reverse-audio pot, into 470R ‖ 100n, buffered into the phase inverter's second gate. This is v2.0's 91k + 1M into 4.7k ‖ 10n scaled by ten (the same divider and the same pole; the goldens matched it to −152 dB). The pickoff has the 16.5 dB that the LM3886's input lost, and makes up for the gentler Cut stage, so the loop gain is v2.0's.
12. **Sag.** The power pair runs on its own 24 V rail: an LM317 from the +35 V rail, with R1 249R (output to adjust) and R2 4.53k ‖ 1u (adjust to ground). R1 carries a fixed current, so the adjust node is simply R2 ‖ 1u (4.5 ms). The current-drive sense resistor feeds a precision full-wave rectifier (a TL072, ×30: 3 V per amp), then 10k / 220n (2.2 ms), then the Sag pot (100k lin, as a divider), then a V-to-I converter (a TL072 and a BC550 with a 470R emitter resistor, its input clamped at 1.2 V by an LM385-1.2) that sinks current from the adjust node. The rail droops by 4.53k times that current, at most 11.6 V, so it never falls below 12.4 V, and recovers in about 4.5 ms. The rail feeds the pair's drains and its bias: rail ÷ 6 (100k / 20k into a TL072 follower) is the 4 V the gate leaks return to, and the reference of the two TL072 stages that drive the gates, so the gates follow the bias at once. As the rail sinks, the pair's current and gain sink with it: the attack of each note passes, the note settles lower, and it swells back as it decays. At 0 the converter is off and the rail is a stiff 24 V.

**The effects.** In hardware, the chorus (an MN3004 bucket brigade with a triangle LFO, dry on the left speaker and wet on the right) and the swell (an envelope follower opening a JFET attenuator) are analog. The two echoes and the hall run on a DSP chip.

## Parts

| Part | Count | Where |
|---|---|---|
| J201 N-channel JFET | 7 | V1, Top Boost stage, follower, phase-inverter pair (2), power pair (2) |
| J201 used as a gate-junction diode | 8 | the power-stage limiter, four each way |
| TL072 dual op-amp | 7 | the volume, Clip and stack buffers, the two phase-inverter stages, the two Cut buffers, the Sag rectifier, the Sag converter and the bias follower |
| Red LED | 3 | Clip (two one way, one the other) |
| LM3886 | 2 | one per speaker |
| LM317 | 1 | the power pair's rail (Sag) |
| BC550 | 1 | the Sag converter |
| LM385-1.2 | 1 | the Sag converter's limit |
| Pots | 9 | Volume 47k log, Treble 100k log, Bass 100k log, Body 10k audio, Clip 100k reverse-log, Master 100k custom law, Cut 100k, Glass 100k reverse-audio, Sag 100k lin |
| Supplies | | 24 V and 4 V bias for the JFETs; the power pair's own 24 V (the LM317); ±35 V for the LM3886s |

The other resistors and capacitors are the values given in the schematic above. Every pot is 100k or less, so a production amp could recall presets with digital pots. The Sag pot only sets a control voltage; it carries no supply current.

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
python3 verify_rindu.py volume=4 body=7 master=5 glass=9
python3 verify_rindu.py volume=8 master=9
python3 verify_rindu.py volume=7 treble=5 cut=4 master=9 sag=10
python3 verify_rindu.py pluck volume=7 treble=5 cut=4 master=9 sag=10
python3 verify_rindu.py volume=10 treble=10 bass=10 body=10 master=10 clip=10 glass=10 sag=10
```

Each run feeds 440 Hz tone bursts (-40, -22, -10 and -4 dBFS), or with `pluck` a plucked string at 196 Hz, through ngspice running [`spice/rindu.cir.tmpl`](spice/rindu.cir.tmpl), and through the plug-in's circuit at its internal 384 kHz rate. It prints the residual at eight nodes: the V1 drain, the follower, the Clip node, the stack output, both phase-inverter drains, the power pair across its limiter, and the speaker. Then, for each burst, the speaker's fundamental and THD in both, and, with Sag on, the rail: its lowest point, how long it takes to droop and to recover. The netlist runs to the speaker: the LM3886 is a behavioural block with the plug-in's own definition (input coupling, bandwidth, current drive through 70 Ω, rails), into the speaker's electrical model, with the Glass network and the Sag circuit.

| Setting | Residual, eight nodes | Speaker: fundamental, THD | Sag rail, lowest (ngspice / plug-in) |
|---|---|---|---|
| volume 3 | -40 to -47 dB | within 0.10 dB, 0.1 points | |
| volume 5, clip 6 | -41 to -51 dB | within 0.09 dB, 0.1 points | |
| volume 4, body 7, master 5, glass 9 | -40 to -47 dB | within 0.08 dB, 0.2 points | |
| volume 8, master 9 | -22 to -47 dB | within 0.10 dB, 0.3 points | |
| volume 7, treble 5, cut 4, master 9 | -33 to -47 dB | within 0.09 dB, 0.3 points | |
| the same, sag 5 | -33 to -47 dB | within 0.09 dB, 0.3 points | 18.54 / 18.53 V |
| the same, sag 10 | -33 to -47 dB | within 0.09 dB, 0.2 points | 14.22 / 14.21 V |
| the same, sag 10, plucked | -16 to -39 dB | | 16.80 / 16.82 V |
| everything on 10, clip 10 | -17 to -47 dB | within 0.06 dB, 0.4 points | |
| everything on 10, glass 10, sag 10 | -17 to -47 dB | within 0.05 dB, 0.9 points | 17.41 / 17.40 V |

With Sag on, the rail's droop reaches 63% in 5.9 to 9.7 ms and falls back to 37% of it 5.9 to 28.7 ms after each burst, the same in both to 0.1 ms. Everything on 10 is the loosest, and so is the hard pluck: with every stage clipping, small timing differences between the two solvers add up as residual, while the speaker's level, THD and the rail still agree.

The netlist uses ideal voltage sources for the op-amp buffers and gain stages. It is solved with `.options method=gear reltol=1e-4 abstol=1e-8 vntol=1e-6 gmin=1e-12 rshunt=1e12`, and reads its input through the XSPICE `filesource` model. ngspice lowercases file paths, so the script runs it from a temporary folder with relative names.
