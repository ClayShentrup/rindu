// Rindu in the browser: everything amp-specific the shared player (player/) needs. The engine binding is
// web/rindu_web.cpp; this file names its parameters (in the binding's id order, which is the plug-in's parameter
// order), their ranges, defaults, skews, labels and help exactly as the plug-in has them (source/PluginProcessor.cpp,
// source/PluginEditor.cpp), the panel layout, the presets, the wordmark and the colours. The panel's own look (deep blue
// lacquer, gold seams that glow with the output, Poiret One) is rindu.css plus decorate() below; the player itself is
// unchanged.
//
// When the plug-in's knobs change (a new version): add or change the entries in `params` (new plug-in parameters go on
// the end, in the order the plug-in adds them, with the same id order in web/rindu_web.cpp), put them in `layout`, and
// copy the plug-in's presets into `presets`. tools/web_parity.mjs then checks the whole list against the native renderer.
// SPDX-License-Identifier: AGPL-3.0-or-later

const one = v => v.toFixed(1);

export const amp = {
  name: 'rindu',
  wasm: 'rindu.wasm',
  tagline: 'THREE LOVES, ONE AMP',
  footer: 'for kintsugi station',
  site: '../',
  source: 'https://github.com/ClayShentrup/rindu',
  // the plug-in's palette (source/PluginEditor.h: kNight, kDeep, kLacquer, kIvory, kMist, kGold, kGoldHi, kGoldLo)
  colours: { black: '#0a1328', graphite: '#1a3266', steel: '#2a3b63', ink: '#eee6d3', brass: '#d9b25f', mute: '#8d9bbd', glow: '#f6dc97',
             deep: '#12224a', gold: '#d9b25f', goldhi: '#f6dc97', goldlo: '#8a6a2c', rule: 'rgba(217,178,95,.28)' },
  fonts: { display: 'Poiret One' },

  // In the binding's id order. key: the plug-in's parameter id (and the name in the address); cli: tools/rindu_cli's
  // name for it; label: the panel's; def: the plug-in's default. Knobs are 0 to 10 in steps of 0.1 unless given.
  // skew: JUCE's NormalisableRange skew (knob position = ((v - min) / (max - min)) ^ skew). kind: knob, or input (not on
  // the panel: set by the recording or the live-input calibration).
  params: [
    { key: 'volume', cli: 'volume', label: 'volume', min: 0, max: 10, step: 0.1, def: 3, fmt: one,
      help: 'Volume: how hard the first JFET stages are driven. Up to about 5 it rings clean even when you dig in; past 6 its edges start to tear, and it still cleans up when you play softly.' },
    { key: 'treble', cli: 'treble', label: 'treble', min: 0, max: 10, step: 0.1, def: 6, fmt: one,
      help: 'Treble: the top of the Top Boost tone stack. Treble and bass lean on each other, so move them slowly.' },
    { key: 'bass', cli: 'bass', label: 'bass', min: 0, max: 10, step: 0.1, def: 4, fmt: one,
      help: 'Bass: the low end of the stack. High bass with high volume blooms into a soft growl.' },
    { key: 'body', cli: 'body', label: 'body', min: 0, max: 10, step: 0.1, def: 3, fmt: one,
      help: "Body: the tone stack's mid resistor, made variable. Low = the scooped chime of a Top Boost (about 3 is the classic); up = fuller, flatter, thicker mids, the warm British clean." },
    { key: 'cut', cli: 'cut', label: 'cut', min: 0, max: 10, step: 0.1, def: 3, fmt: one,
      help: 'Cut: a capacitor across the phase inverter that files the sharpest edge off the treble after the tone stack. Up = darker.' },
    { key: 'master', cli: 'master', label: 'master', min: 0, max: 10, step: 0.1, def: 7, fmt: one,
      help: 'Master: how hard the power stage is pushed (a JFET pair built to bend like four EL84 valves). Higher = more compression and a warm, rounded edge.' },
    { key: 'glass', cli: 'glass', label: 'glass', min: 0, max: 10, step: 0.1, def: 2, fmt: one,
      help: 'Glass: feedback from the speaker back into the phase inverter. 0 = loose and blooming, the speaker shaping the sound like a valve amp with no feedback; up = tighter lows and a flatter, steadier, cleaner response, toward solid-state glass.' },
    { key: 'clip', cli: 'clip', label: 'clip', min: 0, max: 10, step: 0.1, def: 0, fmt: one,
      help: "Clip: red LEDs clip the peaks before the tone stack, the diode-clipping idea of Marshall's split-channel JCM800 heads (1982), carried into the Silver Jubilee (1987), which used LEDs. Flatter tops, more squash and sustain, thicker because they clip unevenly (two one way, one the other). 0 switches them out." },
    { key: 'chorus', cli: 'chorus', label: 'chorus', min: 0, max: 10, step: 0.1, def: 3, fmt: one,
      help: 'Chorus: the bucket-brigade chorus of the solid-state stereo amp. Dry in the left speaker, chorus in the right, so the room itself does the swirling. 0 = off.' },
    { key: 'rate', cli: 'rate', label: 'rate', min: 0, max: 10, step: 0.1, def: 3, fmt: one,
      help: 'Rate: how fast the chorus moves, from a slow tide (0.1 Hz) to a shimmer (3 Hz).' },
    { key: 'echo', cli: 'delaymix', label: 'echoes', min: 0, max: 10, step: 0.1, def: 3, fmt: one,
      help: 'Echoes: two delays, left and right, feeding each other, filtered and gently wobbling, stacked the way Robin Guthrie stacks them.' },
    { key: 'time', cli: 'delayms', label: 'time', min: 60, max: 900, step: 1, def: 250, skew: 0.6, fmt: v => `${Math.round(v)} ms`,
      help: "Time: the left echo's time (60-900 ms). The right one is half again as long, so the repeats fall between each other." },
    { key: 'repeats', cli: 'feedback', label: 'repeats', min: 0, max: 10, step: 0.1, def: 4, fmt: one,
      help: 'Repeats: how long the echoes keep answering each other. Past 8 they hang in the air for a long time.' },
    { key: 'hall', cli: 'hallmix', label: 'hall', min: 0, max: 10, step: 0.1, def: 3, fmt: one,
      help: 'Hall: a large, slowly moving hall, for the space after the note.' },
    { key: 'decay', cli: 'decay', label: 'decay', min: 0, max: 10, step: 0.1, def: 6, fmt: one,
      help: 'Decay: how long the hall rings, from 1.5 to 12 seconds.' },
    { key: 'swell', cli: 'swell', label: 'swell', min: 0, max: 10, step: 0.1, def: 0, fmt: one,
      help: 'Swell: fades every new note in, like a volume pedal under your foot. 0 = off; higher = slower, longer swells.' },
    { key: 'output', cli: 'trim', label: 'output', min: -24, max: 12, step: 0.1, def: 0, fmt: v => `${one(v)} dB`,
      help: "Output: the final level, in decibels. Doesn't change the tone." },
    { key: 'involts', cli: 'involts', label: 'input volts', kind: 'input', min: 0.1, max: 4, step: 0.01, def: 1.6 },
    { key: 'sag', cli: 'sag', label: 'sag', min: 0, max: 10, step: 0.1, def: 0, fmt: one,
      help: "Sag: the power stage's supply gives under hard playing. Each pick's attack comes through, then the note settles a little lower and swells back as it decays, the way a valve amp's supply does. 0 = a stiff supply, switched out." },
  ],

  // the plug-in's panel: the amp on the first row, the air on the second, in the plug-in's order
  layout: [
    [ { title: 'the amp', keys: ['volume', 'treble', 'bass', 'body', 'cut', 'master', 'sag', 'glass', 'clip', 'output'] } ],
    [ { title: 'the air', keys: ['chorus', 'rate', 'echo', 'time', 'repeats', 'hall', 'decay', 'swell'] } ],
  ],
  // the plug-in's presets (source/PluginProcessor.cpp), in its order; knobs a preset doesn't name stay where they are
  presets: [
    { name: 'Kintsugi Station', values: { volume: 3, treble: 6, bass: 4, body: 3, cut: 3, master: 7, glass: 2, clip: 0, chorus: 3, rate: 3, echo: 3, time: 250, repeats: 4, hall: 3, decay: 6, swell: 0, sag: 0 } },
    { name: 'Bare Chime', values: { volume: 2, treble: 6, bass: 4, body: 2, cut: 2, master: 7, glass: 0, clip: 0, chorus: 0, rate: 3, echo: 0, time: 250, repeats: 4, hall: 0, decay: 6, swell: 0, sag: 0 } },
    { name: 'Glass and Water', values: { volume: 4, treble: 6, bass: 4, body: 7, cut: 2, master: 5, glass: 9, clip: 0, chorus: 5, rate: 3, echo: 2, time: 330, repeats: 3, hall: 3, decay: 5, swell: 0, sag: 0 } },
    { name: 'Ember, Warm', values: { volume: 4, treble: 5, bass: 5, body: 9, cut: 4, master: 9, glass: 3, clip: 0, chorus: 0, rate: 3, echo: 2, time: 380, repeats: 3, hall: 2, decay: 4, swell: 0, sag: 0 } },
    { name: 'Torn Chime', values: { volume: 7, treble: 5, bass: 4, body: 3, cut: 4, master: 9, glass: 0, clip: 0, chorus: 2, rate: 3, echo: 3, time: 250, repeats: 4, hall: 3, decay: 5, swell: 0, sag: 4 } },
    { name: 'Long Sustain, Wide Water', values: { volume: 4, treble: 6, bass: 4, body: 5, cut: 3, master: 7, glass: 2, clip: 7, chorus: 5, rate: 2, echo: 6, time: 380, repeats: 7, hall: 7, decay: 9, swell: 0, sag: 0 } },
    { name: 'Cascade', values: { volume: 2, treble: 6, bass: 4, body: 3, cut: 3, master: 7, glass: 2, clip: 0, chorus: 6, rate: 2, echo: 6, time: 260, repeats: 6, hall: 5, decay: 8, swell: 0, sag: 0 } },
    { name: 'Swell and Cathedral', values: { volume: 4, treble: 5, bass: 4, body: 6, cut: 3, master: 6, glass: 7, clip: 3, chorus: 3, rate: 2, echo: 5, time: 480, repeats: 6, hall: 7, decay: 10, swell: 6, sag: 0 } },
  ],
  idleHelp: 'Hover over anything to hear what it does.',

  // live input: the engine reads 0 dBFS as this many volts at the guitar jack (the plug-in's default calibration)
  input: {
    volts: 1.6,
    aimDb: -6,
    note: 'Rindu reads full scale (0 dBFS) as 1.6 volts from the guitar, as the plug-in does by default. A passive guitar played hard peaks at roughly 0.5 to 1 volt, about -6 dBFS here, so set the input trim until your hardest playing peaks near -6 on the input meter. Much hotter and the amp hears a hotter guitar than yours; much quieter and it cleans up.',
  },
};

