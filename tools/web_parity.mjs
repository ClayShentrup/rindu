// Parity: the browser engine (WebAssembly) against the native renderer, sample for sample.
//   node tools/web_parity.mjs --cli build/rindu_cli --wasm docs/play/rindu.wasm --in guitar.wav [--bench] [--limit -100]
// Renders the input through both at each setting in web/parity.json (unset knobs at the plug-in's defaults, from
// docs/play/amp.js), and fails if any output sample, left or right, differs by more than --limit dB relative to that
// output's peak. The input can be any mono or stereo WAV (channel 1, as the plug-in takes it); CI uses a built-in
// recording, decoded. The native renderer (tools/rindu_cli) writes stereo float32 with a 6 s tail after the input (the
// echoes and the hall ring on), so the WebAssembly engine is fed the same length with silence after the input.
// --bench also reports the realtime CPU fraction of the WebAssembly engine here (seconds of processing per second of
// audio, one core, 128-sample blocks, as the AudioWorklet runs it) and nanoseconds per sample.
// Two renderers, two limits (CI runs both). Against the shipping build (-100 dB): on arm64 the compiler fuses a*b+c into
// one rounding (fused multiply-add), which WebAssembly cannot, and the circuit's gain carries those last-bit differences
// up. Against the same source built with -ffp-contract=off (--limit -140): the WebAssembly engine computes what the
// native code does, so only the float output's rounding is left.
// SPDX-License-Identifier: AGPL-3.0-or-later
import { readFileSync, writeFileSync, mkdtempSync, rmSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const arg = (k, d) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : d; };
const cli = arg('--cli', join(root, 'build/rindu_cli'));
const wasmPath = arg('--wasm', join(root, 'docs/play/rindu.wasm'));
const input = arg('--in');
const limitDb = Number(arg('--limit', '-100'));
const bench = process.argv.includes('--bench');
const only = arg('--only');   // a substring of the setting names
if (!input) { console.error('usage: web_parity.mjs --in guitar.wav [--cli path] [--wasm path] [--bench] [--limit dB] [--only name]'); process.exit(2); }

const { amp } = await import(pathToFileURL(join(root, 'docs/play/amp.js')));
const { loadAmp } = await import(pathToFileURL(join(root, 'docs/play/player/wasm-amp.js')));
const settings = JSON.parse(readFileSync(join(root, 'web/parity.json'), 'utf8')).settings.filter(s => !only || s.name.includes(only));
for (const s of settings) for (const k of Object.keys(s.knobs)) if (!amp.params.some(p => p.key === k)) { console.error(`web/parity.json: no parameter ${k}`); process.exit(2); }

// WAV reading as the native renderer does it: channel 1 (as the plug-in takes it), rounded to float
function readWav(path) {
  const b = readFileSync(path); let o = 12, ch = 0, bits = 0, fmt = 0, sr = 0, data = null;
  while (o + 8 <= b.length) {
    const id = b.toString('latin1', o, o + 4), sz = b.readUInt32LE(o + 4);
    if (id === 'fmt ') {
      fmt = b.readUInt16LE(o + 8); ch = b.readUInt16LE(o + 10); sr = b.readUInt32LE(o + 12); bits = b.readUInt16LE(o + 22);
      if (fmt === 0xFFFE && sz >= 26) fmt = b.readUInt16LE(o + 32);
    } else if (id === 'data') { data = b.subarray(o + 8, o + 8 + sz); break; }
    o += 8 + sz + (sz & 1);
  }
  const bps = bits / 8, n = Math.floor(data.length / (bps * ch));
  const chans = Array.from({ length: ch }, () => new Float32Array(n)), mono = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    let s = 0;
    for (let c = 0; c < ch; c++) {
      const p = (i * ch + c) * bps;
      const v = fmt === 3 && bits === 32 ? data.readFloatLE(p) : bits === 16 ? data.readInt16LE(p) / 32768
        : bits === 24 ? data.readIntLE(p, 3) / 8388608 : data.readInt32LE(p) / 2147483648;
      chans[c][i] = v; s += v;
    }
    mono[i] = chans[0][i];   // channel 1, as the plug-in and the native renderer take it
  }
  return { x: mono, chans, sr };
}
function writeMonoFloatWav(path, x, sr) {
  const b = Buffer.alloc(44 + 4 * x.length);
  b.write('RIFF', 0); b.writeUInt32LE(36 + 4 * x.length, 4); b.write('WAVEfmt ', 8); b.writeUInt32LE(16, 16);
  b.writeUInt16LE(3, 20); b.writeUInt16LE(1, 22); b.writeUInt32LE(sr, 24); b.writeUInt32LE(4 * sr, 28); b.writeUInt16LE(4, 32); b.writeUInt16LE(32, 34);
  b.write('data', 36); b.writeUInt32LE(4 * x.length, 40);
  Buffer.from(x.buffer, x.byteOffset, x.byteLength).copy(b, 44);
  writeFileSync(path, b);
}

