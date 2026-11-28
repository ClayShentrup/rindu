// Rindu ("longing", in Indonesian): one clean amp that carries three loves (the chime of a Top Boost, the glass of a Jazz
// Chorus, the warmth of an Orange clean) along continuous knobs, plus a bucket-brigade chorus, two echoes and a long hall.
// The amp is a buildable solid-state circuit: J201 JFET stages, each translated from a valve stage by matching its transfer
// curve in SPICE (hardware/spice), a J201 long-tailed pair, a J201 pair standing in for four EL84s on a rail that sags under
// load, and an LM3886 class AB power amp in current drive. This header simulates that netlist (JfetKit: the vendor J201
// model, solved every sample). Signals are in volts. Header-only C++20. SPDX-License-Identifier: AGPL-3.0-or-later
#pragma once
#include <cmath>
#include <vector>
#include <array>
#include <algorithm>
#include "JfetKit.h"

// RND_REFERENCE=1 builds the reference engine: 8x oversampling and every original numerical path, the engine the committed
// reference set (tests/reference/) was rendered from. tools/reference_check.py holds the normal build to it.
#ifndef RND_REFERENCE
#define RND_REFERENCE 0
#endif

// ---------------------------------------------------------------- profiling (tools/rindu_bench built with -DRND_PROFILE=1)
// A lap timer on the ARM virtual counter (elsewhere the steady clock): each RND_LAP(stage) books the time since the previous lap to that stage. Compiles to
// nothing in normal builds.
#if RND_PROFILE
#include <chrono>
#include <cstdio>
#include <cstdint>
namespace rnd::prof {
enum Stage { UP, V1, VOL, TB, CLIP, STACK, PI, CUT, GATES, PP, LIM, SPK, SAG, FB, CAB, DOWN, FX, NSTAGE };
inline const char* names[NSTAGE] = {"upsampling filter", "input pad + V1", "volume network + TB gate", "Top Boost + follower",
    "clip (LEDs)", "tone stack + master", "phase inverter (JPair)", "cut shelves", "coupled gates (power pair)", "power pair (JPair)",
    "limiter (junction string)", "LM3886 + speaker network", "sag", "glass network", "cab filters", "downsampling filter",
    "swell, chorus, delay, hall"};
inline uint64_t ticks[NSTAGE] = {}, calls[NSTAGE] = {}, last = 0;
#if defined(__aarch64__)
inline uint64_t now() { uint64_t v; asm volatile("isb\n mrs %0, cntvct_el0" : "=r"(v)); return v; }
inline uint64_t freq() { uint64_t v; asm volatile("mrs %0, cntfrq_el0" : "=r"(v)); return v; }
#else
inline uint64_t now() { return (uint64_t)std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
inline uint64_t freq() { return 1000000000ull; }
#endif
inline void lap(Stage s) { const uint64_t t = now(); ticks[s] += t - last; ++calls[s]; last = now(); }
inline void reset() { for (int i = 0; i < NSTAGE; ++i) ticks[i] = calls[i] = 0; last = now(); }
inline void print(double samples) {
    // the cost of one lap with nothing in it, subtracted per call
    const uint64_t t0 = ticks[UP], c0 = calls[UP]; last = now(); for (int i = 0; i < 100000; ++i) lap(UP);
    const double lapCost = double(ticks[UP] - t0) / 100000; ticks[UP] = t0; calls[UP] = c0;
    const double f = (double)freq(); double total = 0, c[NSTAGE];
    for (int i = 0; i < NSTAGE; ++i) { c[i] = std::max(0.0, (double)ticks[i] - lapCost * (double)calls[i]) / f; total += c[i]; }
    std::printf("stage breakdown (timer cost %.1f ns per lap subtracted; shares of the profiled total)\n", lapCost / f * 1e9);
    for (int i = 0; i < NSTAGE; ++i)
        if (calls[i]) std::printf("  %-30s %6.1f%%  %7.1f ns per base sample\n", names[i], 100 * c[i] / total, c[i] / samples * 1e9);
}
}
#define RND_LAP(S) rnd::prof::lap(rnd::prof::S)
#define RND_PROF_RESET() rnd::prof::reset()
#define RND_PROF_PRINT(n) rnd::prof::print(n)
#else
#define RND_LAP(S) ((void)0)
#define RND_PROF_RESET() ((void)0)
#define RND_PROF_PRINT(n) ((void)0)
#endif

namespace rnd {

constexpr double kPi = 3.14159265358979323846;
inline double clampd(double x, double lo, double hi) { return x < lo ? lo : (x > hi ? hi : x); }
inline double taperA(double x) { return x <= 0.5 ? 0.2 * x : 0.1 + 1.8 * (x - 0.5); }   // 10% log pot
// Master's law (v2.1): the 10% log law from 7 up; below 7, 5 dB per number down to a fade at 0. The 10% law's kink at 5 made
// one step of the knob almost 9 dB once the power stage no longer saturated everything; a custom-taper (or digital) pot
inline double taperMaster(double x) { return x >= 0.7 ? taperA(x) : 0.46 * std::pow(10.0, 2.5 * (x - 0.7)) * std::min(1.0, x / 0.1); }

struct Biquad {
    double b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0, z1 = 0, z2 = 0;
    void set(double nb0, double nb1, double nb2, double na1, double na2) { b0 = nb0; b1 = nb1; b2 = nb2; a1 = na1; a2 = na2; }
    void reset() { z1 = z2 = 0; }
    inline double process(double x) { const double y = b0 * x + z1; z1 = b1 * x - a1 * y + z2; z2 = b2 * x - a2 * y; return y; }
    void firstOrder(double n0, double n1, double d0, double d1, double K) {
        const double n = d0 + d1 * K; set((n0 + n1 * K) / n, (n0 - n1 * K) / n, 0, (d0 - d1 * K) / n, 0);
    }
    void secondOrder(double n0, double n1, double n2, double d0, double d1, double d2, double K) {
        const double n = d0 + d1 * K + d2 * K * K;
        set((n0 + n1 * K + n2 * K * K) / n, (2 * n0 - 2 * n2 * K * K) / n, (n0 - n1 * K + n2 * K * K) / n,
            (2 * d0 - 2 * d2 * K * K) / n, (d0 - d1 * K + d2 * K * K) / n);
    }
    static double prewarp(double f, double fs) { const double w = 2 * kPi * f; return w / std::tan(w / (2 * fs)); }
    void hp2(double f, double Q, double fs) { const double w = 2 * kPi * f; secondOrder(0, 0, 1, w * w, w / Q, 1, prewarp(f, fs)); }
    void lp2(double f, double Q, double fs) { const double w = 2 * kPi * f; secondOrder(w * w, 0, 0, w * w, w / Q, 1, prewarp(f, fs)); }
    void lp1(double f, double fs) { firstOrder(1, 0, 1, 1 / (2 * kPi * f), prewarp(f, fs)); }
    void hp1(double f, double fs) { firstOrder(0, 1 / (2 * kPi * f), 1, 1 / (2 * kPi * f), prewarp(f, fs)); }
    void peak(double f0, double gdb, double q, double fs) {
        const double A = std::pow(10.0, gdb / 40), w = 2 * kPi * f0 / fs, al = std::sin(w) / (2 * q), a0 = 1 + al / A;
        set((1 + al * A) / a0, -2 * std::cos(w) / a0, (1 - al * A) / a0, -2 * std::cos(w) / a0, (1 - al / A) / a0);
    }
    // Matched second-order sections (M. Vicanek, "Matched Second Order Digital Filters", 2016): poles by impulse invariance,
    // zeros chosen so the magnitude matches the analog prototype at DC, at f0 and at Nyquist. Close to the analog response
    // almost to Nyquist (no bilinear cramping), for a filter run at the base sample rate. The same prototypes as hp2/lp2/peak.
    struct Matched { double a1, a2, A0, A1, A2, p0, p1, p2; };
    static Matched matched(double f0, double Q, double fs) {
        const double w0 = 2 * kPi * f0 / fs, z = 1 / (2 * Q); Matched m;
        m.a1 = z <= 1 ? -2 * std::exp(-z * w0) * std::cos(std::sqrt(1 - z * z) * w0) : -2 * std::exp(-z * w0) * std::cosh(std::sqrt(z * z - 1) * w0);
        m.a2 = std::exp(-2 * z * w0);
        m.A0 = (1 + m.a1 + m.a2) * (1 + m.a1 + m.a2); m.A1 = (1 - m.a1 + m.a2) * (1 - m.a1 + m.a2); m.A2 = -4 * m.a2;
        m.p1 = std::sin(w0 / 2) * std::sin(w0 / 2); m.p0 = 1 - m.p1; m.p2 = 4 * m.p0 * m.p1;
        return m;
    }
    void mlp2(double f0, double Q, double fs) {
        const Matched m = matched(f0, Q, fs);
        const double R1 = (m.A0 * m.p0 + m.A1 * m.p1 + m.A2 * m.p2) * Q * Q, B0 = m.A0, B1 = (R1 - B0 * m.p0) / m.p1;
        const double c0 = 0.5 * (std::sqrt(B0) + std::sqrt(B1)); set(c0, std::sqrt(B0) - c0, 0, m.a1, m.a2);
    }
    void mhp2(double f0, double Q, double fs) {
        const Matched m = matched(f0, Q, fs);
        const double c0 = std::sqrt(m.A0 * m.p0 + m.A1 * m.p1 + m.A2 * m.p2) * Q / (4 * m.p1); set(c0, -2 * c0, c0, m.a1, m.a2);
    }
    void mpeak(double f0, double gdb, double q, double fs) {   // gain gdb at f0, q as in peak()
        const double A = std::pow(10.0, gdb / 40), G = A * A; const Matched m = matched(f0, A * q, fs);
        const double R1 = (m.A0 * m.p0 + m.A1 * m.p1 + m.A2 * m.p2) * G * G, R2 = (-m.A0 + m.A1 + 4 * (m.p0 - m.p1) * m.A2) * G * G;
        const double B0 = m.A0, B2 = (R1 - R2 * m.p1 - B0) / (4 * m.p1 * m.p1), B1 = R2 + B0 + 4 * (m.p1 - m.p0) * B2;
        const double W = 0.5 * (std::sqrt(B0) + std::sqrt(B1)), c0 = 0.5 * (W + std::sqrt(W * W + B2));
        set(c0, 0.5 * (std::sqrt(B0) - std::sqrt(B1)), -B2 / (4 * c0), m.a1, m.a2);
    }
};

struct Butter8 {   // 8th-order Butterworth low-pass for the oversampling filters
    Biquad s[4];
    void set(double f, double fs) { s[0].lp2(f, 0.5098, fs); s[1].lp2(f, 0.6013, fs); s[2].lp2(f, 0.9000, fs); s[3].lp2(f, 2.5629, fs); }
    void reset() { for (auto& b : s) b.reset(); }
    inline double process(double x) { return s[3].process(s[2].process(s[1].process(s[0].process(x)))); }
};

struct DelayLine {
    std::vector<float> b; int w = 0, mask = 0;
    void init(int minLen) { int n = 1; while (n < minLen + 4) n <<= 1; b.assign(n, 0.f); mask = n - 1; w = 0; }
    void reset() { std::fill(b.begin(), b.end(), 0.f); }
    inline void push(double x) { b[w] = (float)x; w = (w + 1) & mask; }
    inline double tap(double d) const {   // d samples behind the newest (>= 1), cubic interpolation
        const double p = w - d; int i = (int)std::floor(p); const double f = p - i;
        const double y0 = b[(i - 1) & mask], y1 = b[i & mask], y2 = b[(i + 1) & mask], y3 = b[(i + 2) & mask];
        const double c1 = 0.5 * (y2 - y0), c2 = y0 - 2.5 * y1 + 2 * y2 - 0.5 * y3, c3 = 0.5 * (y3 - y0) + 1.5 * (y1 - y2);
        return ((c3 * f + c2) * f + c1) * f + y1;
    }
};

// JC-120 chorus: MN3004 bucket brigade, triangle LFO; dry on the left speaker, wet on the right
struct BBDChorus {
    DelayLine d; Biquad pre1, pre2, post1, post2; double ph = 0, fs = 48000;
    void prepare(double s) {
        fs = s; d.init((int)(0.02 * fs));
        pre1.lp2(9000, 0.54, fs); pre2.lp2(9000, 1.31, fs); post1.lp2(9000, 0.54, fs); post2.lp2(9000, 1.31, fs);
    }
    void reset() { d.reset(); pre1.reset(); pre2.reset(); post1.reset(); post2.reset(); ph = 0; }
    inline double tick(double x, double rateHz, double depthMs) {
        d.push(std::tanh(pre2.process(pre1.process(x)) * 0.25) * 4);   // the BBD runs out of headroom softly
        ph += rateHz / fs; if (ph >= 1) ph -= 1;
        const double tri = ph < 0.5 ? 4 * ph - 1 : 3 - 4 * ph;
        const double ms = 3.3 + depthMs * tri;
        return post2.process(post1.process(d.tap(ms * 1e-3 * fs)));
    }
};

// two cross-fed delays (left / right), filtered and a little wobbly, in the Robin Guthrie manner
struct DualDelay {
    DelayLine l, r; Biquad lpl, lpr, hpl, hpr; double ph = 0, fs = 48000;
    void prepare(double s) {
        fs = s; l.init((int)(2.2 * fs)); r.init((int)(2.2 * fs));
        lpl.lp1(3800, fs); lpr.lp1(3800, fs); hpl.hp1(140, fs); hpr.hp1(140, fs);
    }
    void reset() { l.reset(); r.reset(); lpl.reset(); lpr.reset(); hpl.reset(); hpr.reset(); }
    inline void tick(double inL, double inR, double ms, double fb, double& oL, double& oR) {
        ph += 0.31 / fs; if (ph >= 1) ph -= 1;
        const double wob = 0.35e-3 * fs * std::sin(2 * kPi * ph);
        const double dl = ms * 1e-3 * fs + wob, dr = 1.5 * ms * 1e-3 * fs - wob;
        oL = l.tap(dl); oR = r.tap(dr);
        const double fL = hpl.process(lpl.process(oR)), fR = hpr.process(lpr.process(oL));   // ping-pong
        l.push(inL + fb * std::tanh(fL));
        r.push(inR + fb * std::tanh(fR));
    }
};

// 8-line feedback delay network hall with input diffusion and slow modulation
struct Hall {
    static constexpr int NL = 8;
    DelayLine line[NL], pre, ap[4]; Biquad damp[NL]; double len[NL] = {}, g[NL] = {}, apd[4] = {}, ph = 0, fs = 48000;
    void prepare(double s) {
        fs = s;
        for (auto& x : line) x.init((int)(0.25 * fs));
        pre.init((int)(0.2 * fs));
        const double a[4] = {5.3, 7.9, 11.3, 17.1};
        for (int i = 0; i < 4; ++i) { apd[i] = a[i] * 1e-3 * fs; ap[i].init((int)apd[i] + 8); }
    }
    void reset() { for (auto& x : line) x.reset(); pre.reset(); for (auto& x : ap) x.reset(); for (auto& b : damp) b.reset(); }
    void set(double decaySec, double size) {
        const double base[NL] = {37.1, 41.9, 47.3, 53.3, 59.9, 67.7, 73.1, 83.9};
        for (int i = 0; i < NL; ++i) {
            len[i] = base[i] * size * 1e-3 * fs;
            g[i] = std::pow(10.0, -3 * (len[i] / fs) / decaySec);
            damp[i].lp1(6500, fs);
        }
    }
    inline void tick(double x, double& oL, double& oR) {
        pre.push(x);
        double v = pre.tap(0.035 * fs);
        for (int i = 0; i < 4; ++i) {   // allpass diffusers
            const double dd = ap[i].tap(apd[i]), u = v + 0.62 * dd;
            ap[i].push(u); v = dd - 0.62 * u;
        }
        ph += 0.13 / fs; if (ph >= 1) ph -= 1;
        double y[NL];
        for (int i = 0; i < NL; ++i) {
            const double mod = (i & 1 ? 1 : -1) * 0.0004 * fs * std::sin(2 * kPi * (ph + i * 0.125));
            y[i] = damp[i].process(line[i].tap(len[i] + (i < 4 ? mod : 0))) * g[i];
        }
        // 8x8 Hadamard (normalised)
        double h[NL]; for (int i = 0; i < NL; ++i) h[i] = y[i];
        for (int s = 1; s < NL; s <<= 1)
            for (int i = 0; i < NL; i += 2 * s)
                for (int j = i; j < i + s; ++j) { const double a = h[j], b = h[j + s]; h[j] = a + b; h[j + s] = a - b; }
        for (int i = 0; i < NL; ++i) line[i].push(h[i] * 0.35355339 + v);
        oL = y[0] + y[2] + y[4] + y[6]; oR = y[1] + y[3] + y[5] + y[7];
        oL *= 0.5; oR *= 0.5;
    }
};


// ---------------------------------------------------------------- parameters
struct Params {
    double volume = 3, treble = 6, bass = 4, body = 3, cut = 3, master = 7, glass = 2, clip = 0;
    double chorus = 0, rate = 4;           // chorus depth 0..10 (0 = off), rate 0..10
    double delayMix = 0, delayMs = 250, feedback = 4;   // 0..10, ms, 0..10
    double hallMix = 0, decay = 5;         // 0..10, 0..10 (1.5 s .. 12 s)
    double swell = 0;                      // 0 off .. 10 (1.6 s)
    double sag = 0;                        // 0 (stiff supply, switched out) .. 10
    double inputVolts = 1.6, trimDb = 0;
    bool cabOn = true;                     // false: speaker/mic filters off (measurement only)
    bool operator==(const Params&) const = default;
};

// ---------------------------------------------------------------- circuit blocks beyond JfetKit
// J201 differential pair: drains on Rd from Vp, each source through Rs to the tail node, tail Rt to ground; both gates driven.
// Unknowns: tail voltage and the two drain currents, solved every sample (Newton from the last solution, a bracketed fallback).
struct JPair {
    double Vp = 24, Rd = 47e3, Rs = 47, Rt = 47e3, vt = 0, i1 = 0, i2 = 0, q1 = 0, q2 = 0;
    inline double d1() const { return Vp - Rd * i1; }
    inline double d2() const { return Vp - Rd * i2; }
    inline double s1() const { return vt + Rs * i1; }
    inline double s2() const { return vt + Rs * i2; }
    void solve(double g1, double g2) {
        auto F = [&](const double* y, double* r) {
            const double a = y[0] + Rs * y[1], b = y[0] + Rs * y[2];
            r[0] = (jk::J201::id(g1 - a, Vp - Rd * y[1] - a) - y[1]) * 1e4;
            r[1] = (jk::J201::id(g2 - b, Vp - Rd * y[2] - b) - y[2]) * 1e4;
            r[2] = (y[1] + y[2] - y[0] / Rt) * 1e4;
        };
        double x[3] = {vt, i1, i2}; const double sc[3] = {1.0, 1e-4, 1e-4};
        if (jk::newton<3>(F, x, sc, 12, 1e-11, false) < 1e-11 && x[1] >= 0 && x[2] >= 0) { vt = x[0]; i1 = x[1]; i2 = x[2]; return; }
        robust(g1, g2);
    }
    // the same equations by Newton with their exact Jacobian, eliminated in closed form (each drain current enters only its own
    // side's equation and the tail's): one model evaluation a step instead of four, the same step limit and stopping rule
    double rRt = 1 / 47e3, kd = 47e3 + 47, pvt = 0, pi1 = 0, pi2 = 0;   // set by constants(); the previous solution
    void constants() { rRt = 1 / Rt; kd = Rd + Rs; }
    void solveFast(double g1, double g2) {
        // start from the last two samples' solutions, extrapolated (only the step count changes)
        double x0 = 2 * vt - pvt, x1 = 2 * i1 - pi1, x2 = 2 * i2 - pi2; pvt = vt; pi1 = i1; pi2 = i2;
        for (int it = 0; it <= 12; ++it) {
            const double a = x0 + Rs * x1, b = x0 + Rs * x2, vd1 = Vp - Rd * x1 - a, vd2 = Vp - Rd * x2 - b; double gm1, gd1, gm2, gd2;
            const double u0 = jk::J201::idd(g1 - a, vd1, gm1, gd1) - x1, u1 = jk::J201::idd(g2 - b, vd2, gm2, gd2) - x2;
            const double u2 = x1 + x2 - x0 * rRt;
            if (std::max(std::abs(u0), std::max(std::abs(u1), std::abs(u2))) * 1e4 < 1e-11) {
                if (x1 >= 0 && x2 >= 0) { vt = x0; i1 = x1; i2 = x2; return; }
                break;
            }
            if (it == 12) break;
            const double J00 = -(gm1 + gd1), J01 = -gm1 * Rs - gd1 * kd - 1, J10 = -(gm2 + gd2), J12 = -gm2 * Rs - gd2 * kd - 1;
            const double r01 = 1 / J01, r12 = 1 / J12;   // both <= -1 (never zero)
            const double d0 = (-u2 + u0 * r01 + u1 * r12) / (-rRt - J00 * r01 - J10 * r12);
            const double d1 = (-u0 - J00 * d0) * r01, d2 = (-u1 - J10 * d0) * r12;
            const double lim = std::max(1.0, std::max(std::abs(d0) * 0.5, std::max(std::abs(d1), std::abs(d2)) * 0.5e4));
            x0 += d0 / lim; x1 += d1 / lim; x2 += d2 / lim;
            if (lim == 1 && x1 >= 0 && x2 >= 0) {   // a full step small enough that the bound (jk::kSmallStep2) meets the stopping rule
                const double g1s = -(d0 + Rs * d1), g1d = -(kd * d1 + d0), g2s = -(d0 + Rs * d2), g2d = -(kd * d2 + d0);
                const double na = x0 + Rs * x1, nb = x0 + Rs * x2;
                if (g1s * g1s + g1d * g1d < jk::kSmallStep2 && g2s * g2s + g2d * g2d < jk::kSmallStep2
                    && jk::jfetInBound(g1 - a, vd1) && jk::jfetInBound(g2 - b, vd2)
                    && jk::jfetInBound(g1 - na, Vp - Rd * x1 - na) && jk::jfetInBound(g2 - nb, Vp - Rd * x2 - nb)) { vt = x0; i1 = x1; i2 = x2; return; }
            }
        }
        robust(g1, g2);
    }
    void robust(double g1, double g2) {
        // for a tail voltage each side's current is a monotone 1-D solve, and the tail balance falls as the tail rises
        auto side = [&](double g, double t, double& ii) {
            ii = jk::solve1([&](double i) { const double s = t + Rs * i; return jk::J201::id(g - s, Vp - Rd * i - s) - i; }, 0.0, Vp / Rd, ii, 1e-14, 1e-11);
            return ii;
        };
        vt = jk::solve1([&](double t) { return side(g1, t, i1) + side(g2, t, i2) - t / Rt; }, 0.0, Vp, vt, 1e-10, 1e-6);
        side(g1, vt, i1); side(g2, vt, i2);
    }
    void settle(double vb) { constants(); vt = vb + 0.4; i1 = i2 = 0.5 * vt / Rt; for (int k = 0; k < 6; ++k) solve(vb, vb); q1 = d1(); q2 = d2(); pvt = vt; pi1 = i1; pi2 = i2; }
};

// a gate fed through a coupling capacitor from a low-impedance source (an op-amp output through Rs), leaked by Rg to a bias
// voltage; the gate junction conducts once it is forward-biased against its own source (the J201 vendor diode)
struct CoupledGate {
    double Rs = 4.7e3, C = 0.39e-6, Rg = 100e3, Vb = 4, h = 0, vc = 0, ic = 0;
    void build(double fs) { h = 1 / (2 * C * fs); constants(); }
    void reset() { vc = ic = 0; }
    inline double tick(double vin, double vsrc) {
        const double veq = vin - vc - h * ic, req = Rs + h;
        const double vth = (veq * Rg + Vb * req) / (req + Rg), rth = req * Rg / (req + Rg);
        const double vg = jk::gateClamp(vth, rth, vsrc);
        const double i = (veq - vg) / req;
        vc += h * (i + ic); ic = i;
        return vg;
    }
    // the same, its constant divider worked out once (constants()) and the clamp's opening test precomputed
    double req = 1, rreq = 1, rth = 1, aG = 1, aB = 0, vopen = 1;
    void constants() { req = Rs + h; rreq = 1 / req; rth = req * Rg / (req + Rg); aG = Rg / (req + Rg); aB = req / (req + Rg); vopen = jk::J201::openBelow(rth); }
    inline double tickFast(double vin, double vsrc) {
        const double veq = vin - vc - h * ic;
        const double vth = veq * aG + Vb * aB;
        const double vg = jk::gateClampFast(vth, rth, vsrc, vopen);
        const double i = (veq - vg) * rreq;
        vc += h * (i + ic); ic = i;
        return vg;
    }
};

// ---------------------------------------------------------------- the amp
// Signal path (hardware/README.md has the schematic and parts list). Every pot is 100k or less (Glass too, since v2.1), so a
// production run can recall presets with digital pots; networks whose valve-era values were higher are scaled (R / 10, C x 10).
//   input pad (0.168) -> J201 V1 (22k / 100R || 470u, 24 V)  [the Brilliant channel's first triode, 0.92% shape match]
//   -> buffer -> 5.1k -> 5n -> Volume 47k log (1n across its top)                       [500p into 470k log, scaled]
//   -> J201 Top Boost stage (82k / 3.3k || 10u) DC-coupled into a J201 follower (100k)  [gain triode + cathode follower]
//   -> TL072 buffer -> 1u -> 22k -> CLIP: red LEDs (2 one way, 1 the other) + Clip 100k rev-log to ground, switched out at 0
//      (a J201 follower alone can't sink the LED current: it only pulls down through its 100k)
//   -> buffer -> treble/bass stack (Body = its mid resistor: 330R + 10k audio) -> Master 100k (custom law) -> 0.28 divider
//   -> J201 long-tailed pair (47k drains, 47R per side, 47k tail, gates at 4 V)   [the AC30 phase inverter, 0.68%]
//   -> TL072 x0.6 each side -> 22k -> CUT (100k pot + 16.9n between the sides)
//   -> 4.7k -> 0.39u -> J201 pair (4.7k drains, 1k per side, 6.8k tail, gates at 4 V; 100k leaks), with a limiter across
//      its drains (4 J201 gate junctions each way through 4.7k): a straight middle and a soft knee  [four EL84s, 0.80%]
//   -> LM3886 (one per speaker), current drive with a 70-ohm-equivalent output impedance, +/-35 V rails, its input padded
//      so the rails are never reached (v2.1)
//   SAG: the pair's 24 V rail is an LM317 whose adjust node a V-to-I converter pulls down with the power amp's current
//   GLASS: speaker -> 9.1k + 100k rev-audio -> 470R || 100n -> the phase inverter's second gate (global feedback)
class Engine {
public:
    void prepare(double sampleRate) {
        OS = kFixedOS > 0 ? kFixedOS : std::max(1, (int)std::ceil(kInnerMin / sampleRate - 1e-9));
        fs = sampleRate; FSI = fs * OS;
        aaup.set(19000, FSI); aadn.set(19000, FSI);
        v1.Vdd = 24; v1.Rd = 22e3; v1.Rs1 = 0; v1.Rs2 = 100; v1.Cs = 470e-6;
        tb.a.Vdd = 24; tb.a.Rd = 82e3; tb.a.Rs1 = 0; tb.a.Rs2 = 3300; tb.a.Cs = 10e-6; tb.Rf = 100e3;
        pi.Vp = 24; pi.Rd = 47e3; pi.Rs = 47; pi.Rt = 47e3;
        pp.Vp = 24; pp.Rd = 4.7e3; pp.Rs = 1000; pp.Rt = 6.8e3;
        for (auto* g : {&ga, &gb}) { g->Rs = 4.7e3; g->C = 0.39e-6; g->Rg = 100e3; g->Vb = kPpBias; g->build(FSI); }
        chorus.prepare(fs); delay.prepare(fs); hall.prepare(fs);
        mixHP.hp1(3, FSI);
        padOpen = jk::J201::openBelow(kPadR);
        limiter.set(2 * pp.Rd + kLimR, jk::J201::Is, kLimN * jk::VT, jk::J201::Is, kLimN * jk::VT);
        reset(); update(p, true);
    }
    void reset() {
        aaup.reset(); aadn.reset();
        v1.prepare(FSI); tb.prepare(FSI); pi.settle(kPiBias); pp.settle(kPpBias);
        vcClip = iClip = 0; hClip = 1 / (2 * 1e-6 * FSI);
        clipLeds.set(hClip + 22e3 + rClip, ledIsU, ledNvtU, ledIsD, ledNvtD); clipLeds.reset(); limiter.reset();
        for (auto* g : {&ga, &gb}) g->reset();
        stack.reset(); spk.reset(); vol.reset(); fbN.reset();
        for (auto* b : {&cab0, &cab1, &cab2, &cab3, &cab4, &cab5, &cab6, &cutA, &cutB, &mixHP, &otHP, &otLP}) b->reset();
        vfb = 0; vSag = 24; iSense = 0; sagRun = sagOn;
        chorus.reset(); delay.reset(); hall.reset();
        swEnvF = swEnvS = 0; swGain = 1; swArmed = true;
    }
    void setParams(const Params& np) { if (!(np == p)) update(np, false); }
    const Params& params() const { return p; }

