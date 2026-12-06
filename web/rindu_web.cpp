// The browser build of Rindu: the plug-in's engine (source/dsp/Rindu.h), unchanged, behind a small C API for
// WebAssembly. The page's AudioWorklet (docs/play/player/worklet.js) drives it; tools/web_parity.mjs holds it to the
// native renderer (tools/rindu_cli) to float rounding. Build: tools/build_web.sh.
// SPDX-License-Identifier: AGPL-3.0-or-later
#include "../source/dsp/Rindu.h"
#include <emscripten/emscripten.h>
#include <memory>
#include <vector>

namespace {
// Parameter ids, in the plug-in's parameter order (source/PluginProcessor.cpp, createLayout), which is also the order of
// the `params` list in docs/play/amp.js. A new plug-in parameter goes on the end of both lists, with its line in
// amp_set_param and its default in Amp().
enum Id { VOLUME, TREBLE, BASS, BODY, CUT, MASTER, GLASS, CLIP, CHORUS, RATE, ECHO, TIME, REPEATS, HALL, DECAY, SWELL,
          OUTPUT, INVOLTS, SAG, DRIVE, FUZZ, LEVEL, CHFB, AGE, SHIMMER, CABMODE, NPARAM };   // 19-24: 2.2's pedal, chorus feedback, echo age, shimmer; 25: 2.2.0's "Speaker out" (0 Line, 1 Cab, 2 Mic (classic), 3 Mic (SM57))
constexpr int kMaxBlock = 4096;

struct Amp {
    rnd::Engine e; rnd::Params p; double sr = 48000; bool dirty = false; std::vector<rnd::Engine*> snaps;
    float in[kMaxBlock], l[kMaxBlock], r[kMaxBlock];
    // the plug-in's defaults (its parameter layout), where they differ from rnd::Params' own
    Amp() {
        p.volume = 3; p.treble = 5; p.bass = 2; p.body = 3; p.cut = 2; p.master = 7; p.glass = 2; p.clip = 0;
        p.chorus = 3; p.rate = 3; p.delayMix = 3; p.delayMs = 380; p.feedback = 4; p.hallMix = 4; p.decay = 5; p.swell = 0;
        p.trimDb = 0; p.inputVolts = 1.6; p.sag = 0; p.drive = 0; p.fuzz = 0; p.level = 5; p.chorusFb = 0; p.age = 3; p.shimmer = 0; p.cabMode = 2;
    }
};
// the engine's whole state copied (the engine is copied by construction: the old copy is destroyed, a new one built in place)
void copyEngine(rnd::Engine* to, const rnd::Engine& from) { std::destroy_at(to); std::construct_at(to, from); }
}

extern "C" {
// a new amp at this sample rate, prepared with the plug-in's defaults
EMSCRIPTEN_KEEPALIVE Amp* amp_create(double sampleRate) {
    auto* a = new Amp; a->sr = sampleRate; a->e.setParams(a->p); a->e.prepare(sampleRate); return a;
}
EMSCRIPTEN_KEEPALIVE void amp_destroy(Amp* a) { for (auto* s : a->snaps) delete s; delete a; }
// the engine's whole state (every capacitor, stage and supply node, the chorus, echo and hall lines, and the settings)
// copied into a numbered slot, and back: the buffered player renders ahead in chunks, keeps the state at each chunk's
// start, and when a knob moves it goes back to the first chunk not yet played and renders on from there with the new
// setting, which is exactly what the engine playing live does when the knob moves at that sample
EMSCRIPTEN_KEEPALIVE void amp_snapshot(Amp* a, int slot) {
    if (slot < 0 || slot > 255) return;
    if ((int)a->snaps.size() <= slot) a->snaps.resize((size_t)slot + 1, nullptr);
    if (!a->snaps[(size_t)slot]) a->snaps[(size_t)slot] = new rnd::Engine(a->e); else copyEngine(a->snaps[(size_t)slot], a->e);
}
EMSCRIPTEN_KEEPALIVE int amp_restore(Amp* a, int slot) {
    if (slot < 0 || slot >= (int)a->snaps.size() || !a->snaps[(size_t)slot]) return 0;
    copyEngine(&a->e, *a->snaps[(size_t)slot]); a->p = a->e.params(); a->dirty = false; return 1;
}
// set one control (knobs 0..10; time in ms; output in dB; involts in volts at 0 dBFS); applied at the next process
// call, once per block, as the plug-in applies its parameters
EMSCRIPTEN_KEEPALIVE void amp_set_param(Amp* a, int id, double v) {
    auto& p = a->p;
    switch (id) {
        case VOLUME: p.volume = v; break;   case TREBLE: p.treble = v; break;    case BASS: p.bass = v; break;
        case BODY: p.body = v; break;       case CUT: p.cut = v; break;          case MASTER: p.master = v; break;
        case GLASS: p.glass = v; break;     case CLIP: p.clip = v; break;        case CHORUS: p.chorus = v; break;
        case RATE: p.rate = v; break;       case ECHO: p.delayMix = v; break;    case TIME: p.delayMs = v; break;
        case REPEATS: p.feedback = v; break; case HALL: p.hallMix = v; break;    case DECAY: p.decay = v; break;
        case SWELL: p.swell = v; break;     case OUTPUT: p.trimDb = v; break;    case INVOLTS: p.inputVolts = v; break;
        case SAG: p.sag = v; break;         case DRIVE: p.drive = v; break;      case FUZZ: p.fuzz = v; break;
        case LEVEL: p.level = v; break;     case CHFB: p.chorusFb = v; break;    case AGE: p.age = v; break;
        case SHIMMER: p.shimmer = v; break; case CABMODE: p.cabMode = !(v == v) ? 2 : v < 0.5 ? 0 : v < 1.5 ? 1 : v < 2.5 ? 2 : 3; break;   // (NaN: the default)
        default: return;
    }
    a->dirty = true;
}
// start over at the current settings: the state a freshly prepared plug-in has
EMSCRIPTEN_KEEPALIVE void amp_prepare(Amp* a) { a->e.setParams(a->p); a->e.prepare(a->sr); a->dirty = false; }
// mono in, stereo out (the chorus's two lines, the echoes and the reverb across both), n <= amp_max_block() samples
EMSCRIPTEN_KEEPALIVE void amp_process(Amp* a, const float* in, float* outL, float* outR, int n) {
    if (a->dirty) { a->e.setParams(a->p); a->dirty = false; }
    a->e.process(in, outL, outR, n);
}
// scratch buffers inside the module's memory, so the caller needs no allocator: 0 = in, 1 = left, 2 = right
EMSCRIPTEN_KEEPALIVE float* amp_buffer(Amp* a, int which) { return which == 0 ? a->in : which == 1 ? a->l : a->r; }
EMSCRIPTEN_KEEPALIVE int amp_max_block() { return kMaxBlock; }
// (2.2) the latency the engine adds, in samples: the swell's 0.25 ms lookahead, always in (the plug-in reports it to the host)
EMSCRIPTEN_KEEPALIVE int amp_latency(Amp* a) { return a->e.latencySamples(); }
EMSCRIPTEN_KEEPALIVE int amp_param_count() { return NPARAM; }
}
