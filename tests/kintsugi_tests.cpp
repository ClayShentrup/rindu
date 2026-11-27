// kintsugi_tests — short synthetic signals, each aimed at one property of the engine, plus golden input/output pairs.
//   kintsugi_tests              run everything (exit code 1 on any failure)
//   kintsugi_tests --update     rewrite tests/golden/*.f32 from the current engine (only when the sound is meant to change)
// SPDX-License-Identifier: AGPL-3.0-or-later
#include <cmath>
#include <complex>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
#include <functional>
#include <algorithm>
#include <array>
#include <tuple>
#include <initializer_list>
#define private public   // the tests reach into the solvers; headers above are already included
#include "../source/dsp/Kintsugi.h"
#undef private

using namespace kin;
static int failures = 0;
static void check(bool ok, const char* name, const char* fmt, double value, double limit) {
    std::printf("  %s  %-52s ", ok ? "pass" : "FAIL", name);
    std::printf(fmt, value, limit); std::printf("\n");
    if (!ok) ++failures;
}
static double db(double r) { return 10 * std::log10(r + 1e-300); }

// ---------------------------------------------------------------- signals
static const double FS = 48000;
// a guitar-like part: plucked strings (Karplus-Strong) on E2 A3 E4 B4 E5, deterministic
static std::vector<float> plucks(double seconds, double peak = 0.5) {
    const int n = (int)(seconds * FS); std::vector<double> y(n, 0.0); unsigned r = 12345;
    const double notes[5] = {82.41, 220.0, 329.63, 493.88, 659.26};
    for (int k = 0; k < 5; ++k) {
        const int start = (int)(k * 0.06 * FS), len = (int)std::lround(FS / notes[k]);
        std::vector<double> buf(len); for (auto& b : buf) { r = r * 1664525u + 1013904223u; b = ((r >> 8) / 16777216.0 - 0.5); }
        int p = 0;
        for (int i = start; i < n; ++i) { const int q = (p + 1) % len; const double v = buf[p]; buf[p] = 0.4985 * (buf[p] + buf[q]); p = q; y[i] += v; }
    }
    double m = 0; for (double v : y) m = std::max(m, std::abs(v));
    std::vector<float> out(n); for (int i = 0; i < n; ++i) out[i] = (float)(y[i] / m * peak); return out;
}
static std::vector<float> sine(double f, double dbfs, double seconds) {
    std::vector<float> s((size_t)(seconds * FS)); const double a = std::pow(10.0, dbfs / 20);
    for (size_t i = 0; i < s.size(); ++i) s[i] = (float)(a * std::sin(2 * kPi * f * i / FS)); return s;
}
struct Out { std::vector<double> L, R; };
static Out render(const Params& p, const std::vector<float>& in, double scale = 1.0) {
    Engine e; e.prepare(FS); e.setParams(p); Out o; o.L.resize(in.size()); o.R.resize(in.size());
    for (size_t i = 0; i < in.size(); ++i) e.tick(in[i] * scale, o.L[i], o.R[i]);
    return o;
}
static double rms(const std::vector<double>& v, size_t a = 0, size_t b = 0) { if (!b) b = v.size(); double s = 0; for (size_t i = a; i < b; ++i) s += v[i] * v[i]; return std::sqrt(s / (double)(b - a)); }
static double residualDb(const std::vector<double>& a, const std::vector<double>& b, double bScale = 1) {
    double e = 0, s = 0; for (size_t i = 0; i < a.size(); ++i) { const double d = a[i] - b[i] * bScale; e += d * d; s += a[i] * a[i]; } return db(e / s);
}
// share of the energy (20 Hz - 16 kHz) that is not at a harmonic of f: aliasing, subharmonics, noise
static double inharmonicDb(const std::vector<double>& y, size_t from, double f) {
    const int N = 32768; std::vector<std::complex<double>> X(N);
    for (int i = 0; i < N; ++i) { const double w = 0.42 - 0.5 * std::cos(2 * kPi * i / (N - 1)) + 0.08 * std::cos(4 * kPi * i / (N - 1)); X[i] = y[from + i] * w; }
    for (int i = 1, j = 0; i < N; ++i) { int bit = N >> 1; for (; j & bit; bit >>= 1) j ^= bit; j ^= bit; if (i < j) std::swap(X[i], X[j]); }
    for (int len = 2; len <= N; len <<= 1) {
        const std::complex<double> wl = std::polar(1.0, -2 * kPi / len);
        for (int i = 0; i < N; i += len) { std::complex<double> w = 1; for (int k = 0; k < len / 2; ++k) { const auto u = X[i + k], v = X[i + k + len / 2] * w; X[i + k] = u + v; X[i + k + len / 2] = u - v; w *= wl; } }
    }
    double all = 0, off = 0;
    for (int k = 1; k < N / 2; ++k) {
        const double fr = k * FS / N; if (fr < 20 || fr > 16000) continue;
        const double p = std::norm(X[k]); all += p;
        const double h = std::round(fr / f); if (std::abs(fr - h * f) > 6 * FS / N) off += p;
    }
    return db(off / all);
}
#ifndef LIM_AC1
#define LIM_AC1 -40
#define LIM_AC2 -36
#define LIM_JC -55
#define LIM_OR1 -36
#define LIM_OR2 -30
#endif
static Params P(std::initializer_list<std::pair<const char*, double>> kv) {
    Params p;
    for (auto& [k, v] : kv) {
        const std::string s = k;
        if (s == "voice") p.voice = (int)v; else if (s == "volume") p.volume = v; else if (s == "treble") p.treble = v; else if (s == "middle") p.middle = v;
        else if (s == "bass") p.bass = v; else if (s == "cut") p.cut = v; else if (s == "master") p.master = v; else if (s == "bright") p.bright = v > 0.5;
        else if (s == "chorus") p.chorus = v; else if (s == "rate") p.rate = v; else if (s == "delaymix") p.delayMix = v; else if (s == "delayms") p.delayMs = v;
        else if (s == "feedback") p.feedback = v; else if (s == "hallmix") p.hallMix = v; else if (s == "decay") p.decay = v; else if (s == "swell") p.swell = v;
        else if (s == "cab") p.cabOn = v > 0.5;
    }
    return p;
}
static Params max10(int voice) { return P({{"voice", (double)voice}, {"volume", 10}, {"treble", 10}, {"middle", 10}, {"bass", 10}, {"cut", 0}, {"master", 10}, {"bright", 1}}); }
static Params min0(int voice) { return P({{"voice", (double)voice}, {"volume", 0}, {"treble", 0}, {"middle", 0}, {"bass", 0}, {"cut", 10}, {"master", 0}}); }

