// Rindu ("longing", in Indonesian): one clean amp that carries what Casey loves in three amps (the chime of a Top Boost, the
// glass of a Jazz Chorus, the warmth of an Orange clean) along continuous knobs, plus a bucket-brigade chorus, two echoes and
// a long hall. The amp is a buildable solid-state circuit: J201 JFET stages, each translated from a valve stage by matching
// its transfer curve in SPICE (hardware/spice), a J201 long-tailed pair, a J201 pair standing in for four EL84s, and an
// LM3886 class AB power amp in current drive. This header simulates that netlist (JfetKit: the vendor J201 model, solved
// every sample). Signals are in volts. Header-only C++20. SPDX-License-Identifier: AGPL-3.0-or-later
#pragma once
#include <cmath>
#include <vector>
#include <array>
#include <algorithm>
#include "JfetKit.h"

namespace rnd {

constexpr double kPi = 3.14159265358979323846;
inline double clampd(double x, double lo, double hi) { return x < lo ? lo : (x > hi ? hi : x); }
inline double taperA(double x) { return x <= 0.5 ? 0.2 * x : 0.1 + 1.8 * (x - 0.5); }   // 10% log pot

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
        // for a tail voltage each side's current is a monotone 1-D solve, and the tail balance falls as the tail rises
        auto side = [&](double g, double t, double& ii) {
            ii = jk::solve1([&](double i) { const double s = t + Rs * i; return jk::J201::id(g - s, Vp - Rd * i - s) - i; }, 0.0, Vp / Rd, ii, 1e-14, 1e-11);
            return ii;
        };
        vt = jk::solve1([&](double t) { return side(g1, t, i1) + side(g2, t, i2) - t / Rt; }, 0.0, Vp, vt, 1e-10, 1e-6);
        side(g1, vt, i1); side(g2, vt, i2);
    }
    void settle(double vb) { vt = vb + 0.4; i1 = i2 = 0.5 * vt / Rt; for (int k = 0; k < 6; ++k) solve(vb, vb); q1 = d1(); q2 = d2(); }
};

// a gate fed through a coupling capacitor from a low-impedance source (an op-amp output through Rs), leaked by Rg to a bias
// voltage; the gate junction conducts once it is forward-biased against its own source (the J201 vendor diode)
struct CoupledGate {
    double Rs = 4.7e3, C = 0.39e-6, Rg = 100e3, Vb = 4, h = 0, vc = 0, ic = 0;
    void build(double fs) { h = 1 / (2 * C * fs); }
    void reset() { vc = ic = 0; }
    inline double tick(double vin, double vsrc) {
        const double veq = vin - vc - h * ic, req = Rs + h;
        const double vth = (veq * Rg + Vb * req) / (req + Rg), rth = req * Rg / (req + Rg);
        const double vg = jk::gateClamp(vth, rth, vsrc);
        const double i = (veq - vg) / req;
        vc += h * (i + ic); ic = i;
        return vg;
    }
};

