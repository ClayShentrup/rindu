// rindu_tests — short synthetic signals, each aimed at one property of the engine, plus golden input/output pairs.
//   rindu_tests              run everything (exit code 1 on any failure)
//   rindu_tests --update     rewrite tests/golden/*.f32 from the current engine (only when the sound is meant to change)
//   rindu_tests_reference    the same tests on the reference engine (-DRND_REFERENCE=1), against tests/golden/reference
// SPDX-License-Identifier: AGPL-3.0-or-later
#include <chrono>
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
#include "../source/dsp/Rindu.h"
#undef private

using namespace rnd;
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
// (2.2, review) an engine started at a setting: the knobs set before prepare (which applies them at once; set after it, 2.2's glide
// only moves them as samples are ticked, so a test that drives amp() directly stayed at the defaults), then read back: a test that
// did not get the setting it asked for is counted and fails the run (startFailures, checked at the end)
static int startFailures = 0;
static void start(Engine& e, double rate, const Params& q) {
    e.setParams(q); e.prepare(rate);
    if (!(e.p == q) || !(e.params() == q)) { ++startFailures; std::printf("  (a test's engine did not start at its setting)\n"); }
}

static Out render(const Params& p, const std::vector<float>& in, double scale = 1.0) {
    Engine e; start(e, FS, p); Out o; o.L.resize(in.size()); o.R.resize(in.size());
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
// high-note limits: measured off-harmonic energy plus about 6 dB of headroom (measured -50, -34, -51, -42, -35, -58, -49 dB)
#define LIM_C1 -44
#define LIM_C2 -28
#define LIM_C3 -45
#define LIM_C4 -36
#define LIM_C5 -29
#define LIM_C6 -52
#define LIM_C7 -42
static Params P(std::initializer_list<std::pair<const char*, double>> kv) {
    Params p;
    for (auto& [k, v] : kv) {
        const std::string s = k;
        if (s == "volume") p.volume = v; else if (s == "treble") p.treble = v; else if (s == "bass") p.bass = v; else if (s == "body") p.body = v;
        else if (s == "cut") p.cut = v; else if (s == "master") p.master = v; else if (s == "glass") p.glass = v; else if (s == "clip") p.clip = v;
        else if (s == "chorus") p.chorus = v; else if (s == "rate") p.rate = v; else if (s == "delaymix") p.delayMix = v; else if (s == "delayms") p.delayMs = v;
        else if (s == "feedback") p.feedback = v; else if (s == "hallmix") p.hallMix = v; else if (s == "decay") p.decay = v; else if (s == "swell") p.swell = v; else if (s == "sag") p.sag = v;
        else if (s == "drive") p.drive = v; else if (s == "fuzz") p.fuzz = v; else if (s == "level") p.level = v; else if (s == "chfb") p.chorusFb = v;
        else if (s == "age") p.age = v; else if (s == "shimmer") p.shimmer = v;
        else if (s == "cab") p.cabMode = v > 0.5 ? 2 : 0; else if (s == "cabmode") p.cabMode = (int)v;
    }
    return p;
}
static Params max10() { return P({{"volume", 10}, {"treble", 10}, {"bass", 10}, {"body", 10}, {"cut", 0}, {"master", 10}, {"glass", 10}, {"clip", 10}, {"sag", 10}}); }
static Params min0() { return P({{"volume", 0}, {"treble", 0}, {"bass", 0}, {"body", 0}, {"cut", 10}, {"master", 0}, {"glass", 0}}); }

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
    // the reference engine (-DRND_REFERENCE=1) keeps its own goldens: it stays the engine it was
    std::string f = __FILE__; const size_t s = f.find_last_of("/\\"); return (s == std::string::npos ? std::string(".") : f.substr(0, s)) + (RND_REFERENCE ? "/golden/reference/" : "/golden/");
}

