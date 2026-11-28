// rindu_bench in.wav [seconds] [key=value ...]   CPU cost of the engine on a recording: nanoseconds per 48 kHz sample and
// the share of one core it takes in real time (best of several passes over 128-sample blocks, so a busy machine reads low,
// not high). Built with -DRND_PROFILE=1 it also prints where the time goes, stage by stage (timer overhead subtracted).
// Knobs are the engine's (rnd::Params) defaults unless given, as in rindu_cli. SPDX-License-Identifier: AGPL-3.0-or-later
#include "../source/dsp/Rindu.h"
#include <chrono>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>
#include <map>

static bool readWav(const char* path, std::vector<float>& mono, int& sr) {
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
    const int bps = bits / 8; if (!ch || !bps) return false;
    const size_t n = data.size() / (bps * ch); mono.assign(n, 0.f);
    for (size_t i = 0; i < n; ++i) {
        double s = 0;
        for (int c = 0; c < ch; ++c) {
            const uint8_t* p = &data[(i * ch + c) * bps]; double v = 0;
            if (fmt == 3 && bits == 32) { float x; std::memcpy(&x, p, 4); v = x; }
            else if (bits == 16) v = (int16_t)(p[0] | p[1] << 8) / 32768.0;
            else if (bits == 24) { int32_t x = (p[0] << 8 | p[1] << 16 | p[2] << 24) >> 8; v = x / 8388608.0; }
            else if (bits == 32) { int32_t x; std::memcpy(&x, p, 4); v = x / 2147483648.0; }
            s += v;
        }
        mono[i] = (float)(s / ch);
    }
    return true;
}

static rnd::Params parse(int argc, char** argv, int from) {
    rnd::Params p;
    std::map<std::string, double*> m = {{"volume", &p.volume}, {"treble", &p.treble}, {"body", &p.body}, {"bass", &p.bass}, {"glass", &p.glass}, {"clip", &p.clip},
        {"cut", &p.cut}, {"master", &p.master}, {"chorus", &p.chorus}, {"rate", &p.rate}, {"delaymix", &p.delayMix},
        {"delayms", &p.delayMs}, {"feedback", &p.feedback}, {"hallmix", &p.hallMix}, {"decay", &p.decay}, {"swell", &p.swell}, {"sag", &p.sag},
        {"involts", &p.inputVolts}, {"trim", &p.trimDb}};
    for (int i = from; i < argc; ++i) {
        std::string a = argv[i]; const auto eq = a.find('='); if (eq == std::string::npos) continue;
        const std::string k = a.substr(0, eq); const double v = std::atof(a.c_str() + eq + 1);
        if (k == "cab") p.cabOn = v > 0.5;
        else if (m.count(k)) *m[k] = v; else std::fprintf(stderr, "unknown param %s\n", k.c_str());
    }
    return p;
}

int main(int argc, char** argv) {
    if (argc < 2) { std::fprintf(stderr, "usage: rindu_bench in.wav [seconds] [key=value ...]\n"); return 1; }
    std::vector<float> x; int sr = 48000;
    if (!readWav(argv[1], x, sr)) { std::fprintf(stderr, "cannot read %s\n", argv[1]); return 1; }
    int from = 2; double secs = 20;
    if (argc > 2 && !std::strchr(argv[2], '=')) { secs = std::atof(argv[2]); from = 3; }
    if (x.size() > (size_t)(secs * sr)) x.resize((size_t)(secs * sr));
    const rnd::Params p = parse(argc, argv, from);
    std::vector<float> L(x.size()), R(x.size());
    double best = 1e30; const int passes = 5;
    for (int pass = 0; pass < passes; ++pass) {
        rnd::Engine e; e.setParams(p); e.prepare(sr);
        RND_PROF_RESET();
        const auto t0 = std::chrono::steady_clock::now();
        for (size_t i = 0; i < x.size(); i += 128) { const int n = (int)std::min<size_t>(128, x.size() - i); e.process(&x[i], &L[i], &R[i], n); }
        const double t = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        best = std::min(best, t);
    }
    const double ns = best / x.size() * 1e9;
    std::printf("%.0f ns per sample, %.2f%% of one core at %d Hz\n", ns, 100.0 * ns * 1e-9 * sr, sr);
    RND_PROF_PRINT((double)x.size());   // the counters hold the last pass
    return 0;
}