// ---------------------------------------------------------------- the amp
// Signal path (hardware/README.md has the schematic and parts list). Every pot is 100k or less, so a production run can
// recall presets with digital pots; networks whose valve-era values were higher are scaled (R / 10, C x 10).
//   input pad (0.168) -> J201 V1 (22k / 100R || 470u, 24 V)  [the Brilliant channel's first triode, 0.92% shape match]
//   -> buffer -> 5.1k -> 5n -> Volume 47k log (1n across its top)                       [500p into 470k log, scaled]
//   -> J201 Top Boost stage (82k / 3.3k || 10u) DC-coupled into a J201 follower (100k)  [gain triode + cathode follower]
//   -> TL072 buffer -> 1u -> 22k -> CLIP: red LEDs (2 one way, 1 the other) + Clip 100k rev-log to ground, switched out at 0
//      (a J201 follower alone can't sink the LED current: it only pulls down through its 100k)
//   -> buffer -> treble/bass stack (Body = its mid resistor: 330R + 10k audio) -> Master 100k log -> 0.395 divider
//   -> J201 long-tailed pair (47k drains, 47R per side, 47k tail, gates at 4 V)   [the AC30 phase inverter, 0.68%]
//   -> TL072 x1.64 each side -> 22k -> CUT (100k pot + 16.9n between the sides)
//   -> 4.7k -> 0.39u -> J201 pair (4.7k drains, 1k per side, 6.8k tail, gates at 4 V; 100k leaks), with a limiter across
//      its drains (4 J201 gate junctions each way through 4.7k): a straight middle and a soft knee  [four EL84s, 0.80%]
//   -> LM3886 (one per speaker), current drive with a 70-ohm-equivalent output impedance, +/-35 V rails
//   GLASS: speaker -> 91k + 1M rev-audio -> 4.7k || 10n -> the phase inverter's second gate (global feedback)
class Engine {
public:
    void prepare(double sampleRate) {
        fs = sampleRate; FSI = fs * OS;
        aaup.set(19000, FSI); aadn.set(19000, FSI);
        v1.Vdd = 24; v1.Rd = 22e3; v1.Rs1 = 0; v1.Rs2 = 100; v1.Cs = 470e-6;
        tb.a.Vdd = 24; tb.a.Rd = 82e3; tb.a.Rs1 = 0; tb.a.Rs2 = 3300; tb.a.Cs = 10e-6; tb.Rf = 100e3;
        pi.Vp = 24; pi.Rd = 47e3; pi.Rs = 47; pi.Rt = 47e3;
        pp.Vp = 24; pp.Rd = 4.7e3; pp.Rs = 1000; pp.Rt = 6.8e3;
        for (auto* g : {&ga, &gb}) { g->Rs = 4.7e3; g->C = 0.39e-6; g->Rg = 100e3; g->Vb = kPpBias; g->build(FSI); }
        chorus.prepare(fs); delay.prepare(fs); hall.prepare(fs);
        mixHP.hp1(3, FSI);
        reset(); update(p, true);
    }
    void reset() {
        aaup.reset(); aadn.reset();
        v1.prepare(FSI); tb.prepare(FSI); pi.settle(kPiBias); pp.settle(kPpBias);
        vcClip = iClip = 0; hClip = 1 / (2 * 1e-6 * FSI);
        for (auto* g : {&ga, &gb}) g->reset();
        stack.reset(); spk.reset(); vol.reset(); fbN.reset();
        for (auto* b : {&cab0, &cab1, &cab2, &cab3, &cab4, &cab5, &cab6, &cutA, &cutB, &mixHP, &otHP, &otLP}) b->reset();
        vfb = 0;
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
            const double y = aadn.process(amp(u));
            if (k == 0) ydec = y;
        }
        double a = ydec * gAmp;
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
    }

