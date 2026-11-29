# rindu

![Rindu](docs/screenshot.png)

*Rindu* means longing in Indonesian.

Rindu is one guitar amp that carries three sounds: the chime of a British Top Boost amp, the glass of a Japanese solid-state stereo chorus amp, and the warmth of a British valve clean. They aren't three channels. You move between them with the knobs. The air around the amp comes with it, voiced for ambient, layered clean playing: a stereo bucket-brigade chorus that runs from a steady Dimension-style widening to a deep, feeding-back swirl, a dark modulated 1980s digital delay that ages continuously into tape echo, a long, slowly swirling reverb with an optional octave shimmer, and a swell that fades each note in. In front of the amp sits a pedal: a JFET overdrive that blends into a starved JFET fuzz, switched out at 0.

The amp is designed as a real circuit first: J201 JFET stages, each matched in SPICE to the valve stage it replaces, a J201 long-tailed pair, a J201 pair with a junction limiter in place of four EL84s, a power supply that sags under load, and an LM3886 class AB power amp. The plug-in simulates that netlist, sample by sample. The pedal in front is a J201 circuit too, checked against ngspice the same way; the chorus is two bucket-brigade lines with their clock, compander and filters; the delay and reverb are what a hardware box would run on its DSP chip.

**[Download for Mac or Windows](https://github.com/ClayShentrup/rindu/releases/latest)**: `Rindu.pkg` (Mac) or `Rindu-Setup.exe` (Windows). VST3, AU, CLAP and a standalone app. It works in Reason 12.5 and newer, and in any other DAW that loads VST3, AU or CLAP plug-ins.

Or with [Homebrew](https://brew.sh) on a Mac:

```
brew tap clayshentrup/tap
brew trust clayshentrup/tap
brew install --cask rindu
```

The installer asks for your Mac password, because it puts the plug-ins in the system's plug-in folders.

## Play it in your browser

**[clayshentrup.github.io/rindu/#play](https://clayshentrup.github.io/rindu/#play)**, on the main page: the amp itself, not a recording of it. The engine ([`source/dsp`](source/dsp)) is compiled to WebAssembly unchanged and runs in an AudioWorklet, so every knob on the panel, the air included (names, ranges, defaults and presets as in the plug-in), changes the sound live. The input is a dry guitar recording from the picker or your own guitar through an audio interface (headphones, please); Bypass plays the dry guitar. The knob settings live in the address, so a sound can be shared as a link. On a device too slow to run the amp in real time, recordings play from a buffer rendered ahead on another thread, with the same sound.

## Samples

**[Listen in your browser](https://clayshentrup.github.io/rindu/#samples)**, with one player per sample, or open any file below.

Every sample uses one guitar part: the lead from Broken Ladder's *the puzzle remains*, played on a Gretsch Duo Jet and recorded straight in with no processing. It runs through Rindu at twenty-six settings, alone: the amp on its own (01-13), the air around it (14-19), the pedal in front (20-23), and a Clip series at Volume 5 (24-26). Each file is named by what it measurably is first (the distortion of a 196 Hz tone at medium picking, cab off: under 5% is Clean, 5-15% Edge of breakup, 15-30% Crunch, over 30% Heavy crunch), then by its knobs. There is no compression after the amp: each file is only level-matched to -18 LUFS, with a peak limiter at -1.5 dBFS, so you hear the amp's own dynamics. The two Sag series (07-10 and 11-13) each share the gain of their Sag 0 file, so you hear the supply give: the level drops by the amount shown.

| | | Settings |
|---|---|---|
| 01 | [Clean, bare chime](docs/samples/01%20Clean%2C%20bare%20chime%20-%20volume%202%2C%20treble%206%2C%20bass%204%2C%20body%202%2C%20cut%202%2C%20glass%200%20-%20no%20effects.opus) | volume 2, treble 6, bass 4, body 2, cut 2, glass 0 - no effects |
| 02 | [Clean, bright glass](docs/samples/02%20Clean%2C%20bright%20glass%20-%20volume%204%2C%20treble%208%2C%20bass%203%2C%20body%207%2C%20cut%200%2C%20master%205%2C%20glass%209%20-%20no%20effects.opus) | volume 4, treble 8, bass 3, body 7, cut 0, master 5, glass 9 - no effects |
| 03 | [Clean, ember](docs/samples/03%20Clean%2C%20ember%20-%20volume%204%2C%20treble%205%2C%20bass%205%2C%20body%209%2C%20cut%204%2C%20master%209%20-%20no%20effects.opus) | volume 4, treble 5, bass 5, body 9, cut 4, master 9 - no effects |
| 04 | [Clean, clip 5](docs/samples/04%20Clean%2C%20clip%205%20-%20volume%204%2C%20treble%206%2C%20body%205%20-%20no%20effects.opus) | volume 4, treble 6, body 5 - no effects |
| 05 | [Edge of breakup, chime pushed](docs/samples/05%20Edge%20of%20breakup%2C%20chime%20pushed%20-%20volume%206%2C%20treble%206%2C%20body%204%2C%20master%208%2C%20glass%201%20-%20no%20effects.opus) | volume 6, treble 6, body 4, master 8, glass 1 - no effects |
| 06 | [Edge of breakup, dark ember](docs/samples/06%20Edge%20of%20breakup%2C%20dark%20ember%20-%20volume%205%2C%20treble%203%2C%20bass%206%2C%20body%209%2C%20cut%207%2C%20master%209%20-%20no%20effects.opus) | volume 5, treble 3, bass 6, body 9, cut 7, master 9 - no effects |
| 07 | [Crunch, torn chime, sag 0](docs/samples/07%20Crunch%2C%20torn%20chime%2C%20sag%200%20-%20volume%207%2C%20treble%205%2C%20body%203%2C%20cut%204%2C%20master%208%20-%20no%20effects.opus) | volume 7, treble 5, body 3, cut 4, master 8 - no effects |
| 08 | [Crunch, torn chime, sag 3](docs/samples/08%20Crunch%2C%20torn%20chime%2C%20sag%203%20-%20volume%207%2C%20treble%205%2C%20body%203%2C%20cut%204%2C%20master%208%20-%20no%20effects.opus) | volume 7, treble 5, body 3, cut 4, master 8 - no effects (-1.2 LU) |
| 09 | [Crunch, torn chime, sag 6](docs/samples/09%20Crunch%2C%20torn%20chime%2C%20sag%206%20-%20volume%207%2C%20treble%205%2C%20body%203%2C%20cut%204%2C%20master%208%20-%20no%20effects.opus) | volume 7, treble 5, body 3, cut 4, master 8 - no effects (-2.9 LU) |
| 10 | [Crunch, torn chime, sag 10](docs/samples/10%20Crunch%2C%20torn%20chime%2C%20sag%2010%20-%20volume%207%2C%20treble%205%2C%20body%203%2C%20cut%204%2C%20master%208%20-%20no%20effects.opus) | volume 7, treble 5, body 3, cut 4, master 8 - no effects (-4.3 LU) |
| 11 | [Heavy crunch, ember pushed, sag 0](docs/samples/11%20Heavy%20crunch%2C%20ember%20pushed%2C%20sag%200%20-%20volume%207%2C%20body%209%2C%20master%2010%20-%20no%20effects.opus) | volume 7, body 9, master 10 - no effects |
| 12 | [Heavy crunch, ember pushed, sag 5](docs/samples/12%20Heavy%20crunch%2C%20ember%20pushed%2C%20sag%205%20-%20volume%207%2C%20body%209%2C%20master%2010%20-%20no%20effects.opus) | volume 7, body 9, master 10 - no effects (-2.6 LU) |
| 13 | [Heavy crunch, ember pushed, sag 10](docs/samples/13%20Heavy%20crunch%2C%20ember%20pushed%2C%20sag%2010%20-%20volume%207%2C%20body%209%2C%20master%2010%20-%20no%20effects.opus) | volume 7, body 9, master 10 - no effects (-4.4 LU) |
| 14 | [Clean, Kintsugi Station](docs/samples/14%20Clean%2C%20Kintsugi%20Station%20-%20the%20default%20-%20chorus%203%2C%20echo%203%20at%20380%20ms%2C%20age%203%2C%20reverb%204.opus) | the default - chorus 3, echo 3 at 380 ms, age 3, reverb 4 |
| 15 | [Clean, Dimension wash](docs/samples/15%20Clean%2C%20Dimension%20wash%20-%20glass%203%20-%20chorus%204%20at%20rate%202%2C%20echo%202%20at%20420%20ms%2C%20reverb%206%2C%20decay%207.opus) | glass 3 - chorus 4 at rate 2, echo 2 at 420 ms, reverb 6, decay 7 |
| 16 | [Clean, blue cascade](docs/samples/16%20Clean%2C%20blue%20cascade%20-%20body%203%20-%20chorus%205%2C%20feedback%202%2C%20echo%206%20at%20440%20ms%2C%20repeats%206%2C%20age%202%2C%20reverb%206%2C%20decay%208%2C%20shimmer%202.opus) | body 3 - chorus 5, feedback 2, echo 6 at 440 ms, repeats 6, age 2, reverb 6, decay 8, shimmer 2 |
| 17 | [Clean, underwater glass](docs/samples/17%20Clean%2C%20underwater%20glass%20-%20volume%204%2C%20body%206%2C%20master%206%2C%20glass%207%20-%20chorus%208%20at%20rate%202.5%2C%20feedback%206%2C%20echo%203%20at%20300%20ms%2C%20reverb%204.opus) | volume 4, body 6, master 6, glass 7 - chorus 8 at rate 2.5, feedback 6, echo 3 at 300 ms, reverb 4 |
| 18 | [Clean, tape echoes](docs/samples/18%20Clean%2C%20tape%20echoes%20-%20volume%204%2C%20body%205%20-%20echo%206%20at%20360%20ms%2C%20repeats%206%2C%20age%209%2C%20reverb%203.opus) | volume 4, body 5 - echo 6 at 360 ms, repeats 6, age 9, reverb 3 |
| 19 | [Clean, swell and cathedral](docs/samples/19%20Clean%2C%20swell%20and%20cathedral%20-%20volume%204%2C%20body%206%2C%20glass%206%2C%20clip%203%20-%20swell%206%2C%20chorus%203%2C%20echo%205%20at%20520%20ms%2C%20reverb%208%2C%20decay%209%2C%20shimmer%204.opus) | volume 4, body 6, glass 6, clip 3 - swell 6, chorus 3, echo 5 at 520 ms, reverb 8, decay 9, shimmer 4 |
| 20 | [Edge of breakup, overdrive](docs/samples/20%20Edge%20of%20breakup%2C%20overdrive%20-%20drive%207%20-%20no%20effects.opus) | drive 7 - no effects |
| 21 | [Edge of breakup, overdrive and fuzz](docs/samples/21%20Edge%20of%20breakup%2C%20overdrive%20and%20fuzz%20-%20drive%206%2C%20fuzz%205%20-%20no%20effects.opus) | drive 6, fuzz 5 - no effects |
| 22 | [Crunch, fuzz](docs/samples/22%20Crunch%2C%20fuzz%20-%20drive%206%2C%20fuzz%2010%20-%20no%20effects.opus) | drive 6, fuzz 10 - no effects |
| 23 | [Edge of breakup, honey and fuzz](docs/samples/23%20Edge%20of%20breakup%2C%20honey%20and%20fuzz%20-%20drive%206%2C%20fuzz%205%2C%20body%205%20-%20chorus%203%2C%20echo%204%20at%20480%20ms%2C%20age%206%2C%20reverb%205.opus) | drive 6, fuzz 5, body 5 - chorus 3, echo 4 at 480 ms, age 6, reverb 5 |
| 24 | [Clean, clip 3](docs/samples/24%20Clean%2C%20clip%203%20-%20volume%205%2C%20treble%206%2C%20body%204%2C%20glass%201%20-%20no%20effects.opus) | volume 5, treble 6, body 4, glass 1 - no effects |
| 25 | [Edge of breakup, clip 6](docs/samples/25%20Edge%20of%20breakup%2C%20clip%206%20-%20volume%205%2C%20treble%206%2C%20body%204%2C%20glass%201%20-%20no%20effects.opus) | volume 5, treble 6, body 4, glass 1 - no effects |
| 26 | [Crunch, clip 10](docs/samples/26%20Crunch%2C%20clip%2010%20-%20volume%205%2C%20treble%206%2C%20body%204%2C%20glass%201%20-%20no%20effects.opus) | volume 5, treble 6, body 4, glass 1 - no effects |

## The knobs

Each control, what it does to the sound, and the part of the circuit it is. The same text is in the plug-in: hover over any control.

**The pedal** (in front of the amp)

- **Drive**: A JFET overdrive in front of the amp. The lower half of the knob is a push that thickens the notes and leans on the amp a little, at its lowest level with the pedal switched out; the upper half is a warm, singing overdrive that darkens as it comes up. 0 switches the pedal out, and the amp is exactly as it is without it. *Circuit:* a J201 input follower, the Drive pot (100k, a custom law, over 13.7k), then a J201 gain stage (15k drain, 470R source) into J201 followers, all on a 9 V rail; the Drive pot's second gang opens the overdrive's low-pass from 2.9 kHz at the top to 21 kHz at the bottom.
- **Fuzz**: Blends from the overdrive (0) to a fuzz (10), the way overdrive/fuzz blender pedals do. The fuzz is a starved JFET stage: it squares the notes off unevenly, and a hard chord drives it into gate conduction, so it sags and sputters while soft notes stay round. In between, you hear the two together. *Circuit:* a 100k lin pot from the overdrive's output to the fuzz's, its wiper into a J201 follower. The overdrive is a second 15k/470R J201 stage; the fuzz is a J201 with its source grounded and its drain starved (15k), coupled through 1n so its bass stays tight.
- **Level**: The pedal's output into the amp. About 5 is the amp's own level at moderate Drive; above it the pedal pushes the amp itself harder. *Circuit:* a 100k log pot after the blend.

**The amp**

- **Volume**: How hard the first JFET stages are driven, and so how much the amp distorts. Up to about 5 it rings clean even when you dig in; past 6 its edges start to tear, and it still cleans up when you play softly. *Circuit:* the first J201 stage and the volume pot (47k, a custom law: the usual exponential from 3 up, an even 4.6 dB per number below) feeding the Top Boost stage.
- **Treble**: The top of the stack. Treble and bass lean on each other, so move them slowly. *Circuit:* the treble pot (100k, a law measured so its change of tone is spread evenly) of the Top Boost tone stack.
- **Bass**: The low end of a Top Boost stack, which mostly fills in its low-mid scoop as it rises, evenly over its whole travel. High bass with high volume blooms into a soft growl. *Circuit:* a 7.5k rheostat (custom law) from the bass cap toward ground, in series with Body.
- **Body**: Low is the scooped chime of a Top Boost (about 3 is the classic); up is fuller, flatter, thicker mids, the warm British clean. *Circuit:* the rest of the stack's resistance to ground below the bass cap (a 2.5k rheostat, custom law), under Bass.
- **Cut**: Files the sharpest edge off the treble after the tone stack, darker and darker toward 10, evenly across the knob. *Circuit:* a 100k pot in series with 25.4 nF (two 50.8 nF in series) across the phase inverter's two sides, through 7.32k per side; an even ratio of resistance per number, 101k to 1k.
- **Master**: How hard the power stage is pushed (a J201 pair with a junction limiter, built to bend like four EL84 valves). Higher is more compression and a warm, rounded edge. *Circuit:* the master pot (100k, a log law from 7 up and an even 4 dB per number below it, fading to off under 1) before the phase inverter.
- **Sag**: The power stage's supply gives under the playing, the way a valve rectifier's does: dig in and the notes break up sooner, squeeze and ring on longer, and the amp sits lower while you play hard (at 10, about 6 dB at a pushed setting), and the pick's attack stands out from the squeezed note after it; play softly and it stays as it was. Each quarter of the knob adds about a dB more of that give. It matters most when the amp is pushed. 0 is a stiff supply. *Circuit:* the power pair's own 24 V rail (an LM317), pulled down by the power amp's load current through an emulated source resistance: it droops within 2 ms, recovers over 0.1 s, at most 6.3 V. The Sag pot (a dual-gang digital pot) sets the resistance and the most droop.
- **Glass**: At 0 the speaker shapes the sound, like a valve amp with no feedback, loose and blooming; up gives tighter lows and a flatter, steadier, cleaner response, toward solid-state glass, evenly across the knob. *Circuit:* global feedback from the speaker to the phase inverter's second gate, through 1.47k and a 100k pot (a law that makes the feedback's effect rise evenly) into 100R ‖ 470n.
- **Clip**: Changes how the amp distorts, not how much. Volume sets the amount; at 0 the distortion is the JFET stages' soft squash, and turning Clip up hands the same amount, as heard, to red LEDs that clip harder and unevenly (one side before the other), while the stage before them is driven less: the loudness and the amount of distortion stay put while the edge turns flatter, buzzier and rougher. Where the amp is clean there is little to hand over, so there Clip is subtle; below Volume 1.5 it does nothing. 0 switches it out. The idea is the diode clipping of Marshall's split-channel JCM800 heads (2205/2210, 1982), carried into the Silver Jubilee 2555 (1987), which used LEDs. *Circuit:* a controller reads the Clip pot and sets three digital pots from it and Volume: a divider ahead of the Volume network (the Top Boost stage's drive), an OPA2134 drive stage after the Top Boost follower into a red LED and two 1N4007s one way and a red LED and one 1N4007 the other, and the OPA2134's makeup into the tone stack, by tables measured to hold the perceived distortion and the loudness.
- **Output**: In decibels. It doesn't change the tone. *Circuit:* the final level, after the speaker.

**The air**

- **Chorus**: Two bucket-brigade lines swept in opposite directions by one LFO, so while one delay grows the other shrinks and their wobbles cancel: low settings just widen and thicken the sound with almost no movement, as the Boss Dimension C and Roland Dimension D do. Turning it up deepens the sweep and the wet level toward a classic deep chorus (the Electro-Harmonix Clone Theory's territory). Each speaker gets its own line plus the other one inverted, so it is wide in stereo and still solid in mono. 0 is off. *Circuit:* two 1024-stage BBDs (Coolaudio V3207), each between pre-emphasis, a compander (an SSI2162 VCA, 2:1 and 1:2), 4-pole 9 kHz anti-alias and reconstruction filters, and de-emphasis; a dual-gang 100k pot sets the clock's sweep (+/-6% to +/-36%, centre 185 to 105 kHz, so 2.7 to 4.9 ms) and the wet level.
- **Rate**: How fast the chorus sweeps, from a slow tide (0.08 Hz) to a vibrato-like flutter (6 Hz). About 3 is the Dimension's own pace. *Circuit:* the triangle LFO (100k pot) that moves the BBDs' clock (a CD4046 VCO and a CD4013 for the two clock phases), so the delay follows 1/f, the bucket brigade's own law.
- **Feedback**: Sends each chorus line back into itself, so the sweep starts to ring: a resonant, flanging shimmer, as on the Electro-Harmonix Polychorus. 0 is a plain chorus. *Circuit:* each BBD's output summed back into its input (100k pot, up to 0.72).
- **Echo**: The level of two echoes, left and right, the right half again as long, answering each other: repeats stacked the way Robin Guthrie stacks them. 0 is off. *Circuit:* two delay lines, each feeding the other (ping-pong), on the DSP chip.
- **Time**: The left echo's time, 60 ms to 1 s (the right is half again as long). A move glides, the way tape changes speed. *Circuit:* the delay lines' length.
- **Repeats**: How long the echoes keep answering each other. Near 10 they hang in the air a long time. *Circuit:* the feedback between the lines (up to 0.93, held under 1 at every Age).
- **Age**: 0 is a 1980s rack digital delay: clean first echo, then darker repeats through a 6 dB/octave low-pass in the feedback (6 kHz), and a gentle sine modulation, as in the Yamaha D1500 that Robin Guthrie used. Turning it up carries it continuously to tape: the low-pass falls to 2.4 kHz so each repeat is darker than the last, wow and flutter replace the sine, the heads' bass bump rises, and the repeats saturate. *Circuit:* the delay's loop filters, modulation and saturation, on the DSP chip.
- **Reverb**: The level of a long, slowly swirling ambient reverb, stereo in and stereo out: eight long delay lines mixed into each other, each moved by its own slow LFO so the tail swirls instead of ringing. 0 is off. *Circuit:* an 8-line feedback delay network on the DSP chip.
- **Decay**: How long the reverb rings, from 1.6 to 25 seconds. The highs fade first (never longer than 5 s), so long tails stay soft. *Circuit:* the network's loop gain and its absorbent filters.
- **Shimmer**: Octaves gather in the reverb's tail, a soft halo above the note. 0 is none. *Circuit:* two of the eight lines crossfade toward an octave-up reading of themselves (two heads sweeping a 50 ms window), so the loop's gain stays below one.
- **Swell**: Fades every new note in, like a volume pedal under your foot. 0 is off; higher is slower, longer swells. *Circuit:* an envelope follower opening a JFET attenuator (analog in hardware).

Eight presets are in your DAW's preset menu, starting with *Kintsugi Station*: Kintsugi Station, Dimension Wash, Blue Cascade, Underwater Glass, Tape and Embers, Honey and Fuzz, Swell and Cathedral, and Bare Chime (the amp alone, for a pedalboard).

## The circuit

Each JFET stage was chosen by sweeping J201 resistor values in ngspice and matching its transfer curve to the valve stage it replaces (Koren 12AX7, Munro EL84). The error is RMS over the stage's whole input range, as a share of its output swing.

| Stage | J201 circuit | Shape error |
|---|---|---|
| V1, the bright input triode | 22k drain, 100R source bypassed by 470u, 24 V | 0.92% |
| Top Boost gain stage | 82k drain, 3.3k source bypassed by 10u, into a J201 follower | 1.18% |
| Phase inverter (long-tailed pair) | J201 pair, 47k drains, 47R per side, 47k tail | 0.68% |
| Four EL84s, push-pull | J201 pair, 4.7k drains, 1k per side, 6.8k tail, plus a limiter of 4 gate junctions each way through 4.7k | 0.80% shape, 3.1% middle slope |

Every pot is 100k or less (Volume 47k; Treble, Master, Cut, Clip, Glass and Sag 100k; Bass 7.5k and Body 2.5k), so a production amp could recall presets with digital pots, and the custom laws are digital pots too. Networks whose valve-era values were higher are scaled (R ÷ 10, C × 10). Glass was the last: since 2.1 a 100k pot, and since 2.2 1.47k plus the pot into 100R ‖ 470n, at full Glass the same divider and pole as the old 91k + 1M into 4.7k ‖ 10n.

**Sag** (2.2) is the supply's source impedance, put back. The power pair runs on its own 24 V rail, an LM317 whose adjust node (4.53k ‖ 1u, 4.5 ms) is pulled down by the power amp's load current, read from the current-drive sense resistor and rectified (×50), through an ideal-diode hold (1u: 2.2k to charge it, the droop; 100k bleeding it, the recovery, 0.1 s). The Sag pot sets the emulated resistance, 23 Ω at 10, and with its second gang the most droop (6.3 V at 10); it carries no supply current. The rail feeds the pair's drains and its bias (100k from the rail and 95k from −15 V: 4 V at 24 V, falling 0.49 V per volt of droop), so as it sinks the pair's tail current sinks faster and its swing shrinks: hard picking breaks up earlier, soft picking barely draws on the supply. It never falls below 17.7 V, and at 0 the circuit is out and the rail is a stiff 24 V. Nothing else moves it: no term for overdrive and no slower stage, so a held note never swells back (the sanity suite checks it).

**Clip** (2.2) is a character knob: it holds the amount of distortion, as heard, and moves where it comes from. A controller sets three digital pots from Clip and Volume: gang B, a divider at the input of the buffer ahead of the Volume network, drives the Top Boost stage less (by Clip 10, no harder than at Volume 1.5, at most 24 dB less); gang A, an OPA2134 non-inverting stage on the follower's output (through 1u and 39k / 4.7k), drives the LED strings (4.7k into node K) harder; and the other half of the OPA2134 makes up the level. Their tables ([`source/dsp/RinduClipTables.h`](source/dsp/RinduClipTables.h), written by [`tools/clip_calibrate.py`](tools/clip_calibrate.py)) are measured per Volume and Clip unit to hold the perceived distortion (Rnonlin, Tan et al. 2004, as the sanity suite's clip_character check measures it) and the loudness where Clip 0 has them. The 2.0 and 2.1 Clip clamped the node between the follower and the stack itself, which starved the stages after it; the first 2.2 designs added distortion at every Volume.

**Checked against SPICE.** [`hardware/verify/verify_rindu.py`](hardware/verify/verify_rindu.py) runs the netlist ([`hardware/spice/rindu.cir.tmpl`](hardware/spice/rindu.cir.tmpl)) in ngspice and the plug-in's own circuit on the same tone bursts (440 Hz, -40 to -4 dBFS), or on a plucked string. Since 2.1 the netlist runs all the way to the speaker: the LM3886, the speaker's electrical model, Glass and Sag. It compares eight nodes, from the first drain to the speaker, and reports the residual after DC is removed, then the speaker's fundamental and THD for each burst, and the Sag rail.

| Setting | Residual, eight nodes | Speaker: fundamental, THD (4 levels) | Sag rail, lowest (ngspice / plug-in) |
|---|---|---|---|
| volume 3 (the default) | -40 to -47 dB | within 0.09 dB, 0.1 points | |
| volume 5, clip 6 | -39 to -49 dB | within 0.09 dB, 0.2 points | |
| volume 3, clip 10 | -35 to -47 dB | within 0.10 dB, 0.3 points | |
| volume 8, clip 3 | -22 to -47 dB | within 0.10 dB, 0.5 points | |
| volume 4, body 7, master 5, glass 9 | -40 to -47 dB | within 0.08 dB, 0.2 points | |
| volume 4, bass 10 | -41 to -47 dB | within 0.10 dB, 0.2 points | |
| volume 8, master 9 | -22 to -47 dB | within 0.10 dB, 0.4 points | |
| volume 7, treble 5, cut 4, master 9 (Torn chime) | -33 to -47 dB | within 0.09 dB, 0.3 points | |
| the same, sag 5 | -34 to -47 dB | within 0.09 dB, 0.2 points | 19.32 / 19.31 V |
| the same, sag 10 | -35 to -47 dB | within 0.08 dB, 0.1 points | 18.56 / 18.56 V |
| volume 5, master 8, sag 10 | -39 to -48 dB | within 0.09 dB, 0.2 points | 18.56 / 18.56 V |
| everything on 10, clip 10 | -18 to -47 dB | within 0.01 dB, 0.3 points | |
| everything on 10, glass 10, sag 10 | -18 to -47 dB | within 0.03 dB, 0.4 points | 18.56 / 18.56 V |

At sag 10 the rail droops to 63% within 1 to 12 ms of each burst (later for softer bursts), in both. On a hard plucked string at the Torn chime setting with sag 10 the rail sinks 5.44 / 5.44 V and sits at 19.10 / 19.15, 18.61 / 18.62 and 18.56 / 18.56 V 0.1, 0.3 and 0.5 s after the pluck. Everything on 10 is the loosest match: when every stage clips at once, small timing differences between the two solvers show up as residual, though the speaker's level and THD still agree. In ngspice the Clip drive stage and makeup are behavioural sources clamped at the OPA2134's ±16.5 V swing (rounded within 20 mV), where the plug-in's clamp is hard: a hard clamp stops ngspice at a too-small timestep.

[`hardware/README.md`](hardware/README.md) describes the schematic, lists the parts, and explains how to run the verification.

## What changed in 2.2

- **Clip, redesigned as a character knob.** Volume sets how much the amp distorts and Clip sets how: it holds the amount of distortion as heard (the perceptual measure the sanity suite's clip_character check uses) and the loudness where Clip 0 has them, and hands the distortion from the JFET stages' soft squash to the red LEDs. Three digital pots do it, set from Clip and Volume by measured tables: the Top Boost stage's drive comes down, the LEDs' drive goes up, and a makeup holds the level. Where the amp is clean, Clip is subtle by design. It replaces both earlier 2.2 Clips (a fixed 2-23× drive, then an overdrive that added distortion at every Volume); the 2.0 and 2.1 Clip clamped the node it sat on.
- **Every knob spread across its travel.** Volume's law no longer turns straight near 0 (its bottom two numbers moved 5-6 dB each and the lowest band 15 dB in half a number): below 3 it carries on at the law's own 4.6 dB per number. Glass's law makes the feedback's effect rise evenly (its first number did three times the median's work and its last moved the level 1.4 dB). Master falls 4 dB per number below 7 (5 before). Sag's pot follows 1 − (1 − x)², so half way already does a real share. The pedal at its lowest is level with bypass at every setting the suite plays (it was 1-2.4 dB under at the chimey ones): the overdrive's low-pass opens at the bottom of the Drive knob (its second gang), and the Drive pot sits over 13.7k.
- **Sag, redesigned** as the supply's source impedance: the power pair's rail droops with the power amp's load current through an emulated resistance, within 2 ms, and recovers over 0.1 s, with nothing else moving it (no swell after a note). At the Torn chime setting, Sag 5 and 10 take soft-picking distortion from 9.1% to 13.5% and 17.7% at 2.4 and 4.5 dB less level (2.1's Sag 10: 11.5%); with Body 9 and Master 10, from 7.6% to 12.0% and 16.8%; at Volume 5, Master 8 hard picking goes from 7.3% to 11.4% and 16.4% while soft picking stays clean, and the tail decays a fifth more slowly (3.2 dB/s instead of 3.9). Sag 0 is unchanged.
- **Bass no longer falls off a cliff at its top.** At full Bass the treble pot's bottom was shorted through the bass pot to Body and ground, so the lows fell 17 dB between Bass 9 and 10 (since 2.0). A 33k in series with the bass pot's top stops it; the default moves by at most 0.23 dB (at 50 Hz).
- **The pedal at its lowest is level with the pedal switched out** (within 0.3 dB on a guitar DI; it was 3 dB quieter): the Drive pot's bottom resistor is 13k instead of 8.2k, and its law 6% instead of 10% log, so Drive 5 and up are as they were.
- **Swell** keeps time at every host rate (at 96 and 192 kHz it re-fired on every waveform cycle and muted the guitar), and opens over 20 ms when switched out. Echo and Reverb turned to 0 now fade their tails out (they stopped dead, with a click); Master, Output, the echo's Age modulation and the reverb's Decay and Shimmer glide instead of jumping. The reverb's highs die at the same rate in Hz at every host rate, and the oversampling filters sit under the host's Nyquist at 22.05 and 32 kHz.
- **The air, rebuilt for ambient, layered clean playing** (the knobs above). The chorus is two bucket-brigade lines swept in opposite directions, from a steady Dimension-style widening to a deep chorus, with **Feedback** toward a flanging shimmer, in true stereo. The delay starts as a dark, modulated 1980s rack digital delay and **Age** carries it continuously to tape. The reverb decays for 1.6 to 25 seconds with a swirling tail and an optional octave **Shimmer**.
- **A pedal in front**: a JFET overdrive (**Drive**) blending into a starved JFET fuzz (**Fuzz**), with **Level**, designed as a J201 circuit and checked against ngspice (hardware/). At 0 it is switched out, bit for bit, and the amp is a pedal platform as before: the sanity suite now checks that, and that the pedal at sensible settings keeps the amp's touch, dynamics and chords (below).
- **The voice leans a little further toward its Orange side.** The speaker and mic filters moved a quarter of the way toward the Orange-clean captures they were fitted to: at the same loudness the lows are 0.2 dB lower, the low mids 0.4, and the presence 0.8 to 1.3 dB and the air (6-20 kHz) 1.5 to 2.3 dB higher. The distortion is unchanged. Its distance from the Orange captures fell from 3.4 to 2.7 dB rms.
- **Eight new presets** toward ambient clean playing, the drive and fuzz blend among them, and **twenty-six samples**.
- **More checks** against faults that once slipped through (below): random settings of every knob, knob moves while a chord rings, effects at their extremes, mono sums, every host rate from 44.1 to 192 kHz, every preset, no pumping on held chords with the effects in and out, tone knobs judged by the spectrum's shape, and pluginval at strictness 10 on every CI build.
- CPU: with every effect on and the pedal blending overdrive and fuzz, within about 15% of 2.1.1.

## What changed in 2.1

- **Sag**, a new knob and a real supply circuit (above).
- **Glass** is a 100k pot now, the last one over 100k, with the same response.
- **The hot settings clean up when you play softly.** In 2.0 the phase inverter drove the power pair ten times past its knee, so Torn chime and Volume 10 were fully distorted even at soft picking (distortion within 2 dB of the fundamental at -30 dBFS) and barely cleaned up (1 to 2 dB). The stage between the pairs now attenuates (×0.6 instead of ×2.14) and the master divider is 0.28 instead of 0.395: soft picking at Torn chime is now 12.5 dB under the fundamental and cleans up by 11 dB, Volume 10 by 12 dB. The default setting rings cleaner when you dig in, and the output is level-matched to 2.0 at the default.
- **The LM3886 never reaches its rails.** In 2.0 its rails clipped the peaks at every setting, by up to 14 dB at the hot ones, because in current drive the speaker's resonance raises the voltage fivefold. Its input is now padded 16.5 dB, and Glass's pickoff gains the same, so its loop gain is unchanged.
- **Master** keeps its law from 7 up; below 7 it now moves an even 5 dB per number. The old law's kink at 5 made one step almost 9 dB once the power stage stopped saturating everything.
- **The samples were redone**: seventeen, from clean to heavy crunch, with the tone knobs spread wide, two Sag series at one shared gain, and no compression after the amp. Each name starts with what the setting measures.

## Build it yourself

```
git clone --recursive https://github.com/ClayShentrup/rindu
cd rindu
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release --target Rindu_All Rindu_CLAP
```

The whole sound is in [`source/dsp/Rindu.h`](source/dsp/Rindu.h), with the JFET solvers in [`source/dsp/JfetKit.h`](source/dsp/JfetKit.h). `tools/rindu_cli` renders a WAV file through it offline (`rindu_cli in.wav out.wav volume=4 drive=5 chorus=5 echo=4 reverb=5 ...`, the plug-in's parameter names). `tools/render_samples.py` rebuilds the listening samples from [`docs/samples/permutations.txt`](docs/samples/permutations.txt) (level matching and a -1.5 dBFS peak limiter only, then Opus, 128 kbps VBR, from the float renders). A line's optional `|group=NAME` makes a series share one gain, and the offsets go to `docs/samples/levels.json`. It measures each setting first and refuses to run if a name's first words (Clean, Edge of breakup, Crunch, Heavy crunch) disagree with the distortion of a 196 Hz tone at medium picking; `render_samples.py --check-labels` runs just that, in CI.

## Tests

`ctest --test-dir build -C Release` runs [`tests/rindu_tests.cpp`](tests/rindu_tests.cpp), 63 checks, on every CI build for macOS and Windows:

- **Goldens.** Fifteen input/output pairs (plucked strings through the amp, the pedal and the effects; one with Sag at 7) must match [`tests/golden`](tests/golden) to -100 dB, so any change to the sound fails.
- **Convergence.** A 1 ppm change at the input must move the output by no more than -95 dB at eight settings. No JFET solve may run out of iterations anywhere in the suite.
- **High notes.** Hard high notes, with Clip and without, must stay clean of subharmonics and aliasing.
- **Exact solvers.** J201 gate conduction, the LED strings, the drain and tail currents of both J201 pairs, and the state-space tone stack are checked against their exact equations.
- **Knob moves.** Moving Treble, Body, Glass, Volume, Clip or Sag mid-note must not click, nor switching Sag in from 0 or back out to 0.
- **Sag.** At 0 the rail stays exactly 24 V and the circuit is out; at 5 and 10 a hard note pulls it down, never below its 18.6 V floor; it recovers within half a second; more Sag lets a held note settle lower; turned back to 0 it switches out once the rail has recovered; the rail's steady state matches its equation; it droops within 12 ms of a load and recovers in 30 to 150 ms (measured: 7 and 104 ms).
- **Denormals.** Silence after 20 s of it may cost no more than playing, with no flush-to-zero (the browser's WebAssembly has none): every effect, the pedal and Sag in.
- **Rails.** With everything on 10 and hard plucks, the speaker voltage stays inside the LM3886's rails (under 80% of them).
- **Stability.** The Glass feedback loop must settle after an impulse at every corner of Glass, Cut and Master.
- **Extremes.** Everything on 0 and everything on 10 must stay finite with an 8× hot input and fall silent afterwards.
- **The pedal.** Drive 0 switches it out bit for bit; its stage tables match the exact J201 solve (within 0.4 mV) and its conducting-gate tables the exact clamp (within 2 nV); nudging Drive, Fuzz or Level mid-note doesn't click.
- **The air.** The chorus's BBD clock stays inside the V3207's 10-200 kHz at every setting; the reverb's decay time matches the knob (within 25%, measured from 1.6 to 25 s); every effect on 10 (feedback, repeats and shimmer too) stays bounded and dies away; echo and reverb switched back in start from rest; nudging Chorus, Feedback, Age, Decay or Shimmer mid-note doesn't click.

When the sound is meant to change, `rindu_tests --update` rewrites the goldens in the same commit.

**Sample files.** [`tools/check_samples.py`](tools/check_samples.py) checks every published sample on each CI build: Opus at 48 kHz in two channels (neither silent or flipped), within 1 LU of -18 LUFS (or of the offset `docs/samples/levels.json` declares for a series), true peak at or below -1 dBTP, no quiet holes, and lengths that match. Run it on the live page too: `python3 tools/check_samples.py https://clayshentrup.github.io/rindu/`.

**Sanity suite.** [`tools/amp_sanity.py`](tools/amp_sanity.py) (the suite shared by all three amps) runs the offline renderer through checks for the faults that make an amp sound broken rather than different, every one of which once slipped through on one of them: blocking (dropouts as a gain knob rises), level collapse, compression running backwards, hiss brought up into the playing, an amp that no longer cleans up when you pick softly, aliasing on the top notes, self-oscillation, DC and ringing tails at extreme settings, level jumps between knob steps, dead knobs, 44.1 / 48 / 96 kHz disagreeing, either output channel dropping out with the effects in, and the pedal in front (at 0 switched out bit for bit; at sensible settings the pedal and amp still clean up, keep their dynamics and keep two-note chords apart). Since 2.2 it also runs:
- **range**: each character knob makes a large measurable difference across its travel. Drive: distortion +24 to +28 dB from 0 to 10. Clip: at Volume 2, 4, 6 and 8 distortion +2.6 to +27 dB and compression +3 to +17 dB; at Volume 10 and the Torn chime setting, where the amp already clips, it is held to its compression (+9 to +11 dB). Sag: soft-picking distortion +3 dB or more from 0 to 10 and +2 dB already at 5, with the steady level falling by 0.5 to the window's limit.
- **pump** and **pump_fx**: a held chord (plucked, and steady sines in exact ratios, flat and dying) may never rise more than 1 dB after its first 150 ms, at every Sag and Master setting, cab off, each channel on its own, effects out and in (with effects in, against the same setting at Sag 0). Worst: 0.89 dB.
- **fuzz**: 300 seeded random settings of every knob, effects and pedal included, extremes over-weighted: NaN, DC, runaway or self-oscillation (Echo with Repeats 9 and up is allowed to ring on, and must still decay), silence, one channel collapsing, blocking; aliasing is reported (WARN above -40 dB: 2 of 300 settings, both a pedal at Level 10 into Volume 7.5, Master 9-10 and Treble 9-10, at -35 and -37 dB, an 8x engine's limit at combinations past every corner).
- **clicks**: 200 random knob moves, from one random setting to another value, while a chord rings: the largest step in the 20 ms after the move under 3 times the largest before and after it (worst 2.4).
- **fxmax**, **mono**, **rates_all**, **presets**, **tone**, **cpu**: effects at their extremes (Chorus Feedback 10, Repeats 10, Decay 25 s, Shimmer 10) stay bounded and die away; the stereo chorus, echo and reverb summed to mono lose at most 3 dB with no third octave emptied (worst -1.8 dB, -4.2 dB in one band); every rate from 44.1 to 192 kHz with the effects in agrees with 48 kHz; every factory preset is finite, clean of DC and blocking, cleans up, doesn't pump, stays near the others' loudness and under -1 dBFS; tone knobs move the spectrum's shape across their travel (a stretch that barely moves it is reported); a silent tail costs no more than playing.

Every signal is synthetic, so CI runs it on each build: `python3 tools/amp_sanity.py tests/sanity/rindu.json --cli build/rindu_cli` (add `--quick` for the short version). Limits are at the top of the file; WARN lines are reported but don't fail the build. Rindu's spec ([`tests/sanity/rindu.json`](tests/sanity/rindu.json)) holds soft-picking distortion under -10 dB at every single knob's maximum and at the Torn Chime, Clip lead and pushed Sag settings, because it is a chime amp that breaks up at the edges.

**pluginval.** Every CI build validates the VST3 with [pluginval](https://github.com/Tracktion/pluginval) at strictness 10: on macOS at every host rate from 44.1 to 192 kHz and block sizes from 32 to 1024, including state save and restore and parameter fuzzing.

**Browser engine.** [`web/rindu_web.cpp`](web/rindu_web.cpp) is the plug-in's engine behind a small C API; `tools/build_web.sh` compiles it with Emscripten into `docs/play/rindu.wasm` and records the hashes of its sources in `docs/play/build.json`, which CI checks. [`tools/web_parity.mjs`](tools/web_parity.mjs) renders a recording through the WebAssembly engine and the native renderer at every setting in [`web/parity.json`](web/parity.json), including the 6 s tail, and fails if any sample, left or right, differs by more than -100 dB re peak (against a native build without fused multiply-add, which WebAssembly lacks, -135 dB; it measures about -140, the last bit of the float output). [`tools/worklet_test.mjs`](tools/worklet_test.mjs) runs the player's audio thread with the real engine on a simulated clock: knob changes reach the engine within 100 ms however busy the device, and buffered playback is sample-for-sample the same as real time, knob moves included.

## Credits

Circuit references: the Vox AC30/6 and Top Boost drawings collected at [voxac30.org.uk](https://www.voxac30.org.uk/), the Roland JC-120 service schematic, and the Orange AD30 main board. Tube models by [Norman Koren](https://www.normankoren.com/Audio/Tubemodspice_article.html) and [Duncan Munro](https://www.duncanamps.com/). J201 model from the vendor datasheet. Simulated in [ngspice](https://ngspice.sourceforge.io/). Built with [JUCE](https://juce.com) and [clap-juce-extensions](https://github.com/free-audio/clap-juce-extensions). The wordmark is set in [Poiret One](https://fonts.google.com/specimen/Poiret+One) by Denis Masharov (SIL Open Font License).

Vox, AC30, Roland, Jazz Chorus, JC-120, Dimension, Boss, Orange, Marshall, JCM800, Silver Jubilee, Electro-Harmonix, Clone Theory, Polychorus and Yamaha are trademarks of their owners. They are named here only to describe the circuits studied, and this project is not affiliated with them.

Licensed under the [GNU AGPL v3](LICENSE).

*for kintsugi station*