    // mono in, stereo out
    void process(const float* in, float* outL, float* outR, int n) {
        for (int i = 0; i < n; ++i) { double l, r; tick(in[i], l, r); outL[i] = (float)l; outR[i] = (float)r; }
    }

    inline void tick(double x, double& oL, double& oR) {
        const double xin = x * p.inputVolts;
        double ydec = 0;
        for (int k = 0; k < OS; ++k) {
            const double u = aaup.process(k == 0 ? xin * OS : 0.0);
            RND_LAP(UP);
            const double ya = amp(u);
            const double y = aadn.process(ya);
            RND_LAP(DOWN);
            if (k == 0) ydec = y;
        }
#if RND_REFERENCE
        double a = ydec * gAmp;
#else
        double a = cabBase(ydec) * gAmp;
        RND_LAP(CAB);
#endif
        // swell: an onset restarts a slow fade-in (an envelope follower opening a JFET attenuator)
        if (swellOn) {
            const double ax = std::abs(x);
            swEnvF += (ax > swEnvF ? 0.3 : 0.002) * (ax - swEnvF);
            swEnvS += 0.0005 * (ax - swEnvS);
            if (swArmed && swEnvF > 0.004 && swEnvF > 2.2 * swEnvS + 0.002) { swGain = 0; swArmed = false; }
            if (!swArmed && swEnvF < 1.3 * swEnvS) swArmed = true;
            swGain = std::min(1.0, swGain + swStep);
            a *= swGain * swGain * (3 - 2 * swGain);
        }
        double L = a, R = a;
        if (chorusOn) { const double w = chorus.tick(a, chRate, chDepth); R = w; }   // dry left, chorus right, as the JC-120
        if (delayMix > 0) { double dl, dr; delay.tick(L, R, p.delayMs, fbk, dl, dr); L += delayMix * dl; R += delayMix * dr; }
        if (hallMix > 0) { double hl, hr; hall.tick(0.5 * (L + R), hl, hr); L += hallMix * hl; R += hallMix * hr; }
        oL = L * gOut; oR = R * gOut;
        RND_LAP(FX);
    }

private:
    // Oversampling. The reference engine runs 8x at every host rate. The normal build picks the smallest factor that keeps the
    // inner rate at 352.8 kHz (8 x 44.1 kHz) or above: 8x at 44.1 and 48 kHz, 4x at 88.2 and 96, 2x at 176.4 and 192, so a
    // high host rate no longer multiplies the work. Fewer than 8x at 48 kHz fails the reference set's aliasing rule (no more
    // than 3 dB above the reference): 7x by up to 5 dB on tones between the two the checker gates on, 6x by 7.5 dB, 4x by 20.
    // -DRND_OS=n fixes the factor at n instead.
#if defined(RND_OS)
    static constexpr int kFixedOS = RND_OS;
#elif RND_REFERENCE
    static constexpr int kFixedOS = 8;
#else
    static constexpr int kFixedOS = 0;
#endif
    static constexpr double kInnerMin = 352800;
    int OS = 8;
    // level translation between stages, from the SPICE transfer-curve matches (hardware/spice/*.json)
    static constexpr double kPad = 0.175 * 1e6 / 1.068e6;   // the input pad: J201 gate volts per guitar volt (0.168 matched, +0.37 dB for V1's small-signal gain)
    static constexpr double kPadR = 82e3;                   // its Thevenin resistance
    static constexpr double kVolBuf = 1.066;                // V1 drain -> Top Boost gate level (0.083 x 11.9, +0.67 dB for the stage's small-signal gain)
    static constexpr double kMix = 0.28;                    // stack -> pair gate divider (v2.0: 0.3946 = 0.0756 x 0.45 x 11.6; v2.1 -3 dB)
    static constexpr double kLtpA = 0.0756;                 // phase inverter: J201 gate volts per valve-grid volt
    // TL072 between the pairs. v2.0 had x2.137 (0.0674 x 27.5, +1.24 dB), so the phase inverter's full swing drove the power
    // pair ten times past its knee and even soft picking was torn; v2.1 attenuates (x0.6, -11 dB) so the pair reaches its
    // knee on hard picking at the hot settings and cleans up as you play softer
    static constexpr double kGainPP = 0.6;
    static constexpr double kPP = -242.5;                   // power stage: valve-primary volts per volt across the limiter
    static constexpr double kLimN = 4, kLimR = 4.7e3;      // the limiter: 4 J201 gate junctions each way, through 4.7k
    static constexpr double kPiBias = 4.0, kPpBias = 4.0;
    static constexpr double kRail = 32.0 / 3.125;           // LM3886 swing (+/-32 V at the speaker) in this model's units
    // the LM3886's gain (v2.1): its input is padded by 0.15 (-16.5 dB) relative to v2.0, so the power stage's full swing, even
    // where the speaker's resonance (42 ohms, in current drive) raises the voltage, stays inside the rails: they never clip.
    // Glass takes its feedback from the speaker, so its pickoff gains the same 16.5 dB and the loop gain is unchanged.
    static constexpr double kLM = 0.15, kFbA = kLtpA / kLM * (2.137 / kGainPP);   // Glass: the v2.0 loop gain, kept
    Params p;
    double fs = 48000, FSI = 384000;
    rnd::Butter8 aaup, aadn;
    jk::CSStage v1; jk::GainFollower tb; JPair pi, pp; CoupledGate ga, gb;
    jk::Network<3> vol; jk::Network<6> stack; jk::Network<3> spk; jk::Network<2> fbN;
    Biquad cutA, cutB, mixHP, otHP, otLP, cab0, cab1, cab2, cab3, cab4, cab5, cab6;
    double spkNorm = 1, gAmp = 1, gOut = 1, vfb = 0, masA = 0.5, rClip = 1e9; bool fbOn = false, clipOn = false;
    double ledIsU = 0, ledIsD = 0, hClip = 0, vcClip = 0, iClip = 0;
    // the fast path's precomputed pieces: the gate clamps' opening tests, the LED string and the limiter at their resistances
    double padOpen = 1, volOpen = 1, volRZi = 0; jk::DiodeString clipLeds, limiter;
    // Sag: the power pair's own 24 V rail (an LM317) droops as the power amp draws current, and recovers
    bool sagOn = false, sagRun = false; double gSag = 0, vSag = 24, iSense = 0, aSense = 0;
    double* probe = nullptr;   // verification: the engine writes its internal nodes here
    static constexpr double ledNvtU = 0.13, ledNvtD = 0.12;   // red LED + 2 x 1N4007 one way, red LED + 1 x 1N4007 the other
    // effects
    BBDChorus chorus; DualDelay delay; Hall hall;
    bool chorusOn = false, swellOn = false; double chRate = 0.5, chDepth = 1.5, delayMix = 0, fbk = 0, hallMix = 0;
    double swEnvF = 0, swEnvS = 0, swGain = 1, swStep = 0; bool swArmed = true;

