// Rindu ("longing", in Indonesian): one clean amp that carries three loves (the chime of a Top Boost, the glass of a Jazz
// Chorus, the warmth of an Orange clean) along continuous knobs. In front of it, a JFET overdrive and fuzz pedal (J201s, solved
// like the amp); around it, a stereo bucket-brigade chorus, a delay that ages from 1980s digital to tape, a long ambient reverb
// and a swell.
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
enum Stage { UP, PEDAL, V1, VOL, TB, CLIP, STACK, PI, CUT, GATES, PP, LIM, SPK, SAG, FB, CAB, DOWN, FX, NSTAGE };
inline const char* names[NSTAGE] = {"upsampling filter", "pedal (drive, fuzz)", "input pad + V1", "volume network + TB gate", "Top Boost + follower",
    "clip (LEDs)", "tone stack + master", "phase inverter (JPair)", "cut shelves", "coupled gates (power pair)", "power pair (JPair)",
    "limiter (junction string)", "LM3886 + speaker network", "sag", "glass network", "cab filters", "downsampling filter",
    "swell, chorus, echo, reverb"};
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
    inline double tapLin(double d) const {   // the same, linear interpolation (the reverb's slowly moving lines)
        const double p = (double)(w + (int)b.size()) - d; const int i = (int)p; const double f = p - i;
        const double y0 = b[i & mask]; return y0 + f * (b[(i + 1) & mask] - y0);
    }
    inline double tapInt(int d) const { return b[(w - d) & mask]; }
};

// a sine and cosine by rotation (no sin() per sample), the radius held at 1
struct Rotor {
    double c = 1, s = 0, kc = 1, ks = 0;
    void set(double hz, double fs) { const double w = 2 * kPi * hz / fs; kc = std::cos(w); ks = std::sin(w); }
    void reset(double phase) { c = std::cos(2 * kPi * phase); s = std::sin(2 * kPi * phase); }
    inline void step() { const double nc = c * kc - s * ks, ns = s * kc + c * ks, g = 1.5 - 0.5 * (nc * nc + ns * ns); c = nc * g; s = ns * g; }
};
inline double softSat(double x) {   // tanh's Pade form, clamped where it reaches 1: smooth, odd, cheap
    if (x > 3) return 1; if (x < -3) return -1;
    const double x2 = x * x; return x * (27 + x2) / (27 + 9 * x2);
}

// ---------------------------------------------------------------- the air: chorus, echo, reverb (all at the base rate)
// A bucket-brigade line as built (hardware/README.md, "The chorus"): pre-emphasis -> compressor (2:1) -> anti-alias filter
// (4-pole, 9 kHz) -> a 1024-stage BBD (V3207) -> reconstruction filter (the same) -> expander (1:2) -> de-emphasis. The BBD's
// delay is stages / (2 x clock), and the LFO moves the CLOCK (a CD4046 VCO, linear in volts), so the delay moves as 1/f, the
// bucket-brigade law: the sweep lingers at the long end. The clock stays between 70 and 200 kHz, so the BBD's own sampling
// products sit above 50 kHz and its reconstruction filter removes them; the line is simulated as a delay at the plug-in's rate.
// The compander (an SSI2162 VCA compander in hardware, the NE570 law): the compressor's detector follows its own output and
// its gain cell divides by that level (2:1), the expander's follows its input and multiplies (1:2), each through a 10 ms
// rectifier; the compressor's gain is held to +20 dB. The BBD's charge runs out of headroom softly.
struct BBDLine {
    static constexpr double kStages = 1024, kVref = 0.05, kHead = 0.6;
    DelayLine d; Biquad pre, aa1, aa2, rc1, rc2, de; double envC = 0, envE = 0, aEnv = 0, gC = 1;
    void prepare(double fs) {
        d.init((int)(0.016 * fs) + 8);
        const double K = Biquad::prewarp(3000, fs), wz = 1 / (2 * kPi * 1600), wp = 1 / (2 * kPi * 5300);
        pre.firstOrder(1, wz, 1, wp, K); de.firstOrder(1, wp, 1, wz, K);   // +10.4 dB above 5.3 kHz, and back
        aa1.lp2(9000, 0.5412, fs); aa2.lp2(9000, 1.3066, fs); rc1.lp2(9000, 0.5412, fs); rc2.lp2(9000, 1.3066, fs);
        aEnv = 1 - std::exp(-1 / (0.010 * fs));
    }
    void reset() { d.reset(); for (auto* b : {&pre, &aa1, &aa2, &rc1, &rc2, &de}) b->reset(); envC = envE = 0; gC = 1; }
    inline double tick(double x, double delaySamples) {
        double v = pre.process(x) * gC;                      // compressor: gain = Vref / (its output's level)
        envC += aEnv * (std::abs(v) - envC); gC = kVref / std::max(envC, 0.1 * kVref);
        v = aa2.process(aa1.process(v));
        d.push(kHead * softSat(v * (1 / kHead)));            // the buckets' headroom
        const double z = rc2.process(rc1.process(d.tap(delaySamples)));
        envE += aEnv * (std::abs(z) - envE);                  // expander: gain = (its input's level) / Vref
        return de.process(z * envE * (1 / kVref));
    }
};