// (2.2) the page's defaults and presets are the plug-in's: every default in source/PluginProcessor.cpp (createLayout) and
// every factory preset (tools/rindu_cli --presets, from source/Presets.h) must be in docs/play/amp.js as they are there
let metaBad = 0;
{
  const src = readFileSync(join(root, 'source/PluginProcessor.cpp'), 'utf8');
  const defs = {};
  for (const m of src.matchAll(/knob\("(\w+)",\s*"[^"]*",\s*([-\d.]+)f\)/g)) defs[m[1]] = Number(m[2]);
  for (const m of src.matchAll(/ParameterID\{"(\w+)", 1\}, "[^"]*", NormalisableRange<float>\(([-\d.]+)f, ([-\d.]+)f[^)]*\), ([-\d.]+)f\)/g)) defs[m[1]] = Number(m[4]);
  for (const m of src.matchAll(/AudioParameterBool>\(ParameterID\{"(\w+)", 1\}, "[^"]*", (true|false)\)/g)) defs[m[1]] = m[2] === 'true' ? 1 : 0;
  for (const m of src.matchAll(/AudioParameterChoice>\(ParameterID\{"(\w+)", 1\}, "[^"]*", StringArray\{[^}]*\}, (\d+)\)/g)) defs[m[1]] = Number(m[2]);   // (2.2.0: "Speaker out")
  for (const [k, v] of Object.entries(defs)) {
    const p = amp.params.find(q => q.key === k);
    if (!p) { console.log(`FAIL defaults: the plug-in's ${k} is not in docs/play/amp.js`); metaBad++; }
    else if (Math.abs(p.def - v) > 1e-6) { console.log(`FAIL defaults: ${k} is ${p.def} on the page, ${v} in the plug-in`); metaBad++; }
  }
  const cliPresets = JSON.parse(execFileSync(cli, ['--presets']).toString());
  if (cliPresets.length !== amp.presets.length) { console.log(`FAIL presets: ${amp.presets.length} on the page, ${cliPresets.length} in the plug-in`); metaBad++; }
  cliPresets.forEach((q, i) => {
    const w = amp.presets[i];
    if (!w || w.name !== q.name) { console.log(`FAIL presets: #${i + 1} is "${w ? w.name : '-'}" on the page, "${q.name}" in the plug-in`); metaBad++; return; }
    for (const [ck, v] of Object.entries(q.knobs)) {
      const p = amp.params.find(r => r.cli === ck) || amp.params.find(r => r.key === ck);
      if (!p || Math.abs((w.values[p.key] ?? NaN) - v) > 1e-6) { console.log(`FAIL presets: ${q.name} ${p ? p.key : ck} is ${p ? w.values[p.key] : '-'} on the page, ${v} in the plug-in`); metaBad++; }
    }
  });
  console.log(metaBad ? `defaults and presets: ${metaBad} differences` : `PASS defaults (${Object.keys(defs).length}) and presets (${cliPresets.length}) match the plug-in`);
}

const { x, sr } = readWav(input);
const N = x.length, TAIL = sr * 6, NT = N + TAIL;   // tools/rindu_cli renders 6 s past the input
const engine = await loadAmp(readFileSync(wasmPath));
const tmp = mkdtempSync(join(tmpdir(), 'web-parity-'));
const db = v => 20 * Math.log10(Math.max(v, 1e-30));
let worst = -Infinity, fail = false;
const inF = join(tmp, 'in.wav');
writeMonoFloatWav(inF, x, sr);

for (const s of settings) {
  const vals = Object.fromEntries(amp.params.map(p => [p.key, p.def]));
  Object.assign(vals, s.knobs);
  // native
  const out = join(tmp, 'native.wav');
  execFileSync(cli, [inF, out, ...amp.params.map(p => `${p.cli}=${vals[p.key]}`)]);
  const nat = readWav(out).chans;
  // WebAssembly, in the worklet's 128-sample blocks
  const a = engine.create(sr);
  amp.params.forEach((p, id) => a.setParam(id, vals[p.key]));
  a.prepare();
  const L = new Float32Array(NT), R = new Float32Array(NT), B = 128, inb = new Float32Array(B), lb = new Float32Array(B), rb = new Float32Array(B);
  const t0 = performance.now();
  for (let i = 0; i < NT; i += B) {
    const n = Math.min(B, NT - i); inb.fill(0);
    if (i < N) inb.set(x.subarray(i, Math.min(N, i + n)));
    a.process(inb, lb, rb, n); L.set(lb.subarray(0, n), i); R.set(rb.subarray(0, n), i);
  }
  const secs = (performance.now() - t0) / 1000;
  a.destroy();
  if (nat.length !== 2 || nat[0].length !== NT) { console.log(`FAIL ${s.name}: native output is ${nat.length} channels of ${nat[0].length} samples, not 2 of ${NT}`); fail = true; continue; }
  let peak = 0, diff = 0, same = 0;
  for (let i = 0; i < NT; i++) {
    peak = Math.max(peak, Math.abs(nat[0][i]), Math.abs(nat[1][i]));
    const d = Math.max(Math.abs(nat[0][i] - L[i]), Math.abs(nat[1][i] - R[i])); diff = Math.max(diff, d); if (d === 0) same++;
  }
  const rel = diff === 0 ? -Infinity : db(diff / peak);
  worst = Math.max(worst, rel);
  const ok = rel <= limitDb && peak > 0;
  if (!ok) fail = true;
  console.log(`${ok ? 'PASS' : 'FAIL'} ${s.name.padEnd(44)} peak ${db(peak).toFixed(1)} dBFS, max diff ${diff === 0 ? 'none (bit-identical)' : `${db(diff).toFixed(1)} dBFS = ${rel.toFixed(1)} dB re peak`}`
    + `, ${(100 * same / NT).toFixed(1)}% of samples identical` + (bench ? `, realtime CPU ${(secs / (NT / sr)).toFixed(3)} (${(1e9 * secs / NT).toFixed(0)} ns per sample)` : ''));
}
// (2.2) the latency the engine adds (the swell's 0.25 ms lookahead, in whole samples): the parity above shows the browser's
// output lands sample for sample where the native one does; here, that both report what the plug-in reports to its host
for (const rate of [44100, 48000, 96000, 192000]) {
  const a = engine.create(rate), lat = a.latency(), want = Math.round(0.25e-3 * rate); a.destroy();
  const ok = lat === want; if (!ok) fail = true;
  console.log(`${ok ? 'PASS' : 'FAIL'} latency at ${rate / 1000} kHz: ${lat} samples (the swell's 0.25 ms lookahead: ${want})`);
}
rmSync(tmp, { recursive: true, force: true });
console.log(`worst: ${worst === -Infinity ? 'bit-identical' : worst.toFixed(1) + ' dB re peak'} (limit ${limitDb} dB)`);
process.exit(fail || metaBad ? 1 : 0);
