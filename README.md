# kintsugi

![Kintsugi](docs/screenshot.png)

*Kintsugi* is the Japanese art of mending broken pottery with gold, so the repair becomes the most beautiful part of the bowl.

This is a guitar amp plug-in with three clean amps inside, each built from its circuit, and the air around them: a bucket-brigade chorus that splits across two speakers, two echoes that answer each other, and a long, slowly moving hall. It is made for chime and jangle, for slow, dreamy songs, for playing gently and letting the room do the rest.

**[Download for Mac or Windows](https://github.com/ClayShentrup/kintsugi/releases/latest)**: `Kintsugi.pkg` (Mac) or `Kintsugi-Setup.exe` (Windows). VST3, AU, CLAP and a standalone app. It works in Reason 12.5 and newer, and in every other DAW that loads VST3, AU or CLAP plug-ins.

Or with [Homebrew](https://brew.sh) on a Mac: `brew trust clayshentrup/tap`, then `brew install --cask clayshentrup/tap/kintsugi`

## The three voices

| | | |
|---|---|---|
| **Chime** | British valves, Top Boost | A 1960s Top Boost circuit, part by part: the Brilliant channel's input triode and its 500 pF coupling into the volume control, the Top Boost gain stage and cathode follower, the treble/bass network, the long-tailed-pair phase inverter with its Cut control, and four EL84s with no negative feedback on a valve rectifier. Under volume 3 it rings; past 5 its edges tear. |
| **Glass** | Solid state, stereo chorus | A 1970s Japanese solid-state stereo amp: JFET input, a three-band stack (1500 pF treble, 18k slope, .47 µF bass, .15 µF middle), the bright switch, and the bucket-brigade chorus with the dry signal in the left speaker and the chorus in the right, which is how the room itself does the swirling. |
| **Ember** | Warm valve clean | A British valve clean: two preamp stages, a two-knob passive tone stack (its values are not published, so they are inferred), a long-tailed pair, a master volume, and four cathode-biased EL84s. Round, warm and a little smoky when pushed. |

Every valve stage is solved from published tube models (Norman Koren's 12AX7, Duncan Munro's datasheet EL84) with bias shift, grid conduction and blocking at the coupling capacitors, and power-supply sag. The speaker and microphone of each voice were fitted, to within about 1.5 dB, to measured captures of the real amps playing the same guitar.

## Samples

**[Listen to them in your browser](https://clayshentrup.github.io/kintsugi/#samples)**, one player per sample, or open any file below.

One guitar part, the lead from Broken Ladder's *the puzzle remains* (a Gretsch Duo Jet, recorded straight in, no processing), played through Kintsugi at ten settings. Each file is named by its knobs and set to the same loudness.

| | Settings |
|---|---|
| 01 | [Chime - volume 2, treble 6, bass 4, cut 2 - no effects](docs/samples/01%20Chime%20-%20volume%202%2C%20treble%206%2C%20bass%204%2C%20cut%202%20-%20no%20effects.opus) |
| 02 | [Chime - volume 2, treble 6, bass 4, cut 2 - chorus 3, echoes 3 at 250 ms, hall 3](docs/samples/02%20Chime%20-%20volume%202%2C%20treble%206%2C%20bass%204%2C%20cut%202%20-%20chorus%203%2C%20echoes%203%20at%20250%20ms%2C%20hall%203.opus) |
| 03 | [Chime - volume 6, treble 5, bass 4, cut 4 - echoes 3, hall 3](docs/samples/03%20Chime%20-%20volume%206%2C%20treble%205%2C%20bass%204%2C%20cut%204%20-%20echoes%203%2C%20hall%203.opus) |
| 04 | [Chime - volume 2, treble 6, bass 4, cut 3 - chorus 6, echoes 6 at 260 ms, repeats 6, hall 5, decay 8](docs/samples/04%20Chime%20-%20volume%202%2C%20treble%206%2C%20bass%204%2C%20cut%203%20-%20chorus%206%2C%20echoes%206%20at%20260%20ms%2C%20repeats%206%2C%20hall%205%2C%20decay%208.opus) |
| 05 | [Glass - volume 5, treble 6, middle 5, bass 4 - no effects](docs/samples/05%20Glass%20-%20volume%205%2C%20treble%206%2C%20middle%205%2C%20bass%204%20-%20no%20effects.opus) |
| 06 | [Glass - volume 5, treble 6, middle 5, bass 4 - chorus 5, rate 3](docs/samples/06%20Glass%20-%20volume%205%2C%20treble%206%2C%20middle%205%2C%20bass%204%20-%20chorus%205%2C%20rate%203.opus) |
| 07 | [Glass - volume 5, treble 6, middle 5, bass 4 - chorus 5, echoes 2 at 330 ms, hall 3](docs/samples/07%20Glass%20-%20volume%205%2C%20treble%206%2C%20middle%205%2C%20bass%204%20-%20chorus%205%2C%20echoes%202%20at%20330%20ms%2C%20hall%203.opus) |
| 08 | [Ember - volume 3, treble 5, bass 5, master 5 - no effects](docs/samples/08%20Ember%20-%20volume%203%2C%20treble%205%2C%20bass%205%2C%20master%205%20-%20no%20effects.opus) |
| 09 | [Ember - volume 6, treble 5, bass 5, master 8 - echoes 2 at 380 ms, hall 2](docs/samples/09%20Ember%20-%20volume%206%2C%20treble%205%2C%20bass%205%2C%20master%208%20-%20echoes%202%20at%20380%20ms%2C%20hall%202.opus) |
| 10 | [Glass - volume 5, treble 5, middle 5, bass 4 - swell 6, chorus 3, echoes 5 at 480 ms, repeats 6, hall 7, decay 10](docs/samples/10%20Glass%20-%20volume%205%2C%20treble%205%2C%20middle%205%2C%20bass%204%20-%20swell%206%2C%20chorus%203%2C%20echoes%205%20at%20480%20ms%2C%20repeats%206%2C%20hall%207%2C%20decay%2010.opus) |

## The knobs

**The amp.** Volume, Treble, Middle (Glass only: the other two circuits have no middle control), Bass, Cut (Chime), Master (Ember), Bright (Glass), Output.

**The air.** Chorus (0 is off), Rate, Echoes, Time (the left echo; the right is half again as long), Repeats, Hall, Decay (1.5 to 12 seconds), Swell (fades every new note in, like a volume pedal; 0 is off).

Hover over any control to read what it does. Seven presets are in your DAW's preset menu, starting with *Kintsugi Station*.

## Build it yourself

```
git clone --recursive https://github.com/ClayShentrup/kintsugi
cd kintsugi
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release --target Kintsugi_All Kintsugi_CLAP
```

The whole sound is in one header, [`source/dsp/Kintsugi.h`](source/dsp/Kintsugi.h). `tools/kintsugi_cli` renders a WAV file through it offline (`kintsugi_cli in.wav out.wav voice=0 volume=2 chorus=3 ...`).

**Tests.** `ctest --test-dir build -C Release` runs [`tests/kintsugi_tests.cpp`](tests/kintsugi_tests.cpp) on every CI build: golden input/output pairs for all three voices and the effects (short plucked-string signals whose output must match [`tests/golden`](tests/golden) to -100 dB, so any change to the sound fails), a check that every solver converges (a 1 ppm input change must move the output by no more than -95 dB), hard high notes that must stay free of subharmonics and inside an aliasing budget, the grid and network solves against their exact equations, knob moves that must not click, and extreme settings that must stay finite and fall silent. When the sound is meant to change, `kintsugi_tests --update` rewrites the goldens in the same commit. `tools/render_samples.py` rebuilds the listening samples (Opus, 128 kbps VBR).

## Credits

Circuit references: the Vox AC30/6 and Top Boost drawings collected at [voxac30.org.uk](https://www.voxac30.org.uk/) (OS/010, the 1971 VSL Top Boost sheet), the Roland JC-120 service schematic, and the Orange AD30 main board. Tube models: [Norman Koren](https://www.normankoren.com/Audio/Tubemodspice_article.html) and [Duncan Munro](https://www.duncanamps.com/). Built with [JUCE](https://juce.com) and [clap-juce-extensions](https://github.com/free-audio/clap-juce-extensions).

Vox, AC30, Roland, Jazz Chorus, JC-120 and Orange are trademarks of their owners, named here only to describe the circuits studied. This project is not affiliated with them.

Licensed under the [GNU AGPL v3](LICENSE).

*for kintsugi station*