// One chorus voice, from the Dimension's steadiness to a deep, feeding-back chorus. Two BBD lines are clocked from one
// triangle LFO, line B's clock inverted, so while one delay grows the other shrinks and their average stays put: the pitch
// wobble of one line is cancelled by the other (Boss DC-2, Roland SDD-320). Each speaker gets the dry signal, its own line,
// and the other line inverted through a high-pass (the Dimension's cross-mix): wide, and still in mono. The Chorus knob takes
// the clock's sweep from +/-6% to +/-36% (dual-gang: the sweep and the wet level) and lowers the centre clock, so the voice
// deepens from Dimension shimmer to a Clone Theory-style chorus; Feedback returns each line's output to its own input (as the
// Polychorus does), toward flanged resonance. Stereo in: line A hears the left input, line B the right.
struct Chorus {
    BBDLine a, b; Biquad xa, xb; double ph = 0, fs = 48000, fbA = 0, fbB = 0;
    double rate = 0.3, d0 = 170, m = 0.1, wet = 0.4, cross = 0.5, fb = 0;          // targets (set by the knobs)
    double sd0 = 170, sm = 0.1, swet = 0.4, sfb = 0, aS = 0.001;                  // the same, smoothed (no zipper on a knob move)
    void prepare(double s) { fs = s; a.prepare(fs); b.prepare(fs); xa.hp1(400, fs); xb.hp1(400, fs); aS = 1 - std::exp(-1 / (0.02 * fs)); }
    void reset() { a.reset(); b.reset(); xa.reset(); xb.reset(); ph = 0; fbA = fbB = 0; sd0 = d0; sm = m; swet = wet; sfb = fb; }
    void set(double amount, double rateKnob, double feedback) {   // knobs 0..10
        const double c = clampd(amount / 10, 0, 1), f = clampd(feedback / 10, 0, 1);
        rate = 0.08 * std::pow(75.0, clampd(rateKnob / 10, 0, 1));              // 0.08 .. 6 Hz
        const double fclk = 190e3 - 85e3 * c;                                    // centre clock 190 kHz (2.7 ms) .. 105 kHz (4.9 ms)
        d0 = BBDLine::kStages / (2 * fclk) * fs;
        m = 0.06 + 0.30 * c;                                                     // clock sweep, +/-
        fb = 0.72 * f;
        wet = (0.25 + 0.55 * std::sqrt(c)) * (1 - 0.45 * f);                     // the resonance's gain, partly made up
        cross = 0.55 - 0.25 * c;
    }
    inline void tick(double inL, double inR, double& oL, double& oR) {
        sd0 += aS * (d0 - sd0); sm += aS * (m - sm); swet += aS * (wet - swet); sfb += aS * (fb - sfb);
        ph += rate / fs; if (ph >= 1) ph -= 1;
        const double tri = ph < 0.5 ? 4 * ph - 1 : 3 - 4 * ph;
        const double dA = sd0 / (1 + sm * tri), dB = sd0 / (1 - sm * tri);       // delay = stages / (2 f_clock)
        const double wA = a.tick(inL + sfb * fbA, dA), wB = b.tick(inR + sfb * fbB, dB);
        fbA = wA; fbB = wB;
        oL = inL + swet * (wA - cross * xb.process(wB));
        oR = inR + swet * (wB - cross * xa.process(wA));
    }
};

// Echo: two delays, left and right, the right half again as long, each feeding the other (ping-pong), in the manner of a
// 1980s rack digital delay with a modulated line and a 6 dB/octave low-pass in its feedback (the Yamaha D1500's design), which
// the Age knob carries continuously toward tape: the loop low-pass falls from 6 to 2.4 kHz, the digital line's gentle sine
// modulation gives way to wow and flutter, the heads' bass bump rises, and the repeats saturate as tape does. DSP chip in
// hardware; this is its program.
struct Echo {
    DelayLine l, r; Biquad lpl, lpr, hpl, hpr, bpl, bpr, opl, opr; Rotor dig, wow1, wow2, flut; double fs = 48000;
    double tgt = 12000, t = 12000, aT = 0.0001, k = 0.3, drive = 0.3, rdrive = 1 / 0.3, dDig = 0, dWow1 = 0, dWow2 = 0, dFlut = 0;
    double sDig = 0, sWow1 = 0, sWow2 = 0, sFlut = 0, aM = 0.001;   // the modulation depths, gliding (an Age move would jump the heads)
    void prepare(double s) {
        fs = s; l.init((int)(1.6 * fs) + 64); r.init((int)(2.4 * fs) + 64);
        dig.set(0.7, fs); wow1.set(0.45, fs); wow2.set(0.71, fs); flut.set(6.3, fs); aT = 1 - std::exp(-1 / (0.12 * fs));
        aM = 1 - std::exp(-1 / (0.12 * fs));
    }
    void snap() { sDig = dDig; sWow1 = dWow1; sWow2 = dWow2; sFlut = dFlut; }
    void reset() { l.reset(); r.reset(); for (auto* b : {&lpl, &lpr, &hpl, &hpr, &bpl, &bpr, &opl, &opr}) b->reset();
        dig.reset(0); wow1.reset(0.25); wow2.reset(0.6); flut.reset(0.1); t = tgt; snap(); }
    void set(double ms, double repeats, double age) {
        const double a = clampd(age / 10, 0, 1);
        tgt = clampd(ms, 20, 1000) * 1e-3 * fs;
        const double flp = 6000 * std::pow(0.4, a), fhp = 90 + 50 * a, bump = 2.5 * a;
        lpl.lp1(flp, fs); lpr.lp1(flp, fs); hpl.hp1(fhp, fs); hpr.hp1(fhp, fs);
        bpl.peak(110, bump, 1.2, fs); bpr.peak(110, bump, 1.2, fs);
        const double fo = 11000 * std::pow(0.5, a); opl.lp2(fo, 0.707, fs); opr.lp2(fo, 0.707, fs);
        k = 0.93 * clampd(repeats / 10, 0, 1) / std::pow(10.0, bump / 20);   // the loop's peak gain stays under 1
        drive = 0.3 + 2.7 * a; rdrive = 1 / drive;                            // tape saturates; digital stays clean
        dDig = 0.35e-3 * fs * (1 - a); dWow1 = (0.10 + 0.85 * a) * 1e-3 * fs; dWow2 = 0.45 * a * 1e-3 * fs; dFlut = 0.05 * a * 1e-3 * fs;
    }
    inline void tick(double inL, double inR, double& oL, double& oR) {
        dig.step(); wow1.step(); wow2.step(); flut.step();
        t += aT * (tgt - t);   // a new time glides (the tape speeds up or slows down)
        sDig += aM * (dDig - sDig); sWow1 += aM * (dWow1 - sWow1); sWow2 += aM * (dWow2 - sWow2); sFlut += aM * (dFlut - sFlut);
        const double mod = sDig * dig.s + sWow1 * wow1.s + sWow2 * wow2.s + sFlut * flut.s;
        const double yl = l.tap(t + mod + 2), yr = r.tap(1.5 * t - mod + 2);
        const double fl = bpl.process(hpl.process(lpl.process(yr))), fr = bpr.process(hpr.process(lpr.process(yl)));   // ping-pong
        l.push(inL + k * rdrive * softSat(drive * fl));
        r.push(inR + k * rdrive * softSat(drive * fr));
        oL = opl.process(yl); oR = opr.process(yr);
    }
};