private:
#ifndef RND_OS
#define RND_OS 8
#endif
    static constexpr int OS = RND_OS;
    // level translation between stages, from the SPICE transfer-curve matches (hardware/spice/*.json)
    static constexpr double kPad = 0.175 * 1e6 / 1.068e6;   // the input pad: J201 gate volts per guitar volt (0.168 matched, +0.37 dB for V1's small-signal gain)
    static constexpr double kPadR = 82e3;                   // its Thevenin resistance
    static constexpr double kVolBuf = 1.066;                // V1 drain -> Top Boost gate level (0.083 x 11.9, +0.67 dB for the stage's small-signal gain)
    static constexpr double kMix = 0.3946;                  // stack -> pair gate divider (0.0756 x 0.45 x 11.6)
    static constexpr double kLtpA = 0.0756;                 // phase inverter: J201 gate volts per valve-grid volt
    static constexpr double kGainPP = 2.137;                // TL072 between the pairs (0.0674 x 27.5, +1.24 dB for the phase inverter's small-signal gain)
    static constexpr double kPP = -242.5;                   // power stage: valve-primary volts per volt across the limiter
    static constexpr double kLimN = 4, kLimR = 4.7e3;      // the limiter: 4 J201 gate junctions each way, through 4.7k
    static constexpr double kPiBias = 4.0, kPpBias = 4.0;
    static constexpr double kRail = 32.0 / 3.125;           // LM3886 swing (+/-32 V at the speaker) in this model's units
    Params p;
    double fs = 48000, FSI = 384000;
    rnd::Butter8 aaup, aadn;
    jk::CSStage v1; jk::GainFollower tb; JPair pi, pp; CoupledGate ga, gb;
    jk::Network<3> vol; jk::Network<6> stack; jk::Network<3> spk; jk::Network<2> fbN;
    Biquad cutA, cutB, mixHP, otHP, otLP, cab0, cab1, cab2, cab3, cab4, cab5, cab6;
    double spkNorm = 1, gAmp = 1, gOut = 1, vfb = 0, masA = 0.5, rClip = 1e9; bool fbOn = false, clipOn = false;
    double ledIsU = 0, ledIsD = 0, hClip = 0, vcClip = 0, iClip = 0;
    double* probe = nullptr;   // verification: the engine writes its internal nodes here
    static constexpr double ledNvtU = 0.13, ledNvtD = 0.12;   // red LED + 2 x 1N4007 one way, red LED + 1 x 1N4007 the other
    // effects
    BBDChorus chorus; DualDelay delay; Hall hall;
    bool chorusOn = false, swellOn = false; double chRate = 0.5, chDepth = 1.5, delayMix = 0, fbk = 0, hallMix = 0;
    double swEnvF = 0, swEnvS = 0, swGain = 1, swStep = 0; bool swArmed = true;

    static inline double rail(double x, double lim) { return x / std::pow(1 + std::pow(std::abs(x) / lim, 8), 1.0 / 8); }

    inline double amp(double vin) {
        // input pad into V1 (its gate conducts only if pushed past its source)
        const double g1 = jk::gateClamp(vin * kPad, kPadR, v1.vs);
        const double d1 = v1.tick(g1, 0, 0) - v1.vd0;                    // drain into the buffer's high-impedance input
        // Volume, then the Top Boost stage and its follower; the wiper drives the gate (conducting when overdriven)
        const double vb = d1 * kVolBuf, wOpen = vol.injV(vb);
        const double gw = jk::gateClamp(wOpen, vol.Zi, tb.a.vs);          // its gate current loads the network (blocking)
        vol.process(vb, -(wOpen - gw) / vol.Zi);
        const double f = tb.tick(gw, 0, 0) - tb.vf0;
        // Clip: the LED string pulls the node toward its knee
        double x = f - vcClip;
        if (clipOn) {   // TL072 buffer -> 1u -> 22k -> X -> pot + LED string; the capacitor charges as the LEDs rectify
            const double voc = f - vcClip - hClip * iClip, rt = hClip + 22e3 + rClip;
            const double i = jk::diodeString(voc, rt, ledIsU, ledNvtU, ledIsD, ledNvtD);
            vcClip += hClip * (iClip + i); iClip = i;
            x = f - vcClip - i * 22e3;
        }
        if (probe) { probe[0] = v1.vd; probe[1] = tb.vf; probe[2] = x; }
        // tone stack (Body is its mid resistor), Master, then the phase inverter with the Glass feedback at its second gate
        const double st = stack.process(x);
        if (probe) probe[3] = st;
        const double vg = mixHP.process(st * masA * kMix);
        pi.solve(kPiBias + vg, kPiBias - kLtpA * vfb);
        if (probe) { probe[4] = pi.d1(); probe[5] = pi.d2(); }
        const double oa = cutA.process((pi.d1() - pi.q1) * kGainPP), ob = cutB.process((pi.d2() - pi.q2) * kGainPP);
        // the J201 pair in place of the EL84s, its gates coupled and conducting like the valves' grids
        const double gA = ga.tick(oa, pp.s1()), gB = gb.tick(ob, pp.s2());
        pp.solve(gA, gB);
        // the limiter across the drains (the pair's drains are current sources into their 4.7k loads: Thevenin 2 Rd)
        const double vo = (pp.d1() - pp.d2()) - (pp.q1 - pp.q2), rth = 2 * pp.Rd;
        const double vl = vo - jk::diodeString(vo, rth + kLimR, jk::J201::Is, kLimN * jk::VT, jk::J201::Is, kLimN * jk::VT) * rth;
        const double vprim = kPP * vl;
        if (probe) probe[6] = vl;
        // LM3886 in current drive: the speaker's own impedance shapes the response; the rails set the ceiling
        const double vs = rail(spk.process(otLP.process(otHP.process(vprim))) * spkNorm, kRail);
        vfb = fbOn ? fbN.process(vs) : 0;
        return cab(vs);
    }

    inline double cab(double x) { if (!p.cabOn) return x; return cab6.process(cab5.process(cab4.process(cab3.process(cab2.process(cab1.process(cab0.process(x))))))); }
    // 2x12 open back with Alnico Blues and a close mic, fitted (least squares, 1/6 octave, 90 Hz - 9 kHz) at the centre
    // setting to the average of captures of an AC30, a JC-120 and an Orange clean playing the same DI (each family weighted
    // equally): 1.3 dB rms. HP2 (f, Q), four peaks (f, dB, Q), two LP2 (f, Q)
    static constexpr double kCab[18] = {184.0982, 1.6024, 899.9862, 7.6785, 0.3000, 1126.8211, -8.9982, 4.0000, 5558.4514, 12.9129, 2.1364, 1660.7148, -11.9755, 2.7108, 1715.0519, 1.6549, 3779.9146, 2.5000};
    void setCab(const double* c) {
        cab0.hp2(c[0], c[1], FSI); cab1.peak(c[2], c[3], c[4], FSI); cab2.peak(c[5], c[6], c[7], FSI);
        cab3.peak(c[8], c[9], c[10], FSI); cab4.peak(c[11], c[12], c[13], FSI); cab5.lp2(c[14], c[15], FSI); cab6.lp2(c[16], c[17], FSI);
    }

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
            // Clip: 22k + the 100k reverse-log pot + the follower's ~450 ohm, in series with the LED string
            clipOn = p.clip >= 0.05;
            rClip = 220 + 100e3 * taperA(1 - clampd(p.clip / 10, 0, 1));
            ledIsU = 1e-3 / std::exp(2.75 / ledNvtU); ledIsD = 1e-3 / std::exp(2.15 / ledNvtD);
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
            masA = clampd(taperA(p.master / 10), 0.001, 1);
            // LM3886 stage: input coupling (35 Hz) and the amp's 16 kHz bandwidth limit, into 2 x Alnico Blue (open back)
            otHP.hp1(35, FSI); otLP.lp2(16000, 0.6, FSI);
            spk.clear(); spk.rs = 70;
            { const double Re = 6.4, Le = 0.45e-3, fsr = 75, Qms = 5.0, Qes = 0.9, Res = Re * Qms / Qes, wr = 2 * kPi * fsr;
              spk.R(0, 1, Re); spk.L(1, 2, Le); spk.R(2, -1, Res); spk.L(2, -1, Res / (wr * Qms)); spk.C(2, -1, Qms / (wr * Res)); }
            spk.out = 0; spk.build(FSI);
            spkNorm = (70 + 8.0) / 8.0 / 70;
            // Glass: speaker -> 91k + 1M rev-audio -> node -> 4.7k || 10n; at full, half the feedback that would make it ring
            const double gl = clampd(p.glass / 10, 0, 1);
            fbOn = gl > 0.01;
            fbN.clear(); fbN.rs = 91e3 + 1e6 * taperA(1 - gl); fbN.R(0, -1, 4700); fbN.C(0, -1, 10e-9); fbN.out = 0; fbN.build(FSI);
            setCab(kCab);
        }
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
        gAmp = kOut;
    }
    double kOut = 0.001508 * 0.9226;   // level-matched to the valve design at the centre setting (-0.7 dB)
};

} // namespace rnd
