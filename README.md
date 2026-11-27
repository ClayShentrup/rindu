# rindu

![Rindu](docs/screenshot.png)

*Rindu* means longing in Indonesian. Casey chose the name.

Rindu is one guitar amp that carries the three sounds Casey loves: the chime of a British Top Boost amp, the glass of a Japanese solid-state stereo chorus amp, and the warmth of a British valve clean. They aren't three channels. You move between them with the knobs. The air around the amp comes with it: a bucket-brigade chorus split across two speakers, two echoes that answer each other, a long hall, and a swell that fades each note in.

The amp is designed as a real circuit first: J201 JFET stages, each matched in SPICE to the valve stage it replaces, a J201 long-tailed pair, a J201 pair with a junction limiter in place of four EL84s, and an LM3886 class AB power amp. The plug-in simulates that netlist, sample by sample.

**[Download for Mac or Windows](https://github.com/ClayShentrup/rindu/releases/latest)**: `Rindu.pkg` (Mac) or `Rindu-Setup.exe` (Windows). VST3, AU, CLAP and a standalone app. It works in Reason 12.5 and newer, and in any other DAW that loads VST3, AU or CLAP plug-ins.

Or with [Homebrew](https://brew.sh) on a Mac:

```
brew tap clayshentrup/tap
brew trust clayshentrup/tap
brew install --cask rindu
```

The installer asks for your Mac password, because it puts the plug-ins in the system's plug-in folders.

## Samples

**[Listen in your browser](https://clayshentrup.github.io/rindu/#samples)**, with one player per sample, or open any file below.

Every sample uses one guitar part: the lead from Broken Ladder's *the puzzle remains*, played on a Gretsch Duo Jet and recorded straight in with no processing. It runs through Rindu at ten settings, alone and all at the same loudness. Each file is named by its mood and its knobs.

| | | Settings |
|---|---|---|
| 01 | [Bare chime](docs/samples/01%20Bare%20chime%20-%20volume%202%2C%20treble%206%2C%20bass%204%2C%20body%202%2C%20cut%202%2C%20glass%200%20-%20no%20effects.opus) | volume 2, treble 6, bass 4, body 2, cut 2, glass 0 - no effects |
| 02 | [Chime and water](docs/samples/02%20Chime%20and%20water%20-%20volume%203%2C%20treble%206%2C%20bass%204%2C%20body%203%2C%20glass%202%20-%20chorus%203%2C%20echoes%203%20at%20250%20ms%2C%20hall%203.opus) | volume 3, treble 6, bass 4, body 3, glass 2 - chorus 3, echoes 3 at 250 ms, hall 3 |
| 03 | [Torn chime](docs/samples/03%20Torn%20chime%20-%20volume%207%2C%20treble%205%2C%20body%203%2C%20cut%204%2C%20master%209%20-%20no%20effects.opus) | volume 7, treble 5, body 3, cut 4, master 9 - no effects |
| 04 | [Glass](docs/samples/04%20Glass%20-%20volume%204%2C%20treble%206%2C%20body%207%2C%20master%205%2C%20glass%209%20-%20no%20effects.opus) | volume 4, treble 6, body 7, master 5, glass 9 - no effects |
| 05 | [Glass and water](docs/samples/05%20Glass%20and%20water%20-%20volume%204%2C%20treble%206%2C%20body%207%2C%20glass%209%20-%20chorus%205%2C%20echoes%202%20at%20330%20ms%2C%20hall%203.opus) | volume 4, treble 6, body 7, glass 9 - chorus 5, echoes 2 at 330 ms, hall 3 |
| 06 | [Ember](docs/samples/06%20Ember%20-%20volume%204%2C%20treble%205%2C%20bass%205%2C%20body%209%2C%20cut%204%2C%20master%209%20-%20no%20effects.opus) | volume 4, treble 5, bass 5, body 9, cut 4, master 9 - no effects |
| 07 | [Ember, pushed](docs/samples/07%20Ember%2C%20pushed%20-%20volume%207%2C%20body%209%2C%20master%2010%20-%20echoes%202%20at%20380%20ms%2C%20hall%202.opus) | volume 7, body 9, master 10 - echoes 2 at 380 ms, hall 2 |
| 08 | [Clip 5](docs/samples/08%20Clip%205%20-%20volume%204%2C%20treble%206%2C%20body%205%20-%20no%20effects.opus) | volume 4, treble 6, body 5 - no effects |
| 09 | [Long sustain, wide water](docs/samples/09%20Long%20sustain%2C%20wide%20water%20-%20volume%204%2C%20body%205%2C%20clip%207%20-%20chorus%205%2C%20echoes%206%20at%20380%20ms%2C%20repeats%207%2C%20hall%207%2C%20decay%209.opus) | volume 4, body 5, clip 7 - chorus 5, echoes 6 at 380 ms, repeats 7, hall 7, decay 9 |
| 10 | [Swell and cathedral](docs/samples/10%20Swell%20and%20cathedral%20-%20volume%204%2C%20body%206%2C%20glass%207%2C%20clip%203%20-%20swell%206%2C%20chorus%203%2C%20echoes%205%20at%20480%20ms%2C%20hall%207%2C%20decay%2010.opus) | volume 4, body 6, glass 7, clip 3 - swell 6, chorus 3, echoes 5 at 480 ms, hall 7, decay 10 |

## The knobs

Each control, what it does to the sound, and the part of the circuit it is. The same text is in the plug-in: hover over any control.

**The amp**

- **Volume**: How hard the first JFET stages are driven. Under 3 it rings like glass; past 5 its edges start to tear. *Circuit:* the first J201 stage and the volume pot (47k log) feeding the Top Boost stage.
- **Treble**: The top of the stack. Treble and bass lean on each other, so move them slowly. *Circuit:* the treble pot (100k log) of the Top Boost tone stack.
- **Bass**: The low end. High bass with high volume blooms into a soft growl. *Circuit:* the bass pot (100k log) of the tone stack.
- **Body**: Low is the scooped chime of a Top Boost (about 3 is the classic); up is fuller, flatter, thicker mids, the warm British clean. *Circuit:* the tone stack's middle resistor, made variable (330R plus a 10k pot).
- **Cut**: Files the sharpest edge off the treble after the tone stack. Up is darker. *Circuit:* a 100k pot and 16.9n across the phase inverter's two sides.
- **Master**: How hard the power stage is pushed (a J201 pair with a junction limiter, built to bend like four EL84 valves). Higher is more compression and a warm, rounded edge. *Circuit:* the master pot (100k log) before the phase inverter.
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

Eight presets are in your DAW's preset menu, starting with *Kintsugi Station*.

## The circuit

Each JFET stage was chosen by sweeping J201 resistor values in ngspice and matching its transfer curve to the valve stage it replaces (Koren 12AX7, Munro EL84). The error is RMS over the stage's whole input range, as a share of its output swing.

| Stage | J201 circuit | Shape error |
|---|---|---|
| V1, the bright input triode | 22k drain, 100R source bypassed by 470u, 24 V | 0.92% |
| Top Boost gain stage | 82k drain, 3.3k source bypassed by 10u, into a J201 follower | 1.18% |
| Phase inverter (long-tailed pair) | J201 pair, 47k drains, 47R per side, 47k tail | 0.68% |
| Four EL84s, push-pull | J201 pair, 4.7k drains, 1k per side, 6.8k tail, plus a limiter of 4 gate junctions each way through 4.7k | 0.80% shape, 3.1% middle slope |

Every pot except Glass is 100k or less (Volume 47k, Treble, Bass, Master, Cut and Clip 100k, Body 10k), so a production amp could recall presets with digital pots. Networks whose valve-era values were higher are scaled (R ÷ 10, C × 10). Glass is still a 1M reverse-audio pot in a 91k + 1M, 4.7k ‖ 10n network. Scaling it by ten gives the same response, and that is the next hardware change.

**Checked against SPICE.** [`hardware/verify/verify_rindu.py`](hardware/verify/verify_rindu.py) runs the netlist ([`hardware/spice/rindu.cir.tmpl`](hardware/spice/rindu.cir.tmpl)) in ngspice and the plug-in's own circuit on the same tone bursts (440 Hz, -40 to -4 dBFS). It compares seven nodes, from the first drain to the power pair, and reports the residual after DC is removed. Glass is at 0 in these runs; the speaker stage is not in the netlist.

| Setting | Residual across the seven nodes |
|---|---|
| volume 3 (the default) | -40 to -47 dB |
| volume 5, clip 6 | -42 to -51 dB |
| volume 8, master 9 | -26 to -34 dB |
| everything on 10, clip 10 | -17 to -32 dB |

Everything on 10 is the loosest match: when every stage is clipping at once, small timing differences between the two solvers show up as residual. The sound at that corner is close, not exact.

[`hardware/README.md`](hardware/README.md) describes the schematic, lists the parts, and explains how to run the verification.

## Build it yourself

```
git clone --recursive https://github.com/ClayShentrup/rindu
cd rindu
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release --target Rindu_All Rindu_CLAP
```

The whole sound is in [`source/dsp/Rindu.h`](source/dsp/Rindu.h), with the JFET solvers in [`source/dsp/JfetKit.h`](source/dsp/JfetKit.h). `tools/rindu_cli` renders a WAV file through it offline (`rindu_cli in.wav out.wav volume=4 clip=7 chorus=5 ...`). `tools/render_samples.py` rebuilds the listening samples (Opus, 128 kbps VBR, encoded from the float renders).

## Tests

`ctest --test-dir build -C Release` runs [`tests/rindu_tests.cpp`](tests/rindu_tests.cpp), 50 checks, on every CI build for macOS and Windows:

- **Goldens.** Ten input/output pairs (plucked strings through the amp and the effects) must match [`tests/golden`](tests/golden) to -100 dB, so any change to the sound fails.
- **Convergence.** A 1 ppm change at the input must move the output by no more than -95 dB at seven settings. No JFET solve may run out of iterations anywhere in the suite.
- **High notes.** Hard high notes, with Clip and without, must stay clean of subharmonics and aliasing.
- **Exact solvers.** J201 gate conduction, the LED strings, the drain and tail currents of both J201 pairs, and the state-space tone stack are checked against their exact equations.
- **Knob moves.** Moving Treble, Body, Glass, Volume or Clip mid-note must not click.
- **Stability.** The Glass feedback loop must settle after an impulse at every corner of Glass, Cut and Master.
- **Extremes.** Everything on 0 and everything on 10 must stay finite with an 8× hot input and fall silent afterwards.

When the sound is meant to change, `rindu_tests --update` rewrites the goldens in the same commit.

## Credits

Circuit references: the Vox AC30/6 and Top Boost drawings collected at [voxac30.org.uk](https://www.voxac30.org.uk/), the Roland JC-120 service schematic, and the Orange AD30 main board. Tube models by [Norman Koren](https://www.normankoren.com/Audio/Tubemodspice_article.html) and [Duncan Munro](https://www.duncanamps.com/). J201 model from the vendor datasheet. Simulated in [ngspice](https://ngspice.sourceforge.io/). Built with [JUCE](https://juce.com) and [clap-juce-extensions](https://github.com/free-audio/clap-juce-extensions). The wordmark is set in [Poiret One](https://fonts.google.com/specimen/Poiret+One) by Denis Masharov (SIL Open Font License).

Vox, AC30, Roland, Jazz Chorus, JC-120, Orange, Marshall, JCM800 and Silver Jubilee are trademarks of their owners. They are named here only to describe the circuits studied, and this project is not affiliated with them.

Licensed under the [GNU AGPL v3](LICENSE).

*for kintsugi station*