    // amps of LM3886 output current per unit of the speaker network's port current (model volts -> speaker volts / ohms)
    static constexpr double kAmpA = 3.125 * (70 + 8.0) / 8.0 / 70 * kLM;
    // SAG. The power pair runs on its own 24 V rail, an LM317 (from the +35 V rail) set by R1 240R (out to adjust) and
    // R2 4.53k (adjust to ground) with 1u across R2. R1 carries a fixed 5.2 mA, so the adjust node is just R2 || 1u (4.5 ms).
    // The current drive's 0.1R sense resistor -> a precision full-wave rectifier x30 (3 V per amp) -> 10k / 220n (2.2 ms) ->
    // the Sag pot (100k lin, a divider) -> a V-to-I converter (TL072 + BC550, 470R emitter; its input clamped at 1.2 V by an
    // LM385-1.2) that sinks current from the adjust node. So the rail droops by 4.53k x the sink current, at most 11.6 V (the
    // rail stays above 12.4 V), and recovers with 4.5 ms. The rail feeds the pair's drains and its bias (rail / 6: 100k / 20k
    // into a TL072 follower), which sets both gate leaks and the reference of the two buffers that drive the gates, so the
    // gates follow the bias at once. Sag 0 switches the converter off; once the rail is back at 24 V the circuit is out.
    static constexpr double kSagR2 = 4.53e3, kSagC = 1e-6, kSagTau = 10e3 * 220e-9, kSagRect = 3.0, kSagRE = 470, kSagVmax = 1.2;
    static constexpr double kSagDiv = 20e3 / (100e3 + 20e3);
    inline void sagStep(double iOut) {
        const double dt = 1 / FSI;
        iSense += aSense * (std::abs(iOut) - iSense);
        const double isink = std::min(gSag * kSagRect * iSense, kSagVmax) / kSagRE;
        vSag += dt / kSagC * ((24.0 - vSag) / kSagR2 - isink);
        if (!sagOn && 24.0 - vSag < 1e-7) { sagRun = false; vSag = 24; iSense = 0; ga.Vb = gb.Vb = kPpBias; pp.Vp = 24; }
    }
#if RND_REFERENCE
    static inline double rail(double x, double lim) { return x / std::pow(1 + std::pow(std::abs(x) / lim, 8), 1.0 / 8); }
#else
    // the same law; while (x/lim)^8 is below half an ulp of 1 the divisor is exactly 1
    static inline double rail(double x, double lim) {
        const double r = x / lim, r2 = r * r, r4 = r2 * r2, u = r4 * r4;
        return u < 1.1e-16 ? x : x / std::pow(1 + u, 1.0 / 8);
    }
#endif

