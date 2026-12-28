# Rules for all four amps (Rindu, Hanwell, Rickhouse, Unterholz UH-20)

Two kinds of rule. **Section 1 is the owner's and stands.** Section 2 was set by the previous coordinating agent while working: treat it as a
starting point. You may relax or replace anything in section 2 if you say so, say why, and tell the owner what the difference would sound like.

## 1. The owner's rules

**The product**
- The circuit is the product. The plug-in simulates that circuit's netlist with typical parts; it is checked against ngspice. No behavioral shortcuts and no hidden compensation in the plug-in.
- JFET stages with a class AB solid-state power amp. No tubes, no class D.
- No controller ships: no microcontroller and no digital potentiometers. Standard parts plus trimmers set from a meter reading. A DSP chip only for time-based effects. Made-to-order pot tapers are fine.
- One amp, one sound: knobs move one continuous voice. No channels or modes.

**How it should behave**
- Every knob is clearly audible over its whole travel.
- Clip is a character knob: it holds the amount of distortion fixed and moves its character from JFET squash to LED clipping.
- Sag must be realistic: squash, sponge, longer sustain. Never a dip that swells back while playing.
- Hiss at or below the released version (half a decibel over is the most that was ever accepted).
- No failing check is excused at one setting. Fix it, or use a continuous criterion over a region.
- Between two designs, choose what is actually better. Redo cost and dates don't count.

**How to work**
- Ship as a release once the checks pass; the owner plays it and gives feedback. No demo folders or listening gates before that.
- `main` is protected. Never merge, tag, release or turn on auto-merge without the owner's word. CI stays green on what gets merged.
- Nothing is being manufactured yet: no questions or quotes to vendors.
- Audio in the repos is Opus 128k made from WAV. Only four dry guitar recordings may be public, and they are already in the repos under `docs/play/recordings`. Never add others.
- These repos are public: no personal details, private file paths or credentials in anything committed.
- Reports to the owner: plain language, short, what matters first, American spelling. He is a musician and a programmer, not a circuit designer. If something you told him was wrong, say so.
- "Don't build the hardware yet" notes are on the public Rindu and Hanwell pages. They come off in the release commits of Rindu 2.3.0 and Hanwell 1.4.

## 2. Limits the previous agent set (adjustable)

| What | Limit | Why it exists |
|---|---|---|
| Harder pick must not sound quieter | loudness may fall at most .70 phon for a typical amp, .79 with parts at the ends of their tolerance; judged on 16 recorded picks and 12 synthetic plucks | an amp that gets quieter when you dig in feels wrong. Falls under .3 dB are ignored |
| Clip switch, jump when turned while playing | ratio to a 3 dB volume step at most .95 in ngspice (1.00 with resistors at their ends) | no tick when switching. The engine's map is only a filter (over .884 goes to ngspice) |
| Settings for that test | Gain 0 to 10 in whole steps plus presets at Master 10; Gain 0, default and 10 at the default Master; Master 7 and the tone corner once. Gains 3.5, 5.5, 8.5 held out as a check (7.5 instead of 8.5 on Rickhouse) | the worst setting kept moving as settings were added |
| Clip holds the distortion amount | mean .20, single recording .80; with tolerances .25 / .90 | the owner's Clip rule as numbers |
| Clip's two halves equally large | any six neighboring steps at most .985 | a design check, not a threshold of hearing |
| Knob travel | at least 5 dB for tone knobs, no quarter under 1 dB, no half over 60 % | the owner's knob rule as numbers |
| Plug-in against netlist | .05 dB to 10 kHz, .1 dB at 20 kHz, distortion .2 points, loudness .05 LU | "the plug-in is the circuit" as numbers |
| Silent clicks at the speaker | at most the larger of 8.67 mV and the idle hiss | inaudible switching |
| Op-amp loops | at least 45 degrees of phase margin with 100 pF | stable hardware |

Several of the open problems are near misses of these limits at the very loudest settings. Before spending days on one, work out what the miss sounds like and ask the owner whether it matters.

## 3. Things that went wrong before
- A result counts only with its summary line quoted and the commit it ran on. "Looks fine" was wrong several times.
- Give any new check a planted fault that it must catch.
- "Settled" was said too early for Clip more than once, because a setting hadn't been read. Read the whole list first.
- Test inputs from recordings must be band-limited, not joined by straight lines between samples.
- Rare failures at power loss were real: UH-20's old protection circuit could stay muted after two short losses.
