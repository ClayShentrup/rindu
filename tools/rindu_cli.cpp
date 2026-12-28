// rindu_cli in.wav out.wav [key=value ...]   (mono or stereo in, channel 1 as the plug-in takes it -> stereo float32 out;
//                                            stereo_in=1: a mono file holding interleaved L, R samples)
// rindu_cli --probe [key=value ...]          (stepped sines: level and THD per input level)
// rindu_cli --presets                        (the factory presets as JSON: [{"name", "knobs"}], for the sanity suite)
// A knob can also move during the render: key@seconds=value (e.g. clip@1.5=8) sets it at that time, as a host would at a
// block boundary (the sanity suite's knob-move click check). block=N renders in N-sample blocks as the plug-in's processBlock
// does: the parameters are set before every block, and a move takes effect at the first block starting at or after its time
// (without it, moves land on 64-sample boundaries and the parameters are set only when one moves).
// pedal_tap=FILE also writes the amp's input as it sees it, after the pedal (the dry guitar while the pedal is out), in the
// input's full scale and at the output's length and latency through the converters (stereo float32, both channels the
// same): the sanity suite's blocking check judges the amp's output against it.
// smooth=0 bypasses every parameter smoother (knob glides and ramps, switch crossfades) and nothing else: the knob_lag gate's
// references (the circuit's own memory, its capacitors and supply, stays).
// clip_strings=0 takes Clip's LED strings out of the circuit and nothing else (Engine::setClipStrings): the sanity suite's
// strings-idle gate compares Clip 10 with and without them.
// --from211 (anywhere) reads the knobs as 2.1.1 numbers, as the plug-in loads a 2.1 session (source/dsp/RinduMigrate.h): the
// knobs not given start at 2.1.1's renderer defaults (Treble 6, Bass 4, Cut 3, Rate 4, Decay 5, Time 250, the effects off), the
// setting is moved to today's laws (moves too), and the knobs are printed on stderr; the knobs new in 2.2 keep their defaults.
// --from22 (anywhere) reads them as 2.2 numbers, as the plug-in loads a 2.2 session: Treble alone is moved (its default 5, now 7).
#include "cli_params.h"
#include "../source/dsp/RinduMigrate.h"
#include "../source/Presets.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <cstdlib>
#include <string>
#include <vector>
#include <map>

// The guitar is channel 1, as in the plug-in (2.2: a stereo file was averaged, so a guitar on one side came in 6 dB low).
// 16/24/32-bit PCM and 32/64-bit float; anything else is an error, not silence. interleaved: a mono file whose samples are
// L, R, L, R... (the sanity suite's stereo-input check), read as two channels.
static bool readWav(const char* path, std::vector<float>& mono, int& sr, bool interleaved) {
    FILE* f = std::fopen(path, "rb"); if (!f) return false;
    char id[4]; uint32_t sz; std::fread(id, 1, 4, f); std::fread(&sz, 4, 1, f); std::fread(id, 1, 4, f);
    int ch = 0, bits = 0, fmt = 0; std::vector<uint8_t> data;
    while (std::fread(id, 1, 4, f) == 4 && std::fread(&sz, 4, 1, f) == 1) {
        if (!std::memcmp(id, "fmt ", 4)) {
            std::vector<uint8_t> b(sz); std::fread(b.data(), 1, sz, f);
            fmt = b[0] | b[1] << 8; ch = b[2] | b[3] << 8; sr = b[4] | b[5] << 8 | b[6] << 16 | b[7] << 24; bits = b[14] | b[15] << 8;
            if (fmt == 0xFFFE && sz >= 26) fmt = b[24] | b[25] << 8;
        } else if (!std::memcmp(id, "data", 4)) { data.resize(sz); std::fread(data.data(), 1, sz, f); break; }
        else std::fseek(f, sz + (sz & 1), SEEK_CUR);
    }
    std::fclose(f);
    const bool ok = (fmt == 1 && (bits == 16 || bits == 24 || bits == 32)) || (fmt == 3 && (bits == 32 || bits == 64));
    if (!ok || ch < 1) { std::fprintf(stderr, "%s: unsupported WAV (format %d, %d bits, %d channels)\n", path, fmt, bits, ch); return false; }
    const int bps = bits / 8; const int stride = interleaved && ch == 1 ? 2 : ch;
    const size_t n = data.size() / ((size_t)bps * stride); mono.assign(n, 0.f);
    for (size_t i = 0; i < n; ++i) {
        const uint8_t* q = &data[i * stride * bps]; double v = 0;   // channel 1
        if (fmt == 3 && bits == 32) { float x; std::memcpy(&x, q, 4); v = x; }
        else if (fmt == 3) { double x; std::memcpy(&x, q, 8); v = x; }
        else if (bits == 16) v = (int16_t)(q[0] | q[1] << 8) / 32768.0;
        else if (bits == 24) { int32_t x = (q[0] << 8 | q[1] << 16 | q[2] << 24) >> 8; v = x / 8388608.0; }
        else { int32_t x; std::memcpy(&x, q, 4); v = x / 2147483648.0; }
        mono[i] = (float)v;
    }
    return true;
}