    inline double amp(double vin) {
        // input pad into V1 (its gate conducts only if pushed past its source)
#if RND_REFERENCE
        const double g1 = jk::gateClamp(vin * kPad, kPadR, v1.vs);
        const double d1 = v1.tick(g1, 0, 0) - v1.vd0;                    // drain into the buffer's high-impedance input
#else
        const double g1 = jk::gateClampFast(vin * kPad, kPadR, v1.vs, padOpen);
        const double d1 = v1.tickFast(g1) - v1.vd0;
#endif
        RND_LAP(V1);
        // Volume, then the Top Boost stage and its follower; the wiper drives the gate (conducting when overdriven)
        const double vb = d1 * kVolBuf, wOpen = vol.injV(vb);
#if RND_REFERENCE
        const double gw = jk::gateClamp(wOpen, vol.Zi, tb.a.vs);          // its gate current loads the network (blocking)
        vol.process(vb, -(wOpen - gw) / vol.Zi);
#else
        const double gw = jk::gateClampFast(wOpen, vol.Zi, tb.a.vs, volOpen);
        vol.process(vb, -(wOpen - gw) * volRZi);
#endif
        RND_LAP(VOL);
#if RND_REFERENCE
        const double f = tb.tick(gw, 0, 0) - tb.vf0;
#else
        const double f = tb.tickFast(gw) - tb.vf0;
#endif
        RND_LAP(TB);
        // Clip: the LED string pulls the node toward its knee
        double x = f - vcClip;
        if (clipOn) {   // TL072 buffer -> 1u -> 22k -> X -> pot + LED string; the capacitor charges as the LEDs rectify
            const double voc = f - vcClip - hClip * iClip, rt = hClip + 22e3 + rClip;
#if RND_REFERENCE
            const double i = jk::diodeString(voc, rt, ledIsU, ledNvtU, ledIsD, ledNvtD);
#else
            (void)rt; const double i = clipLeds(voc);
#endif
            vcClip += hClip * (iClip + i); iClip = i;
            x = f - vcClip - i * 22e3;
        }
        if (probe) { probe[0] = v1.vd; probe[1] = tb.vf; probe[2] = x; }
        RND_LAP(CLIP);
        // tone stack (Body is its mid resistor), Master, then the phase inverter with the Glass feedback at its second gate
        const double st = stack.process(x);
        if (probe) probe[3] = st;
        const double vg = mixHP.process(st * masA * kMix);
        RND_LAP(STACK);
#if RND_REFERENCE
        pi.solve(kPiBias + vg, kPiBias - kFbA * vfb);
#else
        pi.solveFast(kPiBias + vg, kPiBias - kFbA * vfb);
#endif
        if (probe) { probe[4] = pi.d1(); probe[5] = pi.d2(); }
        RND_LAP(PI);
        const double oa = cutA.process((pi.d1() - pi.q1) * kGainPP), ob = cutB.process((pi.d2() - pi.q2) * kGainPP);
        RND_LAP(CUT);
        // the J201 pair in place of the EL84s, its gates coupled and conducting like the valves' grids
        double gA, gB;
#if RND_REFERENCE
        if (!sagRun) { gA = ga.tick(oa, pp.s1()); gB = gb.tick(ob, pp.s2()); }
#else
        if (!sagRun) { gA = ga.tickFast(oa, pp.s1()); gB = gb.tickFast(ob, pp.s2()); }
#endif
        else {   // on the sag rail: the bias (VS / 6) moves the leaks and the buffers' reference together
            const double vb = vSag * kSagDiv, off = vb - kPpBias;
            ga.Vb = gb.Vb = vb; pp.Vp = vSag;
#if RND_REFERENCE
            gA = ga.tick(oa + off, pp.s1()); gB = gb.tick(ob + off, pp.s2());
#else
            gA = ga.tickFast(oa + off, pp.s1()); gB = gb.tickFast(ob + off, pp.s2());
#endif
        }
        RND_LAP(GATES);
#if RND_REFERENCE
        pp.solve(gA, gB);
#else
        pp.solveFast(gA, gB);
#endif
        RND_LAP(PP);
        // the limiter across the drains (the pair's drains are current sources into their 4.7k loads: Thevenin 2 Rd)
        const double vo = (pp.d1() - pp.d2()) - (pp.q1 - pp.q2), rth = 2 * pp.Rd;
#if RND_REFERENCE
        const double vl = vo - jk::diodeString(vo, rth + kLimR, jk::J201::Is, kLimN * jk::VT, jk::J201::Is, kLimN * jk::VT) * rth;
#else
        const double vl = vo - limiter(vo) * rth;
#endif
        const double vprim = kPP * vl;
        if (probe) probe[6] = vl;
        RND_LAP(LIM);
        // LM3886 in current drive: the speaker's own impedance shapes the response; the rails are never reached
        const double vamp = otLP.process(otHP.process(vprim));
        const double ipre = sagRun ? (spk.portG() * vamp - spk.portJ()) * kAmpA : 0;   // its output current (the sense)
        const double xs = spk.process(vamp) * spkNorm, vs = rail(xs, kRail);
        if (probe) { probe[7] = xs; probe[8] = vs; probe[9] = vSag; }
        RND_LAP(SPK);
        if (sagRun) sagStep(xs != 0 ? ipre * vs / xs : ipre);
        RND_LAP(SAG);
        vfb = fbOn ? fbN.process(vs) : 0;
        RND_LAP(FB);
#if RND_REFERENCE
        const double out = cab(vs);
        RND_LAP(CAB);
        return out;
#else
        const double out = cabInner(vs);
        RND_LAP(CAB);
        return out;
#endif
    }