// Reverb: an 8-line feedback delay network (a Hadamard mix), long lines (61-138 ms), each slowly moved by its own phase of two
// LFOs so the tail swirls instead of ringing, high frequencies dying faster than the lows (one-pole absorbent filters, Jot's
// design; their decay is held under 5 s however long the tail), stereo in (the left input feeds the even lines through its own
// diffusers, the right the odd) and stereo out. Shimmer crossfades two of the lines toward an octave-up reading of
// themselves (two heads sweeping a 50 ms window, crossfaded so their gains sum to one), so octaves gather in the tail while the
// loop's gain stays below one. DSP chip in hardware; this is its program.
struct Reverb {
    static constexpr int NL = 8;
    DelayLine line[NL], preL, preR, ap[8]; double len[NL] = {}, g[NL] = {}, bd[NL] = {}, zd[NL] = {}, apd[8] = {};
    Biquad hpL, hpR; Rotor m1, m2, win; double fs = 48000, depth = 0, shim = 0, wph = 0, wlen = 2400, norm = 0.5;
    double sShim = 0, sNorm = 0.5, aG = 0.001;   // shimmer and the output scale, gliding (a Decay or Shimmer move jumped the tail)
    void snap() { sShim = shim; sNorm = norm; }
    static constexpr double kBase[NL] = {61.3, 68.9, 79.7, 89.9, 101.3, 111.7, 123.1, 137.9};
    void prepare(double s) {
        fs = s; wlen = 0.05 * fs;
        for (int i = 0; i < NL; ++i) { len[i] = kBase[i] * 1e-3 * fs; line[i].init((int)(len[i] + 0.002 * fs + wlen) + 8); }
        preL.init((int)(0.03 * fs) + 4); preR.init((int)(0.03 * fs) + 4);
        const double a[8] = {4.7, 6.1, 9.7, 13.9, 5.3, 7.3, 10.9, 15.1};
        for (int i = 0; i < 8; ++i) { apd[i] = std::round(a[i] * 1e-3 * fs); ap[i].init((int)apd[i] + 4); }
        hpL.hp1(120, fs); hpR.hp1(120, fs); m1.set(0.11, fs); m2.set(0.23, fs); win.set(fs / wlen, fs); aG = 1 - std::exp(-1 / (0.1 * fs));
        depth = 0.6e-3 * fs;
    }
    void reset() {
        for (auto& x : line) x.reset(); preL.reset(); preR.reset(); for (auto& x : ap) x.reset(); hpL.reset(); hpR.reset();
        for (double& z : zd) z = 0; m1.reset(0); m2.reset(0.37); win.reset(0); wph = 0; snap();
    }
    void set(double decayKnob, double shimmerKnob) {
        const double T60 = 1.6 * std::pow(25 / 1.6, clampd(decayKnob / 10, 0, 1));   // 1.6 .. 25 s
        const double alpha = std::min(0.55, 5.0 / T60);                               // high-frequency decay / low-frequency decay
        for (int i = 0; i < NL; ++i) {
            g[i] = std::pow(10.0, -3 * (len[i] / fs) / T60);
            // Jot's one-pole sets the decay at Nyquist; worked out at 48 kHz and its pole moved to the host's rate, so the
            // highs die at the same rate in Hz at every host rate (as computed at the host's own Nyquist, a 96 kHz tail was
            // 3 dB brighter at 8 kHz)
            bd[i] = std::pow(std::log(10.0) / 4 * std::log10(g[i]) * (1 - 1 / (alpha * alpha)), 48000.0 / fs);
        }
        shim = 0.35 * clampd(shimmerKnob / 10, 0, 1);
        // a long tail isn't much louder than a short one; the octaves take energy from the tail (the highs fade first), so
        // the output makes some of it up
        norm = 0.5 * std::pow(T60 / 3.0, -0.3) * (1 + 1.5 * shim);
    }
    inline void tick(double inL, double inR, double& oL, double& oR) {
        preL.push(hpL.process(inL)); preR.push(hpR.process(inR));
        double vl = preL.tapInt((int)(0.028 * fs)), vr = preR.tapInt((int)(0.028 * fs));
        for (int i = 0; i < 4; ++i) { const double dd = ap[i].tapInt((int)apd[i]), u = vl + 0.65 * dd; ap[i].push(u); vl = dd - 0.65 * u; }
        for (int i = 4; i < 8; ++i) { const double dd = ap[i].tapInt((int)apd[i]), u = vr + 0.65 * dd; ap[i].push(u); vr = dd - 0.65 * u; }
        m1.step(); m2.step();
        const double md[NL] = {m1.s, -m1.s, m1.c, -m1.c, m2.s, -m2.s, m2.c, -m2.c};
        double y[NL];
        for (int i = 0; i < NL; ++i) y[i] = line[i].tapLin(len[i] + depth * (1 + md[i]));
        sShim += aG * (shim - sShim); sNorm += aG * (norm - sNorm); if (shim == 0 && sShim < 1e-7) sShim = 0;
        if (sShim > 0) {   // octave-up heads on lines 0 and 1: delay sweeps from the window's length to 0 (read at twice the speed)
            win.step(); wph += 1 / wlen; if (wph >= 1) { wph -= 1; win.reset(0); }
            double p2 = wph + 0.5; if (p2 >= 1) p2 -= 1;
            const double w1 = 0.5 - 0.5 * win.c;   // sin^2(pi phase): zero where head 1 jumps; head 2 has the rest
            for (int i = 0; i < 2; ++i) {
                const double up = w1 * line[i].tapLin(len[i] + wlen * (1 - wph)) + (1 - w1) * line[i].tapLin(len[i] + wlen * (1 - p2));
                y[i] = (1 - sShim) * y[i] + sShim * up;
            }
        }
        for (int i = 0; i < NL; ++i) { zd[i] = g[i] * (1 - bd[i]) * y[i] + bd[i] * zd[i]; y[i] = zd[i]; }
        double h[NL]; for (int i = 0; i < NL; ++i) h[i] = y[i];
        for (int s = 1; s < NL; s <<= 1)
            for (int i = 0; i < NL; i += 2 * s)
                for (int j = i; j < i + s; ++j) { const double a = h[j], b = h[j + s]; h[j] = a + b; h[j + s] = a - b; }
        for (int i = 0; i < NL; ++i) line[i].push(h[i] * 0.35355339 + (i & 1 ? vr : vl));
        oL = sNorm * (y[0] + y[2] + y[4] + y[6]); oR = sNorm * (y[1] + y[3] + y[5] + y[7]);
    }
};