static void writeWav(const char* path, const std::vector<float>& L, const std::vector<float>& R, int sr) {
    FILE* f = std::fopen(path, "wb"); const uint32_t n = (uint32_t)L.size(), data = n * 8;
    auto u32 = [&](uint32_t v) { std::fwrite(&v, 4, 1, f); }; auto u16 = [&](uint16_t v) { std::fwrite(&v, 2, 1, f); };
    std::fwrite("RIFF", 1, 4, f); u32(36 + data); std::fwrite("WAVEfmt ", 1, 8, f); u32(16); u16(3); u16(2); u32(sr); u32(sr * 8); u16(8); u16(32);
    std::fwrite("data", 1, 4, f); u32(data);
    for (uint32_t i = 0; i < n; ++i) { std::fwrite(&L[i], 4, 1, f); std::fwrite(&R[i], 4, 1, f); }
    std::fclose(f);
}

static bool gFrom211 = false, gFrom22 = false; static rnd::Params gRaw;   // (--from211, --from22: the setting as given, in its own numbers)
static rnd::Params parse(int argc, char** argv, int from) {
    if (gFrom22) {
        gRaw = rnd::Params(); gRaw.treble = 5;
        for (int i = from; i < argc; ++i) applyKnob(gRaw, argv[i]);
        rnd::Params p = gRaw; rnd::migrate::from22(p); std::fprintf(stderr, "from22: treble=%.6f\n", p.treble); return p;
    }
    if (!gFrom211) return parseParams(argc, argv, from);
    gRaw = rnd::migrate::v211::cliDefaults();
    for (int i = from; i < argc; ++i) applyKnob(gRaw, argv[i]);
    rnd::Params p = gRaw; rnd::migrate::from211(p);
    std::fprintf(stderr, "from211: volume=%.6f treble=%.6f bass=%.6f body=%.6f cut=%.6f master=%.6f glass=%.6f clip=%.6f sag=%.6f "
                 "chorus=%.6f rate=%.6f echo=%.6f time=%.6f repeats=%.6f reverb=%.6f decay=%.6f swell=%.6f\n", p.volume, p.treble, p.bass,
                 p.body, p.cut, p.master, p.glass, p.clip, p.sag, p.chorus, p.rate, p.delayMix, p.delayMs, p.feedback, p.hallMix, p.decay, p.swell);
    return p;
}
static void moveKnob(rnd::Params& p, const std::string& m) {   // a move: with --from211 or --from22, in the old numbers, and the setting moved again
    if (!gFrom211 && !gFrom22) { applyKnob(p, m); return; }
    applyKnob(gRaw, m); p = gRaw; if (gFrom22) rnd::migrate::from22(p); else rnd::migrate::from211(p);
}

