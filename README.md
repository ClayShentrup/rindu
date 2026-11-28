# rindu

![Rindu](docs/screenshot.png)

*Rindu* means longing in Indonesian.

Rindu is one guitar amp that carries three sounds: the chime of a British Top Boost amp, the glass of a Japanese solid-state stereo chorus amp, and the warmth of a British valve clean. They aren't three channels. You move between them with the knobs. The air around the amp comes with it: a bucket-brigade chorus split across two speakers, two echoes that answer each other, a long hall, and a swell that fades each note in.

The amp is designed as a real circuit first: J201 JFET stages, each matched in SPICE to the valve stage it replaces, a J201 long-tailed pair, a J201 pair with a junction limiter in place of four EL84s, a power supply that sags under load, and an LM3886 class AB power amp. The plug-in simulates that netlist, sample by sample.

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

Every sample uses one guitar part: the lead from Broken Ladder's *the puzzle remains*, played on a Gretsch Duo Jet and recorded straight in with no processing. It runs through Rindu at seventeen settings, alone. Each file is named by what it measurably is first (the distortion of a 196 Hz tone at medium picking, cab off: under 5% is Clean, 5-15% Edge of breakup, 15-30% Crunch, over 30% Heavy crunch), then by its knobs. There is no compression after the amp: each file is only level-matched to -18 LUFS, with a peak limiter at -1.5 dBFS, so you hear the amp's own dynamics. The two Sag series (10-13 and 14-16) each share the gain of their Sag 0 file, so you hear the supply give: the level drops by the amount shown.