    inline double cab(double x) { if (!p.cabOn) return x; return cab6.process(cab5.process(cab4.process(cab3.process(cab2.process(cab1.process(cab0.process(x))))))); }
    // 2x12 open back with Alnico Blues and a close mic, fitted (least squares, 1/6 octave, 90 Hz - 9 kHz) at the centre
    // setting to the average of captures of an AC30, a JC-120 and an Orange clean playing the same DI (each family weighted
    // equally): 1.3 dB rms. HP2 (f, Q), four peaks (f, dB, Q), two LP2 (f, Q)
    static constexpr double kCab[18] = {184.0982, 1.6024, 899.9862, 7.6785, 0.3000, 1126.8211, -8.9982, 4.0000, 5558.4514, 12.9129, 2.1364, 1660.7148, -11.9755, 2.7108, 1715.0519, 1.6549, 3779.9146, 2.5000};
#if RND_REFERENCE
    void setCab(const double* c) {
        cab0.hp2(c[0], c[1], FSI); cab1.peak(c[2], c[3], c[4], FSI); cab2.peak(c[5], c[6], c[7], FSI);
        cab3.peak(c[8], c[9], c[10], FSI); cab4.peak(c[11], c[12], c[13], FSI); cab5.lp2(c[14], c[15], FSI); cab6.lp2(c[16], c[17], FSI);
    }
#else
    // the cab is linear and after the last nonlinearity (Glass feeds back from the speaker, before it), so its high-pass and
    // its three low peaks (900, 1127, 1661 Hz) run after the output converter at the base rate, as matched sections of the
    // same prototypes: within 0.07 dB of the inner-rate filters to 20 kHz at 44.1 and 48 kHz. The 5.6 kHz peak stays at the
    // inner rate (matched at the base rate it is 0.14 dB off above 14 kHz), and so do the two low-passes, ahead of the
    // converter: they also take the amp's ultrasonic content down before the decimation filter (which alone leaves it
    // about 50 dB down at 40 kHz, folding onto 8 kHz)
    void setCab(const double* c) {
        cab0.mhp2(c[0], c[1], fs); cab1.mpeak(c[2], c[3], c[4], fs); cab2.mpeak(c[5], c[6], c[7], fs);
        cab3.peak(c[8], c[9], c[10], FSI); cab4.mpeak(c[11], c[12], c[13], fs); cab5.lp2(c[14], c[15], FSI); cab6.lp2(c[16], c[17], FSI);
    }
    inline double cabBase(double x) { if (!p.cabOn) return x; return cab4.process(cab2.process(cab1.process(cab0.process(x)))); }
    inline double cabInner(double x) { if (!p.cabOn) return x; return cab6.process(cab5.process(cab3.process(x))); }
#endif