int main(int argc, char** argv) {
    {   // --from211, --from22 (anywhere): taken out of the arguments
        int n = 0; for (int i = 0; i < argc; ++i) { if (!std::strcmp(argv[i], "--from211")) gFrom211 = true; else if (!std::strcmp(argv[i], "--from22")) gFrom22 = true; else argv[n++] = argv[i]; }
        argc = n;
    }
    if (argc >= 2 && !std::strcmp(argv[1], "--probe")) {
        const rnd::Params p = parse(argc, argv, 2); const int sr = 48000; int trips = 0;
        for (double db = -40; db <= 0.1; db += 6) {
            rnd::Engine e; e.setParams(p); e.prepare(sr);
            const double a = std::pow(10.0, db / 20), f0 = 220; const int n = sr; std::vector<double> y(n);
            for (int i = 0; i < n; ++i) { double l, r; e.tick(a * std::sin(2 * rnd::kPi * f0 * i / sr), l, r); y[i] = l; }
            // harmonic amplitudes over the last 0.5 s (exact bins: 220 Hz * 0.5 s = 110 cycles)
            double h[6] = {};
            for (int k = 1; k <= 5; ++k) { double c = 0, s = 0; for (int i = n / 2; i < n; ++i) { const double w = 2 * rnd::kPi * f0 * k * i / sr; c += y[i] * std::cos(w); s += y[i] * std::sin(w); } h[k] = 2 * std::sqrt(c * c + s * s) / (n / 2); }
            const double thd = std::sqrt(h[2] * h[2] + h[3] * h[3] + h[4] * h[4] + h[5] * h[5]) / h[1];
            std::printf("in %6.1f dBFS  out %6.1f dB  gain %6.1f  THD %6.2f%%  H2 %6.1f  H3 %6.1f dB\n", db, 20 * std::log10(h[1] + 1e-12), 20 * std::log10(h[1] / a),
                        100 * thd, 20 * std::log10(h[2] / h[1] + 1e-12), 20 * std::log10(h[3] / h[1] + 1e-12));
            trips += e.guardTrips();
        }
        std::fprintf(stderr, "guard_trips=%d\n", trips);
        return 0;
    }
    if (argc >= 2 && !std::strcmp(argv[1], "--presets")) {
        std::printf("[");
        for (size_t i = 0; i < rnd::presets().size(); ++i) {
            const auto& q = rnd::presets()[i]; std::printf("%s\n {\"name\": \"%s\", \"knobs\": {", i ? "," : "", q.name);
            for (size_t k = 0; k < q.v.size(); ++k)   // the renderer's names (the plug-in's "hall" is the renderer's "reverb")
                std::printf("%s\"%s\": %g", k ? ", " : "", std::strcmp(q.v[k].first, "hall") ? q.v[k].first : "reverb", (double)q.v[k].second);
            std::printf("}}");
        }
        std::printf("\n]\n"); return 0;
    }
    if (rnd::kInstrumented)   // (2.2.0) never mistaken for the shipped engine's figures: first on stderr, every run
        std::fprintf(stderr, "instrumented build: RND_OPTRACK=%d RND_RAIL=%.2f (not the shipped engine)\n", (int)RND_OPTRACK, (double)RND_RAIL);
    if (argc < 3) { std::fprintf(stderr, "usage: rindu_cli in.wav out.wav [key=value...]\n"); return 1; }
    std::vector<float> x; int sr = 48000;
    bool interleaved = false;
    for (int i = 3; i < argc; ++i) if (!std::strcmp(argv[i], "stereo_in=1")) interleaved = true;
    {   // (2.2, the coordinator's guard) every setting parsed, strictly, before anything is read or rendered
        rnd::Params chk; for (int i = 3; i < argc; ++i) { std::string a = argv[i]; const auto at = a.find('@'), eq = a.find('=');
            if (a.rfind("block=", 0) == 0 || a.rfind("pedal_tap=", 0) == 0 || a.rfind("smooth=", 0) == 0 || a.rfind("clip_strings=", 0) == 0 || a.rfind("stereo_in=", 0) == 0) continue;
            applyKnob(chk, at != std::string::npos && eq != std::string::npos && at < eq ? a.substr(0, at) + a.substr(eq) : a); }
    }
    if (!readWav(argv[1], x, sr, interleaved)) { std::fprintf(stderr, "cannot read %s\n", argv[1]); return 1; }
    // key@seconds=value: knob moves during the render, applied at 64-sample block boundaries as a host would (block=N: at
    // the first N-sample block starting at or after the move)
    std::vector<std::pair<size_t, std::string>> moves; std::vector<char*> fixed; int block = 0; std::string tapPath; bool snapAll = false, strings = true;
    for (int i = 3; i < argc; ++i) {
        std::string a = argv[i]; const auto at = a.find('@'), eq = a.find('=');
        if (a.rfind("block=", 0) == 0) block = std::max(1, std::atoi(a.c_str() + 6));
        else if (at != std::string::npos && eq != std::string::npos && at < eq)
            moves.push_back({(size_t)std::llround(std::atof(a.substr(at + 1, eq - at - 1).c_str()) * sr), a.substr(0, at) + a.substr(eq)});
        else if (a.rfind("pedal_tap=", 0) == 0) tapPath = a.substr(10);
        else if (a == "smooth=0" || a == "smooth=1") snapAll = a == "smooth=0";
        else if (a == "clip_strings=0" || a == "clip_strings=1") strings = a == "clip_strings=1";
        else if (a != "stereo_in=1" && a != "stereo_in=0") fixed.push_back(argv[i]);
    }
    { rnd::Params chk; for (auto& m : moves) applyKnob(chk, m.second); }   // (2.2.0: an unknown name in a move exits before rendering)
    if (!block) for (auto& m : moves) m.first = m.first / 64 * 64;
    std::vector<char*> av = {argv[0], argv[1], argv[2]}; av.insert(av.end(), fixed.begin(), fixed.end());
    rnd::Params p = parse((int)av.size(), av.data(), 3);
    std::fprintf(stderr, "%s\n", appliedLine(p).c_str());   // (the settings as applied, before any knob moves: callers check them)
    rnd::Engine e; e.setPedalTap(!tapPath.empty()); e.setSnapSmoothing(snapAll); e.setClipStrings(strings); e.setParams(p); e.prepare(sr);
    // the 6 s tail after the input (RINDU_CLI_TAIL=seconds sets it: a caller that keeps only the input's length, as the sanity
    // suite's renders and tools/clip_calibrate.py do, may set 0)
    const char* tenv = std::getenv("RINDU_CLI_TAIL"); const size_t tail = (size_t)(sr * (tenv ? std::max(0.0, std::atof(tenv)) : 6.0));
    std::vector<float> L(x.size() + tail), R(x.size() + tail), T(tapPath.empty() ? 0 : x.size() + tail);
    if (block) {   // as processBlock: the moves due by this block's start, the parameters set, the block rendered
        std::vector<char> done(moves.size(), 0); std::vector<float> in((size_t)block);
        for (size_t i = 0; i < L.size(); i += (size_t)block) {
            for (size_t k = 0; k < moves.size(); ++k) if (!done[k] && moves[k].first <= i) { moveKnob(p, moves[k].second); done[k] = 1; }
            e.setParams(p);
            const int n = (int)std::min<size_t>((size_t)block, L.size() - i);
            for (int j = 0; j < n; ++j) in[(size_t)j] = i + j < x.size() ? x[i + j] : 0.f;
            if (T.empty()) e.process(in.data(), &L[i], &R[i], n);
            else for (int j = 0; j < n; ++j) { double l, r; e.tick(in[(size_t)j], l, r); L[i + j] = (float)l; R[i + j] = (float)r; T[i + j] = (float)e.pedalTap(); }
        }
    } else
        for (size_t i = 0; i < L.size(); ++i) {
            bool moved = false;
            for (auto& m : moves) if (m.first == i) { moveKnob(p, m.second); moved = true; }
            if (moved) e.setParams(p);
            double l, r; e.tick(i < x.size() ? x[i] : 0.0, l, r); L[i] = (float)l; R[i] = (float)r;
            if (!T.empty()) T[i] = (float)e.pedalTap();
        }
    writeWav(argv[2], L, R, sr);
    if (!T.empty()) writeWav(tapPath.c_str(), T, T, sr);
    std::fprintf(stderr, "guard_trips=%d\n", e.guardTrips());   // (2.2.0: the sanity suite's guard report: inputs sanitized + divergence resets)
    return 0;
}