| | | Settings |
|---|---|---|
| 01 | [Clean, bare chime](docs/samples/01%20Clean%2C%20bare%20chime%20-%20volume%202%2C%20treble%206%2C%20bass%204%2C%20body%202%2C%20cut%202%2C%20glass%200%20-%20no%20effects.opus) | volume 2, treble 6, bass 4, body 2, cut 2, glass 0 - no effects |
| 02 | [Clean, chime and water](docs/samples/02%20Clean%2C%20chime%20and%20water%20-%20volume%203%2C%20treble%206%2C%20bass%204%2C%20body%203%2C%20glass%202%20-%20chorus%203%2C%20echoes%203%20at%20250%20ms%2C%20hall%203.opus) | volume 3, treble 6, bass 4, body 3, glass 2 - chorus 3, echoes 3 at 250 ms, hall 3 |
| 03 | [Clean, bright glass](docs/samples/03%20Clean%2C%20bright%20glass%20-%20volume%204%2C%20treble%208%2C%20bass%203%2C%20body%207%2C%20cut%200%2C%20master%205%2C%20glass%209%20-%20no%20effects.opus) | volume 4, treble 8, bass 3, body 7, cut 0, master 5, glass 9 - no effects |
| 04 | [Clean, glass and water](docs/samples/04%20Clean%2C%20glass%20and%20water%20-%20volume%204%2C%20treble%206%2C%20body%207%2C%20master%205%2C%20glass%209%20-%20chorus%205%2C%20echoes%202%20at%20330%20ms%2C%20hall%203.opus) | volume 4, treble 6, body 7, master 5, glass 9 - chorus 5, echoes 2 at 330 ms, hall 3 |
| 05 | [Clean, ember](docs/samples/05%20Clean%2C%20ember%20-%20volume%204%2C%20treble%205%2C%20bass%205%2C%20body%209%2C%20cut%204%2C%20master%209%20-%20no%20effects.opus) | volume 4, treble 5, bass 5, body 9, cut 4, master 9 - no effects |
| 06 | [Clean, clip 5](docs/samples/06%20Clean%2C%20clip%205%20-%20volume%204%2C%20treble%206%2C%20body%205%20-%20no%20effects.opus) | volume 4, treble 6, body 5 - no effects |
| 07 | [Clean, long sustain, wide water](docs/samples/07%20Clean%2C%20long%20sustain%2C%20wide%20water%20-%20volume%204%2C%20body%205%2C%20clip%207%20-%20chorus%205%2C%20echoes%206%20at%20380%20ms%2C%20repeats%207%2C%20hall%207%2C%20decay%209.opus) | volume 4, body 5, clip 7 - chorus 5, echoes 6 at 380 ms, repeats 7, hall 7, decay 9 |
| 08 | [Edge of breakup, chime pushed](docs/samples/08%20Edge%20of%20breakup%2C%20chime%20pushed%20-%20volume%206%2C%20treble%206%2C%20body%204%2C%20master%208%2C%20glass%201%20-%20no%20effects.opus) | volume 6, treble 6, body 4, master 8, glass 1 - no effects |
| 09 | [Edge of breakup, dark ember](docs/samples/09%20Edge%20of%20breakup%2C%20dark%20ember%20-%20volume%205%2C%20treble%203%2C%20bass%206%2C%20body%209%2C%20cut%207%2C%20master%209%20-%20no%20effects.opus) | volume 5, treble 3, bass 6, body 9, cut 7, master 9 - no effects |
| 10 | [Crunch, torn chime, sag 0](docs/samples/10%20Crunch%2C%20torn%20chime%2C%20sag%200%20-%20volume%207%2C%20treble%205%2C%20body%203%2C%20cut%204%2C%20master%208%20-%20no%20effects.opus) | volume 7, treble 5, body 3, cut 4, master 8 - no effects |
| 11 | [Crunch, torn chime, sag 3](docs/samples/11%20Crunch%2C%20torn%20chime%2C%20sag%203%20-%20volume%207%2C%20treble%205%2C%20body%203%2C%20cut%204%2C%20master%208%20-%20no%20effects.opus) | volume 7, treble 5, body 3, cut 4, master 8 - no effects (-0.4 LU) |
| 12 | [Crunch, torn chime, sag 6](docs/samples/12%20Crunch%2C%20torn%20chime%2C%20sag%206%20-%20volume%207%2C%20treble%205%2C%20body%203%2C%20cut%204%2C%20master%208%20-%20no%20effects.opus) | volume 7, treble 5, body 3, cut 4, master 8 - no effects (-0.8 LU) |
| 13 | [Crunch, torn chime, sag 10](docs/samples/13%20Crunch%2C%20torn%20chime%2C%20sag%2010%20-%20volume%207%2C%20treble%205%2C%20body%203%2C%20cut%204%2C%20master%208%20-%20no%20effects.opus) | volume 7, treble 5, body 3, cut 4, master 8 - no effects (-1.4 LU) |
| 14 | [Heavy crunch, ember pushed, sag 0](docs/samples/14%20Heavy%20crunch%2C%20ember%20pushed%2C%20sag%200%20-%20volume%207%2C%20body%209%2C%20master%2010%20-%20no%20effects.opus) | volume 7, body 9, master 10 - no effects |
| 15 | [Heavy crunch, ember pushed, sag 5](docs/samples/15%20Heavy%20crunch%2C%20ember%20pushed%2C%20sag%205%20-%20volume%207%2C%20body%209%2C%20master%2010%20-%20no%20effects.opus) | volume 7, body 9, master 10 - no effects (-0.8 LU) |
| 16 | [Heavy crunch, ember pushed, sag 10](docs/samples/16%20Heavy%20crunch%2C%20ember%20pushed%2C%20sag%2010%20-%20volume%207%2C%20body%209%2C%20master%2010%20-%20no%20effects.opus) | volume 7, body 9, master 10 - no effects (-1.8 LU) |
| 17 | [Clean, swell and cathedral](docs/samples/17%20Clean%2C%20swell%20and%20cathedral%20-%20volume%204%2C%20body%206%2C%20glass%207%2C%20clip%203%20-%20swell%206%2C%20chorus%203%2C%20echoes%205%20at%20480%20ms%2C%20hall%207%2C%20decay%2010.opus) | volume 4, body 6, glass 7, clip 3 - swell 6, chorus 3, echoes 5 at 480 ms, hall 7, decay 10 |

## The knobs

Each control, what it does to the sound, and the part of the circuit it is. The same text is in the plug-in: hover over any control.

**The amp**