// The plug-in's panel details the shared player doesn't draw: the gold seams across the lacquer (they glow with the
// output level, as the plug-in's do), and the plug-in's glazed blue knob caps.
export function decorate(root) {
  const NS = 'http://www.w3.org/2000/svg';
  const svgEl = (name, attrs, parent) => { const e = document.createElementNS(NS, name); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); if (parent) parent.append(e); return e; };
  const panel = root.querySelector('.panel');
  if (!panel) return;
  // the seams: a few cracks with gold in them, seeded so the panel is always the same panel (as the plug-in's are)
  let s = 1225; const rnd = () => ((s = (s * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff);
  const W = 1000, H = 600, paths = [];
  const crack = (x, y, a, steps) => {
    const a0 = a; let d = `M${x.toFixed(1)} ${y.toFixed(1)}`;
    for (let i = 0; i < steps; i++) {
      a += (rnd() - 0.5) * 0.55 + (a0 - a) * 0.08;
      const len = 7 + rnd() * 15; x += Math.cos(a) * len; y += Math.sin(a) * len;
      d += `L${x.toFixed(1)} ${y.toFixed(1)}`;
      if (rnd() < 0.035 && steps > 20) crack(x, y, a + (rnd() < 0.5 ? 0.8 : -0.8), Math.floor(steps / 4));
      if (x < -20 || y < -20 || x > W + 20 || y > H + 20) break;
    }
    paths.push(d);
  };
  crack(-10, 318, -0.06, 90); crack(520, -10, 1.75, 22); crack(W + 10, 520, 3.30, 34);
  const svg = svgEl('svg', { class: 'seams', viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: 'none', 'aria-hidden': 'true' });
  const grad = svgEl('linearGradient', { id: 'rindu-gold', x1: '0', y1: '0', x2: '1', y2: '1' }, svgEl('defs', {}, svg));
  for (const [o, c] of [['0', '#8a6a2c'], ['0.5', '#d9b25f'], ['1', '#f6dc97']]) svgEl('stop', { offset: o, 'stop-color': c }, grad);
  const dim = svgEl('g', { class: 'dim' }, svg), glow = svgEl('g', { class: 'glow' }, svg);
  for (const d of paths) {
    svgEl('path', { d, class: 'shadow' }, dim); svgEl('path', { d, class: 'line' }, dim);
    svgEl('path', { d, class: 'halo' }, glow); svgEl('path', { d, class: 'core' }, glow);
  }
  panel.prepend(svg);
  // the glow follows the output, as the shared player's pilot jewel does (it carries the level as --lit)
  const jewel = root.querySelector('.jewel');
  if (jewel) {
    let last = -1, phase = 0;
    const tick = () => {
      phase += 0.035;
      const lit = +(jewel.style.getPropertyValue('--lit') || 0), breathe = 0.5 + 0.5 * Math.sin(phase);
      const op = Math.min(1, Math.max(0, (0.18 + 0.82 * Math.min(1, lit * 1.6)) * (0.86 + 0.14 * breathe)));
      if (Math.abs(op - last) > 0.004) { glow.style.opacity = op.toFixed(3); last = op; }
      requestAnimationFrame(tick);
    };
    if (!matchMedia('(prefers-reduced-motion: reduce)').matches) requestAnimationFrame(tick); else glow.style.opacity = '0.3';
  }
  // the plug-in's knob: a glazed blue cap with a gold rim, a gold pointer and a gold value arc
  for (const svgK of root.querySelectorAll('.knob-svg')) {
    const g = svgK.querySelector('radialGradient');
    if (g) { const st = g.querySelectorAll('stop'); st[0].setAttribute('stop-color', '#2e4f92'); st[1].setAttribute('stop-color', '#0a1328'); }
  }
  root.classList.add('decorated');
}
