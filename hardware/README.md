# Rindu hardware

Rindu is designed as a circuit you could build. The plug-in ([`source/dsp/Rindu.h`](../source/dsp/Rindu.h)) simulates this netlist sample by sample, using the vendor J201 model solved by [`JfetKit.h`](../source/dsp/JfetKit.h). This folder holds the netlist, the searches that chose each stage's values, and the script that checks the plug-in against ngspice.

## The schematic

The signal runs from left to right. The valve stage that each JFET stage replaces is in brackets.

1. **Input.** A 0.168 pad into a J201 common-source stage: 22k drain, 100R source bypassed by 470u, 24 V. [The bright channel's first 12AX7 triode.]
2. **Volume.** A buffer (×1.066), then 5.1k, then 5n into a 47k pot with 1n across its top. [500p into 470k log, scaled ÷10.] Its law is the exponential (31^x − 1) / 30 from 3 up (0.06 of the way at 3, the default) and, below 3 (2.2), that law's slope at 3 carried on, an even 4.64 dB per number: a digital pot, or a 47k log pot with 560R under it. The plain law turned straight near 0, so its bottom two numbers moved the level 5-6 dB a number and the spectrum's lowest band 15 dB in half a number. Volume 0 is 38 dB under Volume 10, not silent; Master fades to off. The wiper drives the next gate directly, so when that gate conducts, it loads the wiper, as a valve grid does.
3. **Top Boost stage.** A J201 with an 82k drain and 3.3k source bypassed by 10u, DC-coupled into a J201 source follower (100k). [The Top Boost gain triode and cathode follower.]
4. **Clip** (2.2): a character knob. Volume sets how much the amp distorts; Clip sets how, holding the amount (as heard) while it hands it from the JFET stages' soft squash to red LEDs. A production-style controller sets three digital pots (MCP41HV51 class, as the preset recall already uses) from Clip and Volume, by measured tables (`tools/clip_calibrate.py`, [`RinduClipTables.h`](../source/dsp/RinduClipTables.h)):
   - **Gang B, the stage gain**: a divider at the input of the buffer between V1 and the Volume network. As Clip rises it drives the Top Boost stage less, so that stage squashes less; by Clip 10 it is driven no harder than at Volume 1.5 (at most 24 dB less). Volume's own network, and so its tone, is untouched.
   - **Gang A, the LED drive**: a TL072 buffer on the follower (a J201 follower can only pull down through its 100k, so it cannot drive the stage), 10u into 39k over 470R (×0.0119, so the silicon side stays out of the signal until the drive rises: over 1.1k its rectification cancelled the low swell the Top Boost stage rectifies, a 2 dB step at 62-79 Hz on Clip's first number at Volume 3; 10u, so its 0.36 Hz high-pass passes the low swell the hot Top Boost stage rectifies, as the bypass does: with 1u, switching Clip in at Volume 9.5 and Master 10 stepped 0.6 dB at 50-60 Hz), then a high-voltage op-amp (OPA445 class, on the power amp's ±35 V rails: 32 V of swing) as a non-inverting stage whose gain rises with Clip, 4.7k into node K (on an OPA2134's ±16.5 V the drive reached its rail at Volume 10, Clip 10, where it needs up to 27 V), with two strings to ground: two red LEDs in series one way (3.04 V at 1 mA) and one 1N4007 the other (0.555 V), Hanwell's strings, so the clipping is strongly one-sided: the silicon diode flattens the negative swings, the LEDs only the biggest positive peaks. (The first 2.2 strings, a red LED with one 1N4007 one way and two the other, 2.15 / 2.75 V, were too nearly symmetric for Clip's top half to change the texture audibly at every setting.)
   - **The makeup**, in three places. Gang B and the divider are given back (small-signal unity, so anything the strings leave alone reaches the stack at Clip 0's level) by an OPA2134, as much as keeps its output inside 15 V on the LEDs' knee (k of it, a fifth digital pot on its feedback; never less than gang B's share, and all of it at the switch), and by a TL072 stage after the stack's 0.18 divider, the rest (1/k, up to ×2.8; it swings under 12 V there). With all of it on the OPA2134, the LEDs' 3.2 V knee times a makeup of up to ×13 was 40 V: the ±16.5 V rail clipped the positive peaks hard before the LEDs could (Volume 10, Clip 10: 15% of the samples). Its output is AC-coupled, 1u into 8.2k (19.4 Hz, -0.24 dB at the low E) and a buffer, after the pot's switch, so Clip 0 has the same couplings (10u into the divider's 39.47k ahead of the switch too) and the stage leaves the path without a step (with the coupling on the stage's side alone, Clip back to 0 clicked): the strings clip one way, so a hot pick leaves a rectified step, and DC-coupled into the stack and the phase inverter it shifted their operating point (a blocking dip after the pick at all gain 10: 11.7 dB in the netlist). The rest, which brings Clip's loudness back to Clip 0's, is a fourth digital pot in the output path after the power section, carried by every output. Ahead of the power stage it lifted Clip's compressed soft notes into a breaking-up power stage: at Volume 10 and Master 10, soft picks were 3.4 dB dirtier at Clip 5 than at Clip 0.
   - The tables hold the perceived distortion (Rnonlin, Tan et al. 2004, as the master sanity suite's clip_character check measures it) and the loudness where Clip 0 has them at every Volume. Where the amp is clean there is little distortion to hand over, so there Clip is subtle: up to Volume 3 (gang B at unity) the strings' drive rises to 24 dB at Clip 10, past the silicon side's onset, so Clip adds a little edge on hot picks (the four DIs' mean pdl +2.2 dB at Volume 3) and nothing on soft ones; the four DIs' mean loudness holds within 0.3 LU at every setting (each DI within about 1.3 LU). At 0 a switch on the pot sets gang B to unity and bypasses the LED stage. The makeup's OPA2134 runs on ±18 V (16.5 V of swing), the drive on the ±35 V rails (32 V): at every setting and on hard picking neither reaches its rail (the makeup at most 14.6 V, the drive 27 V).
   - 2.0 and 2.1 had the LED string clamping the node between the follower and the stack (it starved the stages after it); the first 2.2 designs were a fixed 2-23× drive and then an overdrive that added the same LED distortion at every Volume. Both are superseded.
5. **Tone stack.** A buffer, then the Top Boost treble/bass stack scaled ÷10: 100R source, 500p, a 100k treble pot, 124k from its bottom to node W, two 220n caps, a 10k slope resistor and a 40k load. Below the bass cap, node W goes to ground through **Bass** (a 7.5k rheostat: 24R at 0, 500R at 2, 7.5k at 10) and then **Body** (a 2.5k rheostat: 32R at 0, 330R at 3, 2.3k at 10), Bass the larger share of that resistance, so each spreads its effect over its whole travel. Until 2.2.0 Body shunted the bass pot's wiper: Bass did nearly all its work in its first quarter, and at full Bass the treble pot's bottom shorted to Body. The treble, bass, body and cut laws (2.2) are measured so each knob's change of tone is spread evenly over its travel; each pins its old default to a round number (Treble 6 → 5, Bass 4 → 2, Cut 3 → 2, the same circuit values, so the same sound). In a production run the laws are digital pots.
6. **Master.** A 100k pot with a custom law (the usual 10% log law from 7 up; below 7, an even 4 dB per number (5 in 2.1), fading to off below 1; in a production run the digital pot follows it), then a 0.18 divider (0.395 in v2.0, 0.28 in 2.1: at 0.28 the power section already shaved the loudest picks at the default; the LM3886's gain rose by the same 3.8 dB), then 0.53u into the first gate of the phase inverter, with 100k to the 4 V bias.
7. **Phase inverter.** A J201 long-tailed pair: 47k drains, 47R per side, 47k tail, gates at 4 V. [The AC30's long-tailed pair.]
8. **Cut.** A TL072 stage on each side that attenuates by 0.6 (it gained 2.14 in v2.0, which drove the power pair ten times past its knee, so even soft picking was torn), then 7.32k per side into a 100k pot in series with 25.4n (two 50.8n in series) across the two sides: each side sees rc/2 and 50.8n to the midpoint, a shelf. This is 2.1's 22k and 16.9n scaled by three (the same shelf at the default), so the pot covers four times the default's resistance; its law (2.2) is an even ratio per step, from 101k down to 1k (2.1's did 12 of its 13 dB in its last quarter).
9. **Power pair.** On each side, the TL072 output (referenced to the pair's bias), 4.7k, then 0.39u into a gate, with a 100k leak to the pair's bias (4 V at rest; see Sag). The pair itself is a J201 pair with 4.7k drains, 1k per side and a 6.8k tail. Across its drains is a limiter: four J201 gate junctions in series each way, through 4.7k. The degenerated pair gives a straight middle, and the limiter gives the soft knee. [Four EL84s in push-pull.]
10. **Power amp.** An LM3886 per speaker, in current drive (about 70 Ω equivalent output impedance, sensed by a 0.1 Ω resistor in the speaker's return), on ±35 V rails. Its input is padded by 0.15 (−16.5 dB, v2.1), so the power pair's full swing stays inside the rails even at the speaker's resonance, where the impedance rises to 42 Ω and current drive raises the voltage with it. In v2.0 the rails clipped the peaks of every setting, and at the hot settings by up to 14 dB. The price is about 2 W at the speaker's nominal 8 Ω; the rest of the swing is headroom for the resonance.
11. **Glass.** Global feedback from the speaker, through 1.47k plus a 100k pot, into 100R ‖ 470n, buffered into the phase inverter's second gate: at full Glass the divider and the pole of v2.0's 91k + 1M into 4.7k ‖ 10n. The pot's law (2.2, a digital pot) makes the feedback's effect, 20 log10(1 + 3T) with T the loop gain re Glass 10's, rise evenly with the knob, so the speaker's resonance is damped evenly and the level falls evenly; 2.2.0's law (an even ratio of resistance per number) did three times the median's work in its first number and moved the level 1.4 dB in its last. The default is within 0.2 dB of 2.2.0's loop gain. The pickoff has the 16.5 dB that the LM3886's input lost, and makes up for the gentler Cut stage, so the loop gain is v2.0's.
12. **Sag** (2.2): the supply's source impedance. A valve amp's supply is a reservoir behind a rectifier and a transformer with real resistance: a hard attack draws it down within milliseconds, it stays down while the playing loads it, and it comes back as the notes decay. Rindu's supplies are stiff, so Sag puts that impedance back on the power pair's rail, driven by the power amp's load current and nothing else.
    - **The rail**: the power pair's own 24 V, an LM317 from the +35 V rail, R1 249R (output to adjust) and R2 4.53k ‖ 1u (adjust to ground). R1 carries a fixed 5 mA, so the adjust node is R2 ‖ 1u (4.5 ms).
    - **The sense**: the current drive's 0.1 Ω sense resistor, a precision full-wave rectifier (TL072, ×50: 5 V per amp of the power amp's output current).
    - **Droop and recovery**: an ideal diode (TL072) into 1 µF through 2.2k (the droop, 2.2 ms), bled by 100k (the recovery, 0.1 s).
    - **The Sag pot**: a dual-gang digital pot: one gang a divider on the law 1 − (1 − x)² (with a straight law, Sag 5 gave only a third to a half of Sag 10's extra breakup), the other the converter's clamp (below).
    - **The sink**: a V-to-I converter (TL072 and BC550, 1k emitter resistor; its input clamped by the Sag pot's second gang, on the law x^0.44, from 0 to 1.25 V off an LM4040-2.5 through a divider) pulls current from the adjust node, so the rail droops by 4.53k × that current: the load current through an emulated source resistance of about 23 Ω at Sag 10 (at the current's peaks), at most 5.6 V at Sag 10 and less below it, so it never falls below 18.3 V. (Until 2.2.0 it was 6.3 V on the law x^0.6: a hard chord at Sag 10 then dipped 3.8 dB under the amp's own static curve 20 ms after the pick, deeper than any of six real cranked amps on that pick, the sanity suite's onset_duck cap; the law keeps Sag 5 where it was.) (2.2.0 had one 5.4 V clamp at every setting: once the bias fault that made every note swell in was fixed, the last half of the knob had nothing left to do.)
    - **The bias**: the rail feeds the pair's drains and its bias, 100k from the rail and 95k from −15 V into a TL072 follower: 4.0 V at 24 V, falling 0.49 V per volt of droop. That bias is where the gate leaks return and the reference of the two TL072 stages that drive the gates, so the gates follow it at once. As the rail sinks, the pair's tail current sinks faster than the rail, so its swing shrinks: hard picking breaks up earlier and squeezes, while soft picking barely draws on the supply and stays as it was.
    - **At 0** the converter is off and the rail is a stiff 24 V, as in 2.1. There is no term for overdrive and no slower stage: in 2.1 the rail recovered in 4.5 ms and its bias was rail ÷ 6, so it mostly turned the level down.

**The cab.** The plug-in's speaker and mic filters (an open-back 2x12 with Alnico Blues, close-miked) are fitted to captures of the same DI and are outside the published circuit, like the line out's analog cab sim. In 2.2 they lean a quarter of the way further toward the Orange-clean captures: at the same loudness, lows -0.2 dB, low mids -0.4 dB, presence +0.8 to +1.3 dB, air (6-20 kHz) +1.5 to +2.3 dB (`tools/fit/fusion_fit.py lean`).

## The pedal in front (2.2)

Drive, Fuzz and Level. It sits between the input jack and the amp's input pad, all J201s on a 9 V rail (a 78L09 from the 24 V rail), every pot 100k or less. A relay takes it out of the path when Drive is at 0. Netlist: [`spice/drive.cir.tmpl`](spice/drive.cir.tmpl).

1. **Input follower.** 100n into a J201 follower (gate 1M to a 4.5 V divider, 10k source), so the guitar sees 1M.
2. **Drive.** 1u into a 100k pot over 2k to ground (a digital pot in a production run, on a custom law), the wiper taken off between them. From Drive 5 up the divide is 2.2.0's (-14.8 dB at 5 to 0 dB at 10); below 5 it rises evenly in dB (a little faster at first) from -34.2 dB at the bottom of the knob, where the stages are clean even on a hard pick (1 V peaks: 1.8% THD at the pedal's output). Over 15k, the 2.2.0 pot's floor (-17.7 dB), the stages already clipped a real pick at Drive 0.1 (14-22% THD at 0.6-1 V peaks), the first three numbers moved the divide only 0.9 dB, and four real guitar recordings came out 1.5-2.2 LU over bypass. A fifth gang (the bass-restoration summer's gain, step 4) gives back what the lower divide takes, so the pedal at Drive 0.1 is level with bypass: on the four recordings, each one's loudest 20 s, within 0.11 LU at all twelve contexts measured (the sanity suite's six, the three presets and three more).
3. **First stage.** The wiper through a 10k gate stopper and 1n into a J201 gate (1M to ground): a 160 Hz coupling, so the low strings don't swamp the stages, which clip a tight low end. Near the bottom of the knob, where the pedal is nearly clean, that alone thinned the lows (Drive 0 to 0.1: 100 Hz 6 dB down against 1 kHz), so the bass is put back after the overdrive's stages (step 4). An earlier 2.2 design lifted it ahead of them instead (68n under the pot's bottom leg): the low strings then drove the J201s harder, and two-note chords came out 5-6 dB more intermodulated. The J201 has a 15k drain and an unbypassed 470R source (about ×11), and its drain feeds two J201 followers (10k each), one for each of the stages that follow, so neither loads the other.
4. **Overdrive.** 10k and 27n into a second J201 stage, gate 100k (48 Hz, the corner the first 2.2 design had with 3.3n into 1M), 15k drain over an unbypassed 330R: the 10k stopper divides 0.9 dB against the 100k, and the smaller source resistor makes it up. When a hard pick drives the gate into conduction it charges the 27n through the stopper; the 100k lets that bias shift go ten times sooner than the 1M did, so a hard pick at Drive 10 no longer sags for 20-60 ms after the attack (it dipped up to 3.6 dB under the amp's own static curve, deeper than a TS808 into an amp does on the same picks). Then its follower, then 820R plus a second gang of the Drive pot (10k lin) into 4.7n: 21 kHz at the bottom of Drive and 2.9 kHz at the top (with the follower's 800R), as overdrives darken as their gain comes up (2.2.0's fixed 3.1 kHz took the Top Boost's chime off at the lowest Drive, 1-2.4 dB under bypass at the chimey settings), into a J201 output follower. Two gentle square-law stages: mostly even harmonics. Then the bass restoration: the output buffered (a TL072 half) into 10k and 680n (23.4 Hz), and a TL072 summer adding that low-passed copy back through a third Drive gang (a divider) at (1 - a) × 0.898 / a times, a the 2.2.0 pot's divide at that knob position: ×6.6 at the bottom of the knob, where its zero sits on the first stage's 160 Hz pole and the pedal is flat to 60 Hz (Drive 0 to 0.1 moves 100 Hz 0.5 dB against 1 kHz), fading as the wiper rises (its zero at 119 Hz at Drive 5, 51 Hz at 7.5, gone at 10), so the bass tightens as the gain comes up. The summer's own gain is a fifth Drive gang (a digital pot): ×5.0 at the bottom of the knob, easing to ×1 at Drive 5 and staying there, so the pedal's small-signal level runs from bypass's at the bottom to 2.2.0's from 5 up. Each of Drive's gangs glides with the knob (10 ms; set at once, a Drive move clicked on a held chord).
5. **Fuzz.** Its own first stage, driven only a little harder as Drive rises: from the input follower, 1u into 82k over 11k plus the Drive pot's third gang (8k lin: 0.12 to 0.19 of the input follower), then 10k and 1n (a tight 160 Hz) into a J201 (15k drain, 470R source, gate 1M) and its follower; a TL072 inverter (1u, 100k), so the fuzz squares the opposite half-wave to the overdrive's (with both the same, the blend's harmonics cancelled); then 10k and 1n into a J201 with its source grounded and a 33k drain, so it rests starved at 0.6 V: it swings far up and hardly down, squaring the wave unevenly, and on a hard chord its gate conducts, charges the 1n and shifts its bias, so it sags and sputters while soft notes stay round. Its follower, 10k and 6.8n (2.2 kHz), a J201 output follower, and a TL072 inverting makeup on another Drive gang (×4 at Drive 6), level with the overdrive.
6. **Fuzz (the blend).** Each output through 1u into the ends of a 100k lin pot; its wiper into a J201 follower.
7. **Level.** A 100k log pot, to the amp's input pad.

The plug-in simulates this at the amp's 384 kHz inner rate. A J201 stage whose source resistor is unbypassed, DC-coupled into its follower, has no memory, so each one is tabulated once from the exact solve (JfetKit's GainFollower, the follower's gate current included): cubic Hermite cells of 1/512 V, within 0.4 mV of the solve. The coupling capacitors and the gates' conduction through them run every sample; a conducting gate whose source resistance is fixed is solved from a table of the exact clamp (within 2 nV). Each gate also carries its stage's input capacitance to ground, its Cgs and its Cgd times the stage's gain (Miller), as ngspice's AC analysis of the netlist reads it at the operating point: 22.2 pF at the two 15k / 470R first stages, 26.6 pF at the overdrive's second, 8.8 pF at the starved fuzz. Against a 1n coupling into 1M that is a capacitive divider (0.19 dB above 1 kHz) and it moves the high-pass. Each follower's table includes what it drives through its coupling capacitors (the input follower: the Drive pot and the fuzz's divider; the first stages: the next stage's gate network; the output followers: the blend pot). The followers' output resistance (about 800 Ω) is taken as linear.

**Checked against ngspice.** [`verify/verify_drive.py`](verify/verify_drive.py) runs the netlist and the plug-in's pedal on the same 196 Hz tone bursts (-40, -22, -10 and -4 dBFS, 1.6 V at 0 dBFS) and compares seven nodes: the first stage, the overdrive and fuzz outputs, the pedal's output and the three gates.

| Setting | Residual, seven nodes | Output: level, THD (4 levels) |
|---|---|---|
| drive 0.1 | -36 to -43 dB | within 0.03 dB, 0.1 points (THD up to 20%) |
| drive 3 | -36 to -43 dB | within 0.04 dB, 0.1 points (up to 23%) |
| drive 5 | -36 to -43 dB | within 0.04 dB, 0.1 points (up to 29%) |
| drive 10 | -32 to -41 dB | within 0.04 dB, 0.2 points (up to 46%) |
| drive 6, fuzz 5 | -34 to -43 dB | within 0.09 dB, 0.3 points (up to 41%) |
| drive 5, fuzz 10 | -33 to -43 dB | within 0.13 dB, 0.4 points (up to 54%) |
| drive 10, fuzz 10, level 10 | -33 to -41 dB | within 0.07 dB, 0.5 points (up to 47%) |
| drive 6, fuzz 5, a plucked string | -11 to -20 dB | |

The fuzz at 10 is the loosest in its gating knee, where the starved stage's level and distortion turn fastest with the signal: on finer 196 Hz bursts, +0.33 dB at -19 dBFS (drive 10, fuzz 10), ~0 at 100 Hz and 0.2-0.4 dB at 0.5-1 kHz. There the netlist's Miller capacitance follows the starved stage's gain as it swings through its gating; the plug-in's is fixed at its resting value. Everywhere else the pedal is within 0.05 dB of the netlist (before 2.2's review it ran 0.2-0.3 dB hot, and up to 1.6 dB in that knee, without the gates' input capacitance and the followers' loads). The plucked string is the loosest because its excitation reaches far above the audio band at 384 kHz, where the junction capacitances the plug-in leaves out of the stages themselves act; in the plug-in the input is band-limited to 19 kHz first.

## The chorus (2.2)

Analog, after the amp's line-level output, before the echo. Two identical bucket-brigade lines, A and B, each:

pre-emphasis (zero 1.6 kHz, pole 5.3 kHz: +10.4 dB of treble) → compressor (2:1) → 4-pole anti-alias filter (Butterworth, 9 kHz) → a 1024-stage BBD → the same 4-pole reconstruction filter → expander (1:2) → de-emphasis.

- **BBD:** Coolaudio V3207 (1024 stages, the MN3207's current equivalent; 10-200 kHz clock). Delay = 1024 / (2 × clock).
- **Clock:** a CD4046 VCO (linear volts to frequency) and a CD4013 flip-flop for the two clock phases (buffered, with VGG and bias trimmed, as the datasheet wants the crossover near ground). One triangle LFO (a TL072 integrator and comparator; the Rate pot, 100k) drives line A's VCO directly and line B's through an inverter, so A's delay grows while B's shrinks (the Boss DC-2 and Roland SDD-320 arrangement). Because the clock is linear in the LFO, the delay follows 1/f: the sweep lingers at its long end, as every bucket brigade does.
- **Chorus pot** (dual-gang 100k): gang 1 sets the LFO's depth and the VCO's centre together (centre 185 kHz with a ±6% sweep, 2.7 ms, at the low end; 105 kHz with ±36%, 3.6 to 7.6 ms, at the top; the clock stays within 67-200 kHz); gang 2 the wet level.
- **Compander:** an SSI2162 VCA as a 2:1 compressor and 1:2 expander per line (the NE570's law; the NE570 is out of production), with 10 ms rectifiers. The compressor's gain is held to +20 dB.
- **Feedback** (100k): each line's output, after its expander and de-emphasis, summed back into its own input, as in the Electro-Harmonix Polychorus: up to 0.85, on a reverse-log law (1 - 0.15^x, a digital pot), so the comb's peaks rise evenly, about 2 dB a quarter, to 11 dB over its median at 10 (Chorus 5, the sweep held), while the wet comes down 15% to hold the level within 1 dB. The first 2.2 law (0.72 x, with the wet cut 45%) lowered the wet more than the resonance raised its peaks, so the comb got shallower as Feedback rose.
- **Mix:** left = dry + A − 0.3 to 0.55 × HP(B), right = dry + B − HP(A) likewise (the high-pass at 400 Hz), the Dimension D's cross-mix: wide, and still solid in mono.

The plug-in runs the chorus at the host's rate: with the clock at 67 kHz or more, the BBD's sampling products lie above 50 kHz and its reconstruction filter removes them, so each line is simulated as a delay at the 1/f law, with the filters, compander and soft headroom of the real chain. BBD clock noise and hiss are left out.

## The echo and the reverb (2.2)

Digital in hardware too: they run on the head's DSP (a Daisy Seed), and the plug-in's code is their program.

- **Echo:** two lines, left at the Time and right at 1.5 × Time (up to 1 s and 1.5 s), each feeding the other through its loop filters: a 6 dB/octave low-pass (6 kHz at Age 0, 2.4 kHz at 10, after the Yamaha D1500's feedback filter), a high-pass (90 to 140 Hz), the tape heads' bass bump (+2.5 dB at 110 Hz at Age 10) and tape saturation that grows with Age; the loop's peak gain stays under 1. The saturation is antialiased (first-order antiderivative antialiasing, in closed form), and the loop's low-pass gives up its zero at Nyquist to the antialiaser's two-point average, so the loop's small-signal response is unchanged. Modulation: a 0.7 Hz sine (±0.35 ms) at Age 0, crossfading toward 10 into tape's wow and flutter: a 0.45 Hz sine for the capstan (±0.45 ms at 10) and seeded, band-limited noise, wow at 0.5-3 Hz (0.2% rms speed at 10) and flutter at 5-10 Hz (0.1% rms). Age 0 has no noise. A new Time glides over 0.12 s.
- **Reverb:** a 120 Hz high-pass and 28 ms pre-delay per side, six allpass diffusers per side, then a 16-line feedback delay network: lines of 70 to 450 ms, each with an allpass diffuser of its own (10 to 66 ms), 3.8 s of delay in all, enough for a dense tail at the full 25 s decay (Jot's rule asks for about 0.15 × T60). The left input feeds half the lines and the right the other half; the output also taps the lines part way along, so the echoes thicken quickly. The mix between lines is a Hadamard matrix times eight slowly turning rotations (four LFOs, 0.10 to 0.35 Hz), orthogonal at every sample (Schlecht and Habets's time-varying feedback matrix): the tail moves instead of ringing, and the lines' lengths stay fixed, so nothing wobbles in pitch. One-pole absorbent filters (Jot) set the decay from 1.6 to 25 s, with the highs' decay held under 5 s. Shimmer: four lines crossfade (all the way at 10) toward an octave-up reading of themselves, three heads a third of a 60 ms grain apart, each grain starting at a random depth (0 to 25 ms), so the heads don't comb-filter.

**The swell** is digital, part of the DSP's program: an envelope follower that hears the amp 0.25 ms before the attenuator it opens (a lookahead, always in, so the timing never jumps; the plug-in reports it to the host as latency). The attenuator closes on a raised cosine, over 0.1 ms after silence and 0.5 ms on a loud ringing note, so it is shut before the pick arrives without splattering above 4 kHz; the fade-in then opens it. It sits ahead of the chorus, so the DSP needs one converter pair more than the echo and the reverb use.

## Parts

| Part | Count | Where |
|---|---|---|
| J201 N-channel JFET | 7 | the amp: V1, Top Boost stage, follower, phase-inverter pair (2), power pair (2) |
| J201 N-channel JFET | 11 | the pedal: input follower, three gain stages, their four followers, two output followers, the blend follower |
| J201 used as a gate-junction diode | 8 | the power-stage limiter, four each way |
| TL072 dual op-amp | 9 | the volume (with Clip's gang B at its input), Clip and stack buffers, Clip's second makeup after the stack's divider, the two phase-inverter stages, the two Cut buffers, the Sag rectifier, the Sag droop diode, the Sag converter and the bias follower |
| OPA2134 dual op-amp | 1 | Clip: the makeup (±18 V) |
| OPA445 high-voltage op-amp | 1 | Clip: the LED drive (on the ±35 V rails) |
| MCP41HV51 digital pot | 5 | Clip: gang B, the drive's gain, the makeup's two (on the OPA2134 and after the divider), and the output makeup after the power section, set from Clip and Volume by the controller |
| Red LED | 2 | Clip, two in series in one string |
| 1N4007 | 1 | Clip: the other string |
| LM3886 | 2 | one per speaker |
| LM317 | 1 | the power pair's rail (Sag) |
| BC550 | 1 | the Sag converter |
| LM4040-2.5 | 1 | the Sag converter's limit (through the Sag pot's second gang) |
| Pots | 9 | Volume 47k (custom law), Treble 100k (custom law), Bass 7.5k rheostat (custom law), Body 2.5k rheostat (custom law), Clip 100k lin (with a switch at 0; it is read by the controller, which sets the three digital pots), Master 100k custom law, Cut 100k, Glass 100k (custom law), Sag 100k on the law 1 − (1 − x)² |
| TL072 dual op-amp | 2 | the pedal: the fuzz's inverter and makeup; the overdrive's bass restoration (buffer and summer) |
| 78L09 | 1 | the pedal's 9 V rail |
| Relay (DPDT signal relay) | 1 | the pedal in or out (out at Drive 0) |
| Pots, the pedal | 3 | Drive 100k custom law, multi-gang (10k lin: the overdrive's low-pass; a divider on its own law: the bass restoration; the fuzz divider's and makeup's gangs), Fuzz 100k lin, Level 100k log |
| Coolaudio V3207 BBD | 2 | the chorus's two lines |
| CD4046 + CD4013 | 2 each | each line's clock: VCO and two phases |
| SSI2162 dual VCA | 2 | each line's compressor and expander |
| TL072 | 6 | the chorus: LFO, the four-pole filters, the rectifiers, the mix |
| Pots, the chorus | 3 | Chorus 100k dual-gang lin, Rate 100k log, Feedback 100k lin |
| Daisy Seed (STM32H750 + codec) | 1 | the echo and the reverb |
| Pots, read by the Daisy | 8 | Echo, Time, Repeats, Age, Reverb, Decay, Shimmer, Swell (10k lin; the program applies each law) |
| Swell | | in the Daisy's program (the follower, the 0.25 ms lookahead, the attenuator), through a converter pair ahead of the chorus |
| Supplies | | 24 V and 4 V bias for the JFETs; the power pair's own 24 V (the LM317); ±35 V for the LM3886s; ±15 V for the op-amps (±18 V for the Clip OPA2134) |

The other resistors and capacitors are the values given in the schematic above. Every pot is 100k or less (the amp's, the pedal's, the chorus's, and the ones the Daisy reads), so a production amp could recall presets with digital pots. The Sag pot only sets a control voltage; it carries no supply current.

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
python3 verify_rindu.py volume=3 clip=10
python3 verify_rindu.py volume=8 clip=3
python3 verify_rindu.py volume=4 bass=10
python3 verify_rindu.py volume=5 master=8 sag=10
python3 verify_rindu.py volume=4 body=7 master=5 glass=9
python3 verify_rindu.py volume=8 master=9
python3 verify_rindu.py volume=7 treble=5 cut=4 master=9 sag=10
python3 verify_rindu.py pluck volume=7 treble=5 cut=4 master=9 sag=10
python3 verify_rindu.py volume=10 treble=10 bass=10 body=10 master=10 clip=10 glass=10 sag=10
clang++ -std=c++20 -O3 drive_nodes.cpp -o drive_nodes
python3 verify_drive.py drive=0.1
python3 verify_drive.py drive=5
python3 verify_drive.py drive=6 fuzz=5
python3 verify_drive.py drive=10 fuzz=10 level=10
python3 verify_drive.py pluck drive=6 fuzz=5
```

Each run feeds 440 Hz tone bursts (-40, -22, -10 and -4 dBFS), or with `pluck` a plucked string at 196 Hz, through ngspice running [`spice/rindu.cir.tmpl`](spice/rindu.cir.tmpl), and through the plug-in's circuit at its internal 384 kHz rate. It prints the residual at eight nodes: the V1 drain, the follower, the Clip node, the stack output, both phase-inverter drains, the power pair across its limiter, and the speaker. Then, for each burst, the speaker's fundamental and THD in both, and, with Sag on, the rail: its lowest point, how long it takes to droop and to recover. The netlist runs to the speaker: the LM3886 is a behavioural block with the plug-in's own definition (input coupling, bandwidth, current drive through 70 Ω, rails), into the speaker's electrical model, with the Glass network and the Sag circuit.

| Setting | Residual, eight nodes | Speaker: fundamental, THD | Sag rail, lowest (ngspice / plug-in) |
|---|---|---|---|
| volume 3 | -40 to -48 dB | within 0.09 dB, 0.1 points |  |
| volume 5, clip 6 | -41 to -50 dB | within 0.09 dB, 0.2 points |  |
| volume 3, clip 10 | -41 to -50 dB | within 0.09 dB, 0.1 points |  |
| volume 8, clip 3 | -32 to -45 dB | within 0.10 dB, 0.4 points |  |
| volume 4, body 7, master 5, glass 9 | -38 to -44 dB | within 0.09 dB, 0.0 points |  |
| volume 4, bass 10 | -42 to -49 dB | within 0.09 dB, 0.2 points |  |
| volume 8, master 9 | -24 to -45 dB | within 0.10 dB, 0.3 points |  |
| volume 7, treble 5, cut 4, master 9 | -33 to -45 dB | within 0.10 dB, 0.1 points |  |
| the same, sag 5 | -34 to -45 dB | within 0.09 dB, 0.2 points | 19.83 / 19.83 V |
| the same, sag 10 | -34 to -45 dB | within 0.09 dB, 0.3 points | 18.34 / 18.34 V |
| the same, sag 10, plucked | -10 to -19 dB |  | 18.34 / 18.34 V |
| volume 5, master 8, sag 10 | -40 to -47 dB | within 0.09 dB, 0.2 points | 18.34 / 18.34 V |
| everything on 10, clip 10 | -23 to -45 dB | within 0.11 dB, 0.2 points |  |
| everything on 10, glass 10, sag 10 | -23 to -41 dB | within 0.07 dB, 0.2 points | 18.34 / 18.34 V |

With Sag on, the rail's droop reaches 63% within 1 to 12 ms of each burst in both (later for the softer ones), and on the hard plucked string the rail reaches its floor, 5.66 V down, and is still there 0.5 s after the pluck in both. The plug-in's Clip stage runs at twice the inner rate, through two linear-phase half-bands (also with Clip out, so the delay never jumps), which delay it 2.6 to 3.0 inner samples; the script measures that latency on the Clip node and aligns the nodes after it (unaligned, it alone reads as a -33 dB residual at 440 Hz). Everything on 10 is the loosest, and so is the hard pluck: with every stage clipping, small timing differences between the two solvers add up as residual, while the speaker's level, THD and the rail still agree.

The netlist uses ideal voltage sources for the op-amp buffers and gain stages, except the Clip drive stage and its makeup: behavioural sources with their gains (set as the controller sets the digital pots) and a clamp at each op-amp's swing (the drive's 32 V, the makeup's 16.5 V), rounded within 20 mV, because a hard clamp stops ngspice at a too-small timestep where the output slams into a rail. Clip's gang B scales the V1 buffer's gain. The LED models carry 1 Ω and 10 pF for the same reason. It is solved with `.options method=gear reltol=1e-4 abstol=1e-8 vntol=1e-6 gmin=1e-12 rshunt=1e12`, and reads its input through the XSPICE `filesource` model. ngspice lowercases file paths, so the script runs it from a temporary folder with relative names.