- **Volume**: How hard the first JFET stages are driven. Up to about 5 it rings clean even when you dig in; past 6 its edges start to tear, and it still cleans up when you play softly. *Circuit:* the first J201 stage and the volume pot (47k log) feeding the Top Boost stage.
- **Treble**: The top of the stack. Treble and bass lean on each other, so move them slowly. *Circuit:* the treble pot (100k log) of the Top Boost tone stack.
- **Bass**: The low end. High bass with high volume blooms into a soft growl. *Circuit:* the bass pot (100k log) of the tone stack.
- **Body**: Low is the scooped chime of a Top Boost (about 3 is the classic); up is fuller, flatter, thicker mids, the warm British clean. *Circuit:* the tone stack's middle resistor, made variable (330R plus a 10k pot).
- **Cut**: Files the sharpest edge off the treble after the tone stack. Up is darker. *Circuit:* a 100k pot and 16.9n across the phase inverter's two sides.
- **Master**: How hard the power stage is pushed (a J201 pair with a junction limiter, built to bend like four EL84 valves). Higher is more compression and a warm, rounded edge. *Circuit:* the master pot (100k, a log law from 7 up and an even 5 dB per number below it) before the phase inverter.
- **Sag**: The power stage's supply gives under hard playing: each pick's attack comes through, then the note settles a little lower and swells back as it decays, the way a valve amp's supply does. It matters most when the amp is pushed. 0 is a stiff supply. *Circuit:* the power pair's own 24 V rail (an LM317), whose adjust node a transconductor pulls down in proportion to the power amp's output current; the Sag pot (100k lin) sets that transconductor's gain.
- **Glass**: At 0 the speaker shapes the sound, like a valve amp with no feedback, loose and blooming; up gives tighter lows and a flatter, steadier, cleaner response, toward solid-state glass. *Circuit:* global feedback from the speaker to the phase inverter's second gate.
- **Clip**: Flatter tops, more squash and sustain, and thicker, because the LEDs clip unevenly. 0 switches them out. The idea is the diode clipping of Marshall's split-channel JCM800 heads (2205/2210, 1982), carried into the Silver Jubilee 2555 (1987), which used LEDs. *Circuit:* red LEDs, two one way and one the other, to ground through a 100k pot, after the Top Boost stage and before the tone stack.
- **Output**: In decibels. It doesn't change the tone. *Circuit:* the final level, after the speaker.

**The air**

- **Chorus**: Dry in the left speaker, chorus in the right, so the room does the swirling. 0 is off. *Circuit:* a bucket-brigade chorus (MN3004, analog in hardware).
- **Rate**: How fast the chorus moves, from a slow tide (0.1 Hz) to a shimmer (3 Hz). *Circuit:* the chorus's triangle LFO.
- **Echoes**: The echo level: filtered, gently wobbling repeats, stacked the way Robin Guthrie stacks them. *Circuit:* two delays, left and right, feeding each other (DSP chip in hardware).
- **Time**: 60 to 900 ms. The right echo is half again as long, so the repeats fall between each other. *Circuit:* the left delay's length.
- **Repeats**: How long the echoes keep answering each other. Past 8 they hang in the air a long time. *Circuit:* the echoes' feedback.
- **Hall**: The level of a large, slowly moving hall, for the space after the note. *Circuit:* an 8-line feedback-delay-network hall (DSP chip in hardware).
- **Decay**: How long the hall rings, from 1.5 to 12 seconds. *Circuit:* the hall's feedback.
- **Swell**: Fades every new note in, like a volume pedal under your foot. 0 is off; higher is slower, longer swells. *Circuit:* an envelope follower opening a JFET attenuator (analog in hardware).

Eight presets are in your DAW's preset menu, starting with *Kintsugi Station*. *Torn Chime* has Sag at 4.

## The circuit

Each JFET stage was chosen by sweeping J201 resistor values in ngspice and matching its transfer curve to the valve stage it replaces (Koren 12AX7, Munro EL84). The error is RMS over the stage's whole input range, as a share of its output swing.

| Stage | J201 circuit | Shape error |
|---|---|---|
| V1, the bright input triode | 22k drain, 100R source bypassed by 470u, 24 V | 0.92% |
| Top Boost gain stage | 82k drain, 3.3k source bypassed by 10u, into a J201 follower | 1.18% |
| Phase inverter (long-tailed pair) | J201 pair, 47k drains, 47R per side, 47k tail | 0.68% |
| Four EL84s, push-pull | J201 pair, 4.7k drains, 1k per side, 6.8k tail, plus a limiter of 4 gate junctions each way through 4.7k | 0.80% shape, 3.1% middle slope |

Every pot is 100k or less (Volume 47k, Treble, Bass, Master, Cut, Clip, Glass and Sag 100k, Body 10k), so a production amp could recall presets with digital pots. Networks whose valve-era values were higher are scaled (R ÷ 10, C × 10). Glass was the last: since 2.1 it is 9.1k plus a 100k reverse-audio pot into 470R ‖ 100n, the old 91k + 1M into 4.7k ‖ 10n scaled by ten, with the same divider and pole (the goldens matched the old network to −152 dB).