// ---------------------------------------------------------------- parameters
struct Params {
    double volume = 3, treble = 6, bass = 4, body = 3, cut = 3, master = 7, glass = 2, clip = 0;
    double drive = 0, fuzz = 0, level = 5; // the pedal in front: 0..10 (drive 0 = out), overdrive..fuzz blend, its output
    double chorus = 0, rate = 4, chorusFb = 0;          // chorus amount 0..10 (0 = off), rate 0..10, feedback 0..10
    double delayMix = 0, delayMs = 250, feedback = 4, age = 3;   // echo 0..10, ms, repeats 0..10, age 0 (digital) .. 10 (tape)
    double hallMix = 0, decay = 5, shimmer = 0;         // reverb 0..10, decay 0..10 (1.6 s .. 25 s), shimmer 0..10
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
    // the same, the junction solved from a table: with the source resistance fixed, the conducting gate's voltage above its
    // source is a function of (vth - vsrc) alone, so buildTable() tabulates the exact solve (jk::gateClampFast) once, as cubic
    // Hermite cells of 1/256 V on the exact values and slopes (dG/du = gr / (gr + ig'(G))), from the opening voltage to 16 V;
    // beyond it, the exact solve. The pedal's gates conduct for long stretches.
    static constexpr double kTh = 1.0 / 256, kTrh = 256, kTmax = 16;
    std::vector<std::array<double, 4>> ct;
    void buildTable() {
        const int n = (int)std::ceil((kTmax - vopen) * kTrh) + 1; std::vector<double> y(n + 1), m(n + 1); const double gr = 1 / rth;
        for (int i = 0; i <= n; ++i) { const double u = vopen + i * kTh, g = jk::gateClampFast(u, rth, 0, vopen); double di; jk::J201::igd(g, di); y[i] = g; m[i] = gr / (gr + di) * kTh; }
        ct.resize(n);
        for (int i = 0; i < n; ++i) ct[i] = {y[i], m[i], 3 * (y[i + 1] - y[i]) - 2 * m[i] - m[i + 1], 2 * (y[i] - y[i + 1]) + m[i] + m[i + 1]};
    }
    inline double clampTable(double u) const {   // the junction's voltage for u = vth - vsrc >= vopen
        const double p = (u - vopen) * kTrh; const int i = (int)p;
        if (i >= (int)ct.size()) return jk::gateClampFast(u, rth, 0, vopen);
        const double t = p - i; const auto& k = ct[(size_t)i]; return ((k[3] * t + k[2]) * t + k[1]) * t + k[0];
    }
    inline double tickTable(double vin, double vsrc) {
        const double veq = vin - vc - h * ic, vth = veq * aG + Vb * aB, u = vth - vsrc;
        const double vg = u >= vopen ? vsrc + clampTable(u) : vth;
        const double i = (veq - vg) * rreq;
        vc += h * (i + ic); ic = i;
        return vg;
    }
};

// ---------------------------------------------------------------- the pedal in front (Drive, Fuzz, Level)
// A J201 common-source stage with its source resistor unbypassed, DC-coupled into a J201 source follower, is memoryless: its
// output is a fixed function of its gate voltage. So each such stage is tabulated once from the exact solve (JfetKit's
// GainFollower: the follower's gate conduction loading the drain included), as cubic Hermite cells of 1/512 V on the exact
// values and slopes, with the stage's own source voltage beside it (the gate-conduction test needs it). The coupling
// capacitors, the gates' conduction through them and every filter around the tables run every sample.
struct StageTable {
    static constexpr double h = 1.0 / 512, rh = 512;
    double lo = -14, hi = 3; int NC = 0; bool src = true;
    // per cell, cubics in t: the follower's output (cy) and the stage's source voltage (cs, only where it has a source resistor);
    // float coefficients (each cell's own polynomial, so their rounding stays near 1e-7 of the swing), to keep the tables small
    std::vector<std::array<float, 4>> cy, cs;
    double rest = 0;                      // the output at the resting gate voltage (0, or the middle of a follower's range)
    // vdd, rd, rs: the gain stage (rs unbypassed; 0 = the source grounded); rf: the follower's source resistor; the gate-voltage
    // range [lo, hi]. Follower only (rd < 0): the table is the follower's source voltage against its gate.
    StageTable(double vdd, double rd, double rs, double rf, double vlo, double vhi) : lo(vlo), hi(vhi), NC((int)std::lround((vhi - vlo) * rh)), src(rd >= 0 && rs > 0) {
        jk::GainFollower gf; gf.a.Vdd = vdd; gf.a.Rd = rd; gf.a.Rs1 = 0; gf.a.Rs2 = rs > 0 ? rs : 1e-6; gf.a.Cs = 0; gf.Rf = rf;
        if (rd >= 0) { gf.prepare(384000); for (double v = 0; v > lo; v -= 0.05) gf.tick(v, 0, 0); }   // walk out from rest
        auto solve = [&](double vg, double& out, double& vs) {
            if (rd < 0) {   // a follower: vs = rf (id + ig)(vg - vs), falling in vs; bisection to adjacent doubles
                double a = -2 * vdd, b = 2 * vdd;
                for (int it = 0; it < 200; ++it) { const double c = 0.5 * (a + b); if (c <= a || c >= b) break;
                    if (rf * (jk::J201::id(vg - c, vdd - c) + jk::J201::ig(vg - c)) > c) a = c; else b = c; }
                out = 0.5 * (a + b); vs = 0; return;
            }
            for (int k = 0; k < 3; ++k) gf.tick(vg, 0, 0);   // warm from the neighbouring point; converged, it has no memory
            out = gf.vf; vs = gf.a.vs;
        };
        std::vector<double> y(NC + 1), m(NC + 1), s(NC + 1), ms(NC + 1);
        for (int i = 0; i <= NC; ++i) {
            const double v = lo + i * h, e = 1e-6; double o0, s0, o1, s1, o2, s2;
            solve(v - e, o1, s1); solve(v + e, o2, s2); solve(v, o0, s0);
            y[i] = o0; s[i] = s0; m[i] = (o2 - o1) / (2 * e) * h; ms[i] = (s2 - s1) / (2 * e) * h;
        }
        auto herm = [](double y0, double y1, double m0, double m1) { return std::array<float, 4>{(float)y0, (float)m0, (float)(3 * (y1 - y0) - 2 * m0 - m1), (float)(2 * (y0 - y1) + m0 + m1)}; };
        cy.resize(NC); if (src) cs.resize(NC);
        for (int i = 0; i < NC; ++i) { cy[i] = herm(y[i], y[i + 1], m[i], m[i + 1]); if (src) cs[i] = herm(s[i], s[i + 1], ms[i], ms[i + 1]); }
        double vs; rest = (*this)(rd < 0 ? 0.5 * (lo + hi) : 0, vs);
    }
    // cubic Hermite: from the cell's coefficients, 3 multiply-adds each (beyond the range: held at its ends)
    inline double operator()(double v, double& vs) const {
        double p = (v - lo) * rh; if (p < 0) p = 0; if (p > NC - 1e-9) p = NC - 1e-9;
        const int i = (int)p; const double t = p - i; const auto& k = cy[(size_t)i];
        if (src) { const auto& q = cs[(size_t)i]; vs = ((q[3] * t + q[2]) * t + q[1]) * t + q[0]; } else vs = 0;
        return ((k[3] * t + k[2]) * t + k[1]) * t + k[0];
    }
};

// a first-order filter (bilinear), three multiplies
struct OnePole {
    double b0 = 1, b1 = 0, a1 = 0, x1 = 0, y1 = 0;
    void lp(double f, double fs) { const double K = Biquad::prewarp(f, fs) / (2 * kPi * f), n = 1 + K; b0 = b1 = 1 / n; a1 = (1 - K) / n; }
    void hp(double f, double fs) { const double K = Biquad::prewarp(f, fs) / (2 * kPi * f), n = 1 + K; b0 = K / n; b1 = -K / n; a1 = (1 - K) / n; }
    void reset() { x1 = y1 = 0; }
    inline double process(double x) { const double y = b0 * x + b1 * x1 - a1 * y1; x1 = x; y1 = y; return y; }
};