// ---------------------------------------------------------------- reference nodal network (the original per-sample solve)
template <int N> struct RefNetwork {
    struct El { int a, b, type; double val, g = 0, v = 0, i = 0; };
    std::vector<El> el; double rs = 1, MI[N * N] = {}; int out = N - 1;
    void R(int a, int b, double r) { el.push_back({a, b, 0, r}); } void C(int a, int b, double c) { el.push_back({a, b, 1, c}); } void L(int a, int b, double l) { el.push_back({a, b, 2, l}); }
    void build(double fs) {
        double M[N * N] = {}; auto st = [&](int a, int b, double g) { if (a >= 0) M[a * N + a] += g; if (b >= 0) M[b * N + b] += g; if (a >= 0 && b >= 0) { M[a * N + b] -= g; M[b * N + a] -= g; } };
        st(0, -1, 1 / rs); for (auto& e : el) { e.g = e.type == 0 ? 1 / e.val : (e.type == 1 ? 2 * e.val * fs : 1 / (2 * e.val * fs)); st(e.a, e.b, e.g); }
        double A[N * 2 * N]; for (int i = 0; i < N; ++i) for (int j = 0; j < N; ++j) { A[i * 2 * N + j] = M[i * N + j]; A[i * 2 * N + N + j] = (i == j); }
        for (int k = 0; k < N; ++k) { int pr = k; for (int i = k + 1; i < N; ++i) if (std::abs(A[i * 2 * N + k]) > std::abs(A[pr * 2 * N + k])) pr = i;
            if (pr != k) for (int j = 0; j < 2 * N; ++j) std::swap(A[k * 2 * N + j], A[pr * 2 * N + j]);
            const double pv = A[k * 2 * N + k]; for (int j = 0; j < 2 * N; ++j) A[k * 2 * N + j] /= pv;
            for (int i = 0; i < N; ++i) if (i != k) { const double f = A[i * 2 * N + k]; for (int j = 0; j < 2 * N; ++j) A[i * 2 * N + j] -= f * A[k * 2 * N + j]; } }
        for (int i = 0; i < N; ++i) for (int j = 0; j < N; ++j) MI[i * N + j] = A[i * 2 * N + N + j];
    }
    double process(double vs) {
        double rhs[N] = {}, V[N]; rhs[0] = vs / rs;
        for (auto& e : el) { if (!e.type) continue; const double q = e.type == 1 ? -(e.g * e.v + e.i) : (e.i + e.g * e.v); if (e.a >= 0) rhs[e.a] -= q; if (e.b >= 0) rhs[e.b] += q; }
        for (int i = 0; i < N; ++i) { double s = 0; for (int j = 0; j < N; ++j) s += MI[i * N + j] * rhs[j]; V[i] = s; }
        for (auto& e : el) { if (!e.type) continue; const double v = (e.a >= 0 ? V[e.a] : 0) - (e.b >= 0 ? V[e.b] : 0), q = e.type == 1 ? -(e.g * e.v + e.i) : (e.i + e.g * e.v); e.i = e.g * v + q; e.v = v; }
        return V[out];
    }
};