**Sag** is a real supply circuit. The power pair runs on its own 24 V rail, an LM317 whose adjust node (4.53k ‖ 1u, 4.5 ms) a transconductor pulls down in proportion to the LM3886's output current, read from the current-drive sense resistor, rectified and smoothed over 2.2 ms. The Sag pot sets the transconductor's gain; it carries no supply current. The rail feeds the pair's drains and its bias (rail ÷ 6), so as it sinks the pair's current and gain sink with it. It never falls below 12.4 V, and at 0 the circuit is out and the rail is a stiff 24 V.

**Checked against SPICE.** [`hardware/verify/verify_rindu.py`](hardware/verify/verify_rindu.py) runs the netlist ([`hardware/spice/rindu.cir.tmpl`](hardware/spice/rindu.cir.tmpl)) in ngspice and the plug-in's own circuit on the same tone bursts (440 Hz, -40 to -4 dBFS), or on a plucked string. Since 2.1 the netlist runs all the way to the speaker: the LM3886, the speaker's electrical model, Glass and Sag. It compares eight nodes, from the first drain to the speaker, and reports the residual after DC is removed, then the speaker's fundamental and THD for each burst, and the Sag rail.

| Setting | Residual, eight nodes | Speaker: fundamental, THD (4 levels) | Sag rail (ngspice / plug-in) |
|---|---|---|---|
| volume 3 (the default) | -40 to -47 dB | within 0.10 dB, 0.1 points | |
| volume 5, clip 6 | -41 to -51 dB | within 0.09 dB, 0.1 points | |
| volume 4, body 7, master 5, glass 9 | -40 to -47 dB | within 0.08 dB, 0.2 points | |
| volume 8, master 9 | -22 to -47 dB | within 0.10 dB, 0.3 points | |
| volume 7, treble 5, cut 4, master 9 (Torn chime) | -33 to -47 dB | within 0.09 dB, 0.3 points | |
| the same, sag 5 | -33 to -47 dB | within 0.09 dB, 0.3 points | lowest 18.54 / 18.53 V |
| the same, sag 10 | -33 to -47 dB | within 0.09 dB, 0.2 points | lowest 14.22 / 14.21 V |
| everything on 10, clip 10 | -17 to -47 dB | within 0.06 dB, 0.4 points | |
| everything on 10, glass 10, sag 10 | -17 to -47 dB | within 0.05 dB, 0.9 points | lowest 17.41 / 17.40 V |

At sag 10 the rail's droop, the time it takes (63% of it in 5.9 to 9.7 ms) and its recovery after each burst (5.9 to 28.7 ms) agree to 0.1 ms. On a hard plucked string at the Torn chime setting with sag 10 the rail sinks 7.20 / 7.18 V and sits at 19.09 / 19.24, 17.67 / 17.72 and 17.09 / 17.11 V 0.1, 0.3 and 0.5 s after the pluck. Everything on 10 is the loosest match: when every stage clips at once, small timing differences between the two solvers show up as residual, though the speaker's level and THD still agree.

[`hardware/README.md`](hardware/README.md) describes the schematic, lists the parts, and explains how to run the verification.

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

The whole sound is in [`source/dsp/Rindu.h`](source/dsp/Rindu.h), with the JFET solvers in [`source/dsp/JfetKit.h`](source/dsp/JfetKit.h). `tools/rindu_cli` renders a WAV file through it offline (`rindu_cli in.wav out.wav volume=4 clip=7 chorus=5 ...`). `tools/render_samples.py` rebuilds the listening samples from [`docs/samples/permutations.txt`](docs/samples/permutations.txt) (level matching and a -1.5 dBFS peak limiter only, then Opus, 128 kbps VBR, from the float renders). A line's optional `|group=NAME` makes a series share one gain, and the offsets go to `docs/samples/levels.json`. It measures each setting first and refuses to run if a name's first words (Clean, Edge of breakup, Crunch, Heavy crunch) disagree with the distortion of a 196 Hz tone at medium picking; `render_samples.py --check-labels` runs just that, in CI.

## Tests

`ctest --test-dir build -C Release` runs [`tests/rindu_tests.cpp`](tests/rindu_tests.cpp), 63 checks, on every CI build for macOS and Windows:

- **Goldens.** Eleven input/output pairs (one of them with Sag at 7) (plucked strings through the amp and the effects) must match [`tests/golden`](tests/golden) to -100 dB, so any change to the sound fails.
- **Convergence.** A 1 ppm change at the input must move the output by no more than -95 dB at eight settings. No JFET solve may run out of iterations anywhere in the suite.
- **High notes.** Hard high notes, with Clip and without, must stay clean of subharmonics and aliasing.
- **Exact solvers.** J201 gate conduction, the LED strings, the drain and tail currents of both J201 pairs, and the state-space tone stack are checked against their exact equations.
- **Knob moves.** Moving Treble, Body, Glass, Volume, Clip or Sag mid-note must not click, nor switching Sag in from 0 or back out to 0.
- **Sag.** At 0 the rail stays exactly 24 V and the circuit is out; at 5 and 10 a hard note pulls it down, never below its 12.4 V floor; it recovers within half a second; more Sag lets a held note settle lower; turned back to 0 it switches out once the rail has recovered; and the rail's steady state matches its equation.
- **Rails.** With everything on 10 and hard plucks, the speaker voltage stays inside the LM3886's rails (under 80% of them).
- **Stability.** The Glass feedback loop must settle after an impulse at every corner of Glass, Cut and Master.
- **Extremes.** Everything on 0 and everything on 10 must stay finite with an 8× hot input and fall silent afterwards.

When the sound is meant to change, `rindu_tests --update` rewrites the goldens in the same commit.

**Sample files.** [`tools/check_samples.py`](tools/check_samples.py) checks every published sample on each CI build: Opus at 48 kHz in two channels (neither silent or flipped), within 1 LU of -18 LUFS (or of the offset `docs/samples/levels.json` declares for a series), true peak at or below -1 dBTP, no quiet holes, and lengths that match. Run it on the live page too: `python3 tools/check_samples.py https://clayshentrup.github.io/rindu/`.

**Sanity suite.** [`tools/amp_sanity.py`](tools/amp_sanity.py) runs the offline renderer through checks for the faults that make an amp sound broken rather than different: blocking (dropouts as a gain knob rises), level collapse, compression running backwards, hiss brought up into the playing, an amp that no longer cleans up when you pick softly, aliasing on the top notes, self-oscillation, DC and ringing tails at extreme settings, level jumps between knob steps, dead knobs, 44.1 / 48 / 96 kHz disagreeing, and either output channel dropping out with the chorus, echoes or hall in. Every signal is synthetic, so CI runs it on each build: `python3 tools/amp_sanity.py tests/sanity/rindu.json --cli build/rindu_cli` (add `--quick` for the short version). Limits are at the top of the file; WARN lines are reported but don't fail the build. Rindu's spec ([`tests/sanity/rindu.json`](tests/sanity/rindu.json)) holds soft-picking distortion under -10 dB at every single knob's maximum and at the Torn Chime preset, because it is a chime amp that breaks up at the edges.

**Browser engine.** [`web/rindu_web.cpp`](web/rindu_web.cpp) is the plug-in's engine behind a small C API; `tools/build_web.sh` compiles it with Emscripten into `docs/play/rindu.wasm` and records the hashes of its sources in `docs/play/build.json`, which CI checks. [`tools/web_parity.mjs`](tools/web_parity.mjs) renders a recording through the WebAssembly engine and the native renderer at every setting in [`web/parity.json`](web/parity.json), including the 6 s tail, and fails if any sample, left or right, differs by more than -100 dB re peak (against a native build without fused multiply-add, which WebAssembly lacks, -135 dB; it measures about -140, the last bit of the float output). [`tools/worklet_test.mjs`](tools/worklet_test.mjs) runs the player's audio thread with the real engine on a simulated clock: knob changes reach the engine within 100 ms however busy the device, and buffered playback is sample-for-sample the same as real time, knob moves included.

## Credits

Circuit references: the Vox AC30/6 and Top Boost drawings collected at [voxac30.org.uk](https://www.voxac30.org.uk/), the Roland JC-120 service schematic, and the Orange AD30 main board. Tube models by [Norman Koren](https://www.normankoren.com/Audio/Tubemodspice_article.html) and [Duncan Munro](https://www.duncanamps.com/). J201 model from the vendor datasheet. Simulated in [ngspice](https://ngspice.sourceforge.io/). Built with [JUCE](https://juce.com) and [clap-juce-extensions](https://github.com/free-audio/clap-juce-extensions). The wordmark is set in [Poiret One](https://fonts.google.com/specimen/Poiret+One) by Denis Masharov (SIL Open Font License).

Vox, AC30, Roland, Jazz Chorus, JC-120, Orange, Marshall, JCM800 and Silver Jubilee are trademarks of their owners. They are named here only to describe the circuits studied, and this project is not affiliated with them.

Licensed under the [GNU AGPL v3](LICENSE).

*for kintsugi station*