    void update(const Params& np, bool force) {
        const bool tone = force || np.treble != p.treble || np.bass != p.bass || np.body != p.body || np.volume != p.volume || np.cut != p.cut
                       || np.master != p.master || np.glass != p.glass || np.clip != p.clip;
        p = np;
        if (tone) {
            // buffer -> 5.1k (the valve stage's own output resistance, scaled) -> 5n -> Volume 47k log, 1n across its top
            const double va = clampd(taperA(p.volume / 10), 0.001, 0.999);
            vol.clear(); vol.rs = 5.1e3;
            vol.C(0, 1, 5e-9);
            vol.R(1, 2, 47e3 * (1 - va) + 1);
            vol.C(1, 2, 1e-9);
            vol.R(2, -1, 47e3 * va + 1);
            vol.out = 2; vol.inj = 2; vol.build(FSI);
            volOpen = jk::J201::openBelow(vol.Zi); volRZi = 1 / vol.Zi;
            // Clip: 22k + the 100k reverse-log pot + the follower's ~450 ohm, in series with the LED string
            clipOn = p.clip >= 0.05;
            rClip = 220 + 100e3 * taperA(1 - clampd(p.clip / 10, 0, 1));
            ledIsU = 1e-3 / std::exp(2.75 / ledNvtU); ledIsD = 1e-3 / std::exp(2.15 / ledNvtD);
            clipLeds.set(hClip + 22e3 + rClip, ledIsU, ledNvtU, ledIsD, ledNvtD);
            // Top Boost stack, scaled: buffer -> 100R -> 500p -> treble 100k log; treble end B -> bass 100k log -> gnd;
            // end B -> 220n -> M -> 220n -> bass wiper; bass wiper -> Body (330R + 10k audio) -> gnd; M -> 10k -> in; load 40k
            const double tt = clampd(taperA(clampd(p.treble / 10, 0.002, 0.998)), 0.001, 0.999), bb = clampd(taperA(clampd(p.bass / 10, 0.002, 0.998)), 0.001, 0.999);
            const double rBody = 330 + 10e3 * taperA(clampd(p.body / 10, 0, 1));
            stack.clear(); stack.rs = 100;
            stack.C(0, 1, 500e-12);
            stack.R(1, 5, 100e3 * (1 - tt));
            stack.R(5, 2, 100e3 * tt);
            stack.R(2, 4, 100e3 * (1 - bb));
            stack.R(4, -1, 100e3 * bb + 1);
            stack.C(2, 3, 220e-9);
            stack.C(3, 4, 220e-9);
            stack.R(4, -1, rBody);
            stack.R(3, 0, 10e3);
            stack.R(5, -1, 40e3);
            stack.out = 5; stack.build(FSI);
            // Cut: 100k pot + 16.9n between the TL072 outputs, each through 22k (per side: a shelf)
            const double rc = 100e3 * (1 - clampd(p.cut / 10, 0, 1)) + 1000, ro = 22e3, C2 = 16.9e-9;
            cutA.firstOrder(1, rc / 2 * C2, 1, (rc / 2 + ro) * C2, Biquad::prewarp(1000, FSI));
            cutB.firstOrder(1, rc / 2 * C2, 1, (rc / 2 + ro) * C2, Biquad::prewarp(1000, FSI));
            masA = clampd(taperMaster(p.master / 10), 0.001, 1);
            // LM3886 stage: input coupling (35 Hz) and the amp's 16 kHz bandwidth limit, into 2 x Alnico Blue (open back)
            otHP.hp1(35, FSI); otLP.lp2(16000, 0.6, FSI);
            spk.clear(); spk.rs = 70;
            { const double Re = 6.4, Le = 0.45e-3, fsr = 75, Qms = 5.0, Qes = 0.9, Res = Re * Qms / Qes, wr = 2 * kPi * fsr;
              spk.R(0, 1, Re); spk.L(1, 2, Le); spk.R(2, -1, Res); spk.L(2, -1, Res / (wr * Qms)); spk.C(2, -1, Qms / (wr * Res)); }
            spk.out = 0; spk.build(FSI);
            spkNorm = (70 + 8.0) / 8.0 / 70 * kLM;
            // Glass: speaker -> 9.1k + 100k rev-audio -> node -> 470R || 100n; at full, half the feedback that would make it ring
            // (the valve-era 91k + 1M, 4.7k || 10n network scaled by ten: the same divider and the same pole)
            const double gl = clampd(p.glass / 10, 0, 1);
            fbOn = gl > 0.01;
            fbN.clear(); fbN.rs = 9.1e3 + 100e3 * taperA(1 - gl); fbN.R(0, -1, 470); fbN.C(0, -1, 100e-9); fbN.out = 0; fbN.build(FSI);
            setCab(kCab);
        }
        // Sag: the pot divides the rectified sense voltage; 0 switches the converter out (and the rail is stiff again once
        // it has recovered)
        sagOn = p.sag >= 0.05; gSag = sagOn ? clampd(p.sag / 10, 0, 1) : 0; if (sagOn) sagRun = true;
        aSense = 1 - std::exp(-1 / (kSagTau * FSI));
        chorusOn = p.chorus > 0.05;
        chDepth = 0.25 * p.chorus;
        chRate = 0.1 + 0.29 * p.rate;
        delayMix = p.delayMix / 10 * 0.8;
        fbk = p.feedback / 10 * 0.85;
        hallMix = p.hallMix / 10 * 0.9;
        hall.set(1.5 + 1.05 * p.decay, 1.0 + 0.06 * p.decay);
        swellOn = p.swell > 0.05;
        swStep = swellOn ? 1.0 / (0.16 * p.swell * fs) : 1;
        gOut = std::pow(10.0, p.trimDb / 20);
        gAmp = kOut / kLM;
    }
    double kOut = 0.001508 * 0.9226 * 3.96;   // level-matched to v2.0 (and so to the valve design) at the centre setting
};

} // namespace rnd