int main(int argc, char** argv) {
    const bool update = argc > 1 && !std::strcmp(argv[1], "--update");
    const std::vector<Golden> golden = {
        {"chime", P({{"volume", 2}, {"treble", 6}, {"bass", 4}, {"body", 2}, {"cut", 2}, {"glass", 0}}), 0.3},
        {"centre", Params{}, 0.3},
        {"torn", P({{"volume", 8}, {"treble", 6}, {"bass", 5}, {"cut", 3}, {"master", 9}}), 0.3},
        {"glass", P({{"volume", 4}, {"body", 7}, {"glass", 9}, {"master", 5}}), 0.3},
        {"ember", P({{"volume", 4}, {"body", 9}, {"treble", 5}, {"bass", 5}, {"master", 9}, {"glass", 3}}), 0.3},
        {"all_ten", max10(), 0.3},
        {"clip_lead", P({{"volume", 4}, {"body", 5}, {"clip", 7}}), 0.3},
        {"chorus", P({{"chorus", 6}, {"rate", 3}}), 0.4},
        {"echoes_hall", P({{"volume", 3}, {"delaymix", 6}, {"delayms", 120}, {"feedback", 6}, {"hallmix", 5}}), 0.5},
        {"chorus_feedback", P({{"chorus", 9}, {"rate", 6}, {"chfb", 8}}), 0.4},
        {"tape_shimmer", P({{"delaymix", 6}, {"delayms", 90}, {"feedback", 7}, {"age", 9}, {"hallmix", 6}, {"decay", 8}, {"shimmer", 8}}), 0.5},
        {"pedal_od", P({{"drive", 5}}), 0.3},
        {"pedal_blend", P({{"drive", 7}, {"fuzz", 5}, {"level", 6}}), 0.3},
        {"swell", P({{"swell", 3}}), 0.5},
        {"sag", P({{"volume", 7}, {"treble", 5}, {"cut", 4}, {"master", 9}, {"glass", 0}, {"sag", 7}}), 0.5},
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

    std::printf("Clip 0 equals Clip 0.1 (2.2: no switch; at 0 the pot is at its 1M end, the law holds 1M from 0 to 0.1)\n");
    {
        const bool sameR = Pots::clipR(0) == Pots::clipR(0.1) && Pots::clipR(0.05) == Pots::clipR(0.1);
        check(sameR, "Clip 0, 0.05 and 0.1: the same pot resistance", "%.0f ohm%.0f", Pots::clipR(0), 0);
        const auto x = plucks(1.5, 0.8);
        double worst = -300, lv = 0, lvOut = 0;
        for (auto& [name, p] : std::vector<std::pair<const char*, Params>>{{"base", Params{}}, {"lead", P({{"volume", 9.22}, {"master", 8}})},
                 {"all gain 10", P({{"volume", 10}, {"master", 10}, {"sag", 10}, {"treble", 10}, {"bass", 10}, {"body", 10}})}}) {
            Params p0 = p, p1 = p; p0.clip = 0; p1.clip = 0.1;
            const Out a = render(p0, x), b = render(p1, x);
            worst = std::max(worst, residualDb(b.L, a.L)); lv = std::max(lv, std::abs(20 * std::log10(rms(b.L) / rms(a.L))));
            Engine eo; eo.setClipStrings(false); start(eo, FS, p0); std::vector<double> o(x.size()); double oR;
            for (size_t i = 0; i < x.size(); ++i) eo.tick(x[i], o[i], oR);
            const double dOut = 20 * std::log10(rms(a.L) / rms(o)); lvOut = std::max(lvOut, std::abs(dOut));
            std::printf("        %s: residual %.1f dB, level %.3f dB; Clip 0 against the strings taken out: %+.3f dB, residual %.1f dB\n", name,
                        residualDb(b.L, a.L), 20 * std::log10(rms(b.L) / rms(a.L)), dOut, residualDb(o, a.L));
        }
        // (the residual is the two cores' rates, 1x under 0.05 and 2x from it, not the circuit: the same circuit and level, the
        // suite's switch-in measures read the same amp)
        check(worst < -35 && lv < 0.01, "Clip 0 and 0.1: the same output, level within 0.01 dB (0.1 runs on the 2x core)", "%.1f dB residual (limit %.0f)", worst, -35.0);
        // (the README's and the release notes' claim: at the 1M end the strings change the amp by 0.14 dB or less)
        check(lvOut < 0.15, "Clip 0 against the strings taken out (clip_strings=0): level within 0.15 dB", "%.3f dB (limit %.2f)", lvOut, 0.15);
    }
    std::printf("every solver converges: a 1 ppm change at the input moves the output by about -120 dB\n");
    {
        const auto x = plucks(1.0);
        for (auto& [name, p] : std::vector<std::pair<const char*, Params>>{
                 {"chime", P({{"volume", 2}, {"glass", 0}})}, {"centre", Params{}}, {"torn", P({{"volume", 8}, {"master", 10}, {"cut", 0}})},
                 {"glass 10", P({{"glass", 10}, {"body", 8}})}, {"ember", P({{"volume", 5}, {"body", 10}, {"master", 10}})}, {"clip 8", P({{"volume", 6}, {"clip", 8}})}, {"sag 10, pushed", P({{"volume", 7}, {"master", 9}, {"sag", 10}})}, {"all on 10", max10()}}) {
            const Out a = render(p, x), b = render(p, x, 1 + 1e-6);
            check(residualDb(a.L, b.L) < -95, name, "%.1f dB (limit %.0f)", residualDb(a.L, b.L), -95);
        }
    }
    // (2026-12-16, the solver fix ported from UH-20's 15ed38d: solve1 keeps a converged step on the bracket's edge; the gate clamp's
    // bracket top is the junction's own bound and its steps are limited as SPICE's pnjlim does) where the pedal drives the J201 gates
    // hardest, every clamp must still converge in a few steps: before the fix, 10,736 of them took 20-26 at fuzz full on hot plucks
    std::printf("the gate clamps converge fast where they are driven hardest: all on 10, fuzz full, hot plucks\n");
    {
        const auto x = plucks(6.0, 1.0); Params p = max10(); p.drive = 10; p.fuzz = 10; p.level = 10;
        const long u0 = jk::unconverged(), s0 = jk::slowGateSolves();
        const Out a = render(p, x), b = render(p, x, 1 + 1e-6);
        check(residualDb(a.L, b.L) < -95, "a 1 ppm change at the input", "%.1f dB (limit %.0f)", residualDb(a.L, b.L), -95);
        check(jk::unconverged() == u0, "no solve ran out of iterations", "%.0f unconverged (limit %.0f)", (double)(jk::unconverged() - u0), 0);
        check(jk::slowGateSolves() == s0, "no gate clamp took over 20 Newton steps (prepare included)", "%.0f slow (limit %.0f)", (double)(jk::slowGateSolves() - s0), 0);
    }

    std::printf("hard high notes stay clean: steady sine, share of energy off its harmonics (subharmonics, aliasing)\n");
    for (auto& [name, p, f, lim] : std::vector<std::tuple<const char*, Params, double, double>>{
             {"centre, 2637 Hz", Params{}, 2637.0, LIM_C1},
             {"torn, 4186 Hz", P({{"volume", 8}, {"master", 10}}), 4186.0, LIM_C2},
             {"glass 10, 4186 Hz", P({{"glass", 10}, {"body", 8}}), 4186.0, LIM_C3},
             {"all on 10, 2637 Hz", max10(), 2637.0, LIM_C4},
             {"all on 10, 4186 Hz", max10(), 4186.0, LIM_C5},
             {"clip 10, 2637 Hz", P({{"volume", 5}, {"clip", 10}}), 2637.0, LIM_C6},
             {"clip 10, 4186 Hz", P({{"volume", 5}, {"clip", 10}}), 4186.0, LIM_C7}}) {
        const Out o = render(p, sine(f, -6, 2.0)); const double v = inharmonicDb(o.L, (size_t)(1.2 * FS), f);
        check(v < lim, name, "%.1f dB (limit %.0f)", v, lim);
    }

    std::printf("exact solvers\n");
    {
        // a J201 gate behind a Thevenin source: the gate equation holds wherever the junction conducts
        double g = 0;
        for (double v = 0.001; v < 30; v *= 1.003) for (double vs : {0.0, 0.3, 4.2}) for (double rt : {5e3, 4.7e4, 1e5}) {
            const double vg = jk::gateClamp(vs + v, rt, vs); g = std::max(g, std::abs((vs + v - vg) / rt - jk::J201::ig(vg - vs)) * rt);
        }
        check(g < 1e-6, "J201 gate conduction behind a source resistance", "%.2g V (limit %.0g)", g, 1e-6);
        // the Clip LEDs and the power stage's limiter: KVL holds exactly along each string
        double d = 0;
        const double isU = 1e-3 / std::exp(2.75 / 0.13), isD = 1e-3 / std::exp(2.15 / 0.12);
        for (double v = -40; v <= 40; v += 0.0071) for (double rt : {4.7e3, 22e3, 1.2e5}) {
            const double i = jk::diodeString(v, rt, isU, 0.13, isD, 0.12), x = v - i * rt;   // string voltage
            const double law = (v >= 0 ? isU * std::expm1(x / 0.13) : -isD * std::expm1(-x / 0.12));
            if (std::abs(i) > 1e-9) d = std::max(d, std::abs(law - i) / std::abs(i));
        }
        check(d < 1e-6, "Clip LED strings: current matches the diode law", "%.2g relative (limit %.0g)", d, 1e-6);
        // both J201 pairs: Kirchhoff's current law at the tail and each drain, across their whole input range
        double k = 0;
        for (int which = 0; which < 2; ++which) {
            JPair q; if (which == 0) { q.Rd = 47e3; q.Rs = 47; q.Rt = 47e3; } else { q.Rd = 4.7e3; q.Rs = 1000; q.Rt = 6.8e3; }
            q.settle(4);
            for (double x = -6; x <= 6; x += 0.01) {
                q.solve(4 + x / 2, 4 - x / 2);
                const double a = q.s1(), b = q.s2();
                k = std::max({k, std::abs(jk::J201::id(4 + x / 2 - a, q.d1() - a) - q.i1), std::abs(jk::J201::id(4 - x / 2 - b, q.d2() - b) - q.i2), std::abs(q.i1 + q.i2 - q.vt / q.Rt)});
            }
        }
        check(k < 1e-9, "J201 pairs: drain and tail currents balance", "%.2g A (limit %.0g)", k, 1e-9);
        // the fast paths (exact Jacobians, predictors, the proven small-step stop, precomputed tests) against the originals
        double kf = 0, kd = 0;
        for (int which = 0; which < 2; ++which) {
            JPair q, r; for (JPair* z : {&q, &r}) { if (which == 0) { z->Rd = 47e3; z->Rs = 47; z->Rt = 47e3; } else { z->Rd = 4.7e3; z->Rs = 1000; z->Rt = 6.8e3; } z->settle(4); }
            for (double x = -6; x <= 6; x += 0.001) {
                q.solveFast(4 + x / 2, 4 - x / 2); r.solve(4 + x / 2, 4 - x / 2);
                const double a = q.s1(), b = q.s2();
                kf = std::max({kf, std::abs(jk::J201::id(4 + x / 2 - a, q.d1() - a) - q.i1), std::abs(jk::J201::id(4 - x / 2 - b, q.d2() - b) - q.i2), std::abs(q.i1 + q.i2 - q.vt / q.Rt)});
                kd = std::max({kd, std::abs(q.i1 - r.i1), std::abs(q.i2 - r.i2)});
            }
        }
        check(kf < 1e-9 && kd < 1e-12, "J201 pairs, fast solve: the same currents", "%.2g A apart (limit %.0g)", kd, 1e-12);
        double gc = 0;
        for (double v = 0.001; v < 30; v *= 1.003) for (double vs : {0.0, 0.3, 4.2}) for (double rt : {5e3, 4.7e4, 1e5})
            gc = std::max(gc, std::abs(jk::gateClampFast(vs + v, rt, vs, jk::J201::openBelow(rt)) - jk::gateClamp(vs + v, rt, vs)));
        check(gc < 1e-9, "J201 gate conduction, fast clamp: the same gate voltage", "%.2g V apart (limit %.0g)", gc, 1e-9);
        double ds = 0; jk::DiodeString st; st.set(1.2e5, isU, 0.13, isD, 0.12);
        for (double v = -40; v <= 40; v += 0.0071) ds = std::max(ds, std::abs(st(v) - jk::diodeString(v, 1.2e5, isU, 0.13, isD, 0.12)) * 1.2e5);
        // (the limit is the original's own rounding: its exp(x / nvt) multiplies a 1e-14 V error in x by up to 230)
        check(ds < 1e-10, "diode strings, warm-started Newton: the same current", "%.2g V across the resistor (limit %.0g)", ds, 1e-10);
        double fc = 0, fd = 0; for (double v = -31.9; v < 0; v += 0.00037) { double d1, d2; fc = std::max(fc, std::abs(jk::J201::fac(v, d1) / jk::J201::facExact(v, d2) - 1)); fd = std::max(fd, std::abs(d1 - d2)); }
        check(fc < 3e-9, "J201 junction factor table: within 3e-9 of the power law", "%.2g (limit %.0g)", fc, 3e-9);
        {   // the Top Boost stage and its follower: fast path against the original on a hot input
            jk::GainFollower a, b; for (auto* z : {&a, &b}) { z->a.Vdd = 24; z->a.Rd = 82e3; z->a.Rs1 = 0; z->a.Rs2 = 3300; z->a.Cs = 10e-6; z->Rf = 100e3; z->prepare(384000); }
            double gfd = 0; for (int i = 0; i < 100000; ++i) { const double vg = 1.5 * std::sin(2 * kPi * 1000 * i / 384000.0); gfd = std::max(gfd, std::abs(a.tickFast(vg) - b.tick(vg, 0, 0))); }
            check(gfd < 1e-9, "Top Boost stage and follower, fast solve: the same output", "%.2g V apart (limit %.0g)", gfd, 1e-9);
        }
        // state-space networks against the original nodal solve: the scaled Top Boost stack, random input
        jk::Network<6> n; RefNetwork<6> r;
        auto mk = [](auto& s) { s.rs = 100; s.C(0, 1, 500e-12); s.R(1, 5, 5e4); s.R(5, 2, 5e4); s.R(2, 4, 5e4); s.R(4, -1, 5e4); s.C(2, 3, 220e-9); s.C(3, 4, 220e-9); s.R(4, -1, 1e3); s.R(3, 0, 1e4); s.R(5, -1, 4e4); s.out = 5; s.build(384000); };
        mk(n); mk(r); double e = 0, s = 0; unsigned q = 7;
        for (int i = 0; i < 200000; ++i) { q = q * 1664525u + 1013904223u; const double x = (q >> 8) / 16777216.0 - 0.5, a = r.process(x), b = n.process(x); e += (a - b) * (a - b); s += a * a; }
        check(db(e / s) < -200, "tone stack (state-space) against a full nodal solve", "%.1f dB (limit %.0f)", db(e / s), -200);
    }

    std::printf("behaviour\n");
    for (int which = 0; which < 8; ++which) {
        Engine e; Params p = P({{"volume", 5}, {"treble", 6}, {"glass", 5}, {"clip", which == 4 ? 3.0 : 0.0}, {"sag", which == 5 || which == 7 ? 5.0 : 0.0}}); start(e, FS, p);
        double prev = 0, normal = 0, atMove = 0;
        for (int i = 0; i < 96000; ++i) {
            if (i == 48123) { if (which == 0) p.treble = 6.2; else if (which == 1) p.body = p.body + 0.3; else if (which == 2) p.glass = 5.5; else if (which == 3) p.volume = 5.1; else if (which == 4) p.clip = 3.3;
                else if (which == 5) p.sag = 5.5; else if (which == 6) p.sag = 3; else p.sag = 0; e.setParams(p); }
            double l, r; e.tick(0.3 * std::sin(2 * kPi * 110 * i / FS), l, r); const double st = std::abs(l - prev); prev = l;
            if (i > 24000 && i < 48000) normal = std::max(normal, st); if (i >= 48123 && i < 48200) atMove = std::max(atMove, st);
        }
        const char* kn[8] = {"a treble nudge", "a body nudge", "a glass nudge", "a volume nudge", "a clip nudge", "a sag nudge", "sag switched in (0 to 3)", "sag switched out (5 to 0)"};
        check(atMove / normal < 2.5, (std::string(kn[which]) + " mid-note does not click").c_str(), "%.2fx a normal step (limit %.1f)", atMove / normal, 2.5);
    }
    // (2026-12-16) the strings' bootstrapped return (Rindu.h kBootS) under Clip 10: Glass moved mid-note where the return switches
    // in (3 to 4), deep in it (7 to 7.5, 10 to 9), and back out (6 to 2): no click
    for (int which = 0; which < 4; ++which) {
        const double g0[4] = {3, 7, 10, 6}, g1[4] = {4, 7.5, 9, 2};
        Engine e; Params p = P({{"volume", 6}, {"glass", g0[which]}, {"clip", 10.0}}); start(e, FS, p);
        double prev = 0, normal = 0, atMove = 0;
        for (int i = 0; i < 96000; ++i) {
            if (i == 48123) { p.glass = g1[which]; e.setParams(p); }
            double l, r; e.tick(0.3 * std::sin(2 * kPi * 110 * i / FS), l, r); const double st = std::abs(l - prev); prev = l;
            if (i > 24000 && i < 48000) normal = std::max(normal, st); if (i >= 48123 && i < 48200) atMove = std::max(atMove, st);
        }
        char nm[96]; std::snprintf(nm, sizeof nm, "Clip 10, Glass %g to %g mid-note (the strings' return) does not click", g0[which], g1[which]);
        check(atMove / normal < 2.5, nm, "%.2fx a normal step (limit %.1f)", atMove / normal, 2.5);
    }
    // and Clip moved mid-note at Glass 10, where the return's Clip module moves k too: in from Clip 0 (0 to 1), mid (5 to 6), down (10 to 7)
    for (int which = 0; which < 3; ++which) {
        const double c0[3] = {0, 5, 10}, c1[3] = {1, 6, 7};
        Engine e; Params p = P({{"volume", 6}, {"glass", 10.0}, {"clip", c0[which]}}); start(e, FS, p);
        double prev = 0, normal = 0, atMove = 0;
        for (int i = 0; i < 96000; ++i) {
            if (i == 48123) { p.clip = c1[which]; e.setParams(p); }
            double l, r; e.tick(0.3 * std::sin(2 * kPi * 110 * i / FS), l, r); const double st = std::abs(l - prev); prev = l;
            if (i > 24000 && i < 48000) normal = std::max(normal, st); if (i >= 48123 && i < 48200) atMove = std::max(atMove, st);
        }
        char nm[96]; std::snprintf(nm, sizeof nm, "Glass 10, Clip %g to %g mid-note (the strings' return) does not click", c0[which], c1[which]);
        check(atMove / normal < 2.5, nm, "%.2fx a normal step (limit %.1f)", atMove / normal, 2.5);
    }
    // (2.2.0) "Speaker out", every ordered pair of its four positions: switched mid-note it doesn't click; once its glide is over,
    // the engine switched is the one that started there (every path's filters always run, so nothing restarts; within 1e-12, the
    // converter's and the base-rate filters' fading memory of the glide). With the pedal and Clip in (the pedal's core), too.
    {
        const char* nm[4] = {"Line", "Cab", "Mic (classic)", "Mic (SM57)"};
        for (int core = 0; core < 2; ++core) for (int from = 0; from < 4; ++from) for (int to = 0; to < 4; ++to) {
            if (from == to) continue;
            Params p = core ? P({{"volume", 5}, {"treble", 6}, {"glass", 5}, {"drive", 4}, {"fuzz", 3}, {"clip", 6}}) : P({{"volume", 5}, {"treble", 6}, {"glass", 5}});
            Engine e, ref; p.cabMode = from; start(e, FS, p); Params q = p; q.cabMode = to; start(ref, FS, q);
            double prev = 0, normal = 0, atMove = 0, after = 0, d = 0;
            for (int i = 0; i < 96000; ++i) {
                if (i == 24000) { p.cabMode = to; e.setParams(p); }
                const double x = 0.3 * std::sin(2 * kPi * 110 * i / FS); double l, r, l2, r2; e.tick(x, l, r); ref.tick(x, l2, r2); const double st = std::abs(l - prev); prev = l;
                if (i > 12000 && i < 24000) normal = std::max(normal, st); if (i >= 24000 && i < 25000) atMove = std::max(atMove, st);
                if (i > 36000 && i < 48000) after = std::max(after, st); if (i >= 72000) d = std::max(d, std::abs(l - l2));
            }
            const std::string n = std::string("speaker out ") + nm[from] + " -> " + nm[to] + (core ? " (the pedal and Clip in)" : "");
            check(atMove / std::max(normal, after) < 2.5, (n + " mid-note does not click").c_str(), "%.2fx a normal step (limit %.1f)", atMove / std::max(normal, after), 2.5);
            check(d < 1e-12, (n + ": then the same as an engine started there").c_str(), "%.2g (limit %.0g)", d, 1e-12);
        }
        // a reversal mid-glide (Line -> SM57, back to Cab 5 ms in) is as smooth, and ends where an engine started at Cab is
        Params p = P({{"volume", 5}, {"treble", 6}, {"glass", 5}}); Engine e, ref; p.cabMode = 0; start(e, FS, p); Params q = p; q.cabMode = 1; start(ref, FS, q);
        double prev = 0, normal = 0, atMove = 0, d = 0;
        for (int i = 0; i < 96000; ++i) {
            if (i == 24000) { p.cabMode = 3; e.setParams(p); } if (i == 24240) { p.cabMode = 1; e.setParams(p); }
            const double x = 0.3 * std::sin(2 * kPi * 110 * i / FS); double l, r, l2, r2; e.tick(x, l, r); ref.tick(x, l2, r2); const double st = std::abs(l - prev); prev = l;
            if (i > 12000 && i < 24000) normal = std::max(normal, st); if (i >= 24000 && i < 26000) atMove = std::max(atMove, st); if (i >= 72000) d = std::max(d, std::abs(l - l2));
        }
        check(atMove / normal < 2.5, "speaker out reversed mid-glide does not click", "%.2fx a normal step (limit %.1f)", atMove / normal, 2.5);
        check(d < 1e-12, "speaker out reversed mid-glide: then the same as an engine started there", "%.2g (limit %.0g)", d, 1e-12);
    }
    // Sag: the power pair's rail droops under load (never below its floor), recovers, and at 0 the supply is stiff again
    {
        const auto tone = sine(196, -12, 0.4); std::vector<float> x = tone; x.resize((size_t)(1.9 * FS), 0.f);   // (2.2.0: the 22u reservoir recovers over about a second)
        double lo[3] = {24, 24, 24}, back[3] = {0, 0, 0}, settled[3] = {0, 0, 0}; int k = 0; bool stiff = true;
        for (double sg : {0.0, 5.0, 10.0}) {
            Engine e; start(e, FS, P({{"volume", 7}, {"treble", 5}, {"cut", 4}, {"master", 9}, {"sag", sg}})); double s2 = 0;
            for (size_t i = 0; i < x.size(); ++i) { double l, r; e.tick(x[i], l, r); lo[k] = std::min(lo[k], e.vSag); if (i > 0.25 * FS && i < 0.4 * FS) s2 += l * l; if (sg == 0) stiff = stiff && e.vSag == 24 && !e.sagRun; }
            back[k] = e.vSag; settled[k] = 10 * std::log10(s2); ++k;
        }
        check(stiff, "sag 0: the rail stays exactly 24 V (the circuit is out)", "%.0f (limit %.0f)", stiff ? 1.0 : 0.0, 1);
        check(lo[1] < 22 && lo[2] < lo[1], "sag 5 and 10 droop the rail under a hard note", "%.2f V at sag 10 (limit below sag 5's)", lo[2], lo[1]);
        check(lo[2] > 24 - 4.53e3 * 1.25 / 1000 - 1e-6, "the rail never falls below its floor (18.3 V)", "%.3f V (limit %.3f)", lo[2], 24 - 4.53e3 * 1.25 / 1000);
        check(back[2] > 23.9, "the rail recovers within 1.5 s of the note (to 0.1 V)", "%.3f V (limit %.2f)", back[2], 23.9);
        check(settled[1] < settled[0] && settled[2] < settled[1], "more sag, more give: the held note settles lower", "%.2f dB at sag 10 vs sag 0 (limit < 0)", settled[2] - settled[0], 0);
        Engine e; Params p = P({{"volume", 7}, {"master", 9}, {"sag", 6}}); start(e, FS, p);
        for (int i = 0; i < (int)(0.3 * FS); ++i) { double l, r; e.tick(tone[(size_t)i], l, r); }
        p.sag = 0; e.setParams(p); for (int i = 0; i < (int)(2.5 * FS); ++i) { double l, r; e.tick(0.0, l, r); }
        check(!e.sagRun && e.vSag == 24, "turned back to 0, the circuit switches out once the rail has recovered", "%.0f (limit %.0f)", !e.sagRun ? 1.0 : 0.0, 1);
        // the rail's equation: a steady sense current settles the hold capacitor at its divider (2.2k charging, 47k bleeding) and
        // the rail at 24 V - R2 x the sink current
        Engine q; start(q, FS, P({{"sag", 5}})); for (int i = 0; i < (int)(4 * q.FSI); ++i) q.sagStep(0.25);
        const double env = q.kSagRect * 0.25 * q.kSagRR / (q.kSagRA + q.kSagRR), s5 = rnd::knobMap(rnd::kSagKnob, 5) / 10, want = 24 - q.kSagR2 * std::min(q.sagLaw(s5) * env, q.kSagVmax * std::pow(s5, q.kSagClampLaw)) / q.kSagRE;   // (Sag 5 on its knob map; the clamp: its second gang, x^kSagClampLaw)
        check(std::abs(q.vSag - want) < 1e-6, "sag rail: steady state matches its equation", "%.2g V (limit %.0g)", std::abs(q.vSag - want), 1e-6);
        // (2.2.0, the lead's ruling 2026-12-06) the droop is a sponge, not a dip: 63% of it in 50-150 ms of a step of load current
        // (the 22u reservoir, fitted to six cranked amps; it was under 12 ms), and the recovery slower still (150-400 ms to 37%)
        {
            Engine w; start(w, FS, P({{"sag", 10}})); const int n = (int)w.FSI; double t63 = -1, r37 = -1;
            for (int i = 0; i < 3 * n; ++i) w.sagStep(0.25);   // settled under the load
            const double d0 = 24 - w.vSag; Engine u; start(u, FS, P({{"sag", 10}}));
            for (int i = 0; i < 2 * n && t63 < 0; ++i) { u.sagStep(0.25); if (24 - u.vSag >= 0.63 * d0) t63 = i / w.FSI; }
            for (int i = 0; i < 2 * n && r37 < 0; ++i) { w.sagStep(0); if (24 - w.vSag <= 0.37 * d0) r37 = i / w.FSI; }
            check(t63 > 0.05 && t63 < 0.15, "sag: the rail droops over 50-150 ms of a load (a sponge, not a dip)", "%.1f ms to 63%% (limits 50, 150)", 1000 * t63, 50.0);
            check(r37 > 0.15 && r37 < 0.40, "sag: and recovers over 150-400 ms", "%.0f ms to 37%% (limits 150, 400)", 1000 * r37, 150.0);
        }
    }
    // (2.2.0) the converters' FIR stage under 32 kHz (FirHalfband): linear phase (symmetric taps), flat to 0.4535 fs, at the
    // cascade's attenuation from 0.5465 fs (100 dB; 130 for the reference), a whole 38 host samples each way (48), reported with the
    // latency; and off (the elliptic cascade alone, as in every version) from 32 kHz up
    for (double att : {100.0, 130.0}) {
        FirHalfband f; f.design(att); const int M = f.M, N = 2 * M; double sym = 0;
        for (int k = 0; k < N; ++k) sym = std::max(sym, std::abs(f.h1[(size_t)k] - f.h1[(size_t)(N - 1 - k)]));
        double pass = 0, stop = -400;   // |H| of the interpolator, in dB, over frequency as a fraction of the host rate
        for (int i = 0; i <= 2000; ++i) {
            const double fr = i / 2000.0, w = 2 * kPi * fr / 2;   // radians per 2x-rate sample
            double re = 0.5 * std::cos(w * 2 * M), im = -0.5 * std::sin(w * 2 * M);
            for (int k = 0; k < N; ++k) { const int m = 2 * k + 1; re += f.h1[(size_t)k] * std::cos(w * m); im -= f.h1[(size_t)k] * std::sin(w * m); }
            const double g = 20 * std::log10(std::max(1e-30, std::hypot(re, im)));
            if (fr <= 0.4535) pass = std::max(pass, std::abs(g)); else if (fr >= 0.5465) stop = std::max(stop, g);
        }
        char nm[96]; std::snprintf(nm, sizeof nm, "converter FIR (%.0f dB): linear phase, flat to 0.4535 fs", att);
        check(sym < 1e-15 && pass < 0.001, nm, "%.5f dB passband ripple (limit 0.001)", pass, 0.001);
        std::snprintf(nm, sizeof nm, "converter FIR (%.0f dB): stopband from 0.5465 fs", att);
        check(stop <= -att, nm, "%.1f dB (limit %.0f)", stop, -att);
        // up then down: a band-limited pulse comes back exactly 2M host samples later, unchanged
        {   const int n = 800; std::vector<double> x(n), y(n); double err = 0;
            for (int i = 0; i < n; ++i) { const double u = i - 150.0, v = 0.4 * kPi * u; x[i] = 0.4 * (u == 0 ? 1 : std::sin(v) / v) * std::exp(-u * u / 800); }
            for (int i = 0; i < n; ++i) { double a, b; f.up(x[i], a, b); y[i] = f.down(a, b); }
            for (int i = 0; i + 2 * M < n; ++i) err = std::max(err, std::abs(y[i + 2 * M] - x[i]));
            std::snprintf(nm, sizeof nm, "converter FIR (%.0f dB): up and down = a delay of exactly 2M samples", att);
            check(err < 1e-5, nm, "%.2g max error (limit 1e-5)", err, 1e-5); }
    }
    for (double rate : {8000.0, 11025.0, 12000.0, 16000.0, 22050.0, 32000.0, 44100.0}) {
        Engine e; start(e, rate, P({})); const int want = Engine::swLookahead(rate) + (rate < Engine::kFirBelow ? (RND_REFERENCE ? 96 : 76) : 0);
        char nm[96]; std::snprintf(nm, sizeof nm, "latency at %.3f kHz: the lookahead plus the converters' FIR stage", rate / 1000);
        check(e.latencySamples() == want && e.ovs.firOn == (rate < Engine::kFirBelow), nm, "%.0f samples (want the same)", e.latencySamples(), want);
    }
    // (2.2, review) the swell's lookahead: the reported latency is 0.5 ms in whole samples at every rate (2.2 fidelity: the
    // hardware's, its detector hearing the guitar through the same converters as the amp, with no head start), and a pick into a
    // loud ringing note is shut out: from the moment the detector fires (plus the lookahead), its first 3 ms come through 40 dB
    // or more under the same setting with Swell off (before the lookahead, 2 ms of closing let it through 4-8 dB down)
    for (double rate : {44100.0, 48000.0, 96000.0, 192000.0}) {
        const int n = (int)(1.2 * rate), t0 = (int)(0.2 * rate), t1 = (int)(0.55 * rate); std::vector<double> x(n, 0.0);
        // the first note a sine dying over 0.15 s (the detector re-arms as a note dies: its fast follower falls under 1.3 times its
        // 42 ms mean), about 0.03 V when the second, a plucked string, lands on it
        for (int i = t0; i < n; ++i) x[i] += 0.3 * std::exp(-(i - t0) / (0.15 * rate)) * std::sin(2 * kPi * 110 * (i - t0) / rate);
        {   const int len = (int)std::lround(rate / 220); std::vector<double> buf(len), v(n - t1); unsigned r = 777; double m = 0; int q = 0;   // (Karplus-Strong)
            for (auto& z : buf) { r = r * 1664525u + 1013904223u; z = (r >> 8) / 16777216.0 - 0.5; }
            for (int i = 0; i < n - t1; ++i) { const int q2 = (q + 1) % len; v[i] = buf[q]; buf[q] = 0.4993 * (buf[q] + buf[q2]); q = q2; m = std::max(m, std::abs(v[i])); }
            for (int i = 0; i < n - t1; ++i) x[t1 + i] += v[i] / m * 0.5; }
        auto run = [&](double sw, int& fire, int& lat) {
            Engine e; start(e, rate, P({{"swell", sw}})); lat = e.latencySamples(); std::vector<double> y(n); fire = -1;
            for (int i = 0; i < n; ++i) { double l, r; e.tick(x[i], l, r); y[i] = l; if (fire < 0 && i >= t1 - 10 && e.swClosing) fire = i; }
            return y;
        };
        int fire, lat, f0, l0; const auto y = run(3, fire, lat), y0 = run(0, f0, l0);
        const int want = (int)std::lround(0.5e-3 * rate), a = std::max(0, fire) + lat, b = a + (int)std::lround(3e-3 * rate);
        double e1 = 0, e0 = 0; for (int i = a; i < b; ++i) { e1 += y[i] * y[i]; e0 += y0[i] * y0[i]; }
        char nm[96]; std::snprintf(nm, sizeof nm, "swell at %.1f kHz: latency 0.5 ms (%d samples)", rate / 1000, want);
        check(lat == want, nm, "%.0f samples (want the same)", lat, want);
        std::snprintf(nm, sizeof nm, "swell at %.1f kHz: a pick into a ringing note shut out", rate / 1000);
        check(fire > 0 && db(e1 / e0) < -40, nm, "%.1f dB under Swell off (limit -40)", fire > 0 ? db(e1 / e0) : 0.0, -40);
    }
    // the LM3886 never reaches its rails: the speaker voltage before the rails stays inside them, everything on 10
    {
        Engine e; start(e, FS, max10()); double pr[11] = {}; e.probe = pr; double pk = 0; const auto x = plucks(1.0, 1.0);
        for (size_t i = 0; i < x.size(); ++i) { double hi[kMaxOS]; e.ovs.upsample(x[i] * 1.6, hi); for (int k = 0; k < e.OS; ++k) { hi[k] = e.amp(hi[k]); pk = std::max(pk, std::abs(pr[7])); } e.ovs.downsample(hi); }
        check(pk < 0.8 * e.kRail, "everything on 10, hard plucks: the LM3886 stays off its rails", "%.2f (limit %.2f)", pk, 0.8 * e.kRail);
    }
    // the feedback loop must not ring above the audio band (the 48 kHz output would hide it): primary voltage after an impulse
    for (double gl : {0.0, 5.0, 10.0}) for (double cut : {0.0, 10.0}) for (double mas : {3.0, 10.0}) {
        Engine e; start(e, FS, P({{"glass", gl}, {"cut", cut}, {"master", mas}, {"volume", 5}}));
        const int n = (int)e.FSI; double tot = 0;
        for (int i = 0; i < n; i += e.OS) { double hi[kMaxOS]; e.ovs.upsample(i == 800 ? 0.05 : 0.0, hi); for (int k = 0; k < e.OS; ++k) { e.amp(hi[k]); if (i + k > n / 2) { const double v = (e.pp.d1() - e.pp.d2()) - (e.pp.q1 - e.pp.q2); tot += v * v; } } }
        char nm[96]; std::snprintf(nm, sizeof nm, "glass %.0f, cut %.0f, master %.0f: loop settles after an impulse", gl, cut, mas);
        check(std::sqrt(tot / (n / 2)) < 1e-4, nm, "%.2g V (limit %.0g)", std::sqrt(tot / (n / 2)), 1e-4);
    }
    {
        std::vector<float> burst = plucks(1.0, 4.0); burst.resize((size_t)(4 * FS), 0.f);
        for (int hi = 0; hi < 2; ++hi) {
            const Params pp = hi ? max10() : min0(); const Out o = render(pp, burst); double peak = 0; bool finite = true;
            for (double v : o.L) { finite = finite && std::isfinite(v); peak = std::max(peak, std::abs(v)); }
            const std::string nm = hi ? "all on 10" : "all on 0";
            check(finite && peak < 20, (nm + ": 8x-hot input stays finite and bounded").c_str(), "peak %.2f (limit %.0f)", finite ? peak : 1e9, 20);
            const double tail = rms(o.L, (size_t)(3.5 * FS), o.L.size());
            check(tail < 1e-5, (nm + ": silent 2.5 s after the playing stops").c_str(), "rms %.2g (limit %.0g)", tail, 1e-5);
        }
    }

    std::printf("the pedal in front\n");
    {
        // Drive 0 takes it out of the path, whatever Fuzz and Level say
        const auto x = plucks(0.5); Params a = P({{"volume", 4}}), b = P({{"volume", 4}, {"drive", 0}, {"fuzz", 7}, {"level", 9}});
        const Out oa = render(a, x), ob = render(b, x); double d = 0; for (size_t i = 0; i < oa.L.size(); ++i) d = std::max(d, std::abs(oa.L[i] - ob.L[i]));
        check(d == 0, "drive 0: the pedal is switched out (bit-identical)", "%.2g (limit %.0f)", d, 0);
        // its stage tables against the exact solve (JfetKit's GainFollower, a follower's own equation), across their range
        double e = 0;
        for (int which = 0; which < 2; ++which) {
            jk::GainFollower gf; gf.a.Vdd = 9; gf.a.Rd = which ? 14.3e3 : 15e3; gf.a.Rs1 = 0;
            gf.a.Rs2 = which ? 1e-6 : 470; gf.a.Cs = 0; gf.Rf = 10e3; gf.prepare(384000);
            const StageTable& t = which ? Pedal::fz() : Pedal::od(); double vs;
            // (2.2, review) the overdrive's follower drives 110k through its coupling capacitors (Rindu.h Pedal::od, rl): the
            // same load in the exact solve, as GainFollower's companion G vf - J held at the resting output
            const double G = which ? 0.0 : 1 / 110e3, J = G * gf.vf0;
            for (double v = 0; v > -13.9; v -= 0.01) gf.tick(v, G, J);
            for (double v = -13.9; v < 2.9; v += 0.000731) {
                for (int k = 0; k < 3; ++k) { gf.a.jc = 0; gf.tick(v, G, J); }
                if (!which && v > 0.4) break;   // (2.2.2: the overdrive's table is over its buffer's voltage; its conducting gate below)
                e = std::max(e, std::abs(t(v, vs) - gf.vf));
            }
            // (2.2.2) where the gate conducts through its 4.7k from the op-amp: the gate's current by bisection (it falls across the
            // stopper and flows out through the source resistor), the stage solved at each trial
            if (!which) for (double v = 0.4; v < 8.9; v += 0.00737) {
                double a = 0, b = v / Pedal::kStopA;
                auto at = [&](double i) { for (int k = 0; k < 3; ++k) { gf.a.jc = i; gf.tick(v - Pedal::kStopA * i, G, J); } return jk::J201::ig(v - Pedal::kStopA * i - gf.a.vs); };
                for (int it = 0; it < 50; ++it) { const double m = 0.5 * (a + b); if (at(m) > m) a = m; else b = m; }
                at(0.5 * (a + b)); e = std::max(e, std::abs(t(v, vs) - gf.vf));
            }
        }
        // (largest within the cell where a stage enters triode, where the solution's curvature jumps: -80 dB of its swing)
        check(e < 5e-4, "pedal stage tables: within 0.5 mV of the exact solve", "%.2g V (limit %.0g)", e, 5e-4);
        // the conducting gates' tables against the exact clamp
        Pedal q; q.prepare(384000); q.set(6, 0, 5); q.reset(); double ge = 0;
        for (CoupledGate* g : {&q.fzB}) for (double u = g->vopen; u < 15.9; u += 0.000377) ge = std::max(ge, std::abs(g->clampTable(u) - jk::gateClampFast(u, g->rth, 0, g->vopen)));
        check(ge < 1e-8, "pedal gate-conduction tables: within 10 nV of the exact clamp", "%.2g V (limit %.0g)", ge, 1e-8);
        // (2.2.2) the overdrive's gates charge nothing: a burst at twice the input's calibrated level leaves both coupling capacitors
        // where the same burst through the same networks alone leaves them (2.2.1's gate A came out of it 2 V off)
        {   Pedal g; g.prepare(384000); g.set(10, 0, 5); g.reset(); CoupledGate a = g.gA; double off = 0, w = 0; OnePole hp = g.inHP; const double rest = Pedal::buf()(Pedal::kBias, w);
            for (int i = 0; i < 384000 / 5; ++i) {
                const double x = 3.2 * std::sin(2 * kPi * 196 * i / 384000.0), b = hp.process(Pedal::buf()(Pedal::kBias + x, w) - rest);
                g.tick(x); a.tickOpen(g.a * b); off = std::max(off, std::abs(g.gA.vc - a.vc));
            }
            check(off < 1e-9, "a hard burst: the overdrive's first coupling capacitor isn't charged by its gate", "%.2g V (limit %.0g)", off, 1e-9);
        }
        // knob moves mid-note: no click
        for (int which = 0; which < 3; ++which) {
            Engine en; Params pp = P({{"drive", 5}, {"fuzz", 3}}); start(en, FS, pp); double prev = 0, normal = 0, atMove = 0;
            for (int i = 0; i < 96000; ++i) {
                if (i == 48123) { if (which == 0) pp.drive = 5.3; else if (which == 1) pp.fuzz = 3.3; else pp.level = 5.3; en.setParams(pp); }
                double l, r; en.tick(0.3 * std::sin(2 * kPi * 110 * i / FS), l, r); const double st = std::abs(l - prev); prev = l;
                if (i > 24000 && i < 48000) normal = std::max(normal, st); if (i >= 48123 && i < 48200) atMove = std::max(atMove, st);
            }
            const char* kn[3] = {"a drive nudge", "a fuzz nudge", "a level nudge"};
            check(atMove / normal < 2.5, (std::string(kn[which]) + " mid-note does not click").c_str(), "%.2fx a normal step (limit %.1f)", atMove / normal, 2.5);
        }
    }
    {   // (2.2, Glass's V1 source network) the note train: the test that caught a 10,000u source capacitor's slow walk (-0.27 dB over
        // 16 notes) and the fast servo variants (+0.20). Sixteen identical 110 Hz plucks every 0.5 s at the hottest pedal, a 1 s burst
        // twice as hot, 0.3 s rest, three more plucks; the amp's output level per note (0.5 s each). (a) Notes 2 to 16 stay within
        // 0.1 dB of each other (note 1 is the warm-up from rest); (b) the first note after the burst sits no more than 0.1 dB further
        // from the settled third than 0ccc9ae did (before R0 and the 220u: kNtBurst0, this stimulus, this test). Judged at V1's drain
        // (its AC level per note, read each host sample), where those walks showed: the amp's later stages squash them at the output
        std::printf("the note train (Glass's V1 source: no slow walk, no burst memory)\n");
        auto pluck = [](double f, double sec, unsigned seed, double amp) {
            const int n = (int)(sec * FS), L = (int)std::lround(FS / f); std::vector<double> buf(L), y(n); unsigned r = seed;
            for (auto& b : buf) { r = r * 1664525u + 1013904223u; b = ((r >> 8) / 16777216.0 - 0.5); }
            int p = 0; for (int i = 0; i < n; ++i) { const int q = (p + 1) % L; y[i] = buf[p]; buf[p] = 0.4995 * (buf[p] + buf[q]); p = q; }
            double m = 0; for (double v : y) m = std::max(m, std::abs(v)); for (auto& v : y) v *= amp / m; return y;
        };
        const std::vector<double> note = pluck(110, 0.5, 7, 0.5);
        std::vector<double> chord(FS, 0.0);
        for (auto [f, sd] : {std::pair{82.41, 11u}, {123.47, 12u}, {164.81, 13u}}) { const auto c = pluck(f, 1.0, sd, 1.0); for (size_t i = 0; i < chord.size(); ++i) chord[i] += c[i] / 3; }
        std::vector<float> x;
        for (int k = 0; k < 16; ++k) for (double v : note) x.push_back((float)v);
        { double m = 0; for (double v : chord) m = std::max(m, std::abs(v)); for (double v : chord) x.push_back((float)(v / m)); }
        x.insert(x.end(), (size_t)(0.3 * FS), 0.0f);
        for (int k = 0; k < 3; ++k) for (double v : note) x.push_back((float)v);
        const double glasses[4] = {0, 4, 7, 10}, kNtBurst0[4] = {-0.188, -0.181, -0.108, -0.053};   // (0ccc9ae, this test)
        for (int gi = 0; gi < 4; ++gi) {
            Engine e; start(e, FS, P({{"volume", 5}, {"drive", 10}, {"fuzz", 10}, {"level", 10}, {"glass", glasses[gi]}})); std::vector<double> vd(x.size());
            for (size_t i = 0; i < x.size(); ++i) { double l, r; e.tick(x[i], l, r); vd[i] = (e.pc.p && e.xw >= 1 ? *e.pc.p : e).v1.vd; }   // (the running core: with the pedal on, the 2x one)
            auto lv = [&](size_t a) { const size_t b = a + (size_t)(0.5 * FS); double m = 0; for (size_t i = a; i < b; ++i) m += vd[i]; m /= (double)(b - a);
                                      double q = 0; for (size_t i = a; i < b; ++i) q += (vd[i] - m) * (vd[i] - m); return db(q / (double)(b - a)); };
            double lo = 1e9, hi = -1e9; for (int k = 1; k < 16; ++k) { const double v = lv((size_t)(k * 0.5 * FS)); lo = std::min(lo, v); hi = std::max(hi, v); }
            const size_t after = (size_t)((8 + 1 + 0.3) * FS); const double burst = lv(after) - lv(after + FS);
            char nm[96]; std::snprintf(nm, sizeof nm, "Glass %g: notes 2-16 level spread", glasses[gi]);
            check(hi - lo <= 0.1, nm, "%.3f dB (limit %.1f)", hi - lo, 0.1);
            std::snprintf(nm, sizeof nm, "Glass %g: the note after the burst vs settled", glasses[gi]);
            std::printf("  (before R0 and the 220u: %+.3f dB)\n", kNtBurst0[gi]);
            check(std::abs(burst) <= std::abs(kNtBurst0[gi]) + 0.1, nm, "%+.3f dB (limit |.| <= before + %.1f)", burst, 0.1);
        }
    }
    std::printf("the air: chorus, echo, reverb\n");
    {
        // the chorus's BBD clock stays inside the V3207's 10-200 kHz at every setting (delay = 1024 / (2 f_clock))
        double fmin = 1e9, fmax = 0;
        for (double c = 0.5; c <= 10; c += 0.5) for (double f = 0; f <= 10; f += 5) {
            Chorus ch; ch.prepare(FS); ch.set(c, 5, f);
            for (double tri : {-1.0, 1.0}) { const double fa = 1024 / (2 * ch.d0 / FS / (1 + ch.m * tri)); fmin = std::min(fmin, fa); fmax = std::max(fmax, fa); }
        }
        check(fmin >= 10e3 && fmax <= 200e3, "chorus: the BBD clock stays within 10-200 kHz", "%.0f Hz at most (limit %.0f)", fmax, 200e3);
        // the reverb's decay time matches the knob (T60 from the Schroeder integral, -5 to -25 dB, of a burst's tail)
        for (double dk : {0.0, 5.0, 10.0}) {
            Reverb rv; rv.prepare(FS); rv.set(dk, 0); const int n = (int)(30 * FS); std::vector<double> y(n);
            for (int i = 0; i < n; ++i) { const double x = i < 480 ? std::sin(2 * kPi * 440 * i / FS) * 0.3 : 0.0; double l, r; rv.tick(x, x, l, r); y[i] = l; }
            std::vector<double> E(n + 1, 0.0); for (int i = n - 1; i >= 0; --i) E[i] = E[i + 1] + y[i] * y[i];
            int i5 = 0, i25 = 0; for (int i = 0; i < n; ++i) { const double L = 10 * std::log10(E[i] / E[0] + 1e-300); if (!i5 && L < -5) i5 = i; if (!i25 && L < -25) { i25 = i; break; } }
            const double t60 = 3.0 * (i25 - i5) / FS, want = 1.6 * std::pow(25 / 1.6, dk / 10);
            char nm[96]; std::snprintf(nm, sizeof nm, "reverb decay %.0f: T60 within 25%% of %.1f s", dk, want);
            check(std::abs(t60 / want - 1) < 0.25, nm, "%.2f s (limit %.2f off)", t60, 0.25 * want);
        }
        // every effect on 10 (feedback, repeats, shimmer too) dies away after the playing stops, and stays bounded
        struct Mx { const char* name; Params p; };
        for (auto& [name, p] : std::vector<Mx>{{"chorus 10, feedback 10, rate 10", P({{"chorus", 10}, {"chfb", 10}, {"rate", 10}})},
                                                 {"echo 10, repeats 10, digital", P({{"delaymix", 10}, {"feedback", 10}, {"age", 0}, {"delayms", 1000}})},
                                                 {"echo 10, repeats 10, tape", P({{"delaymix", 10}, {"feedback", 10}, {"age", 10}, {"delayms", 300}})},
                                                 {"reverb 10, decay 10, shimmer 10", P({{"hallmix", 10}, {"decay", 10}, {"shimmer", 10}})}}) {
            std::vector<float> x = plucks(1.0, 1.0); x.resize((size_t)(40 * FS), 0.f); const Out o = render(p, x); double pk = 0; bool fin = true;
            for (double v : o.L) { fin = fin && std::isfinite(v); pk = std::max(pk, std::abs(v)); }
            const double a2 = rms(o.L, (size_t)(1 * FS), (size_t)(3 * FS)), a40 = rms(o.L, (size_t)(38 * FS), o.L.size());
            check(fin && pk < 2 && a40 < 0.05 * a2, (std::string(name) + ": bounded, and dying away").c_str(), "%.1f dB from 2 s to 40 s (limit -26)", 20 * std::log10(a40 / a2 + 1e-300), -26);
        }
        // switched in again, an effect starts from rest (no stale tail from the last time it was on)
        Engine en; Params pp = P({{"hallmix", 6}, {"delaymix", 6}, {"chorus", 5}}); start(en, FS, pp); const auto x = plucks(0.5);
        for (float v : x) { double l, r; en.tick(v, l, r); }
        pp.hallMix = pp.delayMix = pp.chorus = 0; en.setParams(pp); for (int i = 0; i < 4800; ++i) { double l, r; en.tick(0, l, r); }
        pp.hallMix = pp.delayMix = 6; en.setParams(pp); double st = 0; for (int i = 0; i < 48000; ++i) { double l, r; en.tick(0, l, r); st = std::max(st, std::abs(l)); }
        check(st < 1e-6, "echo and reverb switched back in start from rest (only the amp's own decay)", "%.2g (limit %.0g)", st, 1e-6);
        // knob moves mid-note: no click (the chorus's sweep and level glide)
        for (int which = 0; which < 5; ++which) {
            Engine e2; Params q = P({{"chorus", 5}, {"chfb", 3}, {"delaymix", 4}, {"hallmix", 4}}); start(e2, FS, q); double prev = 0, normal = 0, atMove = 0;
            for (int i = 0; i < 96000; ++i) {
                if (i == 48123) { if (which == 0) q.chorus = 5.5; else if (which == 1) q.chorusFb = 3.5; else if (which == 2) q.age = 3.5; else if (which == 3) q.decay = 5.5; else q.shimmer = 0.5; e2.setParams(q); }
                double l, r; e2.tick(0.3 * std::sin(2 * kPi * 110 * i / FS), l, r); const double s2 = std::abs(l - prev); prev = l;
                if (i > 24000 && i < 48000) normal = std::max(normal, s2); if (i >= 48123 && i < 48200) atMove = std::max(atMove, s2);
            }
            const char* kn[5] = {"a chorus nudge", "a chorus feedback nudge", "an age nudge", "a decay nudge", "shimmer switched in"};
            check(atMove / normal < 2.5, (std::string(kn[which]) + " mid-note does not click").c_str(), "%.2fx a normal step (limit %.1f)", atMove / normal, 2.5);
        }
    }

    // denormals: the engine itself must not slow down as its states decay toward zero in silence (the plug-in sets flush-to-
    // zero, but the browser player's WebAssembly cannot, and x86 pays dearly for subnormal arithmetic). No flush-to-zero here:
    // 2 s of silence after 20 s of it against 2 s of playing, best of three, every effect and the pedal and Sag in
    std::printf("denormals\n");
    {
        auto timeIt = [](Engine& e, const std::vector<float>& x) { double best = 1e9;
            for (int r = 0; r < 3; ++r) { const auto t0 = std::chrono::steady_clock::now(); double acc = 0;
                for (float v : x) { double l, rr; e.tick(v, l, rr); acc += l; }
                best = std::min(best, std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count() + 0 * acc); }
            return best; };
        const Params p = P({{"volume", 6}, {"master", 8}, {"clip", 5}, {"sag", 7}, {"drive", 4}, {"fuzz", 3}, {"chorus", 5}, {"chfb", 4}, {"delaymix", 4}, {"feedback", 6}, {"hallmix", 5}, {"decay", 6}, {"shimmer", 3}});
        Engine e; start(e, FS, p); const auto play = sine(196, -12, 2.0);
        const double tp = timeIt(e, play);
        const std::vector<float> quiet((size_t)(2 * FS), 0.f); for (int k = 0; k < 10; ++k) { double l, r; for (float v : quiet) e.tick(v, l, r); }
        const double ts = timeIt(e, quiet);
        check(ts < 2.0 * tp, "silence after 20 s costs no more than playing (no denormal slow-down)", "%.2fx (limit %.1f)", ts / tp, 2.0);
    }

    std::printf("bookkeeping\n");
    check(jk::unconverged() == 0, "no JFET solve ran out of iterations in the whole suite", "%.0f unconverged (limit %.0f)", (double)jk::unconverged(), 0);

    // (2.2) guards: a NaN or infinite input sample is silence (the render matches a clean one to rounding 100 ms on), and a
    // state that diverges inside (a NaN put in the reverb's lines and the phase inverter) resets everything and fades back in
    std::printf("guards\n");
    {
        const Params p = P({{"volume", 7}, {"master", 9}, {"clip", 5}, {"sag", 5}, {"chorus", 5}, {"delaymix", 4}, {"hallmix", 5}, {"shimmer", 4}});
        const auto x = plucks(1.5, 0.5);
        for (double bad : {std::nan(""), HUGE_VAL}) {
            auto y = x; y[(size_t)(0.5 * FS)] = (float)bad; const Out a = render(p, x), b = render(p, y);
            // the sanity suite's rule: from 100 ms on, every 10 ms frame finite and within 1 dB of the clean render (the one sample
            // that became silence rings on in the echo and the reverb, a little)
            double worst = 0; bool fin = true; const size_t fr = (size_t)(0.01 * FS);
            for (size_t i = (size_t)(0.6 * FS); i + fr <= a.L.size(); i += fr) {
                double ea = 0, eb = 0; for (size_t k = i; k < i + fr; ++k) { fin = fin && std::isfinite(b.L[k]) && std::isfinite(b.R[k]); ea += a.L[k] * a.L[k]; eb += b.L[k] * b.L[k]; }
                if (ea > 1e-14) worst = std::max(worst, std::abs(db(eb / ea)));
            }
            check(fin && worst < 1, std::isnan(bad) ? "a NaN input sample: back to the clean render 100 ms on" : "an infinite input sample: the same",
                  "worst 10 ms frame %.3f dB off (limit %.0f)", fin ? worst : 1e9, 1);
        }
        Engine e; start(e, FS, p); double l = 0, r = 0;
        for (size_t i = 0; i < x.size(); ++i) {
            if (i == (size_t)(0.5 * FS)) e.reverb.zd[0] = std::nan("");   // a reverb line's absorbent filter
            e.tick(x[i], l, r);
        }
        check(std::isfinite(l) && std::isfinite(r) && e.divergenceResets() >= 1, "a NaN in the reverb: every state reset, the output finite again",
              "%.0f resets (limit >= %.0f)", (double)e.divergenceResets(), 1);
        // (2.2.0, the Rootstock review's principle) a NaN stuck in the amp's own states reaches the guard, is counted, and clears:
        // nothing on the way maps it to a finite value (clampd passes it, every table index goes through cellOf, a table read of
        // a NaN is NaN). Each state alone, mid-note; the output NaN-free from 100 ms after, and guardTrips counts the reset
        {
            // poke(outer engine, the running core: with Clip or the pedal on, the 2x one)
            struct Site { const char* name; bool pedal; std::function<void(Engine&, Engine&)> poke; };
            const Params pp2 = P({{"volume", 6}, {"master", 8}, {"drive", 8}, {"fuzz", 6}, {"delaymix", 4}, {"hallmix", 3}});
            const Site sites[] = {
                {"V1's bypass capacitor", false, [](Engine&, Engine& c) { c.v1.jc = std::nan(""); }},
                {"the Top Boost stage's bypass capacitor", false, [](Engine&, Engine& c) { c.tb.a.jc = std::nan(""); }},
                {"the power pair's gate coupling", false, [](Engine&, Engine& c) { c.ga.vc = std::nan(""); }},
                {"the phase inverter's tail", false, [](Engine&, Engine& c) { c.pi.vt = std::nan(""); }},
                {"the supply rail (sag)", false, [](Engine&, Engine& c) { c.vSag = std::nan(""); }},
                {"V1's Glass rest reference", false, [](Engine&, Engine& c) { c.v1Ref = std::nan(""); }},
                {"the pedal's input buffer gate", true, [](Engine&, Engine& c) { c.pedal.gA.vc = std::nan(""); }},
                {"the pedal's overdrive coupling", true, [](Engine&, Engine& c) { c.pedal.odB.vc = std::nan(""); }},
                {"the echo's delay time", true, [](Engine& o, Engine&) { o.echo.t = std::nan(""); }},
            };
            for (const auto& st : sites) {
                Engine q; start(q, FS, st.pedal ? pp2 : p); double ql = 0, qr = 0; bool finAfter = true; const int before = q.guardTrips();
                for (size_t i = 0; i < x.size(); ++i) {
                    if (i == (size_t)(0.5 * FS)) st.poke(q, q.pc.p && q.xw >= 1 ? *q.pc.p : q);
                    q.tick(x[i], ql, qr);
                    if (i > (size_t)(0.6 * FS)) finAfter = finAfter && std::isfinite(ql) && std::isfinite(qr);
                }
                char nm[128]; std::snprintf(nm, sizeof nm, "a NaN in %s: reaches the guard, counted, the output finite again", st.name);
                check(finAfter && q.divergenceResets() >= 1 && q.guardTrips() - before >= 1, nm, "%.0f trips (limit >= %.0f)", (double)(q.guardTrips() - before), 1);
            }
        }
        // the plug-in's blocks: parameters set before every block of any size give the renderer's output exactly
        Engine e1, e2; start(e1, FS, p); start(e2, FS, p); double worst = 0;
        std::vector<float> L1(x.size()), R1(x.size()), L2(x.size()), R2(x.size());
        e1.process(x.data(), L1.data(), R1.data(), (int)x.size());
        for (size_t i = 0; i < x.size(); i += 61) { const int n = (int)std::min<size_t>(61, x.size() - i); e2.setParams(p); e2.process(&x[i], &L2[i], &R2[i], n); }
        for (size_t i = 0; i < x.size(); ++i) worst = std::max(worst, (double)std::abs(L1[i] - L2[i]));
        check(worst == 0, "blocks of 61 with the parameters set each time: identical", "%.2g (limit %.0f)", worst, 0);
    }

    check(startFailures == 0, "every test's engine started at the setting it asked for (read back after prepare)", "%.0f not (limit %.0f)", startFailures, 0);
    std::printf(failures ? "\n%d FAILED\n" : "\nall passed\n", failures);
    return failures ? 1 : 0;
}