// ---------------------------------------------------------------- golden input/output pairs
struct Golden { const char* name; Params p; double seconds; };
static std::string goldenDir() {
    std::string f = __FILE__; const size_t s = f.find_last_of("/\\"); return (s == std::string::npos ? std::string(".") : f.substr(0, s)) + "/golden/";
}

int main(int argc, char** argv) {
    const bool update = argc > 1 && !std::strcmp(argv[1], "--update");
    const std::vector<Golden> golden = {
        {"ac30_chime", P({{"voice", 0}, {"volume", 2}, {"treble", 6}, {"bass", 4}, {"cut", 2}}), 0.3},
        {"ac30_pushed", P({{"voice", 0}, {"volume", 8}, {"treble", 6}, {"bass", 5}, {"cut", 3}}), 0.3},
        {"ac30_flat_out", max10(0), 0.3},
        {"jc_glass", P({{"voice", 1}, {"volume", 5}, {"treble", 6}, {"middle", 5}, {"bass", 4}}), 0.3},
        {"jc_chorus", P({{"voice", 1}, {"volume", 5}, {"chorus", 6}, {"rate", 3}}), 0.4},
        {"orange_ember", P({{"voice", 2}, {"volume", 3}, {"master", 5}}), 0.3},
        {"orange_pushed", P({{"voice", 2}, {"volume", 8}, {"master", 9}}), 0.3},
        {"echoes_hall", P({{"voice", 0}, {"volume", 3}, {"delaymix", 6}, {"delayms", 120}, {"feedback", 6}, {"hallmix", 5}}), 0.5},
        {"swell", P({{"voice", 1}, {"volume", 5}, {"swell", 3}}), 0.5},
    };
    if (update) {
        for (auto& g : golden) {
            const Out o = render(g.p, plucks(g.seconds)); std::vector<float> f; for (size_t i = 0; i < o.L.size(); ++i) { f.push_back((float)o.L[i]); f.push_back((float)o.R[i]); }
            FILE* h = std::fopen((goldenDir() + g.name + ".f32").c_str(), "wb"); if (!h) { std::printf("cannot write %s\n", g.name); return 1; }
            std::fwrite(f.data(), 4, f.size(), h); std::fclose(h); std::printf("wrote golden/%s.f32\n", g.name);
        }
        return 0;
    }

    std::printf("golden input/output pairs (plucked strings; any change to the sound shows up here)\n");
    for (auto& g : golden) {
        FILE* h = std::fopen((goldenDir() + g.name + ".f32").c_str(), "rb");
        if (!h) { check(false, g.name, "missing golden file%.0f%.0f", 0, 0); continue; }
        std::vector<float> f; float t; while (std::fread(&t, 4, 1, h) == 1) f.push_back(t); std::fclose(h);
        const Out o = render(g.p, plucks(g.seconds)); double e = 0, s = 0;
        for (size_t i = 0; i < o.L.size() && 2 * i + 1 < f.size(); ++i) { const double dl = o.L[i] - f[2 * i], dr = o.R[i] - f[2 * i + 1]; e += dl * dl + dr * dr; s += (double)f[2 * i] * f[2 * i] + (double)f[2 * i + 1] * f[2 * i + 1]; }
        if (f.size() != 2 * o.L.size()) e = s;
        check(db(e / s) < -100, (std::string("matches golden/") + g.name).c_str(), "%.1f dB (limit %.0f)", db(e / s), -100);
    }

    std::printf("every solver converges: a 1 ppm change at the input moves the output by about -120 dB\n");
    {
        const auto x = plucks(1.0);
        for (auto& [name, p] : std::vector<std::pair<const char*, Params>>{
                 {"AC30 chime", P({{"voice", 0}, {"volume", 2}})}, {"AC30 pushed", P({{"voice", 0}, {"volume", 8}, {"cut", 0}})}, {"AC30 all on 10", max10(0)},
                 {"JC-120", P({{"voice", 1}, {"volume", 6}})}, {"JC-120 all on 10", max10(1)},
                 {"Orange ember", P({{"voice", 2}, {"volume", 3}})}, {"Orange all on 10", max10(2)}}) {
            const Out a = render(p, x), b = render(p, x, 1 + 1e-6);
            check(residualDb(a.L, b.L) < -95, name, "%.1f dB (limit %.0f)", residualDb(a.L, b.L), -95);
        }
    }

    std::printf("hard high notes stay clean: steady sine, share of energy off its harmonics (subharmonics, aliasing)\n");
    for (auto& [name, p, f, lim] : std::vector<std::tuple<const char*, Params, double, double>>{
             {"AC30 pushed, 2637 Hz", P({{"voice", 0}, {"volume", 8}}), 2637.0, LIM_AC1},
             {"AC30 all on 10, 4186 Hz", max10(0), 4186.0, LIM_AC2},
             {"JC-120 all on 10, 4186 Hz", max10(1), 4186.0, LIM_JC},
             {"Orange all on 10, 2637 Hz", max10(2), 2637.0, LIM_OR1},
             {"Orange all on 10, 4186 Hz", max10(2), 4186.0, LIM_OR2}}) {
        const Out o = render(p, sine(f, -6, 2.0)); const double v = inharmonicDb(o.L, (size_t)(1.2 * FS), f);
        check(v < lim, name, "%.1f dB (limit %.0f)", v, lim);
    }

    std::printf("exact solvers\n");
    {
        double g = 0;
        for (double v = 0.001; v < 300; v *= 1.003) for (double vk : {0.0, 1.0, 1.5}) for (double rt : {6e4, 1e5, 2.5e5, 1e6}) {
            const double vg = gridClamp(v, rt, vk); g = std::max(g, std::abs((v - vg) / rt - Koren12AX7::ig(vg - vk)) * rt);
        }
        check(g < 1e-9, "12AX7 grid conduction behind a pot", "%.2g V (limit %.0g)", g, 1e-9);
        double cg = 0;
        for (double a = 1e-6; a < 1; a *= 1.05) for (double b : {1e-5, 2e-5, 1e-4}) {
            const double x = gridRoot(a, b, Koren12AX7::IGR, Koren12AX7::IGC); cg = std::max(cg, std::abs(a - b * x - x * x / (Koren12AX7::IGR * (x + Koren12AX7::IGC))) / a);
        }
        check(cg < 1e-9, "12AX7 coupled grid: closed-form root", "%.2g relative (limit %.0g)", cg, 1e-9);
        // EL84 grids (no closed form): drive a coupled grid hard and check its node equation at every step
        CoupledGrid<EL84> c; c.Rs = 40e3; c.C = 0.15e-6; c.Rg = 220e3; c.build(384000); double ce = 0;
        for (int i = 0; i < 384000; ++i) {
            const double vs = 120 * std::sin(2 * kPi * 2637 * i / 384000.0), vk = 9.0;
            const double veq = vs - c.vc - c.h * c.ic, req = c.Rs + c.h;
            const double vg = c.tick(vs, vk, -1);
            ce = std::max(ce, std::abs((veq - vg) / req - vg / c.Rg - (vg - vk > -1 ? EL84::ig(vg - vk) : 0)) * req);
        }
        check(ce < 1e-5, "EL84 coupled grid driven 120 V at 2.6 kHz: KCL error", "%.2g V (limit %.0g)", ce, 1e-5);
        // state-space networks against the original nodal solve: the Top Boost stack, random input
        Network<6> n; RefNetwork<6> r;
        auto mk = [](auto& s) { s.rs = 1000; s.C(0, 1, 50e-12); s.R(1, 5, 5e5); s.R(5, 2, 5e5); s.R(2, 4, 5e5); s.R(4, -1, 5e5); s.C(2, 3, 22e-9); s.C(3, 4, 22e-9); s.R(4, -1, 10e3); s.R(3, 0, 100e3); s.R(5, -1, 400e3); s.out = 5; s.build(384000); };
        mk(n); mk(r); double e = 0, s = 0; unsigned q = 7;
        for (int i = 0; i < 200000; ++i) { q = q * 1664525u + 1013904223u; const double x = (q >> 8) / 16777216.0 - 0.5, a = r.process(x), b = n.process(x); e += (a - b) * (a - b); s += a * a; }
        check(db(e / s) < -200, "Top Boost stack (state-space) against a full nodal solve", "%.1f dB (limit %.0f)", db(e / s), -200);
    }

    std::printf("behaviour\n");
    for (int voice = 0; voice < 3; ++voice) {
        Engine e; e.prepare(FS); Params p = P({{"voice", (double)voice}, {"volume", 5}, {"treble", 6}}); e.setParams(p);
        double prev = 0, normal = 0, atMove = 0;
        for (int i = 0; i < 96000; ++i) {
            if (i == 48123) { p.treble = 6.2; p.bass = 4.2; p.volume = 5.1; e.setParams(p); }
            double l, r; e.tick(0.3 * std::sin(2 * kPi * 110 * i / FS), l, r); const double st = std::abs(l - prev); prev = l;
            if (i > 24000 && i < 48000) normal = std::max(normal, st); if (i >= 48123 && i < 48200) atMove = std::max(atMove, st);
        }
        const char* vn[3] = {"AC30", "JC-120", "Orange"};
        check(atMove / normal < 2.5, (std::string(vn[voice]) + ": a knob nudge mid-note does not click").c_str(), "%.2fx a normal step (limit %.1f)", atMove / normal, 2.5);
    }
    {
        std::vector<float> burst = plucks(1.0, 4.0); burst.resize((size_t)(4 * FS), 0.f);
        const char* vn[3] = {"AC30", "JC-120", "Orange"};
        for (int voice = 0; voice < 3; ++voice) for (int hi = 0; hi < 2; ++hi) {
            const Params pp = hi ? max10(voice) : min0(voice); const Out o = render(pp, burst); double peak = 0; bool finite = true;
            for (double v : o.L) { finite = finite && std::isfinite(v); peak = std::max(peak, std::abs(v)); }
            const std::string nm = std::string(vn[voice]) + (hi ? " all on 10" : " all on 0");
            check(finite && peak < 20, (nm + ": 8x-hot input stays finite and bounded").c_str(), "peak %.2f (limit %.0f)", finite ? peak : 1e9, 20);
            const double tail = rms(o.L, (size_t)(3.5 * FS), o.L.size());
            check(tail < 1e-5, (nm + ": silent 2.5 s after the playing stops").c_str(), "rms %.2g (limit %.0g)", tail, 1e-5);
        }
    }

    std::printf(failures ? "\n%d FAILED\n" : "\nall passed\n", failures);
    return failures ? 1 : 0;
}