// Signal path (hardware/README.md, "The pedal in front"; netlist hardware/spice/drive.cir, checked by verify_drive.py).
// All on a 9 V rail (a 78L09 from the amp's 24 V), every pot 100k or less:
//   input:  100n -> J201 follower (gate 1M to 4.5 V, source 10k) -> 1u -> Drive (100k, 6% log law, over 13k to ground, wiper)
//   first stage: wiper -> 10k -> 1n -> gate (1M to ground) -> J201 stage (15k drain, 470R source), its drain into two J201
//                followers (10k each), one for each of the two stages that follow, so neither loads the other
//     overdrive: 10k -> 3.3n -> gate (1M) -> the same stage + follower again -> 10k + 4.7n (3.1 kHz) -> J201 follower -> 1u
//     fuzz:      10k -> 1n -> gate (1M) -> J201 stage (15k drain, source grounded) + follower -> 10k + 6.8n (2.2 kHz)
//                -> J201 follower -> 1u
//   Fuzz: a 100k lin pot from the overdrive's output to the fuzz's, its wiper into a J201 follower: the blend.
//   Level: 100k log, to the amp's input. Drive at 0 (a relay) takes the pedal out of the path.
// The overdrive is two gentle stages in a row (about x10 each): square-law JFET bending, mostly even harmonics, and a 160 Hz
// coupling into the first that keeps the low strings from swamping the stages. The fuzz stage has its source grounded and its
// drain starved (2 V at rest on 9 V): it swings far up and hardly down, so it squares the wave unevenly, and a hard chord drives
// its gate into conduction, which charges its 10n coupling capacitor and shifts its bias, so it sags and sputters while a soft
// note stays round. Gate stoppers and small coupling capacitors keep that from blocking.
struct Pedal {
    static constexpr double kVdd = 9.0, kBias = 4.5;
    static const StageTable& buf() { static const StageTable t(kVdd, -1, 0, 10e3, -4.0, 13.0); return t; }
    static const StageTable& od() { static const StageTable t(kVdd, 15e3, 470, 10e3, -14.0, 3.0); return t; }
    static const StageTable& fz() { static const StageTable t(kVdd, 15e3, 0, 10e3, -14.0, 3.0); return t; }
    static const StageTable& outF() { static const StageTable t(kVdd, -1, 0, 10e3, -1.0, 10.0); return t; }   // the output followers
    CoupledGate gA, odB, fzB; OnePole inHP, odLP, fzLP, odDC, fzDC;
    double fs = 384000, a = 0.1, blend = 0, level = 0.1, sA = 0, sB = 0, sF = 0, bufRest = 0;
    double aT = 0.1, blendT = 0, levelT = 0.1, kS = 2.6e-4;   // the knobs' targets; a, blend and level glide to them (10 ms)
    bool odRun = false, fzRun = false;
    const StageTable *tBuf = &buf(), *tOd = &od(), *tFz = &fz(), *tOut = &outF();   // (no static-guard check per call)
    double* probe = nullptr;   // verification: the nodes hardware/verify/verify_drive.py compares
    void prepare(double s) {
        fs = s;
        for (auto* g : {&gA, &odB, &fzB}) { g->Rg = 1e6; g->Vb = 0; }
        gA.C = 1e-9; odB.C = 3.3e-9; fzB.C = 1e-9;
        odB.Rs = fzB.Rs = 10e3 + 800;   // the stopper and the follower's own output resistance
        for (auto* g : {&gA, &odB, &fzB}) g->build(fs);
        odB.buildTable(); fzB.buildTable();
        inHP.hp(1.6, fs);                                    // 1u into the Drive pot
        odLP.lp(1 / (2 * kPi * 10.8e3 * 4.7e-9), fs); fzLP.lp(1 / (2 * kPi * 10.8e3 * 6.8e-9), fs);
        odDC.hp(1.6, fs); fzDC.hp(1.6, fs);                  // 1u into the 100k blend pot
        double vs; bufRest = buf()(kBias, vs); kS = 1 - std::exp(-1 / (0.01 * fs));
        reset();
    }
    void reset() {
        for (auto* b : {&inHP, &odLP, &fzLP, &odDC, &fzDC}) b->reset();
        // the coupling capacitors charged to their resting voltages
        gA.reset();
        double vs; od()(0, vs); sA = vs; a = aT; blend = blendT; level = levelT; restOd(); restFz(); odRun = fzRun = false;
    }
    // a path switched in starts from rest: its coupling capacitor charged, its filters at their resting voltages
    void restOd() { double vs; odB.reset(); odB.vc = od().rest; od()(0, vs); sB = vs; odLP.x1 = odLP.y1 = od().rest; odDC.x1 = outF()(od().rest, vs); odDC.y1 = 0; }
    void restFz() { double vs; fzB.reset(); fzB.vc = od().rest; sF = 0; fzLP.x1 = fzLP.y1 = fz().rest; fzDC.x1 = outF()(fz().rest, vs); fzDC.y1 = 0; }
    void set(double driveKnob, double fuzzKnob, double levelKnob) {
        // Drive: input -> 100k (a 6% log law) -> 13k -> ground, the wiper between; its divide and its source resistance. With
        // 8.2k and a 10% law the pedal at its lowest was 3 dB under bypass; 13k puts it level with bypass (within 0.3 dB on a
        // guitar DI) and the 6% law keeps Drive 5 and up where they were (the same divide within 0.1 dB from 5 to 10). The
        // lower half of the knob is a push (3 dB from 0 to 5), the upper half the overdrive (16 dB)
        const double x = clampd(driveKnob / 10, 0, 1), t = x <= 0.5 ? 0.12 * x : 0.06 + 1.88 * (x - 0.5);
        const double rt = 100e3 * (1 - t), rb = 13e3 + 100e3 * t;
        aT = rb / (rt + rb); gA.Rs = rt * rb / (rt + rb) + 10e3; gA.constants(); gA.ct.clear();   // (its source resistance moves with Drive: no table, the exact solve)
        blendT = clampd(fuzzKnob / 10, 0, 1); levelT = taperA(clampd(levelKnob / 10, 0, 1));
    }
    inline double tick(double x) {   // guitar volts in, volts to the amp's input
        double vs;
        a += kS * (aT - a); blend += kS * (blendT - blend); level += kS * (levelT - level);
        const double b = inHP.process((*tBuf)(kBias + x, vs) - bufRest);
        const double g1 = gA.tickTable(a * b, sA), y1 = (*tOd)(g1, sA);
        double o = 0, f = 0, lo = 0, lf = 0, g2o = 0, g2f = 0;
        double z;
        // a path whose share of the blend is nil (Fuzz at 0 or 10) is not computed: its followers keep it from loading the other
        const bool useOd = blend < 0.995 || blendT < 0.995, useFz = blend > 0.005 || blendT > 0.005;
        if (useOd && !odRun) restOd(); if (useFz && !fzRun) restFz(); odRun = useOd; fzRun = useFz;
        if (useOd) { g2o = odB.tickTable(y1, sB); lo = odLP.process((*tOd)(g2o, sB)); o = odDC.process((*tOut)(lo, z)); }
        if (useFz) { g2f = fzB.tickTable(y1, sF); lf = fzLP.process((*tFz)(g2f, sF)); f = fzDC.process((*tOut)(lf, z)); }
        const double out = level * ((1 - blend) * o + blend * f);
        if (probe) { probe[0] = y1; probe[1] = lo; probe[2] = lf; probe[3] = out; probe[4] = g1; probe[5] = g2o; probe[6] = g2f; }
        return out;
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
        aaup.set(std::min(19000.0, 0.45 * fs), FSI); aadn.set(std::min(19000.0, 0.45 * fs), FSI);   // (under the host's Nyquist at 22.05 or 32 kHz)
        aSm = 1 - std::exp(-1 / (0.005 * fs));
        swA = 1 - std::pow(0.7, 48000 / fs); swR = 1 - std::pow(0.998, 48000 / fs); swS = 1 - std::pow(0.9995, 48000 / fs); swOff = 1 / (0.02 * fs);
        v1.Vdd = 24; v1.Rd = 22e3; v1.Rs1 = 0; v1.Rs2 = 100; v1.Cs = 470e-6;
        tb.a.Vdd = 24; tb.a.Rd = 82e3; tb.a.Rs1 = 0; tb.a.Rs2 = 3300; tb.a.Cs = 10e-6; tb.Rf = 100e3;
        pi.Vp = 24; pi.Rd = 47e3; pi.Rs = 47; pi.Rt = 47e3;
        pp.Vp = 24; pp.Rd = 4.7e3; pp.Rs = 1000; pp.Rt = 6.8e3;
        for (auto* g : {&ga, &gb}) { g->Rs = 4.7e3; g->C = 0.39e-6; g->Rg = 100e3; g->Vb = kPpBias; g->build(FSI); }
        chorus.prepare(fs); echo.prepare(fs); reverb.prepare(fs); pedal.prepare(FSI);
        mixHP.hp1(3, FSI);
        padOpen = jk::J201::openBelow(kPadR);
        clipCA = 1 / (2 * kClipCf * FSI); clipIn.hp(1 / (2 * kPi * (39e3 + 4.7e3) * 1e-6), FSI);
        clipLeds.set(kClipRs, ledIsU, ledNvtU, ledIsD, ledNvtD);
        limiter.set(2 * pp.Rd + kLimR, jk::J201::Is, kLimN * jk::VT, jk::J201::Is, kLimN * jk::VT);
        reset(); update(p, true);
    }
    void reset() {
        aaup.reset(); aadn.reset();
        v1.prepare(FSI); tb.prepare(FSI); pi.settle(kPiBias); pp.settle(kPpBias);
        clipVc = clipFb = 0; clipIn.reset(); clipLeds.reset(); limiter.reset();
        for (auto* g : {&ga, &gb}) g->reset();
        stack.reset(); spk.reset(); vol.reset(); fbN.reset();
        for (auto* b : {&cab0, &cab1, &cab2, &cab3, &cab4, &cab5, &cab6, &cutA, &cutB, &mixHP, &otHP, &otLP}) b->reset();
        vfb = 0; vSag = 24; iSense = 0; sagRun = sagOn;
        chorus.reset(); echo.reset(); reverb.reset(); pedal.reset();
        swEnvF = swEnvS = 0; swGain = 1; swArmed = true; swClosing = false;
    }
    void setParams(const Params& np) { if (!(np == p)) update(np, false); }
    const Params& params() const { return p; }

    // mono in, stereo out
    void process(const float* in, float* outL, float* outR, int n) {
        for (int i = 0; i < n; ++i) { double l, r; tick(in[i], l, r); outL[i] = (float)l; outR[i] = (float)r; }
    }

    inline void tick(double x, double& oL, double& oR) {
        const double xin = x * p.inputVolts;
        masS += aSm * (masA - masS);
        double ydec = 0;
        for (int k = 0; k < OS; ++k) {
            double u = aaup.process(k == 0 ? xin * OS : 0.0);
            RND_LAP(UP);
            if (pedalOn) u = pedal.tick(u);   // the pedal in front, at the amp's inner rate (it clips)
            RND_LAP(PEDAL);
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
        // swell: an onset restarts a slow fade-in (an envelope follower opening a JFET attenuator). The follower always runs
        // (in hardware it is always powered), so turning Swell up mid-note sees no false onset; an onset closes the
        // attenuator over 2 ms (not at once, which clicked on the last note's tail) and then the fade-in opens it again.
        {
            const double ax = std::abs(x);
            swEnvF += (ax > swEnvF ? swA : swR) * (ax - swEnvF);   // 58 us attack, 10 ms release (per-sample 0.3 and 0.002 at 48 kHz, held in time at every rate)
            swEnvS += swS * (ax - swEnvS);                          // 42 ms
            if (swellOn) {
                if (swArmed && swEnvF > 0.004 && swEnvF > 2.2 * swEnvS + 0.002) { swClosing = true; swArmed = false; }
                if (!swArmed && swEnvF < 1.3 * swEnvS) swArmed = true;
                if (swClosing) { swGain -= swClose; if (swGain <= 0) { swGain = 0; swClosing = false; } }
                else swGain = std::min(1.0, swGain + swStep);
                a *= swGain * swGain * (3 - 2 * swGain);
            } else {   // switched out: the attenuator opens over 20 ms, not at once
                swClosing = false; swArmed = true;
                if (swGain < 1) { swGain = std::min(1.0, swGain + swOff); a *= swGain * swGain * (3 - 2 * swGain); }
            }
        }
        // the air, in stereo from here: chorus -> echo -> reverb, each adding to the dry
        double L = a, R = a;
        if (chorusOn) chorus.tick(a, a, L, R);
        // the mixes and the output level glide (5 ms): a mix turned to 0 fades the effect's tail out, then it stops running
        sEcho += aSm * (echoMix - sEcho); sRev += aSm * (revMix - sRev); sOut += aSm * (gOut - sOut);
        if (echoMix == 0 && sEcho < 1e-4) sEcho = 0;
        if (revMix == 0 && sRev < 1e-4) sRev = 0;
        if (sEcho > 0) { double dl, dr; echo.tick(L, R, dl, dr); L += sEcho * dl; R += sEcho * dr; }
        if (sRev > 0) { double hl, hr; reverb.tick(L, R, hl, hr); L += sRev * hl; R += sRev * hr; }
        oL = L * sOut; oR = R * sOut;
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
    double spkNorm = 1, gAmp = 1, gOut = 1, vfb = 0, masA = 0.5, masS = 0.5; bool fbOn = false, clipOn = false;   // masS: Master, gliding (5 ms)
    // the Clip stage: its input coupling (1u into 39k + 4.7k), the drive stage's dt / 2 Cf, its coefficients at the pot's
    // setting, the feedback capacitor's voltage and the last inverting-input voltage
    OnePole clipIn; double clipCA = 0, clipA = 0, clipB = 0, clipLin = 1, clipSat = 1, clipVc = 0, clipFb = 0;
    static inline const double ledIsU = 1e-3 / std::exp(2.75 / 0.13), ledIsD = 1e-3 / std::exp(2.15 / 0.12);   // 1 mA at 2.75 V one way, 2.15 V the other
    // the fast path's precomputed pieces: the gate clamps' opening tests, the LED string and the limiter at their resistances
    double padOpen = 1, volOpen = 1, volRZi = 0; jk::DiodeString clipLeds, limiter;
    // Sag: the power pair's own 24 V rail (an LM317) droops as the power amp draws current, and recovers
    bool sagOn = false, sagRun = false; double gSag = 0, vSag = 24, iSense = 0, aSense = 0;
    double* probe = nullptr;   // verification: the engine writes its internal nodes here
    static constexpr double ledNvtU = 0.13, ledNvtD = 0.12;   // red LED + 2 x 1N4007 one way, red LED + 1 x 1N4007 the other
    // CLIP (v2.2): the follower -> TL072 buffer -> 1u -> 39k / 4.7k (x 0.1076) -> an OPA2134 non-inverting drive stage, gain
    // 1 + (4.7k + Clip 100k audio) / 4.7k, 2 to 23, 1n across the feedback resistance (the added drive falls back above
    // 1.5 kHz at full Clip, 34 kHz at the bottom) -> 4.7k -> node K: the LED strings to ground -> the makeup, the other half
    // of the OPA2134, x (1 + 36.5k / 10k) = 4.65, which undoes 0.1076 x 2: unity just above 0, where the LEDs only touch the
    // loudest peaks at full Volume. Turning Clip up drives the LEDs harder while the makeup holds their output where the stack
    // already saw it, so Clip adds saturation and compression at every Volume, not loudness. The op-amps run on +/-15 V
    // (+/-13.5 V of swing). A switch on the pot bypasses the stage at 0 (the buffer drives the stack directly).
    static constexpr double kClipDiv = 4.7e3 / (39e3 + 4.7e3), kClipRg = 4.7e3, kClipRf0 = 4.7e3, kClipPot = 100e3, kClipCf = 1e-9;
    static constexpr double kClipRs = 4.7e3, kClipMake = 1 + 36.5e3 / 10e3, kSwing = 13.5;
    // effects
    Chorus chorus; Echo echo; Reverb reverb; Pedal pedal;
    bool chorusOn = false, swellOn = false, pedalOn = false; double echoMix = 0, revMix = 0, sEcho = 0, sRev = 0, sOut = 1, aSm = 0.004;
    double swA = 0.3, swR = 0.002, swS = 0.0005, swOff = 0.001;
    double swEnvF = 0, swEnvS = 0, swGain = 1, swStep = 0, swClose = 0.01; bool swArmed = true, swClosing = false;

    // amps of LM3886 output current per unit of the speaker network's port current (model volts -> speaker volts / ohms)
    static constexpr double kAmpA = 3.125 * (70 + 8.0) / 8.0 / 70 * kLM;
    // SAG (v2.2): the supply's source impedance, put back. The power pair runs on its own 24 V rail, an LM317 (from the +35 V
    // rail) set by R1 249R (out to adjust) and R2 4.53k (adjust to ground) with 1u across R2: R1 carries a fixed 5 mA, so
    // the adjust node is just R2 || 1u (4.5 ms). The current drive's 0.1R sense resistor -> a precision full-wave rectifier
    // x50 (5 V per amp of the power amp's output current) -> an ideal diode (TL072) into 1u through 2.2k (the droop: 2.2 ms),
    // bled by 100k (the recovery: 0.1 s) -> the Sag pot (100k lin, a divider) -> a V-to-I converter (TL072 + BC550, 1k
    // emitter; its input clamped at 1.2 V by an LM385-1.2) that sinks current from the adjust node. So the rail droops by
    // 4.53k x the sink current, at most 5.4 V: the load current times an emulated source resistance (23 ohm at Sag 10, at the
    // peak of the current), as a valve amp's supply sags under its output stage. It droops within milliseconds of
    // a hard attack, stays down while the playing loads it and recovers as the notes decay. Nothing else moves it: no
    // term for overdrive, no slower stage.
    // The rail feeds the pair's drains and its bias: 100k from the rail and 95k from -15 V into a TL072 follower, 4.0 V at
    // 24 V and 0.49 V per volt of droop, which sets both gate leaks and the reference of the two buffers that drive the gates
    // (so the gates follow the bias at once). As the rail sinks, the pair's tail current sinks faster than the rail, so its
    // swing shrinks: hard picking breaks up earlier and squeezes, soft picking barely draws on the supply and stays as it
    // was. Sag 0 switches the converter off; once the rail is back at 24 V the circuit is out (the bias exactly 4 V).
    static constexpr double kSagR2 = 4.53e3, kSagC = 1e-6, kSagVmax = 1.2, kSagRect = 5.0, kSagRA = 2.2e3, kSagRR = 100e3, kSagCE = 1e-6, kSagRE = 1000;
    static constexpr double kBiasS = 95e3 / (100e3 + 95e3), kBiasN = 100e3 / (100e3 + 95e3) * 15;   // rail x 95k / 195k - 15 V x 100k / 195k   // rail x 95k / 195k - 15 V x 100k / 195k
    // the Sag pot's wiper (100k lin, a divider), as a fraction of the top
    static double sagLaw(double x) { return clampd(x, 0, 1); }
    inline void sagStep(double iOut) {
        const double dt = 1 / FSI, v = kSagRect * std::abs(iOut);
        iSense += dt / kSagCE * ((v > iSense ? (v - iSense) / kSagRA : 0.0) - iSense / kSagRR);   // iSense: the hold capacitor's voltage
        const double isink = std::min(gSag * iSense, kSagVmax) / kSagRE;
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
        double x = f;
        if (clipOn) x = clipStage(f);
        if (probe) { probe[0] = v1.vd; probe[1] = tb.vf; probe[2] = x; }
        RND_LAP(CLIP);
        // tone stack (Body is its mid resistor), Master, then the phase inverter with the Glass feedback at its second gate
        const double st = stack.process(x);
        if (probe) probe[3] = st;
        const double vg = mixHP.process(st * masS * kMix);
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
            const double vb = vSag * kBiasS - kBiasN, off = vb - kPpBias;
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

    // Clip: the drive stage (non-inverting, rail-limited), 4.7k, the LED strings (node K), the makeup. Returns the stack's input.
    // The drive stage: vc, the voltage across its feedback (Rf || Cf), obeys Cf vc' = fb / Rg - vc / Rf, fb its inverting
    // input; linear, fb is its input and the output is input + vc; at a rail the output is the rail and fb = rail - vc.
    // Trapezoidal, exact in either case (the case is the one whose output is consistent).
    inline double clipStage(double f) {
        const double y = kClipDiv * clipIn.process(f);
        const double base = clipVc * (1 - clipA) + clipB * clipFb;
        double vc = (base + clipB * y) * clipLin, out = y + vc, fb = y;
        if (out > kSwing || out < -kSwing) { out = out > 0 ? kSwing : -kSwing; vc = (base + clipB * out) * clipSat; fb = out - vc; }
        clipVc = vc; clipFb = fb;
#if RND_REFERENCE
        const double i = jk::diodeString(out, kClipRs, ledIsU, ledNvtU, ledIsD, ledNvtD);
#else
        const double i = clipLeds(out);
#endif
        return clampd(kClipMake * (out - i * kClipRs), -kSwing, kSwing);
    }

    inline double cab(double x) { if (!p.cabOn) return x; return cab6.process(cab5.process(cab4.process(cab3.process(cab2.process(cab1.process(cab0.process(x))))))); }
    // 2x12 open back with Alnico Blues and a close mic, fitted (least squares, 1/6 octave, 90 Hz - 9 kHz) at the centre
    // setting to the average of captures of an AC30, a JC-120 and an Orange clean playing the same DI (each family weighted
    // equally): 1.3 dB rms. v2.2 leans it a quarter of the way further toward the Orange captures (tools/fit/fusion_fit.py lean:
    // the same filters refitted, held near the old ones): at the same loudness, lows -0.2 dB, low mids -0.4, presence +0.8
    // to +1.3, air (6-20 kHz) +1.5 to +2.3 dB; its distance from the Orange captures falls from 3.4 to 2.7 dB rms. HP2 (f, Q), four peaks (f, dB, Q),
    // two LP2 (f, Q)
    static constexpr double kCab[18] = {186.1588, 1.8409, 865.8219, 8.4619, 0.4526, 1107.9103, -8.3153, 3.8938, 5603.6407, 12.1493, 2.0287, 1694.2814, -9.8109, 2.1550, 1918.0655, 1.6878, 3841.1838, 2.4192};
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
            // Clip: the drive stage's feedback resistance (4.7k + the 100k audio pot) sets its coefficients; switched in above 0
            // (from rest: its feedback capacitor discharged)
            const bool wasClip = clipOn; clipOn = p.clip >= 0.05;
            if (clipOn && !wasClip) { clipVc = clipFb = 0; clipIn.reset(); clipLeds.reset(); }
            { const double rf = kClipRf0 + kClipPot * taperA(clampd(p.clip / 10, 0, 1));
              clipA = clipCA / rf; clipB = clipCA / kClipRg; clipLin = 1 / (1 + clipA); clipSat = 1 / (1 + clipA + clipB); }
            // Top Boost stack, scaled: buffer -> 100R -> 500p -> treble 100k log; treble end B -> bass 100k log -> gnd;
            // end B -> 220n -> M -> 220n -> bass wiper; bass wiper -> Body (330R + 10k audio) -> gnd; M -> 10k -> in; load 40k.
            // End B reaches the bass pot's top through 33k (2.2): without it, at full Bass end B was shorted through the bass pot
            // to the wiper and Body to ground, and the lows fell by 17 dB between Bass 9 and 10
            const double tt = clampd(taperA(clampd(p.treble / 10, 0.002, 0.998)), 0.001, 0.999), bb = clampd(taperA(clampd(p.bass / 10, 0.002, 0.998)), 0.001, 0.999);
            const double rBody = 330 + 10e3 * taperA(clampd(p.body / 10, 0, 1));
            stack.clear(); stack.rs = 100;
            stack.C(0, 1, 500e-12);
            stack.R(1, 5, 100e3 * (1 - tt));
            stack.R(5, 2, 100e3 * tt);
            stack.R(2, 4, 100e3 * (1 - bb) + 33e3);   // (2.2: 33k in series with the bass pot's top, so at full Bass the treble pot's bottom is not shorted to Body)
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
        sagOn = p.sag >= 0.05; gSag = sagOn ? sagLaw(clampd(p.sag / 10, 0, 1)) : 0; if (sagOn) sagRun = true;
        // an effect switched in starts from rest (no stale tail from the last time it was on)
        const bool wasPedal = pedalOn, wasChorus = chorusOn, wasEcho = echoMix > 0 || sEcho > 0, wasRev = revMix > 0 || sRev > 0;
        pedalOn = p.drive >= 0.05; pedal.set(p.drive, p.fuzz, p.level);   // Drive 0: the relay takes the pedal out
        chorusOn = p.chorus >= 0.05; chorus.set(p.chorus, p.rate, p.chorusFb);
        echoMix = p.delayMix >= 0.05 ? p.delayMix / 10 * 0.8 : 0; echo.set(p.delayMs, p.feedback, p.age);
        if (force) echo.t = echo.tgt;   // (prepare: at the host's rate from the start, no glide)
        revMix = p.hallMix >= 0.05 ? p.hallMix / 10 * 0.9 : 0; reverb.set(p.decay, p.shimmer);
        if (!force) {
            if (pedalOn && !wasPedal) pedal.reset();
            if (chorusOn && !wasChorus) chorus.reset();
            if (echoMix > 0 && !wasEcho) echo.reset();
            if (revMix > 0 && !wasRev) reverb.reset();
        } else { echo.snap(); reverb.snap(); sEcho = echoMix; sRev = revMix; sOut = std::pow(10.0, p.trimDb / 20); masS = clampd(taperMaster(p.master / 10), 0.001, 1);
        }
        swellOn = p.swell > 0.05;
        swStep = swellOn ? 1.0 / (0.16 * p.swell * fs) : 1; swClose = 1.0 / (0.002 * fs);
        gOut = std::pow(10.0, p.trimDb / 20);
        gAmp = kOut / kLM;
    }
    double kOut = 0.001508 * 0.9226 * 3.96 * 1.02684;   // level-matched to v2.0 (and so to the valve design) at the centre setting; x1.0268 (+0.23 dB) for the v2.2 cab
};

} // namespace rnd
