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
#include <limits>
#include <vector>
#include <array>
#include <algorithm>
#include <memory>
#include <mutex>
#include "JfetKit.h"
// Rootstock (extern/rootstock, a git submodule): the shared amp framework's half-band oversampling, antiderivative
// antialiasing, knob laws and guards. Included by path, so every build (plug-in, tools, tests, WebAssembly) finds it as is.
#include "~/rindu-222/extern/rootstock/include/rootstock/dsp.h"

// RND_REFERENCE=1 builds the reference engine: every original numerical path (exact solves, no tables, no antialiasing, the
// cab at the inner rate). With -DRND_OS=32 it is the converged engine the committed reference set (tests/reference/) is
// rendered from (CMake target rindu_cli_ref32); tools/reference_check.py and the sanity suite's convergence and standard
// checks hold the normal build to it. Without RND_OS it runs 8x, the engine rindu_tests_reference checks.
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

#if defined(_MSC_VER)
#define RND_NOINLINE __declspec(noinline)
#else
#define RND_NOINLINE __attribute__((noinline))
#endif
namespace rnd {
// (2.2.0, the op-amp ruling 2026-12-15) the op-amps' rails, ±17.75 V trimmed: the engine's two op-amp limits (G's output, the pedal's
// output stage) are the OPA2192's swing on them, 0.11 V inside, and the power pair's bias divider returns to -RND_RAIL. RND_RAIL=17.58
// (rindu_cli_railmin, hardware/verify/swing_check.py) renders them at the bottom of the rails' tolerance instead.
#ifndef RND_RAIL
#define RND_RAIL 17.75
#endif
// (2.2.0, the op-amp audit: the coordinator's ruling 2026-12-15) RND_OPTRACK=1 builds (rindu_cli_optrack, for
// hardware/verify/opaudit.py) track every op-amp position's common-mode input and output, in volts, min and max over a render,
// printed as "optrack" lines at exit. The plug-in and the normal renderer compile it out.
#ifndef RND_OPTRACK
#define RND_OPTRACK 0
#endif
// (2.2.0, the coordinator's ruling 2026-12-16) true in an instrumented build (RND_OPTRACK on, or the rails moved off 17.75 V):
// the plug-in refuses to compile with it (PluginProcessor.cpp), rindu_cli prints "instrumented build" first on every run, the
// fast tier's ctest rindu_cli_not_instrumented fails if the gate renderer prints it, and opaudit / swing_check require it of
// their instrumented renderers and its absence from the nominal one
inline constexpr bool kInstrumented = (RND_OPTRACK != 0) || (RND_RAIL != 17.75);
struct Tap { static constexpr int N = 56; double a[N] = {}; int n[N] = {}; bool on = false; void operator()(int i, double v) { if (on) { a[i] += v; ++n[i]; } }
    void take(float* o) { for (int i = 0; i < N; ++i) { o[i] = n[i] ? float(a[i] / n[i]) : 0.f; a[i] = 0; n[i] = 0; } } };
inline Tap& tapAll() { static Tap t; return t; }
inline double X[90] = {}; struct XEnv { XEnv() { if (const char* e = std::getenv("RND_X")) { std::string q(e); std::stringstream ss(q); std::string t; while (std::getline(ss, t, ',')) { const size_t k = t.find('='); X[std::stoi(t.substr(0, k))] = std::stod(t.substr(k + 1)); } } } }; inline XEnv xenv;   // study switches, all 0 = the released engine
#define RND_TK(i, v) ::rnd::tapAll()((i), (v))
namespace rsd = rootstock::dsp;

constexpr double kPi = 3.14159265358979323846;
// (2.2.0, the Rootstock review's principle) NaN stays visible: clampd passes a NaN through (mapped to a bound it would pin a
// stuck state at a finite value, and the divergence guard would never see it), and every table index is taken through cellOf,
// whose cast is safe for any input (NaN and anything below 0 read cell 0, anything past the last cell the last); a NaN read
// then stays NaN through the cell's arithmetic, reaches the output, and the guard resets and counts it (guard_trips)
inline double clampd(double x, double lo, double hi) { return x < lo ? lo : (x > hi ? hi : x); }
inline int cellOf(double x, int last) { return x >= 0 ? (x < last ? (int)x : last) : 0; }
// Knob laws (2.2). Every one is smooth: 2.0-2.2.0 used two straight segments meeting at half way with slopes 0.2 and 1.8
// (taperA), a 9:1 kink that made one-unit cliffs at 5 -> 6 on the UH-20. Each law is an exponential (b^x - 1) / (b - 1) through
// the points the defaults pin, or a custom law; each is a specific-taper pot made to it (see Pots).
// (Rootstock's AudioTaper, the same law given by its value at half way: 1 / (1 + sqrt b))
inline rsd::AudioTaper expTaper(double b) { return rsd::AudioTaper(0.5, 1 / (1 + std::sqrt(b))); }
// A custom law as eleven points (per knob unit), joined by a monotone cubic (Fritsch-Carlson): smooth, and never turning back
// (flat0: the slope at the bottom is 0, a C1 join to a law held flat below it, as Glass's V1 gang is below Glass 3)
inline double law11(const double (&t)[11], double x, bool flat0 = false) {
    const double k = clampd(x, 0, 1) * 10; const int i = cellOf(k, 9); const double u = k - i;
    auto slope = [&](int j) {   // the monotone tangent at point j
        const double dl = j > 0 ? t[j] - t[j - 1] : t[1] - t[0], dr = j < 10 ? t[j + 1] - t[j] : t[10] - t[9];
        return (j == 0 || j == 10) ? (j == 0 ? (flat0 ? 0.0 : dr) : dl) : (dl * dr <= 0 ? 0.0 : 2 * dl * dr / (dl + dr));
    };
    const double m0 = slope(i), m1 = slope(i + 1), u2 = u * u, u3 = u2 * u;
    return (2 * u3 - 3 * u2 + 1) * t[i] + (u3 - 2 * u2 + u) * m0 + (-2 * u3 + 3 * u2) * t[i + 1] + (u3 - u2) * m1;
}
// Bass, Cut and Treble (2.2, second pass): laws that share each knob's change of tone evenly over its travel, measured (the
// spectrum's shape on a guitar DI, at the base settings and the tone contexts, in tenths of the travel); each pins its old
// default to a round number: Bass 4 -> 2, Cut 3 -> 2, Treble 6 -> 5 (the same circuit values, so the same sound)
constexpr double kBassLaw[11] = {0.0, 0.4048, 0.5282, 0.6266, 0.6883, 0.7385, 0.7821, 0.8231, 0.8663, 0.9183, 1.0};
constexpr double kCutLaw[11] = {0.0, 0.2026, 0.3148, 0.4506, 0.5594, 0.6488, 0.7238, 0.7919, 0.8575, 0.9247, 1.0};
constexpr double kTrebleLaw[11] = {0.0, 0.3889, 0.5353, 0.64, 0.7191, 0.7597, 0.8305, 0.8793, 0.9223, 0.9612, 1.0};
// (2.2, review: the suite's stricter quarters rule, the lead's ruling) KNOB MAPS. Volume, Drive, Bass, Body and Sag are each read
// through a map from the knob to the position on its 2.2 law (a monotone cubic through eleven points; each pot is a specific-taper
// track made to the combined law), so every internal law and calibration (Clip's tables by Volume, the pedal's laws by Drive) stays where it
// was, and only where along the knob each sound sits moves: so each half of the knob carries at most 60% of its main measure in
// every context (for Volume and Drive the gain composite, the breakup onset's move plus PDL's on the real DI; the in-band shape for Bass and Body; for Sag the supply composite of soft-pick THD, compression, squash and sustain). The
// presets, the samples and the spec's named settings are renumbered to the same sounds
// (Volume, 2026-12-12, the lead's ruling: its halves at Clip 10, where the strings clamp what Volume adds, were 61/39) the same
// pot, re-tapered: up to 3 as before (the default and the clean settings keep their numbers and sounds), and knob 5 where 4.58
// was, the rest spread evenly to 10. Knob 5 is where the two worst contexts meet (the minimax): Clip 10's first half and the base
// setting's second, 59.8 % each on the TLHR5400 / 1N4007 strings (the spec's halves_watch)
inline constexpr double kVolKnob[11] = {0, 0.124, 0.222, 0.3, 0.4024, 0.4954, 0.6182, 0.7353, 0.8407, 0.9339, 1};   // 3 stays 3 (the default); 5 is the law's 4.95 (the old map's 4.58)
inline constexpr double kDriveKnob[11] = {0, 0.165, 0.309, 0.424, 0.565, 0.611, 0.665, 0.74, 0.855, 0.931, 1};   // 5 is 2.2's 6.11
// (2.2, Drive's map, 2026-12-12) Drive 4, 6 and 7 moved (0.529, 0.688, 0.771 before): the overdrive arrives over the pot's 0.55-0.75
// (THD at -18 dBFS in offset-log form rises 2.8-3 dB per 0.05 there), and with 4 at 0.529 Drive 4 -> 5 took most of it at once:
// the cliffs check's THD step was 4.6 at Volume 1.24 (clean), over its 4.5 limit (2.2.0's arrival; 4.5 in 2.2.0). Spread from 3
// to 7, no context's integer THD step exceeds 3.5. 3, 5 and 8-10 hold, so the presets and named settings at or under 3 and at 5 keep
// their numbers; those between are renumbered to the same pot positions
// (Bass: the pot's travel ends at 0.9161 of the 2.2 law, 5.0k: a 5k specific-taper rheostat, the end of its track (2.2 had a 7.5k
// rheostat, whose top did 2-3 dB of shape at clean settings and 0.3-0.6 hot), and its law spreads the rest: where the gain stages after
// the stack compress (Volume and Master high), the 2.2 Bass did two thirds of its work in its lower half; its default 2 stays 2)
inline constexpr double kBassKnob[11] = {0, 0.078, 0.2, 0.254, 0.309, 0.377, 0.456, 0.542, 0.643, 0.767, 0.9161};   // 2 stays 2 (the default)
inline constexpr double kBodyKnob[11] = {0, 0.1, 0.2, 0.3, 0.42, 0.54, 0.645, 0.74, 0.83, 0.915, 1};   // 3 stays 3 (the default)
// (Sag, 2026-12-15, re-fitted to kMix 0.28 by the same rule, the coordinator's ruling: the hotter mix raises soft-pick THD evenly
// along the law instead of late, so the old map (5 at the law's 6.0) bunched 67-68 % of the supply composite into 0-5 and left 7.5-10
// dead: soft THD moved 0.5 there, squash, comp6 and sustain 0.6 / 0.7 / 0.4, as at 0.18. 0 to 3 keep their law positions (Tape and
// Embers' Sag among them, re-voiced to 1.35 on 2026-12-16: Presets.h), 0 and 10 their ends, the droop's depth and time constant are the circuit's; 4 to 9 spread the rest: halves
// 54.6 / 45.4 % and 53.4 / 46.6 % in the two supply contexts, the top quarter's largest component 1.7 dB)
inline constexpr double kSagKnob[11] = {0, 0.12, 0.24, 0.36, 0.42, 0.48, 0.558, 0.636, 0.74, 0.87, 1};   // 5 is the law's 4.8 (2.2.0's 6)
inline double knobMap(const double (&t)[11], double v) { return 10 * law11(t, clampd(v / 10, 0, 1)); }
inline double taperA(double x) { static const rsd::AudioTaper t(0.5, 0.1); return t(x); }   // a smooth audio law: 0.1 at half way
// Volume: the exponential law (31^x - 1) / 30 from 3 up (0.06 at 3, the default, as before), and below 3 (2.2, second
// pass) the same law's slope at 3 carried on (easing off toward 0 since the third pass, below), so it no longer turns straight
// near 0: there its bottom two numbers moved the level 5-6 dB a number and the spectrum's lowest band 15 dB in half a number.
// Volume 0 is 0.0137 (37.3 dB under Volume 10), not silent; Master fades to off. A specific-taper 47k pot.
constexpr double kVolDbPerUnit = 4.9629;   // (2.2 voicing) the slope at 3 of the law above it, read through kVolMap (4.6392 x 1.0698, its slope there), so the join is C1   // d/dx of 20 log10((31.049^x - 1) / 30.049) at x = 0.3, per tenth
// (2.2, third pass) below 3 the slope eases off toward 0, smoothly: 20 log of the law is 4.96 u + 0.227 u^2 dB (u = 10 x - 3, so
// u from -3 to 0), its slope 4.96 dB per number at 3 (the mapped law's own, so the join has no kink) and 3.6 at 0. With
// the straight 4.64, Volume's first number moved the loudness 4.1 dB at Master 10 where the rest of the knob, squeezed by the
// power section, moves about 1.6 (the cliffs check: 2.6 times its median). Volume 0 is 1.6 dB louder than it was
constexpr double kVolCurve = 0.2271;      // (2.2 voicing) so the slope is still 3.6 dB per number at 0
// (2.2, voicing; the lead's ruling) above 3 the exponential law is read through this map (a monotone cubic; 3 and below as they
// were, so the default chime is unchanged), so that at the default Master 7 the brief holds: clean up to about 5 (2.8% THD at
// -18 dBFS), the edges tearing just past 6 (5%), Torn chime's tearing edge at 7-8 (8-13%), crunch at the top (17%). With the
// plain law the edge came a number late (4.5% at 7, 9% at 8). Master sets how hard the power stage is hit: at Master 6 the top
// is the edge of breakup (about 10%), at 8 and up it is hotter
inline constexpr double kVolMap[11] = {0, 0.1, 0.2, 0.3, 0.415, 0.555, 0.67, 0.77, 0.86, 0.925, 1.0};
inline double lawVolume(double x) {
    static const rsd::AudioTaper t = expTaper(31.049);
    if (x >= 0.3) return t(law11(kVolMap, x));
    const double u = 10 * x - 3; return 0.06 * std::pow(10.0, (kVolDbPerUnit * u + kVolCurve * u * u) / 20);
}
// Master's law (v2.1): the 10% log law from 7 up; below 7, an even fall per number down to a fade at 0 (5 dB in 2.1, 4 dB
// since 2.2: Master 1 with Volume low was 30 dB under the default, near silent). The 10% law's kink at 5 made one step of the
// knob almost 9 dB once the power stage no longer saturated everything; a specific-taper pot
inline double taperMaster(double x) { return x >= 0.7 ? 0.1 + 1.8 * (x - 0.5) : 0.46 * std::pow(10.0, 2.0 * (x - 0.7)) * std::min(1.0, x / 0.1); }

// Pots: every knob's law as one pure function of the knob (k 0..10), the circuit value its pot sets, each monotone. Each knob
// is a pot (or a stack of pot modules on one shaft, one per gang) whose track is made to that law: a specific-taper part
// (Vishay P11 class, conductive plastic, up to 7 modules on a shaft), the curve given as the law below. update() reads the
// laws through these, as do the plug-in's state migration and the tools, so none of them can drift from the others.
// (Defined after Engine.)
struct Pots {
    static double volumeA(double k);     // Volume's divide (the 47k pot: its wiper over the input)
    static double trebleT(double k);     // the stack's Treble wiper: the fraction of its 100k below the wiper
    static double bassR(double k);       // the Bass rheostat, ohms
    static double bodyR(double k);       // the Body rheostat, ohms
    static double cutR(double k);        // the Cut rheostat, ohms
    static double masterA(double k);     // Master's divide
    static double glassR(double k);      // Glass's feedback series resistance, ohms
    static double glassRs1(double k);    // Glass's V1 source resistance, ohms (0 below Glass 3)
    static double clipR(double k);       // Clip's pot in series with the strings, ohms (no switch: 1M from 0 to 0.1)
    static double sagG(double k);        // Sag's first gang: the sense divider's ratio (0 below the switch at 0.05)
    static double sagClamp(double k);    // Sag's second gang: the converter's clamp, a fraction of its full scale
    static double driveA(double k);      // the pedal's Drive divide
    static double levelA(double k);      // the pedal's Level divide
    static double chorusRate(double k);  // the chorus LFO, Hz
    static double chorusFb(double k);    // the chorus loop gain
    static double chorusWet(double k);   // the chorus wet gang (its Feedback gang apart)
    template <class F> static double knobFor(F f, double y) {   // the inverse of any of them: the knob (0..10) giving y
        double lo = 0, hi = 10; const double f0 = f(0.0), f1 = f(10.0); const bool up = f1 > f0;
        if (up ? y <= f0 : y >= f0) return 0;
        if (up ? y >= f1 : y <= f1) return 10;
        for (int i = 0; i < 80; ++i) { const double m = 0.5 * (lo + hi); if ((f(m) < y) == up) lo = m; else hi = m; }
        return 0.5 * (lo + hi);
    }
};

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
    // (2.2.0) every design's corner held under Nyquist (0.45 fs): a fixed-Hz corner above it (a 6 kHz cab section at an 8 kHz host)
    // made a bilinear section unstable; at 44.1 kHz and up no design here reaches 0.45 fs, so nothing there changes
    static double nyq(double f, double fs) { return std::min(f, 0.45 * fs); }
    static double prewarp(double f, double fs) { const double w = 2 * kPi * f; return w / std::tan(w / (2 * fs)); }
    void hp2(double f, double Q, double fs) { f = nyq(f, fs); const double w = 2 * kPi * f; secondOrder(0, 0, 1, w * w, w / Q, 1, prewarp(f, fs)); }
    void lp2(double f, double Q, double fs) { f = nyq(f, fs); const double w = 2 * kPi * f; secondOrder(w * w, 0, 0, w * w, w / Q, 1, prewarp(f, fs)); }
    void lp1(double f, double fs) { f = nyq(f, fs); firstOrder(1, 0, 1, 1 / (2 * kPi * f), prewarp(f, fs)); }
    void hp1(double f, double fs) { f = nyq(f, fs); firstOrder(0, 1 / (2 * kPi * f), 1, 1 / (2 * kPi * f), prewarp(f, fs)); }
    void peak(double f0, double gdb, double q, double fs) {
        f0 = nyq(f0, fs); const double A = std::pow(10.0, gdb / 40), w = 2 * kPi * f0 / fs, al = std::sin(w) / (2 * q), a0 = 1 + al / A;
        set((1 + al * A) / a0, -2 * std::cos(w) / a0, (1 - al * A) / a0, -2 * std::cos(w) / a0, (1 - al / A) / a0);
    }
    // Matched second-order sections (M. Vicanek, "Matched Second Order Digital Filters", 2016): poles by impulse invariance,
    // zeros chosen so the magnitude matches the analog prototype at DC, at f0 and at Nyquist. Close to the analog response
    // almost to Nyquist (no bilinear cramping), for a filter run at the base sample rate. The same prototypes as hp2/lp2/peak.
    struct Matched { double a1, a2, A0, A1, A2, p0, p1, p2; };
    static Matched matched(double f0, double Q, double fs) {
        f0 = nyq(f0, fs); const double w0 = 2 * kPi * f0 / fs, z = 1 / (2 * Q); Matched m;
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

// (2.2) a section that keeps its last two inputs and outputs, so a core at another rate can take its state (Engine::takeState):
// the transposed direct form's z1 = b1 x[n] - a1 y[n] + b2 x[n-1] - a2 y[n-1] and z2 = b2 x[n] - a2 y[n], with the sample
// before read at this rate's spacing along the other's last step (exact for a first-order section, which needs no x[n-1])
struct TBiquad : Biquad {
    double hx0 = 0, hx1 = 0, hy0 = 0, hy1 = 0;
    void reset() { Biquad::reset(); hx0 = hx1 = hy0 = hy1 = 0; }
    inline double process(double x) { const double y = Biquad::process(x); hx1 = hx0; hx0 = x; hy1 = hy0; hy0 = y; return y; }
    void takeState(const TBiquad& o, double r) {   // r: this rate's sample period over o's
        const double xp = o.hx0 + (o.hx1 - o.hx0) * r, yp = o.hy0 + (o.hy1 - o.hy0) * r;
        hx0 = o.hx0; hy0 = o.hy0; hx1 = xp; hy1 = yp;
        z2 = b2 * hx0 - a2 * hy0; z1 = b1 * hx0 - a1 * hy0 + b2 * xp - a2 * yp;
    }
};

// (2.2, Rootstock) The oversampling filters: polyphase IIR half-bands (rootstock::dsp::Upsampler / Downsampler; Valenzuela &
// Constantinides 1983), one elliptic half-band per factor of two, flat to 20 kHz at 44.1 kHz and 100 dB down on everything
// that would fold onto 0-20 kHz (the reference engine: 130 dB). They replace an 8th-order Butterworth up and down, which
// drooped 10.4 dB at 20 kHz through the pair and let the 17th harmonic of a 2637 Hz note fold onto 729 Hz only 60 dB down at
// 44.1 kHz (the sanity suite's masked-aliasing gate: +15 dB over its threshold at the default settings). Rootstock goes to
// 16x; the 32x reference build adds a fifth half-band, designed at run time to the reference attenuation.
// (2.2.0) A linear-phase FIR half-band for the outermost factor of two under 32 kHz. The elliptic half-bands are flat in level
// to 0.4535 fs but not in delay: their group delay climbs toward the band edge, which at 44.1 kHz sits over 20 kHz, where a
// guitar has nothing; at 11-16 kHz it sits over the guitar's own 4-7 kHz harmonics, and delaying those against the rest
// reshapes every waveform the amp then clips. At Volume 10 that took a 124 Hz difference product 3.3 dB under 48 kHz's at
// 12 kHz (the sanity suite's low-rate comparison; the up-converter alone, run at 12 kHz and rendered at 48, gives the same
// -3.3 dB, and its level response alone moves that band 0.3 dB). Linear phase delays every harmonic alike. A Kaiser-windowed
// sinc: passband to 0.4535 fs (the elliptic stage's), stopband from 0.5465 fs at the cascade's own attenuation (100 dB, the
// reference's 130 dB), Kaiser's length estimate lengthened until the stopband meets it: 153 taps (193 for the reference), half
// of them zero, so about 76 multiplies a host sample each way, at host rates where the amp's own work is 16-32x. Its delay
// is a whole 38 host samples each way (48 for the reference), and is reported with the latency.
struct FirHalfband {
    std::vector<double> h1, hu, hd;   // h1: the odd taps (k = 0 .. 2M-1); the center tap is 1/2, every other even tap 0
    std::vector<double> xu, v0, v1; int M = 0, iu = 0, id = 0, jd = 0;
    // the taps for M (4M + 1 in all), DC exact: each output phase of the interpolator at unit gain
    void taps(int m, double beta) {
        M = m; const int c = 2 * M; const double pi = 3.14159265358979323846;
        auto bessel0 = [](double x) { double s = 1, t = 1; for (int k = 1; k < 80; ++k) { t *= (x / (2 * k)) * (x / (2 * k)); s += t; } return s; };
        h1.assign((size_t)(2 * M), 0.0); double sum = 0;
        for (int k = 0; k < 2 * M; ++k) {
            const int i = 2 * k + 1; const double t = 0.5 * (i - c), r = (double)(i - c) / c;
            h1[(size_t)k] = 0.5 * std::sin(pi * t) / (pi * t) * bessel0(beta * std::sqrt(std::max(0.0, 1 - r * r))) / bessel0(beta); sum += h1[(size_t)k];
        }
        for (auto& v : h1) v *= 0.5 / sum;
    }
    // the interpolator's worst level from 0.5465 fs to fs (fs: the host rate), in dB
    double stopbandDb() const {
        double worst = -400;
        for (int i = 0; i <= 1000; ++i) {
            const double w = 3.14159265358979323846 * (0.5465 + (1 - 0.5465) * i / 1000.0);   // radians per 2x-rate sample
            double re = 0.5 * std::cos(w * 2 * M), im = -0.5 * std::sin(w * 2 * M);
            for (int k = 0; k < 2 * M; ++k) { re += h1[(size_t)k] * std::cos(w * (2 * k + 1)); im -= h1[(size_t)k] * std::sin(w * (2 * k + 1)); }
            worst = std::max(worst, 20 * std::log10(std::max(1e-30, std::hypot(re, im))));
        }
        return worst;
    }
    // Kaiser's estimate of the length, then longer until the stopband meets the attenuation (at prepare: it allocates)
    void design(double attenDb) {
        const double df = (0.5465 - 0.4535) / 2, beta = 0.1102 * (attenDb - 8.7);
        int m = ((int)std::ceil((attenDb - 8) / (2.285 * 2 * 3.14159265358979323846 * df)) + 3) / 4;
        for (taps(m, beta); stopbandDb() > -attenDb && m < 256; taps(++m, beta)) {}
        hu.assign(h1.rbegin(), h1.rend()); hd = hu;   // reversed for a forward dot product over the history
        xu.assign((size_t)(4 * M), 0.0); v0.assign((size_t)(4 * M), 0.0); v1.assign((size_t)(M + 1), 0.0); reset();
    }
    void reset() { std::fill(xu.begin(), xu.end(), 0.0); std::fill(v0.begin(), v0.end(), 0.0); std::fill(v1.begin(), v1.end(), 0.0); iu = id = jd = 0; }
    // a core at another rate on the same design takes this one's history (no allocation: the audio thread)
    void takeState(const FirHalfband& o) {
        if (o.M != M) return;
        std::copy(o.xu.begin(), o.xu.end(), xu.begin()); std::copy(o.v0.begin(), o.v0.end(), v0.begin()); std::copy(o.v1.begin(), o.v1.end(), v1.begin());
        iu = o.iu; id = o.id; jd = o.jd;
    }
    int delay() const { return M; }   // host samples, each way
    // x[n] in, the 2x stream's w[2n] = x[n - M] and w[2n+1] = sum 2 h[2k+1] x[n-k] out
    inline void up(double x, double& a, double& b) {
        const int N = 2 * M; xu[(size_t)iu] = xu[(size_t)(iu + N)] = x;
        const double* q = &xu[(size_t)(iu + 1)];   // x[n-N+1] .. x[n], oldest first
        double s = 0; for (int k = 0; k < N; ++k) s += hu[(size_t)k] * q[k];
        a = q[N - 1 - M]; b = 2 * s; iu = iu + 1 == N ? 0 : iu + 1;
    }
    // the 2x stream's pair (v[2n], v[2n+1]) in, y[n] = sum h[m] v[2n - m] out: the center tap's v[2n - 2M] = the even stream
    // M back, and the odd taps' v[2n - 2k - 1] = the odd stream's v[2(n-1-k) + 1], k = 0 .. 2M-1
    inline double down(double e, double o) {
        const int N = 2 * M; const double* q = &v0[(size_t)id];   // the odd stream's last N, oldest first (before this one)
        double s = 0; for (int k = 0; k < N; ++k) s += hd[(size_t)k] * q[k];
        v0[(size_t)id] = v0[(size_t)(id + N)] = o; id = id + 1 == N ? 0 : id + 1;
        v1[(size_t)jd] = e; jd = jd + 1 == M + 1 ? 0 : jd + 1; const double ed = v1[(size_t)jd];   // the even stream M back
        return s + 0.5 * ed;
    }
};

struct Oversampling {
    rsd::Upsampler up; rsd::Downsampler dn; rsd::HalfbandFilter up5[1], dn5[1]; int os = 8, base = 8; bool x32 = false;
    FirHalfband fir; bool firOn = false;   // (2.2.0) the outermost factor of two as a linear-phase FIR (see FirHalfband)
    // split: the factor as Rootstock's cascade at half of it plus its own innermost stage (the same filters, so the same
    // numbers), so that a core at twice another's rate can take that core's converter states (Engine::takeState).
    // linear: the outermost factor of two is the FIR (host rates under 32 kHz), the rest as above at twice the host rate
    void prepare(int factor, const rsd::HalfbandCascade& design, bool split = false, bool linear = false) {
        firOn = linear && factor >= 2; const int rest = firOn ? factor / 2 : factor;
        if (firOn) fir.design(design.targetDb);
        x32 = rest > rsd::kMaxOversampling || (split && rest >= 2 && rest <= rsd::kMaxOversampling);
        base = !x32 ? rest : rest > rsd::kMaxOversampling ? rsd::kMaxOversampling : rest / 2;
        up.prepare(base, design); dn.prepare(base, design); base = up.factor(); const int inner = x32 ? 2 * base : base; os = firOn ? 2 * inner : inner;
        if (x32 && rest > rsd::kMaxOversampling) {   // the stage between 16x and 32x, as rsd::designHalfbandCascade would make it (normalized to 44.1 kHz)
            const double lo = 44100.0 * rsd::kMaxOversampling, tw = (lo - 2 * 20000.0) / (2 * lo);
            const rsd::HalfbandStage s = rsd::designHalfband(design.targetDb, tw); up5[0].setDesign(s); dn5[0].setDesign(s);
        } else if (x32) { const auto& s = design.stage[rsd::detail::stagesFor(inner) - 1]; up5[0].setDesign(s); dn5[0].setDesign(s); }
    }
    void reset() { up.reset(); dn.reset(); up5[0].reset(); dn5[0].reset(); if (firOn) fir.reset(); }
    int firDelay() const { return firOn ? 2 * fir.delay() : 0; }   // host samples, up and down
    // the converters of a core at half or twice this rate on the same cascade: the stages they share
    void takeState(const Oversampling& o) {
        if (x32 != o.x32 && up.factor() == o.up.factor() && firOn == o.firOn) { up = o.up; dn = o.dn; up5[0].reset(); dn5[0].reset(); if (firOn) fir.takeState(o.fir); }
    }
    inline void upsample(double x, double* out) {
        if (!firOn) { upInner(x, out); return; }
        double a, b; fir.up(x, a, b); const int h = os / 2; upInner(a, out); upInner(b, out + h);
    }
    inline double downsample(const double* in) {
        if (!firOn) return dnInner(in);
        const int h = os / 2; const double e = dnInner(in), o = dnInner(in + h); return fir.down(e, o);
    }
private:
    inline void upInner(double x, double* out) {
        if (!x32) { up.process(x, out); return; }
        double t[rsd::kMaxOversampling]; up.process(x, t);
        for (int i = 0; i < base; ++i) up5[0].up(t[i], out[2 * i], out[2 * i + 1]);
    }
    inline double dnInner(const double* in) {
        if (!x32) return dn.process(in);
        double t[rsd::kMaxOversampling];
        for (int i = 0; i < base; ++i) t[i] = dn5[0].down(in[2 * i], in[2 * i + 1]);
        return dn.process(t);
    }
};
constexpr int kMaxOS = 2 * rsd::kMaxOversampling;

struct DelayLine {
    std::vector<float> b; int w = 0, mask = 0;
    void init(int minLen) { int n = 1; while (n < minLen + 4) n <<= 1; b.assign(n, 0.f); mask = n - 1; w = 0; }
    void reset() { std::fill(b.begin(), b.end(), 0.f); }
    inline void push(double x) { b[w] = (float)x; w = (w + 1) & mask; }
    inline double tap(double d) const {   // d samples behind the newest (>= 1), cubic interpolation
        double p = w - d; const bool ok = std::isfinite(p); if (!ok) p = w - 1.0;   // (2.2.0: a NaN or infinite delay: no index of it, and the read is NaN)
        int i = (int)std::floor(p); const double f = ok ? p - i : p - i + std::numeric_limits<double>::quiet_NaN();
        const double y0 = b[(i - 1) & mask], y1 = b[i & mask], y2 = b[(i + 1) & mask], y3 = b[(i + 2) & mask];
        const double c1 = 0.5 * (y2 - y0), c2 = y0 - 2.5 * y1 + 2 * y2 - 0.5 * y3, c3 = 0.5 * (y3 - y0) + 1.5 * (y1 - y2);
        return ((c3 * f + c2) * f + c1) * f + y1;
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
// softSat with first-order antiderivative antialiasing (Parker, Zavalishin & Le Bivic, "Reducing the aliasing of nonlinear
// waveshaping using continuous-time convolution", DAFx 2016): the output is the curve's mean along the last step,
// (F(x1) - F(x0)) / (x1 - x0), with F its antiderivative. In closed form, softSat = x/9 + (8/3) x / (x^2 + 3), so
// F = x^2/18 + (4/3) ln(1 + x^2/3) inside the clamp and |x| - 3 + F(3) beyond it. Small-signal it is (x0 + x1)/2, a
// half-sample delay and a two-point average. (2.2: Rootstock's Adaa1 runs it, the curve at the step's midpoint for steps
// under a millionth of the input.)
inline double softSatF(double x) {
    const double a = std::abs(x); if (a >= 3) return a - 3 + (0.5 + 4.0 / 3 * std::log(4.0));
    const double x2 = x * x; return x2 / 18 + 4.0 / 3 * std::log1p(x2 / 3);
}
// its slope, for Rootstock's loop solvers: (9 - x^2)^2 / (9 (3 + x^2)^2) inside the clamp
struct SoftSatCurve {
    static double f(double x) { return softSat(x); }
    static double F(double x) { return softSatF(x); }
    static double df(double x) { if (std::abs(x) >= 3) return 0; const double a = 9 - x * x, b = 3 + x * x; return a * a / (9 * b * b); }
};
using SoftSatAdaa = rsd::Adaa1<SoftSatCurve>;
// white noise, seeded (Marsaglia's xorshift32, "Xorshift RNGs", J. Stat. Software 2003): integer arithmetic, so every
// platform draws the same sequence; uniform on [-1, 1), variance 1/3
struct Noise {
    unsigned s = 1;
    void seed(unsigned v) { s = v ? v : 1; }
    inline unsigned bits() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s; }
    inline double next() { return bits() * (2.0 / 4294967296.0) - 1.0; }
};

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
        // (2.2, review) every corner under Nyquist (at host rates of 8-16 kHz a 9 kHz pair above it blew the line up)
        const double fa = std::min(9000.0, 0.45 * fs);
        aa1.lp2(fa, 0.5412, fs); aa2.lp2(fa, 1.3066, fs); rc1.lp2(fa, 0.5412, fs); rc2.lp2(fa, 1.3066, fs);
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
// wobble of one line is canceled by the other (Boss DC-2, Roland SDD-320). Each speaker gets the dry signal, its own line,
// and the other line inverted through a high-pass (the Dimension's cross-mix): wide, and still in mono. The Chorus knob takes
// the clock's sweep from +/-6% to +/-36% (dual-gang: the sweep and the wet level) and lowers the center clock, so the voice
// deepens from Dimension shimmer to a Clone Theory-style chorus; Feedback returns each line's output to its own input (as the
// Polychorus does), toward flanged resonance. Stereo in: line A hears the left input, line B the right.
struct Chorus {
    BBDLine a, b; Biquad xa, xb; double ph = 0, fs = 48000, fbA = 0, fbB = 0;
    double rate = 0.3, d0 = 170, m = 0.1, wet = 0.4, cross = 0.5, fb = 0;          // targets (set by the knobs)
    double sd0 = 170, sm = 0.1, swet = 0.4, sfb = 0, scross = 0.5, aS = 0.001;   // the same, smoothed (no zipper on a knob move; 2.2, review: the cross-mix too)
    void prepare(double s) { fs = s; a.prepare(fs); b.prepare(fs); xa.hp1(400, fs); xb.hp1(400, fs); aS = 1 - std::exp(-1 / (0.02 * fs)); }
    void snapS() { sd0 = d0; sm = m; swet = wet; sfb = fb; scross = cross; }   // (the knob smoothers at their targets: Engine::snapSmoothers)
    void reset() { a.reset(); b.reset(); xa.reset(); xb.reset(); ph = 0; fbA = fbB = 0; sd0 = d0; sm = m; swet = wet; sfb = fb; scross = cross; }
    // the laws (Pots::chorusRate, chorusFb, chorusWet): the Rate pot, Feedback's first gang, Chorus's wet gang
    static double rateLaw(double k) { return 0.08 * std::pow(75.0, clampd(k / 10, 0, 1)); }
    static double fbLaw(double k) { return 1 - std::pow(0.15, clampd(k / 10, 0, 1)); }
    static double wetLaw(double k) { const double c = clampd(k / 10, 0, 1), e = 1 - std::pow(1 - std::min(1.0, c / 0.2), 2); return (0.25 + 0.55 * std::sqrt(c)) * e; }
    void set(double amount, double rateKnob, double feedback) {   // knobs 0..10
        const double c = clampd(amount / 10, 0, 1), f = clampd(feedback / 10, 0, 1);
        rate = rateLaw(rateKnob);                                                // 0.08 .. 6 Hz
        const double fclk = 188e3 - 83e3 * c;                                    // center clock 188 kHz (2.7 ms) .. 105 kHz (4.9 ms): (2.2, review) the sweep's top at or under the V3207's 200 kHz at every Chorus (190 kHz reached 201 kHz at 0.1)
        d0 = BBDLine::kStages / (2 * fclk) * fs;
        m = 0.06 + 0.30 * c;                                                     // clock sweep, +/-
        // (2.2, review) Feedback: the loop gain on a reverse-log law, 1 - 0.15^f (0.85 at 10; a 100k pot, custom law), so the
        // comb's peaks rise evenly, about 2 dB a quarter, to 12 dB over the comb's median at 10 (scratchpad chres3 at Chorus 5,
        // the sweep frozen); the wet comes down only 15% at 10 (+1 dB overall). The first law (0.72 f, the wet cut 45%)
        // lowered the wet more than the resonance raised its peaks: the output's comb got shallower as Feedback rose
        fb = fbLaw(feedback);
        // (2.2, review: the suite's switch-in on the real DIs) the wet comes in from nothing over the first two numbers (an
        // ease-out, level with the old law from 2 up): from 0.25 at the switch, Chorus 0.1 already moved the shape 2.6 dB and
        // the THD 2-3.6 dB (the line's compander) before the knob had done anything
        wet = wetLaw(amount) * (1 - 0.15 * f);                                    // Feedback's second gang: the resonance's gain, partly made up
        cross = 0.55 - 0.25 * c;
    }
    inline void tick(double inL, double inR, double& oL, double& oR) {
        sd0 += aS * (d0 - sd0); sm += aS * (m - sm); swet += aS * (wet - swet); sfb += aS * (fb - sfb); scross += aS * (cross - scross);
        ph += rate / fs; if (ph >= 1) ph -= 1;
        const double tri = ph < 0.5 ? 4 * ph - 1 : 3 - 4 * ph;
        const double dA = sd0 / (1 + sm * tri), dB = sd0 / (1 - sm * tri);       // delay = stages / (2 f_clock)
        const double wA = a.tick(inL + sfb * fbA, dA), wB = b.tick(inR + sfb * fbB, dB);
        fbA = wA; fbB = wB;
        oL = inL + swet * (wA - scross * xb.process(wB));
        oR = inR + swet * (wB - scross * xa.process(wA));
    }
};

// Echo: two delays, left and right, the right half again as long, each feeding the other (ping-pong), in the manner of a
// 1980s rack digital delay with a modulated line and a 6 dB/octave low-pass in its feedback (the Yamaha D1500's design), which
// the Age knob carries continuously toward tape: the loop low-pass falls from 6 to 2.4 kHz, the digital line's gentle sine
// modulation gives way to wow and flutter, the heads' bass bump rises, and the repeats saturate as tape does. DSP chip in
// hardware; this is its program.
// (2.2, the air) Tape's wow and flutter are not pure tones: a capstan's eccentricity gives a periodic part, and the tape's
// slip and the transport's friction a random part spread over a band (the speed fluctuations a flutter meter weights, IEC
// 60386; by the usual split, wow below about 4 Hz and flutter above). So Age brings in seeded, band-limited noise in the
// tape's speed: wow mostly in 0.5-3 Hz and flutter mostly in 5-10 Hz (white noise through a band-pass and a low-pass each),
// at 0.2% and 0.1% rms at Age 10 and the same at every host rate, integrated into the heads' delay, beside one slow sine
// (0.45 Hz) for the capstan. Age 0 has no noise at all, only the slow sines it always had. The saturation in the loop is
// antialiased (SoftSatAdaa); its two-point average is taken out of the loop's low-pass, whose bilinear zero at Nyquist it
// replaces, so the loop's small-signal response is the same as before.
struct Echo {
    DelayLine l, r; Biquad lpl, lpr, hpl, hpr, bpl, bpr, opl, opr, wbp, wlp, fbp, flp2; Rotor dig, wow; SoftSatAdaa satL, satR; Noise nz;
    double fs = 48000;
    double tgt = 12000, t = 12000, aT = 0.0001, k = 0.3, ageG = 1, drive = 0.3, rdrive = 1 / 0.3;
    static constexpr double kTapeRate = 2.0 / 3;   // the most the delay shortens per sample (the right head then reads at 2 x)
    double dDig = 0, dWow = 0, dWowN = 0, dFlN = 0;   // the modulation depths: the sines' in samples, the noises' as rms speed
    double sDig = 0, sWow = 0, sWowN = 0, sFlN = 0, aM = 0.001;   // the same, gliding (an Age move would jump the heads)
    double dN = 0, leak = 1, gW = 1, gF = 1;   // the noises' delay (their speed, integrated), its leak, the speeds' unit-rms scales
    double hw = 0, hf = 0; int nh = 48, kh = 0;   // the noises, drawn every millisecond (nh samples) and held
    void prepare(double s) {
        fs = s; l.init((int)(1.6 * fs) + 64); r.init((int)(2.4 * fs) + 64);
        dig.set(0.7, fs); wow.set(0.45, fs); aT = 1 - std::exp(-1 / (0.12 * fs));
        aM = 1 - std::exp(-1 / (0.12 * fs));
        // the speed's two bands: band-passes (wow 1.3 Hz, Q 1.2; flutter 7.5 Hz, Q 2.5), each under a 2-pole low-pass (2.5 and
        // 10 Hz), so 95% of the wow's power lies in 0.5-3 Hz and 82% of the flutter's in 5-10 Hz
        auto bp = [&](Biquad& b, double f, double q) { const double w = 2 * kPi * f; b.secondOrder(0, w / q, 0, w * w, w / q, 1, Biquad::prewarp(f, fs)); };
        bp(wbp, 1.3, 1.2); wlp.lp2(2.5, 0.7071, fs); bp(fbp, 7.5, 2.5); flp2.lp2(10, 0.7071, fs);
        // the noise is drawn once a millisecond and held, so every host rate draws the same sequence at the same times (drawn
        // every sample, each rate had its own wow, and the echoes' tone differed between rates by 2 dB in a third octave).
        // Unit rms from uniform noise (variance 1/3): the filters' impulse responses' energy worked out at 48 kHz for a fresh
        // draw every sample, and a draw held for nh samples has nh times the power in a band this far below 1 kHz
        nh = std::max(1, (int)std::lround(fs / 1000)); const double hold = std::sqrt(48000.0 * nh / fs);
        gW = 256.785 / hold; gF = 161.482 / hold;
        leak = std::exp(-2 * kPi * 0.05 / fs);   // the integral forgets below 0.05 Hz (no drift)
    }
    void snap() { sDig = dDig; sWow = dWow; sWowN = dWowN; sFlN = dFlN; }
    void reset() { l.reset(); r.reset(); for (auto* b : {&lpl, &lpr, &hpl, &hpr, &bpl, &bpr, &opl, &opr}) b->reset();
        for (auto* b : {&wbp, &wlp, &fbp, &flp2}) b->reset();
        dig.reset(0); wow.reset(0.25); nz.seed(0x6A09E667u); dN = 0; hw = hf = 0; kh = 0; satL.reset(); satR.reset(); t = tgt; snap(); snapAge(); }
    // (2.2, review) Age glides (two one-poles, 5 ms each), its filters, loop gain and drive rebuilt from the glided value every 16
    // samples: set at once, a move stepped the output low-pass and the loop (Age 0 -> 10: -29 dB re the note, and again on each
    // repeat)
    double ageT = 0, ageS = 0, ageM = 0, repT = 0, aAge = 0.004; int ageN = 0;
    void set(double ms, double repeats, double age) {
        tgt = clampd(ms, 20, 1000) * 1e-3 * fs;
        ageT = clampd(age / 10, 0, 1); repT = repeats; aAge = 1 - std::exp(-1 / (0.005 * fs));
        applyAge(ageS);
    }
    void snapAge() { ageS = ageM = ageT; applyAge(ageS); }
    void applyAge(double a) {
        const double repeats = repT;
        const double flp = std::min(6000 * std::pow(0.4, a), 0.45 * fs), fhp = 90 + 50 * a, bump = 2.5 * a;   // (corners under Nyquist at any host rate)
        // the 6 dB/octave low-pass without its zero at Nyquist: the saturator's two-point average supplies it
        lpl.lp1(flp, fs); lpl.set(lpl.b0 + lpl.b1, 0, 0, lpl.a1, 0); lpr.set(lpl.b0, 0, 0, lpl.a1, 0);
        hpl.hp1(fhp, fs); hpr.hp1(fhp, fs);
        bpl.peak(110, bump, 1.2, fs); bpr.peak(110, bump, 1.2, fs);
        const double fo = std::min(11000 * std::pow(0.5, a), 0.45 * fs); opl.lp2(fo, 0.707, fs); opr.lp2(fo, 0.707, fs);
        k = 0.93 * clampd(repeats / 10, 0, 1);    // Repeats' law alone (linear)
        ageG = std::pow(10.0, -bump / 20);        // Age's: its bump's gain taken back in the loop, so the loop's peak gain stays under 1
        drive = 0.3 + 2.7 * a; rdrive = 1 / drive;                            // tape saturates; digital stays clean
        dDig = 0.35e-3 * fs * (1 - a); dWow = (0.10 + 0.35 * a) * 1e-3 * fs; dWowN = 0.0020 * a; dFlN = 0.0010 * a;
    }
    inline void tick(double inL, double inR, double& oL, double& oR) {
        if (ageS != ageT || ageM != ageT) {
            ageM += aAge * (ageT - ageM); ageS += aAge * (ageM - ageS);
            if (std::abs(ageT - ageS) < 1e-6 && std::abs(ageT - ageM) < 1e-6) { ageS = ageM = ageT; applyAge(ageS); ageN = 0; }
            else if (++ageN >= 16) { ageN = 0; applyAge(ageS); }
        }
        dig.step(); wow.step();
        if (kh == 0) { hw = nz.next(); hf = nz.next(); } if (++kh == nh) kh = 0;
        const double vw = gW * wlp.process(wbp.process(hw)), vf = gF * flp2.process(fbp.process(hf));
        // a new time glides (the tape speeds up or slows down), its speed held within an octave either way: the delay may change
        // by at most two thirds of a sample per sample shorter and a third longer, so the right head (1.5 x the time) reads at 0.5 to
        // 2 x and the left within that (2.2.0's plain
        // glide moved it 7.8 samples a sample on a 60 -> 1000 ms jump: the heads ran backwards at 6.8 x for a quarter second)
        t += clampd(aT * (tgt - t), -kTapeRate, kTapeRate * 0.5);
        sDig += aM * (dDig - sDig); sWow += aM * (dWow - sWow); sWowN += aM * (dWowN - sWowN); sFlN += aM * (dFlN - sFlN);
        dN = leak * dN + sWowN * vw + sFlN * vf;   // a speed off by a fraction s moves the heads s samples a sample
        const double mod = sDig * dig.s + sWow * wow.s + dN;
        const double yl = l.tap(t + mod + 2), yr = r.tap(1.5 * t - mod + 2);
        const double fl = bpl.process(hpl.process(lpl.process(yr))), fr = bpr.process(hpr.process(lpr.process(yl)));   // ping-pong
        l.push(inL + k * ageG * rdrive * satL.process(drive * fl));
        r.push(inR + k * ageG * rdrive * satR.process(drive * fr));
        oL = opl.process(yl); oR = opr.process(yr);
    }
};

// (2.2, the air) The shimmer's octave-up heads: a delay-line pitch shifter with overlapping windowed grains (Lent, "An
// efficient method for pitch shifting digitally sampled sounds", Computer Music J. 13(4), 1989; Dutilleux, De Poli & Zolzer,
// "Time-segment processing", in Zolzer (ed.), DAFX, 2002).
// Three heads read a line at twice its speed, a third of a 60 ms grain apart, each under a sin^2 window; the three windows
// sum to one at every sample, so the output is a convex mix of the line's past samples and the loop it sits in keeps its
// gain below one. Two fixed heads (2.1-2.2) always sat 25 ms apart, a comb (notches every 80 Hz, 30 dB deep in white
// noise); here each grain starts a random 0-25 ms deeper (seeded), so the heads' spacings change every grain and the comb
// averages away. For uncorrelated content the three gains' squares also sum to a constant (1/2), so the octave doesn't
// flutter at the grain rate as a two-head crossfade does. Reads are at whole samples: at twice the speed an exact octave.
struct OctaveUp {
    static constexpr int NH = 3;
    int G = 2880, Q = 960, J = 1200, n0 = 0, base = 0, m[NH] = {}, d[NH] = {}; unsigned sd = 1; Noise rng;
    static int grain(double fs) { return 3 * (int)std::round(0.02 * fs); }
    static void window(std::vector<double>& w, double fs) { const int g = grain(fs); w.resize((size_t)g); for (int i = 0; i < g; ++i) { const double v = std::sin(kPi * i / g); w[(size_t)i] = (2.0 / 3) * v * v; } }
    void prepare(double fs, int idx) {
        G = grain(fs); Q = G / 3; J = std::max(1, (int)std::round(0.025 * fs));
        n0 = (idx * G / 7) % G; sd = 0x9E3779B9u ^ (0x85EBCA6Bu * (unsigned)(idx + 1));
    }
    int reach() const { return G + J + 4; }   // the furthest a head reads behind the line's own delay
    inline int draw() { return 2 + (int)(J * (rng.bits() * (1.0 / 4294967296.0))); }   // the same share of J at every rate
    // Head k is k thirds of a grain on: at m[k] samples into its grain, its window is (2/3) sin^2(pi m / G), and the three sum
    // to (2/3)(sin^2 + sin^2(+60) + sin^2(+120)) = 1. It reads d[k] = base + G - m + jitter samples behind the line's write
    // index, one sample less each sample (twice the line's speed: an octave up), from base + G + a new jitter at each grain.
    // lineDelay: the line's own delay (base).
    void reset(int lineDelay) {
        rng.seed(sd); base = lineDelay;
        for (int k = 0; k < NH; ++k) { m[k] = (n0 + k * Q) % G; d[k] = base + G - m[k] + draw(); }
    }
    // b: a line's buffer (mask + 1 long), wr: where its next sample goes; win: the window, (2/3) sin^2(pi m / G) for m = 0 ..
    // G-1 (window(); one table the reverb keeps for all its lines)
    inline double read(const float* b, int mask, int wr, const double* win) const {
        return win[m[0]] * b[(wr - d[0]) & mask] + win[m[1]] * b[(wr - d[1]) & mask] + win[m[2]] * b[(wr - d[2]) & mask];
    }
    inline void step() {   // a head whose window has reached zero starts its next grain at a new depth
        for (int k = 0; k < NH; ++k) { --d[k]; if (++m[k] == G) { m[k] = 0; d[k] = base + G + draw(); } }
    }
};

// Reverb: a 16-line feedback delay network, stereo in (the left input feeds half the lines through its own diffusers, the
// right the other half) and stereo out, high frequencies dying faster than the lows (one-pole absorbent filters, Jot's design;
// their decay is held under 5 s however long the tail). DSP chip in hardware; this is its program.
// (2.2, the air) Density. Jot's rule of thumb for a tail that sounds dense rather than metallic wants the network's total
// delay at least about 0.15 T60 (Jot & Chaigne, "Digital delay networks for designing artificial reverberators", AES 90th
// Convention, 1991; the modal density of a feedback delay network is its total delay): 3.75 s for Decay's 25 s. The 2.1-2.2
// network (eight lines, 774 ms) met it only to T60 = 5 s and hid the ringing behind each line's pitch-wobbling delay
// modulation. Now: sixteen lines, 70 to 450 ms, each with a Schroeder allpass diffuser at its input (10 to 66 ms, gain 0.6;
// allpasses inside the loop as in Gardner, "Reverberation algorithms", in Kahrs & Brandenburg (eds.), Applications of DSP
// to Audio and Acoustics, 1998, and Dattorro, "Effect design part 1", JAES 45(9), 1997), 3.80 s in all; the lengths are
// primes at 48 kHz. Long lines build echo density slowly, so the output also taps the lines inside (at 0.381 and 0.703 of
// their length, never earlier than 56 ms, Dattorro's output taps), and each side's input diffuser has six allpasses (4.7
// to 28.9 ms; four, to 15.1 ms, before): Abel & Huang's normal echo density ("A simple, robust measure of reverberation echo
// density", AES 121st Convention, 2006) of the impulse response at Decay 10 reaches 0.9 by 0.21 s (0.26 s before).
// Time variance is in the feedback matrix, not the lines (Schlecht & Habets, "Time-varying feedback matrices in feedback
// delay networks and their application in artificial reverberation", JASA 138(3), 2015; and "Practical considerations of
// time-varying feedback delay networks", AES 138th Convention, 2015): the matrix is a Hadamard (scaled to be orthogonal)
// times eight 2x2 rotations whose angles follow four slow LFOs, the real form of their modulated eigenvalue phases. It is
// orthogonal at every sample (each rotation by the Cayley form, cos and sin from tan(angle/2) exactly on the unit circle), so
// the modes drift by a fraction of their spacing and nothing rings, while the lines are read at fixed whole samples: no
// Doppler, so a held note's tail keeps its pitch. Shimmer crossfades four of the lines toward an octave-up reading of
// themselves (OctaveUp; at 10, all the way), so octaves gather in the tail while the loop's gain stays below one.
struct Reverb {
    static constexpr int NL = 16, NS = 4;   // lines; the first NS carry the shimmer
    static constexpr double kLine[NL] = {70.021, 79.604, 90.146, 101.604, 114.979, 130.354, 147.479, 166.854, 188.896, 213.896,
                                         242.021, 273.979, 310.229, 351.479, 397.521, 450.021};   // ms
    static constexpr double kAp[NL] = {9.979, 13.354, 9.521, 16.396, 17.104, 14.229, 25.604, 21.229, 23.979, 37.146, 26.729,
                                       40.229, 50.229, 37.021, 65.896, 63.896};                  // ms, the lines' own allpasses
    // the in-line allpasses' gain; the input into each line; tan(half the rotations' depth: +-0.93 rad); the output taps' gain
    static constexpr double kApG = 0.6, kIn = 0.70710678, kTilt = 0.5, kTap = 0.7;
    // the lines and their allpasses, each a bank of equal power-of-two buffers sharing one write index (one index and mask
    // for all sixteen, not sixteen DelayLines), laid out a cache line (16 floats) more than their length apart: at a
    // power-of-two stride all sixteen writes of a sample fell in one cache set, and the reverb took over twice as long
    std::vector<float> lb, ab; int lmask = 0, amask = 0, wr = 0; size_t ls = 0, as = 0;
    DelayLine preL, preR, ap[12]; int dl[NL] = {}, da[NL] = {}, apd[12] = {}, pre = 1;
    double rc[NL / 2] = {}, rs[NL / 2] = {}; int kr = 0;   // the rotations' cos and sin, worked out every kCtl samples
    static constexpr int kCtl = 16;
    int nt[2] = {}, tl[2][NL] = {}, td[2][NL] = {}; double ts[2][NL] = {};   // the output taps inside the lines, each side's: line, delay, sign
    double g[NL] = {}, bd[NL] = {}, zd[NL] = {};
    OctaveUp oct[NS]; std::vector<double> octWin; Rotor lfo[4]; Biquad hpL, hpR; double fs = 48000, shim = 0, norm = 0.5;
    double sShim = 0, sNorm = 0.5, aG = 0.001;   // shimmer and the output scale, gliding (a Decay or Shimmer move jumped the tail)
    void snap() { sShim = shim; sNorm = norm; }
    // the side a line belongs to: 0 1 1 0 0 1 1 0 ..., so each side has lines of every length (alternate lines gave the left
    // the shorter of each pair, and a mono input came out 1 dB louder on the left); each rotated pair is one line of each
    static constexpr int side(int i) { return (i ^ (i >> 1)) & 1; }
    void prepare(double s) {
        fs = s;
        OctaveUp::window(octWin, fs); for (int i = 0; i < NS; ++i) oct[i].prepare(fs, i);
        int ln = 0, an = 0;
        for (int i = 0; i < NL; ++i) {
            dl[i] = std::max(2, (int)std::lround(kLine[i] * 1e-3 * fs)); da[i] = std::max(1, (int)std::lround(kAp[i] * 1e-3 * fs));
            ln = std::max(ln, dl[i] + (i < NS ? oct[i].reach() : 0) + 4); an = std::max(an, da[i] + 4);
        }
        int n = 1; while (n < ln) n <<= 1; lmask = n - 1; ls = (size_t)n + 16; lb.assign(ls * NL, 0.f);
        n = 1; while (n < an) n <<= 1; amask = n - 1; as = (size_t)n + 16; ab.assign(as * NL, 0.f);
        nt[0] = nt[1] = 0;
        for (int i = 2; i < NL; ++i) for (const double f : {0.381, 0.703})   // as many taps on each side
            if (f > 0.5 || i >= 6) { const int c = side(i), k = nt[c]++; tl[c][k] = i; td[c][k] = (int)(f * dl[i]); ts[c][k] = f < 0.5 ? kTap : -kTap; }
        pre = (int)(0.028 * fs); preL.init(pre + 4); preR.init(pre + 4);
        const double a[12] = {4.7, 6.1, 9.7, 13.9, 19.7, 26.3, 5.3, 7.3, 10.9, 15.1, 21.1, 28.9};
        for (int i = 0; i < 12; ++i) { apd[i] = (int)std::round(a[i] * 1e-3 * fs); ap[i].init(apd[i] + 4); }
        hpL.hp1(120, fs); hpR.hp1(120, fs); aG = 1 - std::exp(-1 / (0.1 * fs));
        const double hz[4] = {0.1005, 0.1635, 0.2355, 0.3495}; for (int i = 0; i < 4; ++i) lfo[i].set(hz[i] * kCtl, fs);
    }
    void reset() {
        std::fill(lb.begin(), lb.end(), 0.f); std::fill(ab.begin(), ab.end(), 0.f); wr = 0; kr = 0;
        preL.reset(); preR.reset(); for (auto& x : ap) x.reset();
        hpL.reset(); hpR.reset(); for (double& z : zd) z = 0; for (int i = 0; i < NS; ++i) oct[i].reset(dl[i]);
        const double ph[4] = {0, 0.21, 0.47, 0.71}; for (int i = 0; i < 4; ++i) lfo[i].reset(ph[i]);
        snap();
    }
    void set(double decayKnob, double shimmerKnob) {
        const double T60 = 1.6 * std::pow(25 / 1.6, clampd(decayKnob / 10, 0, 1));   // 1.6 .. 25 s
        const double alpha = std::min(0.55, 5.0 / T60);                               // high-frequency decay / low-frequency decay
        for (int i = 0; i < NL; ++i) {
            g[i] = std::pow(10.0, -3 * ((dl[i] + da[i]) / fs) / T60);                 // a pass: the line and its allpass
            // Jot's one-pole, g (1 - b) / (1 - b z^-1), sets the decay at Nyquist: its gain there, g (1 - b) / (1 + b), is
            // g^(1/alpha), so b = (1 - r) / (1 + r) with r = g^(1/alpha - 1). (2.2, the air: exactly; Jot's linearized
            // b = ln(10)/4 log10(g) (1 - 1/alpha^2) holds only for a small loss a pass, and the long lines at Decay 0 lose
            // 30 dB a pass, where it put the pole outside the unit circle.) Worked out at 48 kHz and its pole moved to the
            // host's rate, so the highs die at the same rate in Hz at every host rate (as computed at the host's own Nyquist,
            // a 96 kHz tail was 3 dB brighter at 8 kHz)
            const double r = std::pow(g[i], 1 / alpha - 1);
            bd[i] = std::pow((1 - r) / (1 + r), 48000.0 / fs);
        }
        shim = clampd(shimmerKnob / 10, 0, 1);   // at 10 the shimmer lines hold only their octave-up reading
        // a long tail isn't much louder than a short one; the octaves take energy from the tail (the highs fade first), so
        // the output makes some of it up. (2.2, the air: level-matched to the 8-line network on a guitar DI, within 0.3 dB at
        // every Decay; the in-line taps make a short tail relatively louder, hence the 1/T60^2 term)
        norm = 0.599 * std::pow(T60 / 3.0, -0.3) * std::pow(10.0, -0.3663 / (T60 * T60)) * (1 + 0.1 * shim);
    }
    // the shimmer lines' octave-up readings crossfaded in (out of line: inlined, it made the rest of tick() slower to run)
    RND_NOINLINE void shimmerLines(double* y) {
        const size_t LN = ls;
        for (int i = 0; i < NS; ++i) { y[i] = (1 - sShim) * y[i] + sShim * oct[i].read(&lb[i * LN], lmask, wr, octWin.data()); oct[i].step(); }
    }
    inline void tick(double inL, double inR, double& oL, double& oR) {
        preL.push(hpL.process(inL)); preR.push(hpR.process(inR));
        double vl = preL.tapInt(pre), vr = preR.tapInt(pre);
        for (int i = 0; i < 6; ++i) { const double dd = ap[i].tapInt(apd[i]), u = vl + 0.65 * dd; ap[i].push(u); vl = dd - 0.65 * u; }
        for (int i = 6; i < 12; ++i) { const double dd = ap[i].tapInt(apd[i]), u = vr + 0.65 * dd; ap[i].push(u); vr = dd - 0.65 * u; }
        vl *= kIn; vr *= kIn;
        const size_t LN = ls, AN = as;
        double y[NL];
        for (int i = 0; i < NL; ++i) y[i] = lb[i * LN + ((wr - dl[i]) & lmask)];
        sShim += aG * (shim - sShim); sNorm += aG * (norm - sNorm); if (shim == 0 && sShim < 1e-7) sShim = 0;
        if (sShim > 0) shimmerLines(y);
        for (int i = 0; i < NL; ++i) { zd[i] = g[i] * (1 - bd[i]) * y[i] + bd[i] * zd[i]; y[i] = zd[i]; }
        double sl = (y[0] + y[3]) + (y[4] + y[7]) + (y[8] + y[11]) + (y[12] + y[15]);   // side(i) = 0
        double sr = (y[1] + y[2]) + (y[5] + y[6]) + (y[9] + y[10]) + (y[13] + y[14]);   // side(i) = 1
        for (int k = 0; k < nt[0]; ++k) sl += ts[0][k] * lb[tl[0][k] * LN + ((wr - td[0][k]) & lmask)];
        for (int k = 0; k < nt[1]; ++k) sr += ts[1][k] * lb[tl[1][k] * LN + ((wr - td[1][k]) & lmask)];
        oL = sNorm * sl; oR = sNorm * sr;
        // the time-varying part of the matrix: line pairs (2k, 2k + 1) rotated by angles that follow the LFOs (the angles move
        // by under 0.001 rad in kCtl samples, so they are worked out at that rate; the matrix is orthogonal at every sample)
        if (kr == 0) {
            for (auto& o : lfo) o.step();
            for (int k = 0; k < NL / 2; ++k) {
                const double t = kTilt * (k & 1 ? lfo[k >> 1].c : lfo[k >> 1].s), r = 1 / (1 + t * t); rc[k] = (1 - t * t) * r; rs[k] = 2 * t * r;
            }
        }
        if (++kr == kCtl) kr = 0;
        for (int k = 0; k < NL / 2; ++k) {
            const double a = y[2 * k], b = y[2 * k + 1]; y[2 * k] = rc[k] * a - rs[k] * b; y[2 * k + 1] = rs[k] * a + rc[k] * b;
        }
        for (int s = 1; s < NL; s <<= 1)   // the Hadamard, as a fast Walsh-Hadamard transform
            for (int i = 0; i < NL; i += 2 * s)
                for (int j = i; j < i + s; ++j) { const double a = y[j], b = y[j + s]; y[j] = a + b; y[j + s] = a - b; }
        for (int i = 0; i < NL; ++i) {   // into each line through its allpass
            float* a = &ab[i * AN]; const double x = 0.25 * y[i] + (side(i) ? vr : vl), dd = a[(wr - da[i]) & amask], u = x + kApG * dd;
            a[wr & amask] = (float)u; lb[i * LN + (wr & lmask)] = (float)(dd - kApG * u);
        }
        wr = (wr + 1) & 0x3fffffff;
    }
};

// ---------------------------------------------------------------- parameters
struct Params {
    double volume = 3, treble = 5, bass = 2, body = 3, cut = 2, master = 7, glass = 2, clip = 0;
    double drive = 0, fuzz = 0, level = 5; // the pedal in front: 0..10 (drive 0 = out), overdrive..fuzz blend, its output
    // (the effects' levels default to off here, the renderer's and the tests' convention; every other default is the plug-in's)
    double chorus = 0, rate = 3, chorusFb = 0;          // chorus amount 0..10 (0 = off), rate 0..10, feedback 0..10
    double delayMix = 0, delayMs = 380, feedback = 4, age = 3;   // echo 0..10, ms, repeats 0..10, age 0 (digital) .. 10 (tape)
    double hallMix = 0, decay = 5, shimmer = 0;         // reverb 0..10, decay 0..10 (1.6 s .. 25 s), shimmer 0..10
    double swell = 0;                      // 0 off .. 10 (1.6 s)
    double sag = 0;                        // 0 (stiff supply, switched out) .. 10
    double inputVolts = 1.6, trimDb = 0;
    // (2.2.0) "Speaker out", the output switch (the plug-in's last parameter): 0 Line (the speaker terminals, for a player's own
    // IR or cab: the speaker's electrical load stays in the power section's and Glass's loop, the speaker and close-mic filters
    // are bypassed), 1 Cab (the cabinet heard from in front, no mic: Mic (classic) with the estimated capture-mic signature
    // taken out), 2 Mic (classic) (the fitted close-mic curve, the default: bit-identical to 2.2's output when settled there),
    // 3 Mic (SM57) (Cab with a model of an SM57 on the cone's center, 2.5 cm away). Each position has one fixed loudness trim;
    // the air (chorus, echo, reverb) stays after the switch. Switching glides (Engine::cabWt, two 7.6 ms poles): every path's
    // filters always run, so nothing restarts. (handoffs/MIC_MODEL.md: the model, its sources and its coefficients)
    int cabMode = 2;
    bool operator==(const Params&) const = default;
};

// ---------------------------------------------------------------- circuit blocks beyond JfetKit
// J201 differential pair: drains on Rd from Vp, each source through Rs to the tail node, tail Rt to ground; both gates driven.
// Unknowns: tail voltage and the two drain currents, solved every sample (Newton from the last solution, a bracketed fallback).
struct JPair {
    double Vn = 0; double Vp = 24, Rd = 47e3, Rs = 47, Rt = 47e3, vt = 0, i1 = 0, i2 = 0, q1 = 0, q2 = 0;
    inline double d1() const { return Vp - Rd * i1; }
    inline double d2() const { return Vp - Rd * i2; }
    inline double s1() const { return vt + Rs * i1; }
    inline double s2() const { return vt + Rs * i2; }
    // (2.2 fidelity, item 2) each J201's channel sits behind the card's 1-ohm Rs and Rd (jk::J201::RS, RD): the equations below
    // take the channel at its intrinsic nodes, the source RS and the drain RD further from the terminals (exact, folded into the
    // pair's own resistances); d1(), s1() above are the terminals the networks see, s1i(), s2i() the intrinsic sources (a gate
    // junction's reference)
    static constexpr double kRS = jk::J201::RS, kRD = jk::J201::RD;
    inline double s1i() const { return vt + (Rs + kRS) * i1; }
    inline double s2i() const { return vt + (Rs + kRS) * i2; }
    // (2.2.0) a NaN gate or state: the pair's states and outputs NaN (its bracketed fallback would close on a finite answer)
    inline bool poisoned(double g1, double g2) { if (jk::fin(g1) && jk::fin(g2) && jk::fin(vt) && jk::fin(i1) && jk::fin(i2)) return false; vt = i1 = i2 = jk::kNaN; return true; }
    void solve(double g1, double g2) {
        if (poisoned(g1, g2)) return;
        auto F = [&](const double* y, double* r) {
            const double a = y[0] + (Rs + kRS) * y[1], b = y[0] + (Rs + kRS) * y[2];
            r[0] = (jk::J201::chId(g1 - a, Vp - (Rd + kRD) * y[1] - a) - y[1]) * 1e4;
            r[1] = (jk::J201::chId(g2 - b, Vp - (Rd + kRD) * y[2] - b) - y[2]) * 1e4;
            r[2] = (y[1] + y[2] - (y[0] - Vn) / Rt) * 1e4;
        };
        double x[3] = {vt, i1, i2}; const double sc[3] = {1.0, 1e-4, 1e-4};
        if (jk::newton<3>(F, x, sc, 12, 1e-11, false) < 1e-11 && x[1] >= 0 && x[2] >= 0) { vt = x[0]; i1 = x[1]; i2 = x[2]; return; }
        robust(g1, g2);
    }
    // the same equations by Newton with their exact Jacobian, eliminated in closed form (each drain current enters only its own
    // side's equation and the tail's): one model evaluation a step instead of four, the same step limit and stopping rule
    double rRt = 1 / 47e3, kd = 47e3 + 47, rsi = 48, rdi = 47e3 + 1, pvt = 0, pi1 = 0, pi2 = 0;   // set by constants(); the previous solution
    void constants() { rRt = 1 / Rt; rsi = Rs + kRS; rdi = Rd + kRD; kd = rdi + rsi; }
    void solveFast(double g1, double g2) {
        if (poisoned(g1, g2)) return;
        // start from the last two samples' solutions, extrapolated (only the step count changes)
        double x0 = 2 * vt - pvt, x1 = 2 * i1 - pi1, x2 = 2 * i2 - pi2; pvt = vt; pi1 = i1; pi2 = i2;
        for (int it = 0; it <= 12; ++it) {
            const double a = x0 + rsi * x1, b = x0 + rsi * x2, vd1 = Vp - rdi * x1 - a, vd2 = Vp - rdi * x2 - b; double gm1, gd1, gm2, gd2;
            const double u0 = jk::J201::chIdd(g1 - a, vd1, gm1, gd1) - x1, u1 = jk::J201::chIdd(g2 - b, vd2, gm2, gd2) - x2;
            const double u2 = x1 + x2 - (x0 - Vn) * rRt;
            if (std::max(std::abs(u0), std::max(std::abs(u1), std::abs(u2))) * 1e4 < 1e-11) {
                if (x1 >= 0 && x2 >= 0) { vt = x0; i1 = x1; i2 = x2; return; }
                break;
            }
            if (it == 12) break;
            const double J00 = -(gm1 + gd1), J01 = -gm1 * rsi - gd1 * kd - 1, J10 = -(gm2 + gd2), J12 = -gm2 * rsi - gd2 * kd - 1;
            const double r01 = 1 / J01, r12 = 1 / J12;   // both <= -1 (never zero)
            const double d0 = (-u2 + u0 * r01 + u1 * r12) / (-rRt - J00 * r01 - J10 * r12);
            const double d1 = (-u0 - J00 * d0) * r01, d2 = (-u1 - J10 * d0) * r12;
            const double lim = std::max(1.0, std::max(std::abs(d0) * 0.5, std::max(std::abs(d1), std::abs(d2)) * 0.5e4));
            x0 += d0 / lim; x1 += d1 / lim; x2 += d2 / lim;
            if (lim == 1 && x1 >= 0 && x2 >= 0) {   // a full step small enough that the bound (jk::kSmallStep2) meets the stopping rule
                const double g1s = -(d0 + rsi * d1), g1d = -(kd * d1 + d0), g2s = -(d0 + rsi * d2), g2d = -(kd * d2 + d0);
                const double na = x0 + rsi * x1, nb = x0 + rsi * x2;
                if (g1s * g1s + g1d * g1d < jk::kSmallStep2 && g2s * g2s + g2d * g2d < jk::kSmallStep2
                    && jk::jfetInBound(g1 - a, vd1) && jk::jfetInBound(g2 - b, vd2)
                    && jk::jfetInBound(g1 - na, Vp - rdi * x1 - na) && jk::jfetInBound(g2 - nb, Vp - rdi * x2 - nb)) { vt = x0; i1 = x1; i2 = x2; return; }
            }
        }
        robust(g1, g2);
    }
    void robust(double g1, double g2) {
        // for a tail voltage each side's current is a monotone 1-D solve, and the tail balance falls as the tail rises
        auto side = [&](double g, double t, double& ii) {
            ii = jk::solve1([&](double i) { const double s = t + (Rs + kRS) * i; return jk::J201::chId(g - s, Vp - (Rd + kRD) * i - s) - i; }, 0.0, Vp / Rd, ii, 1e-14, 1e-11);
            return ii;
        };
        vt = jk::solve1([&](double t) { return side(g1, t, i1) + side(g2, t, i2) - (t - Vn) / Rt; }, 0.0, Vp, vt, 1e-10, 1e-6);
        side(g1, vt, i1); side(g2, vt, i2);
    }
    void settle(double vb) { constants(); vt = vb + 0.4; i1 = i2 = 0.5 * (vt - Vn) / Rt; for (int k = 0; k < 6; ++k) solve(vb, vb); q1 = d1(); q2 = d2(); pvt = vt; pi1 = i1; pi2 = i2; }
};

// (2.2) first-order antiderivative antialiasing (Parker, Zavalishin & Le Bivic, DAFx 2016) for the tabulated memoryless
// stages, by Rootstock (rootstock::dsp::TabulatedCurve): each stage's exact solve sampled on its table's grid and joined
// linearly, with its antiderivative integrated exactly, and the stage's output is the curve's mean along the last step (the
// mean of the curve over [last input, input], exact for any step with no small-step threshold), so what a hard-clipping stage
// makes above half the inner rate folds back about 10 dB less. Its state (rootstock::dsp::TabulatedAdaa1, one per output):
// the last input, and the antiderivative there. The curve is handed over at each call, not kept, since an engine is copied
// (the browser player's snapshots). After a reset (the stage solved exactly outside its table) the first output is the curve
// at the input itself. (The cubic cells beside them serve the stages' plain lookups.)
// (2.2 fidelity, item 1) THE CURVES ARE CUBIC. Joined linearly, a table's error is periodic in the cell (h^2 f''/8 at its middle,
// a kink at every knot), and a note sweeping the cells reads it as a comb of false harmonics far above the true ones (the
// UH-20's and Hanwell's fid finding; Catmull-Rom's three-point slopes, exact to h^3, still sat 54 dB over ngspice at Hanwell's
// clean speaker). CubicCurve joins the same samples by cubic Hermite cells whose slopes at the knots are the five-point
// (fourth-order) central difference, (y[k-2] - 8 y[k-1] + 8 y[k+1] - y[k+2]) / 12h (within two knots of an end, the
// three-point), so the interpolant is C1 and exact to h^4; its mean over a step is the cells' quartic antiderivative, exact,
// with no cancellation (inside one cell, the mean of the cubic in closed form). The ends as Rootstock's: held, or extended
// with the end slope. Same interface as rsd::TabulatedCurve (build, f, mean), so the stages and Adaa read either.
struct CubicCurve {
    enum class Ends { Hold, Extend };
    void build(const double* s, int n, double xmin, double xmax, Ends ends = Ends::Hold) {
        n = std::max(n, 3); N = n - 1; x0 = xmin; h = (xmax - xmin) / N; ih = 1 / h; e = ends;
        std::vector<double> m((size_t)n);   // slopes per cell (h times d/dx)
        for (int k = 0; k < n; ++k) {
            if (k >= 2 && k + 2 < n) m[(size_t)k] = (s[k - 2] - 8 * s[k - 1] + 8 * s[k + 1] - s[k + 2]) / 12.0;
            else if (k == 0) m[0] = (-3 * s[0] + 4 * s[1] - s[2]) / 2.0;
            else if (k == n - 1) m[(size_t)k] = (3 * s[k] - 4 * s[k - 1] + s[k - 2]) / 2.0;
            else m[(size_t)k] = 0.5 * (s[k + 1] - s[k - 1]);
        }
        c.assign((size_t)N, {}); P.assign((size_t)N + 1, 0.0);
        for (int k = 0; k < N; ++k) {
            const double y0 = s[k], y1 = s[k + 1], m0 = m[(size_t)k], m1 = m[(size_t)k + 1];
            c[(size_t)k] = {y0, m0, 3 * (y1 - y0) - 2 * m0 - m1, 2 * (y0 - y1) + m0 + m1};
            const auto& q = c[(size_t)k]; P[(size_t)k + 1] = P[(size_t)k] + h * (q[0] + q[1] / 2 + q[2] / 3 + q[3] / 4);
        }
        y0e = s[0]; y1e = s[N]; sl0 = m[0] * ih; sl1 = m[(size_t)N] * ih;
    }
    int size() const { return N + 1; }
    double xmin() const { return x0; }
    double xmax() const { return x0 + h * N; }
    inline double f(double x) const {
        const double u = (x - x0) * ih;
        if (!(u > 0)) return u != u ? u : y0e + (e == Ends::Extend ? sl0 * (x - x0) : 0.0);
        if (u >= N) return y1e + (e == Ends::Extend ? sl1 * (x - xmax()) : 0.0);
        const int i = (int)u; const double t = u - i; const auto& q = c[(size_t)i];
        return ((q[3] * t + q[2]) * t + q[1]) * t + q[0];
    }
    // the mean of the interpolant over [a, b]: inside one cell (or one end region) in closed form, else the partial cells'
    // integrals and the whole cells' between, over the length
    inline double mean(double a, double b) const {
        if (a == b) return f(a);
        if (b < a) std::swap(a, b);
        if (a != a || b != b) return a + b;   // (a NaN stays NaN)
        const double ua = (a - x0) * ih, ub = (b - x0) * ih;
        const int ca = cellOf(ua), cb = cellOf(ub);
        if (ca == cb) return cellMean(ca, ua, ub);
        const double ea = ca + 1.0, eb = (double)cb;   // the right edge of a's cell, the left edge of b's (in cells)
        double sum = (ea - ua) * cellMean(ca, ua, ea) + (ub - eb) * cellMean(cb, eb, ub);
        if (cb > ca + 1) sum += (P[(size_t)cb] - P[(size_t)(ca + 1)]) * ih;
        return sum / (ub - ua);
    }
private:
    // -1 below the table, N above it, else the cell
    inline int cellOf(double u) const { return u < 0 ? -1 : (u >= N ? N : (int)u); }
    // the mean over [ua, ub] (table units) inside cell k: the cubic's mean in closed form; the end regions held or extended
    inline double cellMean(int k, double ua, double ub) const {
        if (k < 0) return y0e + (e == Ends::Extend ? sl0 * h * 0.5 * (ua + ub) : 0.0);
        if (k >= N) return y1e + (e == Ends::Extend ? sl1 * h * (0.5 * (ua + ub) - N) : 0.0);
        const double ta = ua - k, tb = ub - k; const auto& q = c[(size_t)k];
        return q[0] + q[1] * 0.5 * (ta + tb) + q[2] * (ta * ta + ta * tb + tb * tb) / 3 + q[3] * (ta + tb) * (ta * ta + tb * tb) * 0.25;
    }
    std::vector<std::array<double, 4>> c; std::vector<double> P;
    double x0 = 0, h = 1, ih = 1, y0e = 0, y1e = 0, sl0 = 0, sl1 = 0; int N = 1; Ends e = Ends::Hold;
};
// first-order ADAA through a CubicCurve (as rsd::TabulatedAdaa1: the state is the last input)
struct CubicAdaa1 {
    double x1 = 0;
    void reset(double x0 = 0) { x1 = x0; }
    inline double process(const CubicCurve& t, double x) { const double y = t.mean(x1, x); x1 = x; return y; }
    double previousInput() const { return x1; }
};
struct Adaa {
    CubicAdaa1 a, b; bool on = false;
    void reset() { on = false; }
    inline double one(const CubicCurve& c, double x) { if (!on) { a.reset(x); on = true; } return a.process(c, x); }
    inline void two(const CubicCurve& c, const CubicCurve& d, double x, double& y, double& z) {
        if (!on) { a.reset(x); b.reset(x); on = true; } y = a.process(c, x); z = b.process(d, x);
    }
};

// (2.2, review) J201::openBelow (a gate's opening voltage for its source resistance: a bisection, about 1.5 us) for a resistance
// that glides: solved exactly when asked, else kept while the resistance stays within 5% of the one it was solved for (the
// opening voltage moves 1.2 mV per 5%: below it the gate's current is under 1e-9 V across the resistance, either way)
struct OpenCache {
    double r = -1, v = 0;
    double get(double rth, bool exact) { if ((exact && rth != r) || r <= 0 || std::abs(rth / r - 1) > 0.05) { r = rth; v = jk::J201::openBelow(rth); } return v; }   // (exact at the resistance it holds: kept, the same value)
};

// a gate fed through a coupling capacitor from a low-impedance source (an op-amp output through Rs), leaked by Rg to a bias
// voltage; the gate junction conducts once it is forward-biased against its own source (the J201 vendor diode).
// Cm (2.2, review): the stage's input capacitance at the gate, to ground: its Cgs and its Cgd times the stage's gain (Miller),
// at the operating point, as ngspice's AC analysis of the netlist reads it at the gate (a constant shunt from 100 Hz to 20
// kHz). Against a 1n coupling into 1M it is a capacitive divider (-0.19 dB above 1 kHz at the pedal's first stages, 22 pF)
// and moves the high-pass: without it the pedal ran 0.2-0.3 dB hot of the netlist, and 2.2.0's fuzz up to 1.6 dB hot in
// its gating knee. Its trapezoidal companion (conductance gm, history jm) joins the leak in the gate's Thevenin source
inline bool wornOn = false; inline double wornR = 0;   // a worn wiper on the second gang: ohms in series, under 0 = open
inline double bS[12] = {}, bN[12] = {}, bH[12] = {}; inline bool batOn = false;   // the battery study: X57 1 = record each capacitor's mean voltage while batOn, 2 = hold it there
inline bool batM(int k) { return !X[59] || (((int) X[59]) >> k & 1); }   // X59: which slots (bits), 0 = all
inline double bat(int k, double v) { if (!batM(k)) return v; if (X[57] == 1) { if (batOn) { bS[k] += v; bN[k] += 1; } return v; } return X[57] == 2 ? bH[k] : v; }
struct CoupledGate {
    int pin = 0;
    int slot = 0;
    double Rs = 4.7e3, C = 0.39e-6, Rg = 100e3, Vb = 4, Cm = 0, h = 0, gm = 0, jm = 0, vc = 0, ic = 0;
    void build(double fs) { h = 1 / (2 * C * fs); gm = 2 * Cm * fs; constants(); }
    void reset() { vc = ic = 0; jm = gm * Vb; }   // (the gate at rest: at its bias, no current in Cm)
    inline double tick(double vin, double vsrc) {
        const double veq = vin - vc - h * ic, req = Rs + h;
        const double rth = 1 / (1 / req + 1 / Rg + gm), vth = (veq / req + Vb / Rg + jm) * rth;
        const double vg = jk::gateClamp(vth, rth, vsrc);
        const double i = (veq - vg) / req;
        vc += h * (i + ic); ic = i; jm = 2 * gm * vg - jm;
        return vg;
    }
    // the same, its constant divider worked out once (constants()) and the clamp's opening test precomputed
    double req = 1, rreq = 1, rth = 1, aG = 1, aB = 0, aJ = 0, vopen = 1; OpenCache oc;
    void constants(bool exact = true) {   // (exact false: while a knob glides the source resistance, the opening voltage cached)
        req = Rs + h; rreq = 1 / req;
        if (gm > 0) { rth = 1 / (1 / req + 1 / Rg + gm); aG = rth / req; aB = rth / Rg; aJ = rth; }
        else { rth = req * Rg / (req + Rg); aG = Rg / (req + Rg); aB = req / (req + Rg); aJ = 0; }
        vopen = oc.get(rth, exact);
    }
    // the network alone, nothing at its far end but an op-amp's input (2.2.2, the pedal's overdrive): linear, no gate to conduct
    void constantsOpen() { req = Rs + h; rreq = 1 / req; rth = 1 / (1 / req + 1 / Rg + gm); aG = rth / req; aB = rth / Rg; aJ = rth; }
    inline double tickOpen(double vin) {
        const double veq = vin - vc - h * ic, v = veq * aG + Vb * aB + aJ * jm, i = (veq - v) * rreq;
        vc += h * (i + ic); ic = i; jm = 2 * gm * v - jm; return v;
    }
    inline double tickFast(double vin, double vsrc) {
        const double veq = vin - vc - h * ic;
        const double vth = veq * aG + Vb * aB + aJ * jm;
        const double vg = jk::gateClampFast(vth, rth, vsrc, vopen);
        const double i = (veq - vg) * rreq;
        vc += h * (i + ic); ic = i; jm = 2 * gm * vg - jm;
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
        // what the conducting junction takes off u (u less the junction's voltage above the source): 0 below the opening
        // voltage (a volt of zeros, then held), the exact solve's above, to the table's end
        std::vector<double> cv((size_t)n + 1 + 256, 0.0);
        for (int i = 0; i <= n; ++i) cv[(size_t)(256 + i)] = (vopen + i * kTh) - y[(size_t)i];
        gc.build(cv.data(), (int)cv.size(), vopen - 1, vopen + n * kTh, CubicCurve::Ends::Hold);
        gEnd = vopen + n * kTh;
    }
    CubicCurve gc; double gEnd = 0;   // the junction's conduction (for tickAdaa) and where its table ends
    // (2.2) tickTable with antiderivative antialiasing of the junction: the gate's voltage above its source is a memoryless
    // function of u, u itself less what the conducting junction takes off it (0 below the opening voltage), taken as its mean
    // over the last step (Adaa): u's mean is (u + its last value) / 2, the conduction's from its table. (Averaging only the
    // conduction left the loop without its lag but let 7.5 dB more of the phase inverter's aliasing through at Volume 10; the
    // lag is answered at the Glass pickoff instead.) The power pair's gates (beyond the table: the exact solve, and the state
    // starts again)
    Adaa ad;
    inline double tickAdaa(double vin, double vsrc) {
        const double veq = vin - vc - h * ic, vth = veq * aG + Vb * aB + aJ * jm, u = vth - vsrc;
        if (!(u < gEnd)) { ad.reset(); const double vg = jk::gateClampFast(vth, rth, vsrc, vopen);   // (2.2.0: !(u < gEnd): a NaN takes the exact solve, never a table index)
            const double c = (veq - vg) * rreq; vc += h * (c + ic); ic = c; if (X[57] && slot) { vc = bat(slot, vc); if (X[57] == 2 && batM(slot)) ic = 0; } jm = 2 * gm * vg - jm; return vg; }
        const double up = ad.on ? ad.a.previousInput() : u, G = 0.5 * (u + up) - ad.one(gc, u);
        const double vg = vsrc + G, c = (veq - vg) * rreq;
        vc += h * (c + ic); ic = c; if (X[57] && slot) { vc = bat(slot, vc); if (X[57] == 2 && batM(slot)) ic = 0; } jm = 2 * gm * vg - jm;
        return vg;
    }
    inline double clampTable(double u) const {   // the junction's voltage for u = vth - vsrc >= vopen
        if (u != u) return u;   // (2.2.0: a NaN stays NaN)
        const double p = (u - vopen) * kTrh;
        if (!(p >= 0) || p >= (double)ct.size()) return jk::gateClampFast(u, rth, 0, vopen);   // (2.2.0: range-safe)
        const int i = (int)p;
        if (i >= (int)ct.size()) return jk::gateClampFast(u, rth, 0, vopen);
        const double t = p - i; const auto& k = ct[(size_t)i]; return ((k[3] * t + k[2]) * t + k[1]) * t + k[0];
    }
    inline double tickTable(double vin, double vsrc) {
        const double veq = vin - vc - h * ic, vth = veq * aG + Vb * aB + aJ * jm, u = vth - vsrc;
        const double vg = u >= vopen ? vsrc + clampTable(u) : vth;
        const double vk = pin == 1 ? vth : vg, i = (veq - vk) * rreq;
        vc += h * (i + ic); ic = i; jm = 2 * gm * vk - jm; if (pin == 2) { vc = 0; ic = 0; }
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
    CubicCurve ly;               // the output as a Rootstock curve (for Adaa)
    // vdd, rd, rs: the gain stage (rs unbypassed; 0 = the source grounded); rf: the follower's source resistor; the gate-voltage
    // range [lo, hi]. Follower only (rd < 0): the table is the follower's source voltage against its gate.
    // rl (2.2, review): what the follower drives through its coupling capacitors, a resistance to the follower's resting voltage
    // (the capacitors hold it), at the gate voltage vr (a follower alone; a gain stage rests at 0). Without it the pedal's
    // followers ran unloaded and the pedal 0.1 dB hot of the netlist (the input follower into the Drive pot and the fuzz's
    // divider)
    // stop (2.2.2): the table is over the voltage of an op-amp that drives the gate through this resistor. The gate's conduction is
    // then part of the memoryless stage (the op-amp holds its voltage, so nothing charges) and is solved with it: the gate's
    // current drops across the stopper and flows out through the source resistor
    StageTable(double vdd, double rd, double rs, double rf, double vlo, double vhi, double rl = 0, double vr = 0, double stop = 0) : lo(vlo), hi(vhi), NC((int)std::lround((vhi - vlo) * rh)), src(rd >= 0 && rs > 0 && stop <= 0) {
        jk::GainFollower gf; gf.a.Vdd = vdd; gf.a.Rd = rd; gf.a.Rs1 = 0; gf.a.Rs2 = rs > 0 ? rs : 1e-6; gf.a.Cs = 0; gf.Rf = rf;
        auto fol = [&](double vg, double G, double vq) {   // a follower: vs = rf (id + ig - G (vs - vq)), falling in vs; bisection to adjacent doubles
            double a = -2 * vdd, b = 2 * vdd;
            for (int it = 0; it < 200; ++it) { const double c = 0.5 * (a + b); if (c <= a || c >= b) break;
                if (rf * (jk::J201::id(vg - c, vdd - c) + jk::J201::ig(vg - c) - G * (c - vq)) > c) a = c; else b = c; }
            return 0.5 * (a + b);
        };
        const double G = rl > 0 ? 1 / rl : 0.0; double J = 0, vq = 0;   // the load as GainFollower's companion: G vf - J
        if (rd >= 0) { gf.prepare(384000); J = G * gf.vf0; for (double v = 0; v > lo; v -= 0.05) gf.tick(v, G, J); }   // walk out from rest
        else if (G > 0) vq = fol(vr, 0.0, 0.0);
        double gw = 0.7;   // (stop: the last conducting gate, where the next solve starts)
        auto solve = [&](double vg, double& out, double& vs) {
            if (rd < 0) { out = fol(vg, G, vq); vs = 0; return; }
            if (stop > 0) {   // the gate from (vg - g) / stop = Ig(g - vs), vs with that current through the source resistor
                const double vb = vg, gr = 1 / stop; double ig = 0, dg = 0;
                auto at = [&](double g) { const double i = (vb - g) * gr; for (int k = 0; k < 2; ++k) { gf.a.jc = i; gf.tick(g, G, J); } ig = jk::J201::igd(g - gf.a.vs, dg); return i - ig; };
                for (int k = 0; k < 3; ++k) { gf.a.jc = 0; gf.tick(vb, G, J); }
                if (jk::J201::igd(vb - gf.a.vs, dg) * stop >= 1e-9) {
                    double a = 0, b = vb, g = std::min(vb, gw);   // i - Ig falls as g rises
                    for (int it = 0; it < 200; ++it) {
                        const double fx = at(g); if (fx > 0) a = g; else b = g;
                        double n = g + fx / (gr + dg); if (!(n > a && n < b)) n = 0.5 * (a + b);
                        if (std::abs(n - g) < 1e-12 || b - a < 1e-13) { g = n; break; } g = n;
                    }
                    at(g); gw = g;
                }
                out = gf.vf; vs = 0; return;
            }
            for (int k = 0; k < 3; ++k) gf.tick(vg, G, J);   // warm from the neighbouring point; converged, it has no memory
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
        ly.build(y.data(), NC + 1, lo, hi, CubicCurve::Ends::Hold);   // (held at its ends, as the cells are)
    }
    // the output with antiderivative antialiasing (vs as operator() gives it, at v itself: the gate-conduction tests use it)
    inline double adaa(double v, Adaa& a, double& vs) const {
        if (v != v) { vs = v; return v; }   // (2.2.0: a NaN stays NaN, and never reaches a table index or Rootstock's curve)
        double p = (v - lo) * rh; if (!(p >= 0)) p = 0; if (p > NC - 1e-9) p = NC - 1e-9;
        const int i = (int)p; const double t = p - i;
        if (src) { const auto& q = cs[(size_t)i]; vs = ((q[3] * t + q[2]) * t + q[1]) * t + q[0]; } else vs = 0;
        return a.one(ly, v);   // (beyond the table: held at its ends)
    }
    // cubic Hermite: from the cell's coefficients, 3 multiply-adds each (beyond the range: held at its ends)
    inline double operator()(double v, double& vs) const {
        if (v != v) { vs = v; return v; }   // (2.2.0: a NaN stays NaN)
        double p = (v - lo) * rh; if (!(p >= 0)) p = 0; if (p > NC - 1e-9) p = NC - 1e-9;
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

// (2.2, speed) A J201 stage whose source resistor is bypassed by a large capacitor (V1: 100R || 470u; the Top Boost stage:
// 3.3k || 10u, with its DC-coupled follower) has its source pinned at the capacitor's voltage within a fraction of a millivolt
// (the capacitor's companion conductance, 2 C fs, is 361 S and 7.7 S at 384 kHz). So for a given gate-to-capacitor voltage u
// the stage's current, drain and follower voltages are a fixed function of u, solved exactly once (the stage's own solver,
// its capacitor held at its resting voltage) and tabulated as cubic Hermite cells of 1/1024 V on the exact values and slopes.
// Per sample: the table at u, then the capacitor advanced by the current, as the full solve does. What the table leaves out
// is the capacitor's own movement in the stage's drain-source voltage (the Early effect over its swing): under -100 dB.
// Outside the table, the exact solve.
struct BypassTable {
    static constexpr double h = 1.0 / 1024, rh = 1024;
    double lo = -6, hi = 3, voff0 = 0; int NC = 0;
    std::vector<std::array<double, 4>> ti, tf;   // the current; the follower's source (GainFollower) or the drain (CSStage)
    CubicCurve cI, cF;                  // the same as Rootstock curves (for Adaa)
    template <class Solve> void build(double vlo, double vhi, double v0, Solve&& solve) {   // solve(u, I&, out&)
        lo = vlo; hi = vhi; voff0 = v0; NC = (int)std::lround((hi - lo) * rh);
        std::vector<double> I(NC + 1), F(NC + 1), dI(NC + 1), dF(NC + 1);
        for (int k = 0; k <= NC; ++k) {
            const double u = lo + k * h, e = 1e-6; double i0, f0, i1, f1, i2, f2;
            solve(u - e, i1, f1); solve(u + e, i2, f2); solve(u, i0, f0);
            I[k] = i0; F[k] = f0; dI[k] = (i2 - i1) / (2 * e) * h; dF[k] = (f2 - f1) / (2 * e) * h;
        }
        auto herm = [](double y0, double y1, double m0, double m1) { return std::array<double, 4>{y0, m0, 3 * (y1 - y0) - 2 * m0 - m1, 2 * (y0 - y1) + m0 + m1}; };
        ti.resize(NC); tf.resize(NC);
        for (int k = 0; k < NC; ++k) { ti[k] = herm(I[k], I[k + 1], dI[k], dI[k + 1]); tf[k] = herm(F[k], F[k + 1], dF[k], dF[k + 1]); }
        cI.build(I.data(), NC + 1, lo, hi); cF.build(F.data(), NC + 1, lo, hi);
    }
    // both outputs with antiderivative antialiasing; false outside the table (the caller solves exactly and resets a)
    inline bool adaa(double u, Adaa& a, double& I, double& F) const {
        const double p = (u - lo) * rh; if (!(p >= 0) || p >= NC) { a.reset(); return false; }
        a.two(cI, cF, u, I, F); return true;
    }
    // the same with the previous input given (V1's Glass nodes share one: blending two tables needs no state per table)
    inline bool adaaAt(double x1, double u, double& I, double& F) const {
        const double p = (u - lo) * rh, p1 = (x1 - lo) * rh; if (!(p >= 0) || p >= NC || !(p1 >= 0) || p1 >= NC) return false;
        I = cI.mean(x1, u); F = cF.mean(x1, u); return true;
    }
    inline bool operator()(double u, double& I, double& F) const {
        const double p = (u - lo) * rh; if (!(p >= 0) || p >= NC) return false;
        const int k = (int)p; const double t = p - k; const auto& a = ti[(size_t)k]; const auto& b = tf[(size_t)k];
        I = ((a[3] * t + a[2]) * t + a[1]) * t + a[0]; F = ((b[3] * t + b[2]) * t + b[1]) * t + b[0]; return true;
    }
};
// (2.2, speed) the limiter's current as a function of the voltage across it (a fixed series resistance: memoryless), the
// exact string solve tabulated the same way, 1/256 V cells over +/-16 V; outside, the exact solve
struct StringTable {
    static constexpr double h = 1.0 / 256, rh = 256; double lim = 16; int NC = 0; std::vector<std::array<double, 4>> c;
    void build(jk::DiodeString d, double range = 16) {
        lim = range;
        NC = (int)(2 * lim * rh); std::vector<double> y(NC + 1), m(NC + 1);
        for (int k = 0; k <= NC; ++k) { const double v = -lim + k * h, e = 1e-6; jk::DiodeString a = d, b = d, z = d; y[k] = z(v); m[k] = (b(v + e) - a(v - e)) / (2 * e) * h; }
        c.resize(NC);
        for (int k = 0; k < NC; ++k) c[k] = {y[k], m[k], 3 * (y[k + 1] - y[k]) - 2 * m[k] - m[k + 1], 2 * (y[k] - y[k + 1]) + m[k] + m[k + 1]};
        cy.build(y.data(), NC + 1, -lim, lim);
    }
    CubicCurve cy;   // the current as a Rootstock curve (for Adaa)
    inline bool adaa(double v, Adaa& a, double& i) const {   // the current with antiderivative antialiasing
        const double p = (v + lim) * rh; if (!(p >= 0) || p >= NC) { a.reset(); return false; }
        i = a.one(cy, v); return true;
    }
    inline bool operator()(double v, double& i) const {
        const double p = (v + lim) * rh; if (!(p >= 0) || p >= NC) return false;
        const int k = (int)p; const double t = p - k; const auto& a = c[(size_t)k]; i = ((a[3] * t + a[2]) * t + a[1]) * t + a[0]; return true;
    }
};

// Signal path (hardware/README.md, "The pedal in front"; netlist hardware/spice/drive.cir, checked by verify_drive.py).
// All on a 9 V rail (a 78L09 from the amp's 24 V), every pot 100k or less:
//   input:  100n -> J201 follower (gate 1M to 4.5 V, source 10k) -> 1u -> Drive (100k, a custom law, over 2k to ground, wiper)
//   first stage: wiper -> 1k -> 1n (1M to ground) -> OPA2192 follower -> 4.7k -> gate -> J201 stage (15k drain, 470R source) -> J201 follower (10k)
//     overdrive: 10k (+ Drive's seventh module, a 100k rheostat, below Drive 4.3) -> 27n (100k to ground) -> OPA2192 follower -> 2.2k -> gate -> the same stage (330R
//                source) + follower again -> 820R + Drive's second gang (10k lin) + 4.7n
//                (21 kHz at the bottom of Drive, 2.9 kHz at the top) -> J201 follower -> 1u
//     fuzz:      (its own) input follower -> 1u -> 82k / (5.62k + 30k gang) -> 10k -> 1n -> gate (1M) -> J201 stage (15k drain, 470R source)
//                + follower -> 10n -> OPA2192 inverter (100k in, 332k back: x3.32) -> 10k -> gate (1M, DC-coupled) -> J201 stage (14.3k drain,
//                source grounded) + follower -> 10k + 4.7n (3.1 kHz) -> J201 follower -> 1u -> OPA2192 inverter (100k in, 20k back)
//   output: the blend, 1u into Level, then the makeup (x4 at Drive 6, a Drive gang) as the output stage, an OPA2192 on the amp's rails;
//           a Drive gang divides the overdrive's side by the same makeup ahead of its summer
//   Fuzz: a 100k pot (a specific taper, fuzzLaw) from the overdrive's output to the fuzz's, its wiper into a J201 follower: the blend.
//   Level: 100k log, to the amp's input. Drive at 0 (a relay) takes the pedal out of the path.
// The overdrive is two gentle stages in a row (about x10 each): square-law JFET bending, mostly even harmonics, and a 160 Hz
// coupling into the first that keeps the low strings from swamping the stages. The fuzz stage has its source grounded and a
// 14.3k drain (2.35 V at rest on 9 V, x20 through its follower): it amplifies the softest note, and squares a harder one against cutoff above
// and its own gate's conduction through the 10k below; its gate is DC-coupled (2.2.0, F3), so nothing charges and its bias never
// shifts after the pick. (2.2.0's drain was 33k: it rested in its triode region at 0.6 V, x0.6, so soft notes and tails sat 20-28 dB
// under the overdrive and the level rose 3.6 dB per dB as a note passed its knee: it gated and crackled. 2.2.1.) The overdrive's gates are driven by op-amps (2.2.2), so they charge nothing either; a gate stopper and a small coupling capacitor keep the fuzz's own first stage from blocking.
// an op-amp's output swing, +/-lim, rounded within 20 mV as the netlists' clamp is (u - k ln(1 + e^((u - lim)/k)) + k
// ln(1 + e^((-u - lim)/k)), k = 20 mV): within lim - 0.5 V it is u to under 1e-12 V, so nothing is computed there
inline double swingLim(double u, double lim) {
    constexpr double k = 0.02;
    if (std::abs(u) < lim - 0.5) return u;
    // (softplus without overflow: z + ln(1 + e^-z) for z > 0; a drive can sit hundreds of volts past the swing)
    auto sp = [](double z) { return z > 0 ? z + std::log1p(std::exp(-z)) : std::log1p(std::exp(z)); };
    return u - k * sp((u - lim) / k) + k * sp((-u - lim) / k);
}
struct Pedal {
    // (kPedalSwing: the output stage's swing, an OPA2192 half on the amp's +/-17.75 V rails into the amp's input buffer, within 0.11 V
    // of them (2.2.0, the op-amp audit: 8 V, a TL072 on a charge pump no part list had, never shaped the sound: the stage peaks
    // at 8.17 V unlimited, and the amp's output is the same to 0.000 LU and difference R 1.00000 with the limit at 8, 8.6, 8.9 V or none)
    static constexpr double kVdd = 9.0, kBias = 4.5, kPedalSwing = RND_RAIL - 0.11;
    // (2.2, review: the lead's ruling) Level: the 2.2 law (a smooth audio law, 0.1 at half way) up to 5, then easing to 0.228 at 10,
    // where the hottest fuzz (35 V before Level: Drive 10, Fuzz 10, a hard pick) just reaches the output stage's 8 V; at 1.0 the
    // pedal could put 35 V into an input calibrated to 1.6 V at full scale. A specific-taper pot on this law
    static constexpr double kLevelLaw[11] = {0, 0.006898, 0.017603, 0.034215, 0.059994, 0.1, 0.130, 0.156, 0.181, 0.205, 0.228};
    // (the input follower drives the Drive pot, 102k, and the fuzz's divider, 82k + 11-19k (Drive's third gang: 15k taken,
    // within 0.005 dB of either end), each through 1u; the overdrive's first stage drives 10k + 27n into 100k, the fuzz's
    // its inverter's 1u into 100k: the tables' rl)
    static constexpr double kDrivePot = 100e3, kDriveLeg = 2e3;   // Drive's first gang: 100k over 2k to ground (below)
    // (2.2.2) BUFFERS AT THE OVERDRIVE'S TWO GATES. A hard pick makes a J201's gate conduct, and through 2.2.1's coupling capacitors
    // (1n, 27n) that charged them: the stages then conducted in ever narrower pulses, and from about 6 dB over a hard pick the
    // pedal itself got quieter (ngspice, a riff's note at Drive 10 into a hot amp: 3.5 dB lost over 12 dB of picking). Now each
    // coupling network ends at an OPA2192 half (its 6.4 pF there), and that drives the gate through a stopper, so a conducting
    // gate draws from the op-amp and charges nothing (the same note: 0.03 dB). kAheadA, kStopA: 1k ahead of the first capacitor
    // and 4.7k into the gate (10k in both places added 1.9 dB of hiss at Drive 1; these are at or under 2.2.1's). kStopC: 2.2k into the
    // second gate (its 10k stays ahead of the capacitor, where the leak and Drive's rheostat divide against it).
    // kBufTrimDb: the lighter first network passes a little more; the summer's gain takes it back
    static constexpr double kAheadA = 1e3, kStopA = 4.7e3, kStopC = 2.2e3, kOpC = 6.4e-12, kBufTrimDb = -0.18;
    static const StageTable& buf() { static const StageTable t(kVdd, -1, 0, 10e3, -4.0, 13.0, (kDrivePot + kDriveLeg) * 97e3 / (kDrivePot + kDriveLeg + 97e3), kBias); return t; }
    static const StageTable& od() { static const StageTable t(kVdd, 15e3, 470, 10e3, -14.0, 9.0, 110e3, 0, kStopA); return t; }
    static double envR(const char* n, double v) { const char* e = std::getenv(n); return e ? std::stod(e) : v; }
    static const StageTable& odF() { static const StageTable t(kVdd, 15e3, envR("FZ_RS1", 470), 10e3, -14.0, 3.0, 100e3); return t; }   // the fuzz's first stage
    // the overdrive's second stage: 330R under its source (470R in the first stage), making up the 0.9 dB its gate's 10k stopper
    // now divides against the 100k leak (below) (it held the pedal, over 15k, at its lowest level with bypass: now the summer's gain does). Between two of the
    // sanity suite's rules (scratchpad rsq.py, d6q.py): with 390R the switch-in at Drive 0.1 read -0.54 LU at the base (its floor
    // -0.5); with 300R the brief's "overdrive arriving" at Drive 6 read 9.6% at -18 dBFS (at most 8% + 1 dB). 330R, with the bass restored after
    // the stages (below): -0.19 to +0.44 LU, and 7.6%
    static const StageTable& od2() { static const StageTable t(kVdd, 15e3, 330, 10e3, -14.0, 9.0, 0, 0, kStopC); return t; }
    static const StageTable& fz() { static const double fs_ = X[70] ? X[70] : 1; static const StageTable t(kVdd / fs_, X[70] ? X[71] : envR("FZ_RD2", 14.3e3), envR("FZ_RS2", 0), 10e3, -14.0 / std::min(1.0, fs_), 3.0 / std::min(1.0, fs_)); return t; }
    static double fzS() { return X[70] ? X[70] : 1; }   // (2.2.1: 14.3k; 2.2.0's 33k left it nearly off at rest)
    // the output followers, each 1u into its side of the 100k blend pot (rl), resting at its tone filter's voltage
    static const StageTable& outO() { static const StageTable t(kVdd, -1, 0, 10e3, -1.0, 10.0, 100e3, od2().rest); return t; }
    static const StageTable& outFz() { static const StageTable t(kVdd, -1, 0, 10e3, -1.0, 10.0, 100e3, fzS() * fz().rest); return t; }
    CoupledGate gA, gF, odB, fzB; OnePole inHP, odLP, fzLP, odDC, fzDC, dLeg, fzIn;
    double sAF = 0, fzDiv = 0.18, fzDivT = 0.18, fzMake = 4, fzMakeT = 4, fs = 384000, a = 0.1, blend = 0, level = 0.1, sF = 0, bufRest = 0;
    double aT = 0.1, blendT = 0, levelT = 0.1, kS = 5.2e-4;   // the knobs' targets; a, blend and level glide to them (2 x 5 ms)
    // (2.2, review) the rest of Drive's gangs glide with them: the knob's position (the overdrive's low-pass gang, xd), the
    // bass restoration's gain (ksh) and the overdrive's makeup (odMk); the gates' source resistances follow the glided divides.
    // Set at once, a Drive move stepped the low-pass and the gates' dividers: a click on a sustained chord (-42 dB re the note,
    // Drive 6 -> 1)
    double xd = 0, xdT = 0, ksh = 0, kshT = 0, odMk = 1, odMkT = 1; int glN = 0; bool gl = false;
    // (2.2, review) each glide is two one-poles in a row (5 ms each, critically damped): a one-pole's rate jumps at the start, a
    // kink in the level that read as an HF burst (-60 dB re a chord on Drive 6 -> 1); the first poles' states
    double aM = 0.1, blendM = 0, levelM = 0.1, fzDivM = 0.18, fzMakeM = 4, xdM = 0, kshM = 0, odMkM = 1;
    double oR = 0, fR = 0; bool odRun = false, fzRun = false; double fzBi = 0, fzBiT = 0, fzBk = 0, fzRs = 220e3, fzTr = 0;   // the fuzz stage's bias: the second gang's divider (X60 volts at its top, X62 1 = the two-slope track) behind 220k and X61 uF
    const StageTable *tBuf = &buf(), *tOd = &od(), *tOdF = &odF(), *tOd2 = &od2(), *tFz = &fz(), *tOutO = &outO(), *tOutF = &outFz();   // (no static-guard check per call)
    Adaa aOd1, aOd2, aFz, aOo, aFo, aF1;   // the stages' antialiasing state (the input buffer stays clean: none)
    double* probe = nullptr;   // verification: the nodes hardware/verify/verify_drive.py compares
    void prepare(double s) {
        fs = s;
        for (auto* g : {&gA, &gF, &odB, &fzB}) { g->Rg = 1e6; g->Vb = 0; }
        // (2.2, the lead's ruling) the overdrive's second gate: 27n into 100k (3.3n into 1M before; the same 48 Hz corner). A
        // conducting gate charges its coupling capacitor through the 10k stopper and the leak lets it go: at 1M the bias shifted
        // ten times further, and a hard pick at Drive 10 then dipped up to 3.6 dB under the amp's static curve 20-60 ms on,
        // deeper than TS808-into-amp captures do on the same picks (the sanity suite's onset_duck cap)
        // (2.2, the switch-in fix: with the stopper and the follower that corner is 53 Hz, not 48; see kStopB)
        odB.Rg = kOdBRg;
        // (2.2.0, the coordinator's ruling 2026-12-15, F3) the fuzz stage's gate is DC-coupled: its 1n is shorted, so a
        // conducting gate charges nothing and its bias never shifts (with the 1n, a hard chord charged it through the stopper and
        // the stage sagged for 10-30 ms after the pick). The low cut moves ahead of the inverter: 10n into its 100k
        // (fzIn, 159 Hz; was 1u, 1.6 Hz), the same tight bass the 1n into 1M gave (158 Hz). fzB.C = 1 F stands for the short
        gA.C = 1e-9; gF.C = 1e-9; odB.C = 27e-9; fzB.C = 1.0;
        // (2.2, review) the stages' input capacitance at each gate (CoupledGate::Cm), from ngspice's AC analysis of
        // drive.cir.tmpl (the J201 card's junction capacitances at the operating point, Cgd times each stage's gain): 22.2 pF
        // at the two 15k / 470R first stages, 26.6 pF at the overdrive's second, 49.9 pF at the fuzz stage (2.2.1:
        // its gain at rest is x22 at the drain; 2.2.0's was 8.8 pF at x0.6)
        // (2.2.2: at the overdrive's two networks the op-amp's 6.4 pF instead; the stages' own sit behind 4.7k and 2.2k, over 1 MHz)
        gA.Cm = odB.Cm = kOpC; gF.Cm = 22.2e-12; fzB.Cm = 49.9e-12;
        odB.Rs = kOdBRs0;   // the stopper and the follower's own output resistance (and the seventh gang's rheostat: applyGlide)
        fzB.Rs = 10e3;         // the stopper, driven by the inverter
        gF.Rs = 10e3 + 82e3 * fzBottom(0) / (82e3 + fzBottom(0));   // the stopper and the fuzz divider's source resistance (it glides with Drive)
        for (auto* g : {&gA, &gF, &odB, &fzB}) g->build(fs);
        fzB.buildTable();   // (gF: its source resistance moves with Drive: the exact solve)
        inHP.hp(1.6, fs);                                    // 1u into the Drive pot
        dLeg.lp(1 / (2 * kPi * kShelfR * kShelfC), fs);   // the bass restoration's low-pass (10k into 680n, 23.4 Hz)
        odLP.lp(1 / (2 * kPi * odR(0.0) * 4.7e-9), fs); fzLP.lp(1 / (2 * kPi * 10.8e3 * 4.7e-9), fs);
        odDC.hp(1.6, fs); fzDC.hp(1.6, fs);                  // 1u into the 100k blend pot
        fzIn.hp(X[44] ? X[44] : 1 / (2 * kPi * 100e3 * 10e-9), fs);          // (F3) 10n into the inverter's 100k
        double vs; bufRest = buf()(kBias, vs); kS = 1 - std::exp(-1 / (0.005 * fs));
        reset();
    }
    void reset() {
        for (auto* b : {&inHP, &odLP, &fzLP, &odDC, &fzDC, &dLeg, &fzIn}) b->reset();
        // the coupling capacitors charged to their resting voltages
        gA.reset(); for (auto* q : {&aOd1, &aOd2, &aFz, &aOo, &aFo}) q->reset();
        snap(); restOd(); restFz(); odRun = fzRun = false;
    }
    // the knobs at their targets at once (reset, and the engine's prepare): no glide
    void snap(bool all = true) { aM = a = aT; blendM = blend = blendT; if (all) fzBi = fzBiT; levelM = level = levelT; fzDivM = fzDiv = fzDivT; fzMakeM = fzMake = fzMakeT; xdM = xd = xdT; kshM = ksh = kshT; odMkM = odMk = odMkT; applyGlide(true); gl = false; }
    // the gangs that rebuild something (the gates' source resistances, the low-pass), from the glided values
    void applyGlide(bool exact = false) {
        gA.Rs = (kDrivePot + kDriveLeg) * a * (1 - a) + kAheadA; gA.constantsOpen();   // the 1k and the wiper's source resistance
        gF.Rs = 10e3 + 82e3 * fzDiv; gF.constants(exact);                            // the stopper and the fuzz divider's (82k || its bottom)
        odLP.lp(1 / (2 * kPi * odR(xd) * 4.7e-9), fs);                         // the overdrive's treble roll-off, on Drive's second gang
        odB.Rs = kOdBStop + stopB(xd); odB.constantsOpen();   // the 10k, the follower and Drive's seventh module
    }
    // a path switched in starts from rest: its coupling capacitor charged, its filters at their resting voltages
    void restOd() { double vs; aOd2.reset(); aOo.reset(); odB.reset(); dLeg.reset(); odB.vc = od().rest; odLP.x1 = odLP.y1 = od2().rest; odDC.x1 = oR = outO()(od2().rest, vs); odDC.y1 = 0; }
    void restFz() { double vs; aF1.reset(); gF.reset(); odF()(0, vs); sAF = vs; aFz.reset(); aFo.reset(); fzB.reset(); fzB.vc = odF().rest; fzIn.reset(); sF = 0; fzLP.x1 = fzLP.y1 = fzS() * fz().rest; fzDC.x1 = fR = outFz()(fzS() * fz().rest, vs); fzDC.y1 = 0; }
    // (2.2, second pass) the overdrive's low-pass after its second stage: 820R plus a second gang of the Drive pot (10k lin)
    // into 4.7n, with the follower's output resistance (kFolR): 21 kHz at the bottom of the knob, 2.9 kHz at the top (3.1 kHz before). With the
    // fixed 3.1 kHz the pedal at its lowest took the Top Boost's chime off and sat 1-2.4 dB under bypass, more at the chimey
    // settings; overdrives darken as their gain comes up anyway
    static const rsd::AudioTaper& driveLaw() { static const rsd::AudioTaper t = expTaper(245.4); return t; }
    // (2.2, the switch-in fix) the J201 followers' output resistance (1/gm in parallel with their 10k): 630R, fitted to
    // drive.cir.tmpl's AC response of the low-pass above at Drive 0.1, 5 and 10 (within 0.01 dB to 20 kHz at each); the 800R
    // used before left the plug-in 0.17 dB darker than the netlist at 8 kHz, 0.25 at 10 kHz, at the bottom of the knob
    static constexpr double kFolR = 630;
    static double odR(double x) { return kFolR + 820 + 10e3 * clampd(x, 0, 1); }
    // (2.2, the switch-in fix) DRIVE'S SEVENTH MODULE: a 100k rheostat in series with the overdrive's second gate stopper, all in
    // at the bottom of the knob and out (0) from Drive 4.3 up (x 0.58; a smoothstep in the knob's position, flat at both ends).
    // At Drive 0.1 switching the pedal in thinned a clean amp's low end and thickened a lead's (the sanity suite's switch_in at
    // Volume 1.24: shape 1.07 dB on four real DIs, 1.54 on the chorus lead). Two causes, both at this gate: (1) its coupling,
    // 27n into 100k through the stopper and the follower (53 Hz, not the 48 the ruling below meant), which the bass restoration
    // (it restores the first gate's pole) leaves in: the pedal stood 2.5 dB under bypass at 62 Hz, 1.6 at 79 (ngspice's AC
    // analysis); (2) the second stage's even-order difference tones, generated after the first gate's cut and then lifted by
    // the restoration's shelf (x 2.6 at 62 Hz), 4-5 dB over a lead DI's own 62 Hz band at the pedal's output. With 110k in
    // series the gate's divide is 0.47 (0.90), so the second stage takes 5.6 dB less (and its difference tones, from the first
    // stage's and its own, partly canceling, fall further), and its corner falls to 28 Hz; the overdrive summer's gain (the
    // fifth module, odMakeLaw) gives the divide back. From Drive 4.3 up the gate is the ruling's, at Drive 10 exactly.
    // Its fade: out by Drive 2 (x 0.3, the first design), the rheostat moved the gate's corner and the stage's drive inside one
    // knob unit and Drive 1 -> 2 became a cliff (the cliffs check with Drive among the knobs: a 79 Hz shape step of 4.0 dB,
    // 2.5x its neighbours, at the base context and at Sag 10; 2.2.0 had 3.3, 1.7x). Out by x 0.529 the step moved
    // to Drive 2 -> 3 at Clip 10 (1.53 dB, 2.7x); out by x 0.58, at the base, Master 10, Sag 10, Clip 10 and clean contexts,
    // each step over the check's 1.5 dB floor is within 1.2x its larger neighbour (2.2.0: up to 2.5x, Master 10's 1 -> 2), and
    // Clip 10's 2 -> 3 is 1.36 dB. (Out by x 0.6 instead, the clean context's THD step from Drive 4 to 5, 2.2.0's overdrive
    // arriving, grew more: 4.52 in 2.2.0, 4.61 out by x 0.58, 4.66 out by x 0.6, the check's limit 4.5; Drive's map, kDriveKnob,
    // now spreads that arrival over Drive 3-7, so these Drive numbers are the map's before 2026-12-12.)
    // In the fade the gain given back is a little less than the divide (stopTrimDb, the same module's law: 0.06 dB at Drive
    // 0.1, 0.34 at 1, 0.17 at 2, 0.02 at 3): with the stage driven less, its gate conducts less on the picks, and given
    // back in full the pedal came out 0.2-0.8 LU louder at Drive 1-2 than 2.2.0 (bypass -> Drive 1 then a 1.1 LU loudness
    // step on the cliffs DI, over the check's 1.0); with the trim it is 2.2.0's within 0.1 LU at Drive 0-1 and 0.5 LU
    // over it at 2-3 (trimmed there too, the amp's own low-end response to the lower level brought the 1 -> 2 step back)
    static constexpr double kOdBStop = 10e3 + kFolR, kOdBRs0 = kOdBStop, kOdBRg = 100e3, kStopB = 100e3, kStopEnd = 0.58,
                            kTrimA = 0.05, kTrimC = 2.9;
    static double stopB(double x) { const double t = clampd(x / kStopEnd, 0, 1); return kStopB * (1 - t * t * (3 - 2 * t)); }
    static double stopTrimDb(double x) { const double r = stopB(x) / kStopB; return kTrimA * r + kTrimC * r * r * r * (1 - r); }
    static double stopGain(double x) {   // what the rheostat's divide takes, less the trim
        return (kOdBStop + stopB(x) + kOdBRg) / (kOdBStop + kOdBRg) * std::pow(10.0, -stopTrimDb(x) / 20); }
    // (2.2, review) the bass the first stage's coupling takes off, put back after the clipping stages. The first stage's 1n into
    // 1M is a 156 Hz high-pass that keeps the low strings from swamping the stages at high Drive, but at the bottom of the knob,
    // the pedal nearly clean, it only thinned the lows (Drive 0 -> 0.1: 100 Hz -6 dB, the low E -8). The first fix lifted the
    // divide below 160 Hz at the Drive pot's bottom leg (68n under 13.7k, 15k since), ahead of the stages: the low strings then drove the
    // J201s harder, and two-note chords came out 5-6 dB more intermodulated (the sanity suite's pedal check, -9.6 dB against its
    // -14 at Drive 5, bright clean). Now, as overdrives do, the stages clip a tight low end and a low shelf after them restores
    // it: the overdrive's output buffered into 10k and 680n (23.4 Hz), that low-passed copy added back by a OPA2192 summer through
    // a Drive gang (a divider) at K = (1 - a) 0.898 / a times, a the Drive pot's divide: the same response the leg gave (x 6.6
    // at the bottom of the knob, its zero on the high-pass's pole, flat to 60 Hz; fading as the wiper rises: Drive 5 zero 119
    // Hz, 7.5 51 Hz, 10 none), so the tone at a given Drive is as before and only the chords' mush is gone
    static constexpr double kShelfR = 10e3, kShelfC = 680e-9, kShelfBleed = 1e6 / (115e3 + 1e6);
    // (2.2, voicing) Drive's upper half: the overdrive arrived in the last three numbers (THD at -18 dBFS 2.5% at 6, 5.8 at 7,
    // 11 at 8); the pot's law is now read through this map (the lower half as it was, the push), so it comes in from 5 on:
    // about 4.5, 8.5, 13.5, 20 and 27% at 6, 7, 8, 9 and 10 (the overdrive's THD at -18 dBFS, base)
    static constexpr double kDriveMap[11] = {0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.665, 0.752, 0.839, 0.923, 1};
    // (2.2, voicing; restaged in 2.2.1) the fuzz side, Royal Jelly-style: its own first stage from the input follower at its own divide
    // (82k over 5.62k and the Drive gang below), then an OPA2192 inverter (kFzDrive: 332k over 100k) into the fuzz stage. The inverter also
    // sets which half-wave it squares, against the overdrive's: with both the same, the blend's harmonics partly cancel (2.2.1, the amp's
    // output at -6 dBFS, Drive 8, Fuzz 5, at 0.6 of this drive: about 21% THD, H2 to H5, and 18% without the inversion). The fuzz stage's drain is
    // 14.3k (fz(), above), and the other OPA2192 half inverts back at kFzReturn (20k over 100k), so the Fuzz knob changes the sound and
    // raises the loudness by at most about 3 dB
    // (2.2 voicing, the lead's ruling (ii): a deliberate departure from the Royal Jelly split, so that Drive is clearly audible
    // at every Fuzz) Drive drives the fuzz side too: a third gang (linear) under its divider, 5.62k + 30k x (x the knob, 0..1): 0.064 to
    // 0.30 of the input follower (+13 dB; 2.2.0's 11k + 8k gave 4, too little for Drive to be heard at Fuzz 10), and a fourth (a specific-taper gang on this law, in dB) in the output stage's
    // feedback, so the fuzz's level follows the overdrive's (-3.2 dB at the bottom of Drive, +1.8 at the top, re Drive 6; held
    // from 9 to 10, where the first law turned back to 1.6: a track can only rise or hold; 2.2.0's fell to -5.6 at the bottom, which
    // with the divider's new bottom left the fuzz up to 3 dB under the overdrive there)
    static constexpr double kFzDrive = 332e3 / 100e3, kFzReturn = 20e3 / 100e3;
    // the Fuzz pot's law (2.2.1): the fuzz's side of the blend, x^1.35. Linear, the first half of the knob did two thirds of the work at
    // Drive 8, and its last quarter was under the sanity suite's audible floor
    static double fuzzLaw(double x) { return std::pow(clampd(x, 0, 1), 1.35); }
    static constexpr double kFzMakeDb[11] = {-3.2, -3.1, -2.9, -2.6, -2.0, -1.2, 0, 1.1, 1.7, 1.8, 1.8};
    static double fzBottom(double x) { return 5.62e3 + 30e3 * clampd(x, 0, 1); }
    // (2.2, review: the lead's ruling) DRIVE'S BOTTOM. With 100k over 15k the wiper never fell below 0.13 of the input, so at
    // Drive 0.1 the stages already clipped a real pick (14-22% THD at 0.6-1 V peaks, the pedal's level 2.3 dB over bypass on soft
    // playing and under it on hard), and Drive 0.1 -> 3 moved the divide only 0.130 -> 0.145: the owner's DIs came out 1.5-2.2 LU over
    // bypass at Drive 0.1, and the first units did nearly nothing. Now the pot's bottom leg is 2k (0.0196: the stages clean on a
    // hard pick), its law (a specific-taper track) rises evenly in dB from there to the 2.2 law's Drive 5 and is the 2.2 law above
    // (the voicing of the upper half unchanged), and the bass-restoration summer (below) gives back what the lower divide takes
    // (a fifth gang: its gain), so the pedal's small-signal level at the bottom of Drive is the bypass's (kOdLevel0Db) and
    // rises to the 2.2 pedal's by Drive 5
    // the 2.2 pot's divide (100k on driveLaw through kDriveMap, over 15k): the upper half's law, and the shelf's and makeup's reference
    static double aRef(double x) { const double t = driveLaw()(law11(kDriveMap, clampd(x, 0, 1))); return (15e3 + 100e3 * t) / 115e3; }
    static constexpr double kOdLevel0Db = -2.55;  // the overdrive's small-signal level at the bottom of Drive, re the 2.2 pedal's
    // the law's slope at the bottom, over its mean slope to half way: a little front-loaded, so the first units move a hard pick
    // (the puzzle lead, Volume 3: the level-matched difference per unit -32, -25, -21, -21, -21 dB from 0.1 to 5; the 2.2 law
    // -33, -32, -31, -28, -25)
    static constexpr double kDriveS0 = 1.5;
    static double divDb(double x) {   // the divide in dB: a cubic (Hermite) from the leg's divide at 0 into the 2.2 law at half way
        x = clampd(x, 0, 1);
        if (x >= 0.5) return 20 * std::log10(aRef(x));
        static const double d0 = 20 * std::log10(kDriveLeg / (kDrivePot + kDriveLeg)), d5 = 20 * std::log10(aRef(0.5)),
                            s5 = (20 * std::log10(aRef(0.5 + 1e-7)) - d5) / 1e-7, s0 = kDriveS0 * (d5 - d0) / 0.5;
        const double h = 0.5, t = x / h, t2 = t * t, t3 = t2 * t;
        return (2 * t3 - 3 * t2 + 1) * d0 + (t3 - 2 * t2 + t) * h * s0 + (-2 * t3 + 3 * t2) * d5 + (t3 - t2) * h * s5;
    }
    static double divide(double x) { return std::pow(10.0, divDb(x) / 20); }
    static double bufTrim() { return std::pow(10.0, kBufTrimDb / 20); }   // (2.2.2)
    static double odMakeLaw(double x) {   // the summer's gain: what the lower divide takes back, less the level trim, easing out by 5
        x = clampd(x, 0, 1); if (x >= 0.5) return 1.0;
        const double u = 1 - x / 0.5; return aRef(x) / divide(x) * std::pow(10.0, kOdLevel0Db * u * u / 20);
    }
    void set(double driveKnob, double fuzzKnob, double levelKnob) {
        { const double x = clampd(fuzzKnob / 10, 0, 1), t = X[62] ? (x < 0.5 ? 0.3 * x : 0.15 + 1.7 * (x - 0.5)) : (std::pow(81.0, x) - 1) / 80, rs = 100e3 * t * (1 - t) + 220e3, rp = 4.7e6 * rs / (4.7e6 + rs); fzRs = rs; fzTr = t; fzBiT = X[60] * t * 4.7e6 / (4.7e6 + rs); fzBk = 1 - std::exp(-1 / (fs * rp * std::max(1e-3, X[61]) * 1e-6)); }
        // Drive: input -> 100k (a specific-taper track on divDb's law) -> 2k -> ground, the wiper between; its divide glides (10 ms), and
        // with it the wiper's source resistance. The 2.1 law was two straight segments meeting at half way (a kink)
        const double x = clampd(driveKnob / 10, 0, 1);
        aT = divide(x); xdT = x;
        // the bass restoration's gain (a Drive gang, a divider): as the 2.2 pedal had it at each knob position (aRef)
        { const double ar = aRef(x); kshT = (1 - ar) * kShelfBleed / ar; }
        odMkT = odMakeLaw(x) * stopGain(x) * bufTrim();   // (the summer's gain gives back the seventh module's divide)
        fzDivT = fzBottom(x) / (82e3 + fzBottom(x));
        fzMakeT = 4.0 * std::pow(10.0, law11(kFzMakeDb, x) / 20);
        blendT = fuzzLaw(fuzzKnob / 10); levelT = law11(kLevelLaw, clampd(levelKnob / 10, 0, 1));
        gl = true;
    }
    inline double tick(double x) {   // guitar volts in, volts to the amp's input
        double vs;
        if (gl) {   // the knobs gliding; the rebuilds every 8 samples (21 us at 384 kHz) until they arrive
            auto g2 = [this](double& v, double& m, double t) { m += kS * (t - m); v += kS * (m - v); };
            g2(a, aM, aT); g2(blend, blendM, blendT); g2(level, levelM, levelT); g2(fzDiv, fzDivM, fzDivT); g2(fzMake, fzMakeM, fzMakeT);
            g2(xd, xdM, xdT); g2(ksh, kshM, kshT); g2(odMk, odMkM, odMkT);
            if (++glN >= 8) {
                glN = 0;
                auto near = [](double v, double m, double t) { return std::abs(t - v) < 1e-9 * (1 + std::abs(t)) && std::abs(t - m) < 1e-9 * (1 + std::abs(t)); };
                if (near(a, aM, aT) && near(blend, blendM, blendT) && near(level, levelM, levelT) && near(fzDiv, fzDivM, fzDivT) && near(fzMake, fzMakeM, fzMakeT)
                    && near(xd, xdM, xdT) && near(ksh, kshM, kshT) && near(odMk, odMkM, odMkT)) snap(false);
                else applyGlide();
            }
        }
        const double b0 = (*tBuf)(kBias + x, vs) - bufRest, bh = inHP.process(b0), b = ((int) X[78] & 8) ? b0 : bh;
        const double g1 = gA.tickOpen(a * b), y1 = tOd->adaa(g1, aOd1, vs);   // the wiper; the buffer; the stage with its stopper
        double o = 0, f = 0, lo = 0, lf = 0, g2o = 0, g2f = 0; if (wornOn) { const double rs = wornR < 0 ? 1e12 : fzRs + wornR, rp = 4.7e6 * rs / (4.7e6 + rs); fzBiT = X[60] * fzTr * 4.7e6 / (4.7e6 + rs); fzBk = 1 - std::exp(-1 / (fs * rp * X[61] * 1e-6)); } fzBi += fzBk * (fzBiT - fzBi);
        double z;
        // a path whose share of the blend is nil (Fuzz at 0 or 10) is not computed: its followers keep it from loading the other
        const bool useOd = blend < 0.995 || blendT < 0.995, useFz = blend > 0.005 || blendT > 0.005;
        if (useOd && !odRun) restOd(); if (useFz && !fzRun) restFz(); odRun = useOd; fzRun = useFz;
        if (useOd) { g2o = odB.tickOpen(y1); lo = odLP.process(tOd2->adaa(g2o + X[63], aOd2, vs)); { const double q = tOutO->adaa(lo, aOo, z), h = odDC.process(q); o = ((int) X[78] & 16) ? q - oR : h; }
                     RND_TK(17, o); o = odMk * (o + ksh * dLeg.process(o)); RND_TK(18, o / fzMake); }   // the bass restored after the clipping (above), the summer's gain
        if (useFz) { const int pf = (int) X[78]; gF.pin = pf & 2 ? 2 : pf & 1; const double yf1 = tOdF->adaa(gF.tickTable(fzDiv * b, sAF), aF1, sAF); const double ficH = kFzDrive * fzIn.process(tOdF->rest - yf1), fic = pf & 4 ? kFzDrive * (tOdF->rest - yf1) : ficH; RND_TK(19, fic); g2f = X[41] ? tOdF->rest + fic + X[40] + fzBi : fzB.tickTable(tOdF->rest + fic * (X[42] ? X[42] : 1) + X[40] + fzBi, sF); if (X[43]) g2f = std::max(g2f, X[43]); lf = fzLP.process(fzS() * tFz->adaa(g2f / fzS(), aFz, sF)); { const double q = tOutF->adaa(lf, aFo, z), h = fzDC.process(q); f = kFzReturn * (pf & 16 ? q - fR : h); } }
        // (2.2, review: the lead's ruling) re-staged so no op-amp is asked past its swing: the fuzz's makeup (x4 at Drive 6, its
        // gang's law) asked a TL072 for 29-35 V on hard picking. The pedal's op-amps (OPA2192s, 2.2.0) run on the amp's own rails,
        // with no charge pump (the op-amp audit: the coordinator's ruling 2026-12-15). A Drive gang divides the overdrive's side by the fuzz's makeup ahead of
        // its summer (passive, 0.21-0.36: the summer then swings under 4 V), the fuzz's side is inverted back at unity, the blend
        // and Level pots follow, and the makeup is the output stage after Level, which clips softly at its swing. Level's law
        // (kLevelLaw) tops out where the hottest fuzz just reaches that swing. (2.2.0, the coordinator's ruling 2026-12-15) The
        // blend's follower is the pedal's sixth OPA2192 half, DC-coupled to the Level track: the blend pot's wiper rests at 0 V
        // through each side's 100k return, so the pot carries only the half's offset. A J201 follower there rested near +0.6 V and
        // needed 1u into Level, a second subsonic corner behind the blend's 1u (1.6 Hz each) that turned the fuzz's per-note
        // envelope into one note of memory after a hard burst (the note train, +0.175 dB at Glass 10)
        const double bl = (1 - blend) * o / fzMake - blend * f, lw = level * bl;
        RND_TK(20, -f); RND_TK(24, bl); RND_TK(21, lw); RND_TK(22, fzMake * lw);
        RND_TK(40, y1); RND_TK(41, g2o); RND_TK(42, lo); RND_TK(43, g2f); RND_TK(44, lf); RND_TK(45, odB.vc); RND_TK(46, gA.vc); RND_TK(47, gF.vc);
        const double out = swingLim(fzMake * lw, kPedalSwing); RND_TK(23, out);
        if (probe) { probe[0] = y1; probe[1] = lo; probe[2] = lf; probe[3] = out; probe[4] = g1; probe[5] = g2o; probe[6] = g2f; }
        return out;
    }
};

// ---------------------------------------------------------------- the amp
// Signal path (hardware/README.md has the schematic and parts list). Every pot is 100k or less (Glass too, since v2.1), each knob's
// law a specific-taper track (Pots); networks whose valve-era values were higher are scaled (R / 10, C x 10).
//   input pad (0.168) -> J201 V1 (22k / 100R || 470u, 24 V)  [the Brilliant channel's first triode, 0.92% shape match]
//   -> buffer -> 5.1k -> 5n -> Volume 47k log (1n across its top)                       [500p into 470k log, scaled]
//   -> J201 Top Boost stage (82k / 3.3k || 10u) DC-coupled into a J201 follower (100k)  [gain triode + cathode follower]
//   -> 100n into 3.947M -> OPA2192 buffer -> 1u -> 22k -> node X (1M to ground) -> buffer       [CLIP, 2.1.1's circuit: from X
//      to ground the Clip pot (1M specific taper) in series with a TLHR5400 + two 1N4007 one way, a TLHR5400 + one 1N4007 the other;
//      no switch: at 0 the pot is at its 1M end]
//   -> treble/bass stack (Body = its mid resistor: 330R + 10k audio) -> Master 100k (custom law) -> 0.28 divider -> OPA2192
//      (Glass's makeup gang B)
//   -> J201 long-tailed pair (47k drains, 47R per side, 47k tail, gates at 4 V)   [the AC30 phase inverter, 0.68%]
//   -> OPA2192 x0.6 each side -> 22k -> CUT (100k pot + 16.9n between the sides)
//   -> 4.7k -> 0.39u -> J201 pair (4.7k drains, 1k per side, 6.8k tail, gates at 4 V; 100k leaks), with a limiter across
//      its drains (4 J201 gate junctions each way through 4.7k): a straight middle and a soft knee  [four EL84s, 0.80%]
//   -> LM3886 (one per speaker), current drive with a 70-ohm-equivalent output impedance, +/-35 V rails, its input padded
//      so the rails are never reached (v2.1)
//   SAG: the pair's 24 V rail is an LM317 whose adjust node a V-to-I converter pulls down with the power amp's current
//   GLASS: speaker -> 9.1k + 100k rev-audio -> 470R || 100n -> the phase inverter's second gate (global feedback)
class Engine;
// (2.2) the pedal's own core (see Engine::xfadeInner): an engine owned by pointer and copied whole with its owner (the web
// player's snapshots copy the engine by construction)
struct CorePtr {
    std::unique_ptr<Engine> p;
    CorePtr() = default; CorePtr(const CorePtr& o); CorePtr& operator=(const CorePtr& o); ~CorePtr();
    CorePtr(CorePtr&&) noexcept = default; CorePtr& operator=(CorePtr&&) noexcept = default;
    Engine* operator->() const { return p.get(); }
    explicit operator bool() const { return (bool)p; }
};
class Engine {
    friend struct Pots;   // (the knobs' laws read the ones kept here)
public:
    void prepare(double sampleRate) { prepareAt(sampleRate, 0, false); }
    // (2.2) os > 0 fixes the factor (the pedal's core: twice the amp's); a sub-engine is the inner rate alone (the pedal and
    // the amp, up to the output converter): its owner runs the cab's base-rate filters and the air
    void prepareAt(double sampleRate, int os, bool asSub) {
        sub = asSub;
        // (2.2.0) under 22.05 kHz the factor Rootstock's cascade offers (16x at most) left the inner rate at 128-256 kHz, under the
        // 352.8 kHz this rule asks for: there the amp runs at 32x (the FIR stage and the cascade at 16x), 256 kHz at 8 kHz and
        // 352.8-512 kHz above. (The low-rate comparison's 124 Hz difference at 11-12 kHz was the converter's phase, not this: see
        // FirHalfband.)
        { const int need = std::max(1, (int)std::ceil(kInnerMin / sampleRate - 1e-9));
          OS = std::min(kMaxOS, os > 0 ? os : kFixedOS > 0 ? kFixedOS : need > rsd::kMaxOversampling ? kMaxOS : rsd::supportedFactor(need)); }
        fs = sampleRate; FSI = fs * OS;
        ovs.prepare(OS, RND_REFERENCE ? rsd::halfband::reference : rsd::halfband::standard, sub, fs < kFirBelow); OS = ovs.os; FSI = fs * OS;
        if (tapOn) ovsT.prepare(OS, RND_REFERENCE ? rsd::halfband::reference : rsd::halfband::standard, sub, fs < kFirBelow);
        ovsX.prepare(OS, RND_REFERENCE ? rsd::halfband::reference : rsd::halfband::standard, sub, fs < kFirBelow);   // (the swell detector's round trip)
        FSL = FSI;
        aSm = 1 - std::exp(-1 / (0.005 * fs)); aSm2 = 1 - std::exp(-1 / (0.0025 * fs)); aCab = 1 - std::exp(-1 / (0.0076 * fs)); pedStep = 1 / (0.010 * FSI); aGlRs = 1 - std::exp(-1 / (kGlRsRamp * FSI)); aGlMk = 1 - std::exp(-1 / (0.001 * FSI)); fbStep = 1 / (0.010 * FSL); aFbC = 1 - std::exp(-1 / (0.0005 * FSL)); chStep = 1 / (0.020 * fs);
        swA = 1 - std::pow(0.7, 48000 / fs); swR = 1 - std::pow(0.998, 48000 / fs); swS = 1 - std::pow(0.9995, 48000 / fs); swOff = 1 / (0.02 * fs);
        // (2.2 fidelity, item 2) the buffers' 10M input resistors load V1's drain and the phase inverter's through their 10u
        // couplings (the netlist's RB1, RP1 and RP2): at audio each drain sees Rd in parallel with 10M, returned to the drain's own
        // rest voltage q (the coupling holds it: no DC through the 10M). As a Thevenin source, Rd || 10M from q + (Vdd - q) x
        // 10M / (Rd + 10M): the operating point is the unloaded one, the gain the loaded one. Left out until then, V1 and the
        // phase inverter ran 0.019 and 0.041 dB over ngspice's gain (verify_rindu.py's per-node line)
        v1.Vdd = 24; v1.Rd = 22e3; v1.Rs1 = 0; v1.Rs2 = 100; v1.Cs = 470e-6;
        { jk::CSStage t = v1; t.Rs1 = 0; t.R0 = 0; t.Cx = 0; t.prepare(FSI); v1Id0 = t.id; const double q = t.vd;   // V1's resting current with its source fully bypassed (Glass's gang at 0)
          v1.Vdd = q + (24 - q) * kBufR / (22e3 + kBufR); v1.Rd = 22e3 * kBufR / (22e3 + kBufR); }
        // (2.2, DC on the controls) R0 carries V1's DC, Glass's rheostat and 220u from the source to the fixed node at the source's
        // rest (Vx); the gate's fixed bias puts V1 at that same current (v1Bias)
        v1.R0 = kV1R0; v1.Cx = kV1Cx; v1.Rp = v1Rp(0); v1.Vx = v1Id0 * (kV1R0 + v1.Rs2); v1Vb = v1Bias();
        if (X[39]) {   // candidate D2: the Top Boost's rest point as a law of Volume, its clean gain kept
            const double V = tgt.volume > 1.0001 ? tgt.volume : tgt.volume * 10; static const double vv[] = {4, 4.1, 4.25, 4.35, 4.5, 6, 6.5, 10}, rr[] = {3300, 2400, 1800, 1500, 1200, 1200, 1000, 1000}, gg[] = {1, .9033, .832, .79, .751, .751, .722, .722};
            int k = 0; while (k < 6 && V > vv[k + 1]) ++k; const double w = clampd((V - vv[k]) / (vv[k + 1] - vv[k]), 0, 1); X[1] = std::round(rr[k] * std::pow(rr[k + 1] / rr[k], w)); X[4] = gg[k] * std::pow(gg[k + 1] / gg[k], w); d2Top = std::pow(10.0, -X[39] * clampd(V - 9, 0, 1) / 20); }
        tb.a.Vdd = X[38] ? X[38] : 24; tb.a.Rd = X[2] ? X[2] : 82e3; tb.a.Rs1 = 0; tb.a.Rs2 = X[1] ? X[1] : 3300; tb.a.Cs = X[3] ? X[3] : 10e-6; tb.Rf = 100e3; tb.Vr = 0; tb.Cd = X[82] * 1e-12;
        // (the same for the follower: the Clip stage's 100n into 3.947M (CCL, RCLB) loads its 100k source resistor at audio)
        { jk::GainFollower t = tb; t.prepare(FSI); const double q = t.vf; tb.Rf = 100e3 * kClipInR / (100e3 + kClipInR); tb.Vr = q * 100e3 / (100e3 + kClipInR); }
        pi.Vp = 24; pi.Rd = 47e3; pi.Rs = X[5] ? X[5] : 47; pi.Rt = X[14] ? X[14] : 47e3; pi.Rd = X[15] ? X[15] : 47e3; pi.Vn = X[81]; const double pRd = pi.Rd;
        { JPair t = pi; t.settle(kPiBias); const double q = t.d1(); pi.Vp = q + (24 - q) * kBufR / (pRd + kBufR); pi.Rd = pRd * kBufR / (pRd + kBufR); }
        pp.Vp = 24; pp.Rd = 4.7e3; pp.Rs = X[18] ? X[18] : 1000; pp.Rt = X[19] ? X[19] : 6.8e3;
        for (auto* g : {&ga, &gb}) { g->Rs = X[45] ? X[45] : 4.7e3; g->C = X[12] ? X[12] : 0.39e-6; g->Rg = X[46] ? X[46] : 100e3; g->Vb = kPpBias; g->build(FSL); g->buildTable(); } ga.slot = 5; gb.slot = 6;
        // (2.2.0) the air at a host rate under 44.1 kHz runs at 2x, 4x or 8x it (44.1 kHz or more): the chorus's bucket brigades
        // have their anti-alias and reconstruction filters where the hardware's are (9 kHz), and the echo and the reverb run as on
        // the head's DSP, whose own rate never drops to the host's (at 8 kHz the shimmer's octave folded the tail's top into the
        // lows). (2.2, the sanity suite's 16 kHz row) At 32 kHz, the rate 2.2.0 gave a 16 kHz host, the chorus's and the echo's
        // feedback loops at their tops (chorus feedback 9.9, echo 20 ms with repeats 10) drifted 1.9 dB from 48 kHz at 4 kHz;
        // at 64 kHz 0.3 dB, inside the 44.1-to-48 kHz spread
        airK = 1; while (fs * airK < 44100 && airK < 8) airK *= 2;
        if (airK > 1) { airUp.prepare(airK, rsd::halfband::standard); airDnL.prepare(airK, rsd::halfband::standard); airDnR.prepare(airK, rsd::halfband::standard); }
        if (!sub) { chorus.prepare(fs * airK); echo.prepare(fs * airK); reverb.prepare(fs * airK); guardL.prepare(fs, 1e3, 64, 0.02); guardR.prepare(fs, 1e3, 64, 0.02); }
        pedal.prepare(FSI);
        mixHP.hp1(X[8] ? X[8] : 3, FSI); studyLP.lp1(X[9] ? X[9] : 20000, FSI); fbLP.lp1(X[9] ? X[9] : 20000, FSI); fbHP.hp1(X[36] ? X[36] : 3, FSI); piLinK = 0; tbK = 0; { jk::CSStage q = tb.a; q.settle(); tbRestV = q.vc; } masTop = std::pow(10.0, X[31] * clampd((tgt.master - 8) / 2, 0, 1) / 20); volTop = std::pow(10.0, X[28] * clampd((tgt.volume > 1.0001 ? tgt.volume / 10 : tgt.volume) - 0.4, 0, 0.6) / 0.6 / 20); if (X[22]) { preLP.lp1(X[22], FSI); postSh.firstOrder(1, 1 / (2 * kPi * X[22]), 1, 1 / (2 * kPi * (X[23] ? X[23] : 16000)), TBiquad::prewarp(3000, FSI)); }
        padOpen = jk::J201::openBelow(kPadR);
        { jk::CSStage a = v1; a.Rp = v1Rp(0); a.prepare(FSI); a.atRest(v1Id0); padC = a.inputCapacitance(0, v1Vb); const double fPad = 1 / (2 * kPi * kPadR * (padC + kPadC));
          // (2.2.0) the corner held under 0.46 of the inner rate, as the low-rate work holds every corner (the bilinear map's prewarp
          // can't place a pole past Nyquist: at a low pad resistance it went unstable); continuous in the resistance, and the 82k
          // pad's 50 kHz pole was always under it
          padLP.lp(std::min(fPad, 0.46 * FSI), FSI); }
        clipIn.hp(X[16] ? X[16] : 1 / (2 * kPi * 3.947e6 * 100e-9), FSI);   // (2.2, review: 100n into 3.947M ahead of the buffer, so the buffer doesn't sit at the follower's +16 V)
        // the Clip stage at twice the inner rate: the standard cascade's next half-band, or past Rootstock's 16x the same
        // stage designed at run time (as Oversampling's fifth) for the pedal's core at 16x
        clip2 = !RND_REFERENCE && OS < kMaxOS && rsd::detail::stagesFor(OS) >= 0;
        if (clip2) {
            const int st = rsd::detail::stagesFor(OS);
            if (st < rsd::kHalfbandMaxStages) { const auto& hs = rsd::halfband::standard.stage[st]; cUp.setDesign(hs); cDn.setDesign(hs); }
            else { const double lo = 44100.0 * OS, tw = (lo - 2 * 20000.0) / (2 * lo);
                   const rsd::HalfbandStage hs = rsd::designHalfband(rsd::halfband::standard.targetDb, tw); cUp.setDesign(hs); cDn.setDesign(hs); }
        }
        limiter.set(2 * pp.Rd + kLimR, jk::J201::Is, kLimN * jk::VT, jk::J201::Is, kLimN * jk::VT);
        {   // Clip's node at the stage's rate: the coupling capacitor's trapezoidal companion in series with the 22k, against the 1M
            const double kCc = X[32] ? X[32] : kClipC, kRb = X[33] ? X[33] : kClipRb; clipHc = 1 / (2 * kCc * (clip2 ? 2 * FSI : FSI)); const double rser = kClipRs + clipHc;
            clipRser = rser; clipRth = rser * kRb / (rser + kRb); clipKth = kRb / (rser + kRb);
            bootA = 1 / (2 * kBootTau * (clip2 ? 2 * FSI : FSI)); bootP = (1 - bootA) / (1 + bootA); bootQG = sBootKG * bootA / (1 + bootA); bootQ = sBootWC * bootQG; clipSetR(true);
        }
        buildTables();
        p = tgt; gliding = false; glideSync(); glideStep = std::max(1, (int)std::lround(0.00025 / kGlideSub * fs));
        xStep = snapSmoothing ? 1.0 : 1 / (kXfadeS * fs);
        // the pedal's core at twice the amp's rate, where the factor allows it (the fixed-factor builds, the 32x and the
        // reference engines, run the pedal in their one core)
        if (!sub && kFixedOS == 0 && 2 * OS <= kMaxOS) {
            if (!pc) pc.p = std::make_unique<Engine>();
            pc->tgt = tgt; pc->tapOn = tapOn; pc->snapSmoothing = snapSmoothing; pc->clipStrings = clipStrings; pc->prepareAt(fs, 2 * OS, true);   // (the test switches too: set before prepare, when there is no core yet)
        } else pc.p.reset();
        if (sub) { update(p, true); resetInner(); return; }
        reset(); update(p, true); if (pc) { pc->probe = probe; xw = hiRate() ? 1 : 0; } settle();
    }
    // the tables, per inner rate (the capacitors' companions depend on it), built once and shared by every engine
    void buildTables() {
#if !RND_REFERENCE
        struct Set { double kx[10]; double fsi; BypassTable v1[kGlN], tb; StringTable lim, led[kClipRN]; double v1d0[kGlN], v1c1[kGlN], v1c2[kGlN]; };
        static std::vector<std::unique_ptr<Set>> sets; static std::mutex mu; std::lock_guard<std::mutex> lock(mu);
        Set* st = nullptr; for (auto& x : sets) if (x->fsi == FSI && x->kx[1] == X[1] && x->kx[2] == X[2] && x->kx[3] == X[3] && x->kx[0] == X[38] && x->kx[4] == X[51] && x->kx[5] == X[52] && x->kx[6] == X[53] && x->kx[7] == X[54] && x->kx[8] == X[55] && x->kx[9] == X[56]) st = x.get();
        if (!st) {
            auto ns = std::make_unique<Set>(); ns->fsi = FSI; for (int q = 0; q < 4; ++q) ns->kx[q] = q ? X[q] : X[38]; ns->kx[4] = X[51]; ns->kx[5] = X[52]; ns->kx[6] = X[53]; ns->kx[7] = X[54]; ns->kx[8] = X[55]; ns->kx[9] = X[56];
            for (int k = 0; k < kGlN; ++k) {   // V1 at each of Glass's degeneration nodes (k = 0: Glass 0, the source fully bypassed)
              // (2.2, DC on the controls) the node's rheostat in the source network; at rest (Id0, both capacitors at rest) the table's
              // input u is the gate less the network's offset, voff = c1 jc + c2 (gx Vx + jx), each node with its own c1, c2
              jk::CSStage a = v1; a.Rp = v1Rp(glRs1Node(k)); a.prepare(FSI); a.atRest(v1Id0); a.constants();
              const double jc0 = a.jc, jx0 = a.jx, v0 = a.voffNow();
              ns->v1d0[k] = a.vd0; ns->v1c1[k] = a.nc1; ns->v1c2[k] = a.nc2;
              ns->v1[k].build(-6.0, 1.0, v0, [&](double u, double& I, double& F) { a.jc = jc0; a.jx = jx0; a.tickFast(u + v0); I = a.id; F = a.vd; }); }
            { jk::GainFollower g = tb; g.prepare(FSI); const double v0 = g.a.jc * g.a.rgc;
              ns->tb.build(-14.0, 3.0, v0, [&](double u, double& I, double& F) { g.a.jc = v0 / g.a.rgc; g.tickFast(u + v0); I = g.a.id; F = g.vf;
                  if (X[51] && g.a.vd < std::max({X[51], X[53], X[55]}) + 0.4) {   // candidate F: up to three catch diodes (1N4148) to the drain, each from a tap: volts X51/53/55, its resistance X52/54/56 (a divider's own Thevenin resistance)
                      const double reff = g.a.reffc, vg = u + v0, nvt = 1.752 * 0.025852, Is = 2.52e-9;
                      auto bis = [](auto&& f, double a, double b) { for (int k = 0; k < 200; ++k) { const double c = 0.5 * (a + b); if (c <= a || c >= b) break; if (f(c) > 0) a = c; else b = c; } return 0.5 * (a + b); };
                      auto Id = [&](double v) { return bis([&](double i) { const double vs = reff * i + v0; return jk::J201::id(vg - vs, v - vs) - i; }, 0.0, 8e-3); };
                      auto Ic = [&](double v) { double t = 0; for (int k = 51; k < 57; k += 2) if (X[k]) t += bis([&](double i) { return Is * (std::exp(std::min(60.0, (X[k] - v - i * (X[k + 1] + 0.568)) / nvt)) - 1) - i; }, -1e-8, 0.05); return t; };
                      const double vd = bis([&](double v) { return (g.a.Vdd - v) / g.a.Rd + Ic(v) - Id(v); }, v0, g.a.Vdd);
                      I = Id(vd); F = bis([&](double t) { return jk::J201::id(vd - t, g.a.Vdd - t) + jk::J201::ig(vd - t) - (t - g.Vr) / g.Rf; }, -5.0, g.a.Vdd); } }); }
            ns->lim.build(limiter);
            for (int k = 0; k < kClipRN; ++k) { jk::DiodeString d; d.set(clipRNode(k), ledIsU, ledNvtU, ledIsD, ledNvtD); ns->led[k].build(d, kClipLim); }   // (Clip's strings at each node of their series resistance)
            sets.push_back(std::move(ns)); st = sets.back().get();
        }
        tV1 = st->v1; tV1d0 = st->v1d0; tV1c1 = st->v1c1; tV1c2 = st->v1c2; tTB = &st->tb; tLim = &st->lim; tLed = st->led;
#endif
    }
    // (2.2) 50 ms of silence run through at prepare, so the engine starts where it settles: the resting state reset() sets
    // (from tables and the junctions' exact solves) is a hair off the one the running stages settle to, and that start-up
    // transient (under 1e-7) differs between the native renderer and the WebAssembly engine in their libms' last bits
    // (tools/web_parity.mjs, the strict check: -130 dB re the peak in the first 5 ms, nowhere after)
    // (2.2) the latency the engine adds and reports to the host: the swell's lookahead, always in. (2.2 fidelity) 0.5 ms rounded
    // to whole samples (22 at 44.1 kHz, 24 at 48, 48 at 96, 96 at 192), the hardware's: its detector hears the guitar through the
    // same converters as the amp's output, with no head start (0.25 ms leaned on the oversampling's 0.2 ms, which the detector
    // skipped). (The oversampling's own half-band filters add about 0.2 ms more, as in every version; they are not reported.)
    // (2.2.0) Under 32 kHz the input and output converters' linear-phase FIR stage (FirHalfband) adds a whole 76 host samples (96
    // in the reference engine), and that is reported too.
    static int swLookahead(double rate) { return std::max(1, std::min(kSwLaMax, (int)std::lround(0.5e-3 * rate))); }
    int latencySamples() const { return swLaN + ovs.firDelay(); }
    static constexpr double kFirBelow = 32000;   // host rates under it take the converters' FIR stage (FirHalfband)
    // The air starts empty after it (2.2): the settling amp's start-up transient went into the echo and the hall, and came
    // back 330 ms into playing (1e-7 of full scale, but a little different in the browser's engine: -109 dB re the peak in
    // the strict parity check, where the rest agrees to -138 dB)
    void settle() {
        const int n = (int)std::lround(0.05 * fs); for (int i = 0; i < n; ++i) { double l, r; tick(0.0, l, r); }
        chorus.reset(); echo.reset(); reverb.reset(); airUp.reset(); airDnL.reset(); airDnR.reset();
    }
    void reset() {
        resetInner();
        for (auto* b : {&cab0, &cab1, &cab2, &cab4}) b->reset();
        for (auto& b : dCab) b.reset(); for (auto& b : d57) b.reset();
        chorus.reset(); echo.reset(); reverb.reset(); airUp.reset(); airDnL.reset(); airDnR.reset();
        swEnvF = swEnvS = 0; detX = 0; swGain = 1; swMul = 1; swArmed = true; swClosing = false; swLaN = swLookahead(fs); swLaI = 0; for (auto& v : swLa) v = 0; for (auto& v : tapLa) v = 0; tapD = 0;
        if (pc) { pc->resetInner(); xw = hiRate() ? 1 : 0; }
    }
    // the inner rate's states (the pedal, the amp, the cab's inner-rate filters) at rest
    void resetInner() {
        for (auto* b : {&padLead, &fbHP, &fbLP, &stLP2, &studyLP, &preLP, &postSh}) b->reset();   // the study filters too, in both cores (the hot settings' second one resets here only)
        ovs.reset(); ovsT.reset(); ovsX.reset(); tapY = 0; detX = 0;
        // (2.2, review) the Sag rail at rest before the pairs settle on it (a reset while it sagged left their bias and the
        // pair's supply where the playing had them)
        vSag = 24; iSense = 0; ga.Vb = gb.Vb = kPpBias; pp.Vp = 24;
        v1AtRest(); tb.prepare(FSI); pi.settle(kPiBias); pp.settle(kPpBias); adV1.reset(); adTB.reset(); adLim.reset(); adLed.reset();
        clipIn.reset(); clipLeds.reset(); clipVc = clipIc = clipVp = clipVpv = 0; bootR = bootXp = 0; limiter.reset();
        sGlMkA = glMkA; sGlMkB = glMkB; sBootKG = bootKG; sBootWC = bootWC; bootSet();
        // the power pair's coupling capacitors charged to their resting voltage (the OPA2192s' outputs rest at 0, the gates at the
        // pair's bias): at 0 V the amp started 2-10 dB quiet and swelled in over 150 ms after every prepare
        for (auto* g : {&ga, &gb}) { g->reset(); g->vc = -g->Vb; g->ad.reset(); }
        stack.reset(); spk.reset(); vol.reset(); fbN.reset(); fbP.reset(); padLP.reset();
        for (auto* b : {&cab3, &cab5, &cab6, &cutA, &cutB, &mixHP, &otHP, &otLP}) b->reset();
        vfb = 0; hP1 = hP2 = 0; gFb = fbOn ? 1 : 0; vSag = 24; iSense = 0; sagRun = sagOn; gSag = gSagT; gSagClamp = gSagCT; nSag = 0;
        pedal.reset(); cUp.reset(); cDn.reset();
    }
    // a core switched in (see xfadeInner) starts at rest, at its settings: what glided while it was idle is where it went
    void wakeInner() {
        if (glRsS != glRsT || glRsM != glRsT) { glRsS = glRsM = glRsT; setRs1(glRsS); }
        fbP.b0 = fbT.b0; fbP.b1 = fbT.b1; fbP.a1 = fbT.a1; masS = masM = masA; sGlMkA = glMkA; sGlMkB = glMkB; sBootKG = bootKG; sBootWC = bootWC; bootSet();
        resetInner(); pedM = 0;   // (the pedal's relay closes from open, as when the pedal is switched in)
    }
    // (2.2) the knobs whose change rebuilds a network (Volume, the stack, Cut, Glass, Clip, the reverb's Decay) glide
    // to a new setting: about 15 ms, a rebuild every millisecond on the way (a stepped knob or a preset change ticked, up to
    // -29 dB re the note for a Volume jump); every other knob applies at once (each smooths itself)
    void setParams(const Params& np) {
        if (np == tgt) return;
        if (snapSmoothing) { tgt = np; update(np, false); gliding = false; snapSmoothers(); if (pc) pc->setParams(np); return; }
        if (!gliding) glideSync();
        tgt = np; Params q = np; q.volume = p.volume; q.treble = p.treble; q.bass = p.bass; q.body = p.body; q.cut = p.cut;
        q.glass = p.glass; q.clip = p.clip; q.decay = p.decay; q.sag = p.sag;
        if (!(q == p)) update(q, false);
        gliding = !(q == np);   // (2.2, review: glideN runs on: reset here, blocks of 1-2 samples froze the glide)
        if (pc && xw > 0) pc->setParams(np);   // (an idle core takes the settings when it is switched in)
    }
    const Params& params() const { return tgt; }

    // mono in, stereo out
    void process(const float* in, float* outL, float* outR, int n) {
        for (int i = 0; i < n; ++i) { double l, r; tick(in[i], l, r); outL[i] = (float)l; outR[i] = (float)r; }
    }

    inline void tick(double x, double& oL, double& oR) {
        // (2.2) a NaN or infinite input sample (from a host or a plug-in before this one) becomes silence before it reaches a
        // single state (rootstock::dsp::sanitize); one such sample left every state in the amp NaN, and the output with it
        { const double xs = rsd::sanitize(x, 1e4); if (xs != x) ++sanitizeTrips; x = xs; }
        if (gliding && ++glideN >= glideStep) { glideN = 0; glide(); }
        if (cabMoving) glideCab();
        const double ydec = pc ? xfadeInner(x) : inner(x);
#if RND_REFERENCE
        double a = speakerOut(ydec) * gAmp;
#else
        double a = speakerOut(cabBase(ydec)) * gAmp;
        RND_LAP(CAB);
#endif
        // swell: an onset restarts a slow fade-in (an envelope follower opening a JFET attenuator; with the effects, on their
        // DSP). The follower always runs, so turning Swell up mid-note sees no false onset; an onset closes the attenuator and
        // then the fade-in opens it again. The follower hears the guitar 0.5 ms before the attenuator hears the amp (a lookahead,
        // always in, so the timing never jumps; reported to the host as latency), so the attenuator can close smoothly and still
        // be shut before the pick arrives: a raised cosine over 0.5 ms on a loud tail (faster, it splattered above 4 kHz on clean
        // tails), over 0.1 ms after silence, where there is nothing to click. (2.2 fidelity) The detector hears the input as the
        // hardware's does, through the same converters as the amp (detX: the input up and down through its own copy of the
        // oversampling, the delay and filtering the amp's signal has), not the raw input 0.2 ms ahead of the amp: that head start
        // was the plug-in's alone, and with the hardware's timing the old 0.25 ms let picks through at 17 dB. At 0.5 ms every pick
        // of four real DIs comes through 79 dB or more under the open amp and 52 dB or more under the swelled note, with no HF
        // burst (scratchpad swq.py).
        {
            const double ax = std::abs(detX);
            swEnvF += (ax > swEnvF ? swA : swR) * (ax - swEnvF);   // 58 us attack, 10 ms release (per-sample 0.3 and 0.002 at 48 kHz, held in time at every rate)
            swEnvS += swS * (ax - swEnvS);                          // 42 ms
            if (tapOn) { const double t = tapLa[swLaI]; tapLa[swLaI] = tapY; tapD = t; }   // (the pedal tap, at the output's latency)
            { const double d = swLa[swLaI]; swLa[swLaI] = a; if (++swLaI >= swLaN) swLaI = 0; a = d; }   // the lookahead
            if (swellOn) {
                if (swArmed && swEnvF > 0.004 && swEnvF > 2.2 * swEnvS + 0.002) {
                    const double tc = 0.1e-3 + 0.4e-3 * std::min(1.0, swEnvS / 0.02);
                    swM0 = swMul; swPh = 0; swPhStep = 1 / std::max(1.0, tc * fs); swClosing = true; swArmed = false;
                }
                if (!swArmed && swEnvF < 1.3 * swEnvS) swArmed = true;
                if (swClosing) {
                    swPh += swPhStep;
                    if (swPh >= 1) { swGain = 0; swClosing = false; swMul = 0; }
                    else swMul = swM0 * 0.5 * (1 + std::cos(kPi * swPh));
                } else { swGain = std::min(1.0, swGain + swStep); swMul = swGain * swGain * (3 - 2 * swGain); }
                a *= 1 - swDepth * (1 - swMul);
            } else {   // switched out: the attenuator opens over 20 ms, not at once (from where a close left it)
                if (swClosing) { swClosing = false; swGain = 0.5 - std::sin(std::asin(1 - 2 * swMul) / 3); }   // (the smoothstep's inverse)
                swArmed = true;
                if (swGain < 1) { swGain = std::min(1.0, swGain + swOff); swMul = swGain * swGain * (3 - 2 * swGain); a *= 1 - swDepth * (1 - swMul); } else swMul = 1;
            }
        }
        // the air, in stereo from here: chorus -> echo -> reverb, each adding to the dry
        double L = a, R = a;
        if (airK == 1) {
        if (chorusOn || chM > 0) {   // switched in and out over 20 ms (at once, it clicked)
            chM = chorusOn ? std::min(1.0, chM + chStep) : std::max(0.0, chM - chStep);
            double cl, cr; chorus.tick(a, a, cl, cr);
            const double w = chM * chM * (3 - 2 * chM); L = a + w * (cl - a); R = a + w * (cr - a);
        }
        // the mixes and the output level glide (5 ms): a mix turned to 0 fades the effect's tail out, then it stops running
        // (2.2, review) two one-poles each (2.5 ms; a one-pole's rate jumps at the start: Master 10 -> 0 left an HF burst at -60 dB)
        sEchoM += aSm2 * (echoMix - sEchoM); sEcho += aSm2 * (sEchoM - sEcho); sRevM += aSm2 * (revMix - sRevM); sRev += aSm2 * (sRevM - sRev);
        sOutM += aSm2 * (gOut - sOutM); sOut += aSm2 * (sOutM - sOut);
        if (echoMix == 0 && sEcho < 1e-4 && sEchoM < 1e-4) sEcho = sEchoM = 0;
        if (revMix == 0 && sRev < 1e-4 && sRevM < 1e-4) sRev = sRevM = 0;
        if (sEcho > 0) { double dl, dr; echo.tick(L, R, dl, dr); L += sEcho * dl; R += sEcho * dr; }
        if (sRev > 0) { double hl, hr; reverb.tick(L, R, hl, hr); L += sRev * hl; R += sRev * hr; }
        } else {   // (2.2.0) under 44.1 kHz: the air at airK x the host rate (the switches and mixes glide at the host's)
            if (chorusOn || chM > 0) chM = chorusOn ? std::min(1.0, chM + chStep) : std::max(0.0, chM - chStep);
            sEchoM += aSm2 * (echoMix - sEchoM); sEcho += aSm2 * (sEchoM - sEcho); sRevM += aSm2 * (revMix - sRevM); sRev += aSm2 * (sRevM - sRev);
            sOutM += aSm2 * (gOut - sOutM); sOut += aSm2 * (sOutM - sOut);
            if (echoMix == 0 && sEcho < 1e-4 && sEchoM < 1e-4) sEcho = sEchoM = 0;
            if (revMix == 0 && sRev < 1e-4 && sRevM < 1e-4) sRev = sRevM = 0;
            double ua[kMaxOS], uL[kMaxOS], uR[kMaxOS]; airUp.upsample(a, ua); const double w = chM * chM * (3 - 2 * chM);
            for (int k = 0; k < airK; ++k) {
                double l = ua[k], r = ua[k];
                if (chorusOn || chM > 0) { double cl, cr; chorus.tick(ua[k], ua[k], cl, cr); l = ua[k] + w * (cl - ua[k]); r = ua[k] + w * (cr - ua[k]); }
                if (sEcho > 0) { double dl, dr; echo.tick(l, r, dl, dr); l += sEcho * dl; r += sEcho * dr; }
                if (sRev > 0) { double hl, hr; reverb.tick(l, r, hl, hr); l += sRev * hl; r += sRev * hr; }
                uL[k] = l; uR[k] = r;
            }
            L = airDnL.downsample(uL); R = airDnR.downsample(uR);
        }
        oL = L * sOut; oR = R * sOut;
        // and if anything inside ever diverges (a non-finite output, or one past any physical bound for 64 samples), every
        // state is put back to rest, the effects' lines and tails too, and the output fades back in over 20 ms
        bool cleared = false; auto clear = [&] { if (!cleared) { reset(); cleared = true; } };
        oL = guardL.check(oL, clear); oR = guardR.check(oR, clear);
        RND_LAP(FX);
    }
    int divergenceResets() const { return guardL.resets() + guardR.resets(); }
    // (2.2.0, for the sanity suite's guard report) every trip of the engine's guards: inputs sanitized (NaN, infinity, beyond 1e4)
    // and divergence resets; rindu_cli prints it on stderr after every render (guard_trips=N)
    int guardTrips() const { return sanitizeTrips + divergenceResets(); }
    int sanitizeTrips = 0;
    // (2.2.0, for the sanity suite's knob_lag gate; rindu_cli smooth=0) every parameter smoother bypassed: a knob move takes effect
    // at once (no glide, no rebuild every millisecond, Glass's V1 gang and makeup, Clip's gangs, Master, the input volts, the pedal's
    // gangs, the mixes and the output, the effects' own knob smoothing) and a switch toggles at once (no relay, JFET or core
    // crossfade). The circuit's own state (capacitors, the supply rail, the effects' lines) is untouched. Set before prepare();
    // measurement only, never in the plug-in
    void setSnapSmoothing(bool on) { snapSmoothing = on; if (pc) pc->setSnapSmoothing(on); }
    bool snapSmoothing = false;
    // (2.2, for the sanity suite's strings-idle gate; rindu_cli clip_strings=0) Clip's two LED strings taken out of the circuit:
    // node X sees the coupling, the 22k and the 1M as before, the pot then carries no current. Everything else (the core's
    // rate, the crossfades) as with them, so Clip 10 with and without differs only by what the strings conduct. Set before
    // prepare(); measurement only, never in the plug-in
    void setClipStrings(bool on) { clipStrings = on; if (pc) pc->clipStrings = on; }
    bool clipStrings = true;
    // (2.2) THE PEDAL TAP, for the tools (rindu_cli pedal_tap=): the signal the amp's input sees, after the pedal (or the dry
    // guitar while it is out, and through its relay crossfade), brought back down to the base rate through a second set of
    // the inner rate's converters and expressed in the input's full scale, so it compares with the guitar directly. The
    // sanity suite judges blocking against it: a dip is the amp's only where the amp's output falls by more than its input
    // does (what the pedal does to the level is its own, judged by the suite's expansion and onset_duck checks). Set before prepare(); off in
    // the plug-in (it costs a second downsampler).
    void setPedalTap(bool on) { tapOn = on; }
    double pedalTap() const { return tapD; }

private:
    // the inner rate: the pedal and the amp, between the converters (returns the base-rate sample before the cab's base-rate
    // filters)
    inline double inner(double x) {
        // (2.2, review) the input's volts per full scale glide (two one-poles, 2.5 ms: a jump stepped the whole amp), and Master
        if (inS != p.inputVolts || inM != p.inputVolts) { inM += aSm2 * (p.inputVolts - inM); inS += aSm2 * (inM - inS); if (std::abs(inS - p.inputVolts) < 1e-9 && std::abs(inM - p.inputVolts) < 1e-9) inS = inM = p.inputVolts; }
        const double xin = x * inS;
        masM += aSm2 * (masA - masM); masS += aSm2 * (masM - masS);
        double hb[kMaxOS], tb[kMaxOS], db[kMaxOS];
        ovs.upsample(xin, hb);
        for (int k = 0; k < OS; ++k) db[k] = hb[k];   // (2.2 fidelity: the swell's detector, the input through the same converters)
        RND_LAP(UP);
        const bool ped = !pc && (pedalOn || pedM > 0);   // (with a pedal's core, this one never runs the pedal)
        for (int k = 0; k < OS; ++k) {
            double u = hb[k];
            // the pedal in front, at the amp's inner rate (it clips); switched by a relay with a 10 ms JFET crossfade around it (a
            // bare relay clicked: the pedal's output differs from the dry signal in phase and shape)
            if (ped) {
                pedM = pedalOn ? std::min(1.0, pedM + pedStep) : std::max(0.0, pedM - pedStep);
                const double y = pedal.tick(u);
                u = pedM >= 1 ? y : u + (y - u) * pedM * pedM * (3 - 2 * pedM);
            }
            if (tapOn) tb[k] = u;
            RND_LAP(PEDAL);
            hb[k] = amp(u);
        }
        const double y = ovs.downsample(hb);
        if (tapOn) tapY = ovsT.downsample(tb) / inS;
        detX = ovsX.downsample(db) / inS;
        RND_LAP(DOWN);
        return y;
    }
    // a sub-engine's sample: its own glide, then its inner rate
    inline double subTick(double x) { if (gliding && ++glideN >= glideStep) { glideN = 0; glide(); } return inner(x); }
    // (2.2) THE PEDAL'S CORE. A pedal's hard edges (the fuzz's squared notes, the overdrive's clipping, into the amp and its
    // Clip LEDs) fold back into the audio band at the amp's inner rate (8x at 44.1 and 48 kHz): against the 32x engine, up to
    // +3.8 dB over the masked threshold on real playing (the sanity suite's alias_music, Drive 10, Clip 10, Fuzz 7), where the
    // amp alone sits 16 dB under it. So with the pedal engaged the pedal and the amp run at twice the rate (16x at 44.1 and
    // 48 kHz; the cost doubles only while the pedal is in), in a second core, pc. When the pedal is switched, both cores
    // run for kXfadeS through a crossfade: the core coming in starts at rest, takes the settings, and is faded in while the
    // other is faded out; then the old one stops. Both carry the same signal (the pedal's own relay crossfade runs inside the
    // pedal's core), so the fade is complementary in amplitude (an equal-power law, for uncorrelated signals, would bump
    // them 3 dB half way).
    static constexpr double kXfadeS = 0.015;
    // (2.2, review) and with Clip up from 0.05: the strings' hard, one-sided edges into the Glass loop and the power pair left
    // the lows they rectify 0.4-0.6 dB off the 32x engine's at 384 kHz (Clip lead with Glass 10, the 50-62 Hz third octaves;
    // the convergence check's 0.5 dB), converged at twice the rate (0.2 at 768 kHz, 0.01 at 1.5 MHz). Under 0.05 the strings
    // sit behind the pot's 1M end and barely conduct (clipHi: the rate only; the strings are always in, there is no switch)
    bool hiRate() const { return pedalOn || clipHi; }
    inline double xfadeInner(double x) {
        pc->cabW = cabW;   // (the output switch's blend: the core runs cabInner on its owner's)
        if (hiRate()) { if (xw < 1) { if (xw == 0) wakePc(); xw = std::min(1.0, xw + xStep); } }
        else if (xw > 0) { if (xw == 1) { wakeInner(); takeState(*pc.p); } xw = std::max(0.0, xw - xStep); }
        if (xw >= 1) { const double b = pc->subTick(x); tapY = pc->tapY; detX = pc->detX; return b; }
        if (xw <= 0) return inner(x);
        const double g = xw * xw * (3 - 2 * xw), a = inner(x), ta = tapY, da = detX, b = pc->subTick(x);
        tapY = ta + g * (pc->tapY - ta); detX = da + g * (pc->detX - da);
        return a + g * (b - a);
    }
    void wakePc() {
        Engine& c = *pc.p;
        c.tgt = tgt; if (!(c.p == p)) c.update(p, false);
        c.gliding = gliding; c.glideN = glideN; c.probe = probe; for (int i = 0; i < kNG; ++i) { c.gv[i] = gv[i]; c.gm[i] = gm[i]; } c.cabW = cabW;
        c.wakeInner(); c.takeState(*this);
    }
    // the core coming in takes the running core's circuit state: the two simulate the same circuit, so its capacitors'
    // voltages and currents, its inductor's, its supply rail and its junctions' operating points carry over, re-expressed at
    // this core's rate (without, the core coming in from rest differed from the running one by up to -15 dB re the note for
    // 60 ms at hot settings: the supply, the coupling capacitors and V1's bypass recharging). What does not carry over (the
    // fast filters' discrete states, the antialiasing's last inputs, the converters' innermost stage) starts at rest and
    // settles within a fraction of a millisecond, under the crossfade
    void takeState(const Engine& o) {
        v1Ref = o.v1Ref; v1Vb = o.v1Vb;
        ovs.takeState(o.ovs); ovsX.takeState(o.ovsX);
        padLP.x1 = o.padLP.x1; padLP.y1 = o.padLP.y1;
        auto cs = [](jk::CSStage& a, const jk::CSStage& b) {   // a bypassed stage: its capacitor's voltage and current, its operating point
            const double ic = b.jc - b.gc * b.vc; a.vc = b.vc; a.jc = a.gc * b.vc + ic; a.id = b.id; a.pid = b.pid; a.vd = b.vd; a.vs = b.vs;
        };
        cs(v1, o.v1); cs(tb.a, o.tb.a);
        { const double ix = o.v1.jx - o.v1.gx * o.v1.vxc; v1.vxc = o.v1.vxc; v1.jx = v1.gx * o.v1.vxc + ix; }   // (2.2) V1's 220u, the same way tb.vf = o.tb.vf; tb.pId = o.tb.pId; tb.pVd = o.tb.pVd; tb.pVf = o.tb.pVf;
        vol.takeState(o.vol); stack.takeState(o.stack); spk.takeState(o.spk);
        clipVc = o.clipVc; clipIc = o.clipIc; clipVp = o.clipVp; clipIn.x1 = o.clipIn.x1; clipIn.y1 = o.clipIn.y1;   // (Clip's coupling capacitors)
        clipLeds = o.clipLeds; limiter = o.limiter;
        glRsM = o.glRsM; if (glRsS != o.glRsS) { glRsS = o.glRsS; setRs1(glRsS); }
        masS = o.masS; masM = o.masM; inS = o.inS; inM = o.inM; gFb = o.gFb; vfb = o.vfb; sGlMkA = o.sGlMkA; sGlMkB = o.sGlMkB; sBootKG = o.sBootKG; sBootWC = o.sBootWC; bootQG = o.bootQG; bootQ = o.bootQ; bootR = o.bootR; bootXp = o.bootXp; bootOn = o.bootOn; clipVpv = o.clipVpv;
        { const double r = o.FSI / FSI;   // the filters at the inner rate, from their last inputs and outputs
          for (auto [a, b] : {std::pair{&cutA, &o.cutA}, {&cutB, &o.cutB}, {&mixHP, &o.mixHP}, {&otHP, &o.otHP}, {&otLP, &o.otLP},
                              {&cab3, &o.cab3}, {&cab5, &o.cab5}, {&cab6, &o.cab6}, {&fbP, &o.fbP}}) a->takeState(*b, r);
          hP1 = o.hP1; hP2 = o.hP1 + (o.hP2 - o.hP1) * r; }
        adV1 = o.adV1; adV1.on = false; adTB = o.adTB;   // (V1's per-node previous inputs come from its own state: restarted) adLim = o.adLim; adLed = o.adLed; ga.ad = o.ga.ad; gb.ad = o.gb.ad;   // (their last inputs)
        pi.vt = o.pi.vt; pi.i1 = o.pi.i1; pi.i2 = o.pi.i2; pp.vt = o.pp.vt; pp.i1 = o.pp.i1; pp.i2 = o.pp.i2;
        ga.vc = o.ga.vc; ga.ic = o.ga.ic; gb.vc = o.gb.vc; gb.ic = o.gb.ic;
        vSag = o.vSag; iSense = o.iSense; sagRun = o.sagRun; ga.Vb = o.ga.Vb; gb.Vb = o.gb.Vb; pp.Vp = o.pp.Vp;
        gSag = o.gSag; gSagClamp = o.gSagClamp; nSag = o.nSag > 0 ? std::max(1, o.nSag * OS / o.OS) : 0;   // (the Sag gangs mid-ramp: on to this core's targets)
        if (nSag > 0) { dSag = (gSagT - gSag) / nSag; dSagC = (gSagCT - gSagClamp) / nSag; } else { gSag = gSagT; gSagClamp = gSagCT; }
    }
    // Oversampling. The reference engine runs 8x at every host rate (32x with -DRND_OS=32). The normal build picks the
    // smallest power of two (the half-band cascade's factors) that keeps the inner rate at 352.8 kHz (8 x 44.1 kHz) or above:
    // 8x at 44.1 and 48 kHz, 4x at 88.2 and 96, 2x at 176.4 and 192, 16x at 22.05 and 32 kHz, so a high host rate no longer
    // multiplies the work. -DRND_OS=n (1, 2, 4, 8, 16 or 32) fixes the factor at n instead.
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
    // (2.2.0, the noise audit: the lead's ruling) the pad is buffered: an OPA2192 half (2.2.0, one op-amp part: the op-amp ruling 2026-12-15; 1M in, so the pickup sees what it
    // did) drives 6.8k over 1.33k, the gate's Thevenin resistance 1.11k (until 2.2.0 the pad was passive, 82k Thevenin: its 36.8 nV/rtHz
    // at the gate, 218 nV/rtHz referred to the input, was 95% of the idle hiss). No series gate resistor: against 82k, the gate's
    // conduction on the hottest pedal (Drive 10 / Fuzz 10 / Level 10, Drive 10 / Level 10, every Volume, four DIs and the chord) differs
    // by difference R 1.0000 (hardware/verify/pad_sweep.py); the gate peaks 0.28 V over its source there in the netlist (0.3 uA).
    // kPadC, across the gate to the pad's ground leg, keeps the pole the 82k made with V1's input capacitance (about 50 kHz)
    static constexpr double kPadR = 6.8e3 * 1.33e3 / (6.8e3 + 1.33e3);   // its Thevenin resistance (1112 ohm)
    static constexpr double kPadC = 2.7e-9;
    static constexpr double kVolBuf = 1.066;                // V1 drain -> Top Boost gate level (0.083 x 11.9, +0.67 dB for the stage's small-signal gain)
    // stack -> pair gate divider (v2.0: 0.3946 = 0.0756 x 0.45 x 11.6; v2.1 -3 dB). (2.2.0, the coordinator's ruling 2026-12-15) 2.1's
    // drive, restored: a 2.2 work in progress had divided it a further 3.8 dB (0.18, the LM3886's gain raised to match) without
    // a ruling, so a 2.1 session at Volume 6-10 opened 1-3 LU louder and shaped differently; that softer drive is Master 3.8 dB
    // lower (within 0.3 LU), still on the knob, while 0.18 took away the top 3.8 dB of drive 2.1.1 has
    static constexpr double kMix = 0.28;
    static constexpr double kBufR = 10e6, kClipInR = 3.947e6;   // the OPA2192 buffers' input resistors after V1 and the phase inverter (AC loads on their drains)
    static constexpr double kLtpA = 0.0756;                 // phase inverter: J201 gate volts per valve-grid volt
    // OPA2192 between the pairs. v2.0 had x2.137 (0.0674 x 27.5, +1.24 dB), so the phase inverter's full swing drove the power
    // pair ten times past its knee and even soft picking was torn; v2.1 attenuates (x0.6, -11 dB) so the pair reaches its
    // knee on hard picking at the hot settings and cleans up as you play softer
    static constexpr double kGainPP = 0.6;
    static constexpr double kPP = -242.5;                   // power stage: valve-primary volts per volt across the limiter
    static constexpr double kLimN = 4, kLimR = 4.7e3;      // the limiter: 4 J201 gate junctions each way, through 4.7k
    static constexpr double kPiBias = 4.0, kPpBias = 4.0 - (RND_RAIL - 17.75) / 127e3 / (1 / 113e3 + 1 / 127e3 + 1 / 698e3);   // (kPpBias: the power pair's bias at rest, 4.0 V on the nominal rails; it moves with the negative rail through 127k: kBiasN)
    static constexpr double kRail = 32.0 / 3.125;           // LM3886 swing (+/-32 V at the speaker) in this model's units
    // the LM3886's gain (v2.1): its input is padded by 0.15 (-16.5 dB) relative to v2.0, so the power stage's full swing, even
    // where the speaker's resonance (42 ohms, in current drive) raises the voltage, stays inside the rails: they never clip.
    // Glass takes its feedback from the speaker, so its pickoff gains the same 16.5 dB and the loop gain is unchanged.
    // (2.2, review: the lead's ruling) a further pad of 0.75 (-2.5 dB) on the LM3886's input: with the makeup split and the pedal
    // hotter, its peaks reached 1.06 of the rails (Volume and Master 10, Clip 10, the pedal at 10, Sag 0); now at most 0.80 over that
    // hot grid. Glass's pickoff and the output gain follow kLM, and the Sag sense's rectifier gains 1 / 0.75 (kSagRect), so every
    // setting where the rails stay out of it sounds the same
    static constexpr double kLmPad = 0.75;
    static constexpr double kLM = 0.15 * kLmPad, kFbA = kLtpA / kLM * (2.137 / kGainPP);   // Glass: the v2.0 loop gain, kept
    Params p;
    double fs = 48000, FSI = 384000, FSL = 384000;   // FSL: the Glass loop's rate (the inner rate)
    Oversampling ovs, ovsT, ovsX; bool tapOn = false; double tapY = 0, tapD = 0, detX = 0;   // (the pedal tap: see pedalTap; detX: the swell's detector input)
    jk::CSStage v1; jk::GainFollower tb; JPair pi, pp; CoupledGate ga, gb;
    jk::Network<3> vol; jk::Network<7> stack; jk::Network<3> spk; jk::Network<2> fbN;
    Biquad cab0, cab1, cab2, cab4; TBiquad cutA, cutB, mixHP, otHP, otLP, cab3, cab5, cab6;   // (TBiquad: the inner rate's, for takeState)
    double hP1 = 0, hP2 = 0, gFb = 0, fbStep = 1;   // the LM3886 coupling's last two outputs (the Glass loop's prediction); Glass's switch
    double spkNorm = 1, gAmp = 1, gOut = 1, vfb = 0, masA = 0.5, masS = 0.5; bool fbOn = false, clipHi = false;   // masS: Master, gliding (5 ms)
    OnePole clipIn;   // Clip's input coupling (100n into 3.947M, ahead of the buffer: light enough not to load the follower)
    // the fast path's precomputed pieces: the gate clamps' opening tests, the LED string and the limiter at their resistances
    double d2Top = 1, volTop = 1, masTop = 1, tbRestV = 0; TBiquad padLead, fbHP, fbLP, stLP2, studyLP, preLP, postSh; double piLinK = 0, tbK = 0; OnePole padLP; double padC = 40e-12;   // V1's input capacitance against the pad (its Miller pole)
    double padOpen = 1; jk::DiodeString clipLeds, limiter; bool glideFast = false;
    static constexpr double kGStop = 10e3, kGSwing = RND_RAIL - 0.11, kGWiperC = 62.4e-12;   // (G: the stopper, the OPA2192's swing on +/-17.75 V into it, the wiper's capacitance)
    static inline const double gOpen = jk::J201::openBelow(kGStop);   // (glideFast: a glide's step, not its last)
    // (2.2, speed) the tables of V1, the Top Boost stage and the limiter (built once per inner rate, shared), and Glass as one pole
    // (2.2) the Clip stage at twice the inner rate (the standard cascade's next half-band each way): at the inner rate a
    // fuzzed pedal's square edges into the LEDs folded and intermodulated down to 100-180 Hz (alias_music against the 32x
    // build, up to +6.2 dB over the masked threshold at Drive 5, Clip 10, Fuzz 7)
    bool clip2 = false; rsd::HalfbandFilter cUp, cDn;
    int glJ = 0; double glW = 0, glMkA = 1, glMkB = 1, bootKG = 0, bootWC = 0, glRsS = 0, glRsM = 0, glRsT = 0, aGlRs = 0.001;
    // (2.2.0) Glass's V1 gang ramps through two one-poles of 25 ms: its step moves V1's bias, and one 20 ms pole thumped to -55 dBFS
    // on a Glass 0 <-> 10 jump in silence at the lead setting (the switches check's -60); two of 25 ms reach -61.2 there, and while a
    // chord rings they are within 0.29 dB of the ideal moves from 150 ms on (the knob_lag gate's 0.5: two of 30 ms trailed 0.78 dB, one
    // of 80 ms 4 dB for 250 ms)
    static constexpr double kGlRsRamp = 0.01; const double* tV1d0 = nullptr; const double* tV1c1 = nullptr; const double* tV1c2 = nullptr;
    // (2.2.0) GLASS'S BIAS TRIM. Glass's gang un-bypasses V1's source (Rs1); on its own that moves V1's DC (the drain 14.8 V at Glass 0,
    // 19.1 V at 10), and through CB1 and the 5n into Volume the drift thumped (-46 dBFS at the lead setting, a 50 ms ramp, the
    // netlist's own behavior). So a third gang on Glass's shaft (a divider on the same law) sets V1's gate bias, v1Vb = Id0 x Rs1 at the pad's
    // ground leg: the stage keeps its Glass-0 current, so its drain does not move, and Glass changes only the AC degeneration
    // (2.2, DC ON THE CONTROLS) That trim put V1's 0.417 mA through the rheostat's wiper (150 mV across it at Glass 10), and a
    // wiper carrying DC scratches as it turns (the P11S's 2% contact variation: about -36 dBFS at the input). Now a fixed R0 (390R)
    // carries the DC and the rheostat, in series with 220u, runs from the source to a node held at the source's resting voltage (a
    // slow servo in the hardware: an OPA2192 follower of the source through 1M into 10u, whose 10 s state is under 0.001 dB here and
    // left out, bounded by verify_rindu.py fid). At audio the source sees R0 || the rheostat, Glass's law (v1Rp); at DC R0 + 100R,
    // whatever Glass, so the gate's bias is fixed (v1Bias: V1 at Id0) and Glass moves no DC
    static constexpr double kV1R0 = 390, kV1Cx = 220e-6;
    static double v1Rp(double rs) { return rs < 1e-9 ? 1e-3 : kV1R0 * rs / (kV1R0 - rs); }
    double v1Id0 = 4e-4, v1Vb = 0, v1Ref = 0, v1pVg = 0, v1pJc = 0, v1pJx = 0;
    double v1Bias() const {   // the gate's bias for V1 at Id0 through R0 + 100R (the drain at its rest)
        const double vs0 = v1Id0 * (kV1R0 + v1.Rs2), vd0 = v1.Vdd - v1.Rd * v1Id0; double lo = -2, hi = 3;
        for (int it = 0; it < 100; ++it) { const double m = 0.5 * (lo + hi); if (jk::J201::id(m - vs0, vd0 - vs0) > v1Id0) hi = m; else lo = m; }
        return 0.5 * (lo + hi);
    }
    void v1AtRest() {   // V1 at rest at its bias (Id0): the drain, the source, both capacitors
        v1.prepare(FSI); v1.atRest(v1Id0); v1.constants(); v1Ref = v1.vd;
    }
    // (2.2, review) Glass's two makeup gangs follow their targets per sample (1 ms): set at each rebuild of a glide they stepped
    // the level every 0.25 ms, an HF burst at -60 dB re the note on Glass 0 -> 10
    double sGlMkA = 1, sGlMkB = 1, sBootKG = 0, sBootWC = 0, aGlMk = 0.003;
    double bootA = 0, bootP = 1, bootQG = 0, bootQ = 0, bootR = 0, bootXp = 0, clipVpv = 0; bool bootOn = false;   // the bootstrap: its bilinear constants, the inverter's output (state), the last X; the last Thevenin voltage at X
    // V1's source resistance follows Glass per sample (a 20 ms glide: stepped at each rebuild it left an HF burst at -12 dB re the
    // note on a Glass jump), its node and the drain's resting voltage with it (a DC servo at the buffer: the bias moves with the
    // degeneration, and its step thumped)
    inline void setRs1(double rs) { const double x = clampd(rs / kGlRs1 * (kGlN - 1), 0, kGlN - 1); glJ = cellOf(x, kGlN - 2); glW = x - glJ; if (glW < 1e-12) glW = 0; v1.Rp = v1Rp(rs); v1.constants(); }
    inline void glideRs1() { glRsM += aGlRs * (glRsT - glRsM); glRsS += aGlRs * (glRsM - glRsS); if (std::abs(glRsS - glRsT) < 1e-6 && std::abs(glRsM - glRsT) < 1e-6) glRsS = glRsM = glRsT; setRs1(glRsS); }   // (two one-poles: the ramp starts gently)   // V1's Glass nodes (the lower one, the fraction to the next) and the makeup
    const BypassTable* tV1 = nullptr; const BypassTable* tTB = nullptr; const StringTable* tLim = nullptr; const StringTable* tLed = nullptr; TBiquad fbP; Biquad fbT; double aFbC = 0.01;   // fbT: the pickoff's target coefficients
    Adaa adV1, adTB, adLim, adLed;   // their antialiasing state (adLed: the Clip LEDs)
    // Sag: the power pair's own 24 V rail (an LM317) droops as the power amp draws current, and recovers
    bool sagOn = false, sagRun = false; double gSag = 0, gSagClamp = 0, vSag = 24, iSense = 0, aSense = 0;
    double gSagT = 0, gSagCT = 0, dSag = 0, dSagC = 0; int nSag = 0; bool inGlide = false;   // (2.2.0: the Sag gangs' ramp over a glide's step)
    double* probe = nullptr;   // verification: the engine writes its internal nodes here (11 of them: [10] Clip's string current)
    // CLIP (2.1.1's circuit, kept in 2.2: the lead's ruling 2026-12-10). The follower -> 100n into 3.947M -> OPA2192 buffer -> 1u ->
    // 22k -> node X, buffered into the stack, with 1M from X to ground (the buffer's DC path). From X to ground, the Clip pot (1M
    // specific taper, 220R at its end) in series with the strings: a red LED (TLHR5400) and two 1N4007 one way (2.62 V at 1 mA), a
    // TLHR5400 and one 1N4007 the other (2.07 V). (2026-12-12, fidelity: the parts' own cards, shared with the other amps, replace
    // 2.1.1's lumped strings, which sat 0.15-0.2 V high at Clip's currents.) Diodes in series are one diode whose N x VT is the sum
    // and whose IS is the N-weighted geometric mean, so each string is lumped exactly (within 1 mV of the cards in series from 10 uA
    // to 50 mA; hardware/spice/rindu.cir.tmpl has the parts themselves); their bulk resistance (12R, the LED's) joins the pot's.
    // Their capacitances (CJO 50p, TT 90n) sit behind 21.7k or more: poles above 140 kHz (hardware/verify: led_check). Turning Clip up lowers the
    // pot's resistance, so the strings pull X toward their knees harder: flatter tops, more squash and sustain, unevenly (the two
    // knees differ, and the coupling capacitor charges as they rectify). There is no switch (2.2: 2.1.1's clicked): at 0 the pot is at its 1M end. Clip also
    // lowers the level that reaches the stack and the stages after it (as in 2.0 and 2.1).
    // the cards (at 27 C): TLHR5400 IS 2.5e-16 N 2 RS 12 (Vishay 83012, fitted to its Fig. 5 within 0.03 V over 1-50 mA);
    // 1N4007 IS 7.02767n N 1.80803 RS 0.0341512 (the common D1N4007 model)
    static constexpr double kLedIs = 2.5e-16, kLedN = 2, kLedRs = 12, k4007Is = 7.02767e-9, k4007N = 1.80803, k4007Rs = 0.0341512;
    static constexpr double ledNvtU = (kLedN + 2 * k4007N) * jk::VT, ledNvtD = (kLedN + k4007N) * jk::VT;
    static inline const double ledIsU = std::exp((kLedN * std::log(kLedIs) + 2 * k4007N * std::log(k4007Is)) / (kLedN + 2 * k4007N)),
                               ledIsD = std::exp((kLedN * std::log(kLedIs) + k4007N * std::log(k4007Is)) / (kLedN + k4007N));
    static constexpr double kStringRs = kLedRs + 1.5 * k4007Rs;   // (the two strings' bulk resistances, 12.07 and 12.03, as one: 0.02 R off)
    static constexpr double kSwing = 16.5;   // an op-amp's swing on +/-18 V (swing())
    static constexpr double kClipRs = 22e3, kClipRb = 1e6, kClipC = 1e-6, kClipLim = 24;
    // (2026-12-12, the lead's ruling) Clip's pot: a 1M specific-taper track (P11S class) with a 220R end, its law in log R
    // straight between these points (Pots::clipR); 2.1.1's 100k 10% log pot put Clip's whole effect in its top quarter at clean
    // settings. The points are the minimax of the suite's Clip halves over its contexts, holding Clip's first quarter (0.1 ->
    // 2.6) audible at clean (tests/sanity/rindu.json, clip_character.halves_guard: the search and its evidence)
    // (below 2.5, three more points so the strings' onset spreads evenly over 0.1-2.5 where the amp is hot: at Volume 10 Clip's
    // THD rose 2.4 (the suite's offset-log scale) from 1 to 2 and little elsewhere)
    // (2026-12-15, re-fitted to kMix 0.28, the coordinator's ruling: with the hotter mix the strings' onset at Volume 10 came between
    // 1.5 and 2.5, 54k to 18k, a 2.9 step in the suite's cliffs (2.7x its median), and at Master 10 the top quarter, 3.1k to 220R,
    // moved shape, PDL and attack 0.7 / 0.7 / 0.5 dB, under every floor. The law is now one smooth curve, a monotone cubic in log R
    // through 1M at 0.1, 64.4k at 0.7, 43.2k at 1.9, 19.0k at 3.5, 10.9k at 6, 3.74k at 8 and 220R at 10, tabulated every 0.3
    // here (straight in log R between): the onset spreads over 1 to 4 (the largest per-unit THD step at Volume 10 1.9, median
    // 1.0), every quarter in every context moves a measure 1.2 dB or more, and the halves' worst is 63.7 % (crunch, 5-10; it was
    // 69.4 % at Master 10). Clip 0 (1M) and 10 (220R) are where they were; the named settings at 3 and 7.5 are renumbered to their
    // resistances (4.34 and 8.23). Fitted on the suite's own measures at 25 constant resistances in 7 contexts (r25 clipgrid))
    // (2026-12-22, the coordinator's ruling: the shaft re-tapered, this pot and the return's module kBootWC together) that law was fitted
    // with crunch at Master 9 and Glass not swept; at crunch's own Master, 7.37, and Glass 2, 5-10 carried 70 % of Clip's work. Both tracks
    // now read the 2026-12-15 laws at phi(Clip), phi a monotone cubic through 0, 1.4 -> 1.0, 2.5, 5 -> 5.47, 7.5 -> 7.57 and 10. 5 is set by
    // the halves over seven contexts at Glass 2 to 10 (crunch at Glass 2, 5-10, against Master 10 at Glass 6, 0-5), 7.5 keeps every
    // quarter's best measure 1.1 dB or more (Master 10's third and fourth), and 1.4 spreads the strings' onset over Clip 0 to 2 (from 0 to
    // 1 it was over 2.3x the knob's median step in loudness at the default). The halves' record: tests/sanity/rindu.json,
    // clip_character.halves_guard). The named settings keep their resistances: 4.34 is 3.97, 8.23 is 8.22
    static constexpr int kClipLawN = 34;
    static constexpr double kClipLawK[kClipLawN] = {0.1, 0.4, 0.7, 1, 1.3, 1.6, 1.9, 2.2, 2.5, 2.8, 3.1, 3.4, 3.7, 4, 4.3, 4.6, 4.9, 5.2, 5.5, 5.8, 6.1, 6.4, 6.7, 7, 7.3, 7.6, 7.9, 8.2, 8.5, 8.8, 9.1, 9.4, 9.7, 10},
                            kClipLawR[kClipLawN] = {1000000, 580358, 175500, 79145, 57886, 51716, 46882, 39707, 31711, 25361, 20877, 18203, 16545, 15379, 14448, 13618, 12807, 11975, 11111, 10227, 9340, 8437, 7523, 6611, 5698, 4789, 3923, 3101, 2297, 1595, 1045, 649, 385, 220};
    // the strings' tables at kClipRN nodes of their series resistance (X's Thevenin resistance plus the pot: about 21.7k to 1.02M),
    // log-spaced; between two nodes the current is blended linearly in log R, and so is its antialiasing (the two nodes'
    // antiderivatives on one last input): exact at the nodes (hardware/verify: within 1e-4 of the exact string between them)
    static constexpr int kClipRN = 28;
    static constexpr double kClipRTop = 1.03e6;
    static double clipRNode(int k) { return 21.0e3 * std::pow(kClipRTop / 21.0e3, k / double(kClipRN - 1)); }
    double rClip = kClipLawR[0] + kStringRs, clipHc = 0, clipRser = kClipRs, clipRth = kClipRs, clipKth = 1;   // the pot (and the strings' bulk resistance); the source's companion, series and Thevenin resistances, its divider
    double clipVc = 0, clipIc = 0, clipVp = 0, clipW = 0; int clipJ = 0;   // the capacitor's voltage and current, the last Thevenin voltage, the table cell
    void clipSetR(bool force = false) {
        const double r = (1 + bootQ) * clipRth + rClip, u = std::log(r / clipRNode(0)) / std::log(kClipRTop / 21.0e3) * (kClipRN - 1);
        const int j = std::max(0, std::min(kClipRN - 2, (int)std::floor(u)));
        if (j != clipJ || force) adLed.reset();
        clipJ = j; clipW = clampd(u - j, 0, 1);
        // the exact string at this resistance (the reference engine; outside the tables' range)
        clipLeds.set(r, ledIsU, ledNvtU, ledIsD, ledNvtD);
    }
    // the bootstrap's step (trapezoidal, at the Clip stage's rate): the inverter's output Ro_n = bootP Ro_n-1 - bootQG (X_n + X_n-1),
    // the return wC Ro_n, so the strings see (1 + bootQ) X_n + d, bootQ = wC bootQG, d = bootQ X_n-1 - wC bootP Ro_n-1: the source
    // scaled and offset, the same one-dimensional string solve
    void bootSet() {
        bootQG = sBootKG * bootA / (1 + bootA); bootQ = sBootWC * bootQG;
        if (bootQ != 0) bootOn = true;
        clipSetR();
    }
    static constexpr double kGlR = 100, kGlC = 470e-9, kGlS = 1470, kGlT = 5 * 1.07;   // Glass: pickoff, series, law
    // (2.2 voicing, the lead's ruling: the glass voice is the JC-120's, measured on its own circuit) Glass's second gang
    // un-bypasses V1's source, the JC-120's own mechanism (its 2SK117 input stage has an unbypassed 1K source resistor): a
    // resistance kGlRs1 x gl between the source and the bypassed 100R || 470u, so V1 is degenerated progressively and its H2
    // falls (none up to Glass 3: bit-identical there). Its third gang makes up the gain V1 loses, at the stack-to-phase-inverter divider
    // (kMix), so Glass's loudness is its feedback law's alone. V1 is tabulated at kGlN nodes along Glass and blended between
    // them. hardware/spice/rindu.cir.tmpl has the same resistor (__RS1__) and makeup (in EMX)
    static constexpr int kGlN = 6;
    // (2.2.0, the bias trim) the gang's law refitted so the trimmed stage (its Glass-0 current at every Glass) has, at each point, the
    // distortion the untrimmed stage had on 2.2's first law (773R at 10: the JC-120 point, 0.65 % at -18 dBFS), kGlRsLaw at t = Glass
    // 3 -> 10; at its higher current the stage then has more gain (kGlV1Db, by Glass), which the buffer's makeup gang takes back, so
    // what reaches Volume is as before (scratchpad rsfit3.cpp: H2-H5 of a 196 Hz sine at the gate, the source's 100R bypassed)
    static constexpr double kGlRs1 = 360.3, kGlRs1From = 0.3;
    static constexpr double kGlRsLaw[11] = {0, 0.02936, 0.10744, 0.21736, 0.34369, 0.47473, 0.60249, 0.72179, 0.82916, 0.92250, 1};
    static constexpr double kGlV1Db[11] = {0, 0, 0, 0, 0.246, 0.850, 1.614, 2.396, 3.115, 3.728, 4.211};
    static constexpr double kV1Trim = 4.167966e-4;   // V1's resting current (A), its Glass-0 current, which every Glass keeps (2.2, DC on the controls: through R0 + 100R, the gate at v1Bias(); the hardware's bench trim sets it as 162.6 mV across R0; verify_rindu.py reads it. 2.2 fidelity: with the J201's 1-ohm Rd and Rs, was 4.173311e-4)
    // the degeneration's law: none up to Glass 3 (the presets and settings at low Glass unchanged), then half a smoothstep and
    // half a square to the whole of it at 10 (773R; 648 ohm at 9, where the glass point is judged, as with 2.2.0's smoothstep to 686R). (2.2, review) The smoothstep alone
    // arrived flat, so with the bypass's 19.4 Hz coupling Glass's last quarter moved the shape 14.4% of its total (the tone
    // check's floor 15%); the square's share keeps it moving to the end: 2.1, 3.0, 3.6, 1.8 dB a quarter (17%)
    // (2.2.0) the law starts flat at Glass 3 (flat0), so a glide through 3 meets no corner: it held 0 below and left at 15 ohm a
    // number above (the UH-20's finding: a glide across a hard corner in a law bursts); between 3 and 3.7 the gang reads up to 1.3
    // ohm less, under 0.02 dB of V1's gain, the nodes (kGlRsLaw's points) unchanged
    static double glRs1(double gl) { const double t = clampd((gl - kGlRs1From) / (1 - kGlRs1From), 0, 1); return kGlRs1 * law11(kGlRsLaw, t, true); }
    static constexpr double kGlMakeDb[11] = {0, 0, 0, 0, 0.40, 1.58, 3.11, 4.62, 5.95, 7.05, 7.91};   // measured: V1's gain loss at 1 kHz, small signal (r25 glmk.cpp)
    // (2.2, the lead's ruling) the makeup is two gangs on Glass's shaft, at the buffer after V1 (A) and at the stack-to-phase-
    // inverter divider (B), a fixed share s of it (in dB) at B, the rest at A. (2.2 had s follow Volume, 1 up to Volume 5 easing to
    // 0.45 at 10, so that the power stage, pushed harder at Volume 10, met less of the feedback's rising loop gain; that was a law
    // of two knobs, which only a controller could set, and on the fidelity engine it is no longer needed: with s fixed at 1 the
    // worst unit of Glass at Volume 10 is 2.3 dB of medium-picking THD, inside the cliffs check.) 0.94 puts the JC-120's two
    // points (Volume 3, Glass 9; the brief check) in the middle of their windows: soft picking 0.091% (-60.83 dB against the floor's
    // -60.92: all of it at B, s = 1, left it at -60.99) and hard picking 0.72% (-42.83 against the ceiling's -42.74). The two move
    // together (the Top Boost stage's THD rises 18.0 dB over the 18 dB between them, the JC-120's 14.7), so 0.09 dB is the margin
    // either way.
    static constexpr double kGlShare = 0.94;
    // (2026-12-16, the coordinator's rulings on Clip at high Glass) the strings' bootstrapped return. Glass thins V1's gain, so less
    // of the signal reaches Clip's knees and Clip went dead at Glass 7 and 10; a make-up in front of node X (the withdrawn split)
    // is plain extra swing wherever Glass does not thin the signal, and drove the Clip-in and stack buffers past their rails. So
    // the strings' far end is not ground but R: the stack buffer (X) into a 10k divider on Glass's shaft, its wiper through 100k
    // into an OPA2192 inverter (Rf = 100k x kBootKG[10] in its feedback, 75.0k E96, 22 pF across it: one pole, kBootTau = Rf x 22 pF, 96 kHz), its output into a 10k divider on
    // Clip's shaft, whose wiper the spare OPA2192 half buffers to the strings. R = -kG wC X: the strings see (1 + k) X, k = kG wC,
    // so their knees, seen at X, fall to Vk / (1 + k), and nothing is boosted: X never exceeds what it is with the strings out, and
    // the make-up stays after Master (gang B). kG by Glass (kBootKG, the divider's law, the 100k's loading of its wiper included in
    // its track) is 0 up to Glass 3, so the engine is bit-identical there; at Glass 10 the wiper is at the track's end and kG =
    // kBootKG[10] = 0.75, two 1 % resistors. wC by Clip (kBootWC) is 0 at Clip 0, the track's grounded end (the return at ground: Clip 0 is
    // untouched at every Glass), and 1 at 10. A lower knee loads the early part of Clip's travel, so wC rises with Clip and moves
    // the bootstrap's share of Clip's effect into its upper half. The loop (X -> buffer -> divider -> inverter -> divider ->
    // follower -> strings -> X) has a gain of at most k Rth / (Rth + the strings): with 22 pF it never passes 0 dB above DC
    // (TI's OPAx192 macro, hardware/README.md). Both laws are fitted (2026-12-16) to the quarters' halves at Glass 5, 7 and 10 in seven
    // contexts each and to 2.1.1's Clip loudness pattern: kG monotone through knots at 5, 7 and 10 (PCHIP to 7, straight from 7 to
    // 10; kBootKG[10] set by the pattern), wC monotone through knots at Clip 1, 2.5, 5 and 7.5 (PCHIP; its steepest step, 0 to 1,
    // no steeper than (Clip / 10)^0.6's), set by the halves of the clean context at Glass 10 against Master 10 at Glass 7. (2026-12-22)
    // wC is that law at phi(Clip), the pot's re-taper (kClipLawR above)
    static constexpr double kBootKG[11] = {0, 0, 0, 0, 0.0496, 0.1349, 0.2946, 0.4477, 0.5485, 0.6492, 0.75};
    static constexpr double kBootWC[11] = {0, 0.1449, 0.3976, 0.5688, 0.6740, 0.7537, 0.8121, 0.8599, 0.9083, 0.9559, 1};
    static constexpr double kBootTau = 100e3 * kBootKG[10] * 22e-12;   // the inverter's Rf (100k x GK) with its 22 pF
    static double bootLaw(const double (&t)[11], double x) { return x <= 0 ? t[0] : law11(t, x, true); }
    static double glRs1Node(int k) { return kGlRs1 * k / (kGlN - 1); }
    // (2.2) the antialiased gates of the power pair, inside the Glass loop, lag it by a fraction of an inner sample (their
    // two-point average, as the coupling network passes it on); the pickoff's one pole gets a lead of that time,
    // k (1 + s T) / (1 + s tau), so the loop's phase is the circuit's: T = 0.3 inner samples, measured against the netlist
    // (hardware/verify/ac_check.py: Glass 10 at 20 kHz +0.82 dB with none, -0.41 dB with half a sample, +0.06 dB with 0.3; the
    // other settings within 0.15 dB). The lead falls with the rate, so a faster engine converges on the circuit
    static constexpr double kGateLag = 0.3;
    // (2.2, third pass: the law's constant 5 x 1.07, was 3 x 1.07; the tone check's quarters of Glass's travel were 2.5, 2.0, 1.5
    // and 1.1 dB of a 7.1 dB move, its last quarter at the floor; now 2.2, 2.0, 1.7, 1.3. Glass 10 is the same, the default 0.16
    // dB louder)
    static double glassR(double gl) {   // the series resistance for Glass gl (0..1): 20 log10(1 + kGlT tau) even in gl
        const double tau = (std::pow(1 + kGlT, gl) - 1) / kGlT;   // the loop gain re Glass 10's
        return clampd((kGlS + kGlR) / std::max(tau, 1e-6) - kGlR, kGlS, kGlS + 100e3);
    }
    static double bassLaw(double x) { return 7.5e3 * std::exp(5.743 * (law11(kBassLaw, x) - 1)); }   // the Bass rheostat's resistance (to 5.0k on the knob: see kBassKnob)
    static double bodyLaw(double y) { return std::exp(3.4587 + 4.2709 * std::pow(y, 0.4962)); }
    void snapSmoothers() {   // (snapSmoothing) every smoother to its target, after update()
        if (glRsS != glRsT || glRsM != glRsT) { glRsS = glRsM = glRsT; setRs1(glRsS); }
        sGlMkA = glMkA; sGlMkB = glMkB; sBootKG = bootKG; sBootWC = bootWC; bootSet(); fbP.b0 = fbT.b0; fbP.b1 = fbT.b1; fbP.a1 = fbT.a1; gFb = fbOn ? 1 : 0;
        masS = masM = masA; inS = inM = p.inputVolts;
        if (!sub) { snapCab(); if (pc) pc->cabW = cabW; }   // (a pedal's core keeps its owner's blend)
        if (pedalOn) pedal.snap();
        pedM = pedalOn ? 1 : 0;
        if (sub) return;
        chM = chorusOn ? 1 : 0; chorus.snapS(); echo.t = echo.tgt; echo.snapAge(); echo.snap(); reverb.snap();
        sEcho = sEchoM = echoMix; sRev = sRevM = revMix; sOut = sOutM = gOut;
        if (!swellOn) { swClosing = false; swGain = 1; swMul = 1; }
    }
        // effects
    Chorus chorus; Echo echo; Reverb reverb; Pedal pedal;
    rsd::DivergenceGuard guardL, guardR;   // (2.2) a divergence (non-finite, or over 1000x full scale for 64 samples) resets every state
    bool chorusOn = false, swellOn = false, pedalOn = false; double echoMix = 0, revMix = 0, sEcho = 0, sRev = 0, sOut = 1, aSm = 0.004;
    double sEchoM = 0, sRevM = 0, sOutM = 1, masM = 0.5, inS = 1.6, inM = 1.6, aSm2 = 0.008;   // (the two-pole glides' first poles; the input volts)
    double pedM = 0, pedStep = 1, chM = 0, chStep = 1;   // the pedal's and the chorus's switch crossfades (0 out .. 1 in)
    Params tgt; bool gliding = false; int glideN = 0, glideStep = 48;   // the knobs' target (setParams) and the glide toward it
    // (2.2, review) the glide is two one-poles in a row (critically damped, 7.6 ms each): it leaves with no jump in its rate (the
    // one-pole's kink at the start was an HF burst of its own) and its fastest step is a third smaller. It steps every 62.5 us,
    // each step rebuilding only what the moving knobs set (update()): at 0.25 ms Volume's network stepped audibly (an HF burst
    // at -58 dB re the note on Volume 8 -> 3, Treble 0 -> 10 -55; none past the steady playing's at 62.5 us). gv, gm: each
    // glided knob's value and its first pole's state (the knob's value when idle)
    static constexpr int kGlideSub = 4;
    // (2.2.0) Sag glides too: set at once, a jump stepped the sink current, and the rail's slope with it (an HF burst at -85 dB re
    // the note, 16.5 dB over the steady HF of the settings passed through, a Sag jump in the suite's knob walks); its two gangs
    // also ramp across each glide step (see update), so the pot reaches the circuit as it moves, continuously
    static constexpr int kNG = 9;
    double gv[kNG] = {}, gm[kNG] = {};
    static double* glidedKnob(Params& q, int i) { double* k[kNG] = {&q.volume, &q.treble, &q.bass, &q.body, &q.cut, &q.glass, &q.clip, &q.decay, &q.sag}; return k[i]; }
    void glideSync() { for (int i = 0; i < kNG; ++i) gv[i] = gm[i] = *glidedKnob(p, i); }
    void glide() {
        Params q = p; bool more = false;
        for (int i = 0; i < kNG; ++i) {   // 2 x 7.6 ms
            const double t = *glidedKnob(tgt, i);
            // (2.2.0, the UH-20's finding) the two poles finish together, and only once both are within 1e-6 of the target: snapped
            // within 1e-3, the glide's last step was a jump of up to a thousandth of a unit, a slope corner on a steep law
            if (std::abs(t - gv[i]) < 1e-6 && std::abs(t - gm[i]) < 1e-6) gv[i] = gm[i] = t;
            else { gm[i] += 0.00819 * (t - gm[i]); gv[i] += 0.00819 * (gm[i] - gv[i]); more = true; }
        }
        for (int i = 0; i < kNG; ++i) *glidedKnob(q, i) = gv[i];
        glideFast = more; inGlide = true; if (!(q == p)) update(q, false); glideFast = false; inGlide = false;
        gliding = more;
    }
    double swA = 0.3, swR = 0.002, swS = 0.0005, swOff = 0.001;
    double swDepth = 1, swEnvF = 0, swEnvS = 0, swGain = 1, swStep = 0, swMul = 1, swM0 = 1, swPh = 0, swPhStep = 1; bool swArmed = true, swClosing = false;
    static constexpr int kSwLaMax = 256; double swLa[kSwLaMax] = {}, tapLa[kSwLaMax] = {}; int swLaN = 1, swLaI = 0;   // the swell's lookahead: 0.5 ms (96 samples at 192 kHz)

    // amps of LM3886 output current per unit of the speaker network's port current (model volts -> speaker volts / ohms)
    static constexpr double kAmpA = 3.125 * (70 + 8.0) / 8.0 / 70 * kLM;
    // SAG (v2.2): the supply's source impedance, put back. The power pair runs on its own 24 V rail, an LM317 (from the +35 V
    // rail) set by R1 249R (out to adjust) and R2 (adjust to ground, 4.49k: below) with 22u across R2: R1 carries a fixed 5 mA
    // and the adjust pin its 50 uA, so the adjust node is just R2 || 22u. The current drive's 0.1R sense resistor -> a precision full-wave rectifier
    // x50 (5 V per amp of the power amp's output current) -> an ideal diode (OPA2192) into 1u through 2.2k (the droop: 2.2 ms),
    // bled by 100k (the recovery: 0.1 s) -> the Sag pot (100k lin, a divider) -> a V-to-I converter (OPA2192 + BC550, 1k
    // emitter; its input clamped by the Sag pot's second gang, at most 1.4 V) that sinks current from the adjust node. So the rail droops by
    // R2 x the sink current, at most 6.3 V (2.2.0: 5.4 V): the load current times an emulated source resistance (23 ohm at Sag 10, at the
    // peak of the current), as a valve amp's supply sags under its output stage. It droops within milliseconds of
    // a hard attack, stays down while the playing loads it and recovers as the notes decay. Nothing else moves it: no
    // term for overdrive, no slower stage.
    // The rail feeds the pair's drains and its bias: 113k from the rail, 127k from -17.75 V and 698k to ground into an OPA2192 follower, 4.0 V at
    // 24 V and 0.49 V per volt of droop, which sets both gate leaks and the reference of the two buffers that drive the gates
    // (so the gates follow the bias at once). As the rail sinks, the pair's tail current sinks faster than the rail, so its
    // swing shrinks: hard picking breaks up earlier and squeezes, soft picking barely draws on the supply and stays as it
    // was. Sag 0 switches the converter off; once the rail is back at 24 V the circuit is out (the bias exactly 4 V).
    // (2.2, the lead's ruling) the converter's clamp: 1.25 V at Sag 10 (5.6 V of droop; it was 1.4 V, 6.3 V), on the law x^0.44
    // (was x^0.6), so Sag 5's clamp is where it was (0.92 V) and only the top half is shallower. At 6.3 V a hard chord at Sag 10
    // dipped 3.8 dB below the amp's own static curve 20 ms after the pick, deeper than any of six real cranked amps on that pick
    // (the sanity suite's onset_duck cap); the 5 V tried first left three of Sag's quarters dead. Each quarter still moves the
    // steady level 1.0-1.6 LU (its quarters pass on level alone: shape, THD and attack stay at 0.1-0.9)
    // (2.2.0, the lead's ruling 2026-12-06) the adjust node's capacitor 22u, not 1u: the rail now follows the converter with a 100 ms
    // time constant (R2 x 22u), the value that best fits six cranked amps' gain trajectories after the suite's onset picks (r25
    // sagfit.py: the shape 15-150 ms after the pick within 1.15 dB rms of their median, against 2.18 at 1u, 1.25 at 15u, 1.34 at
    // 33u). With 1u the rail drooped 63% within ~6 ms of a hard pick: a fast dip right after the attack (4.0 dB at all gain 10,
    // the netlist 4.6) where real supplies squash and sponge
    static constexpr double kSagClampLaw = 0.44;
    // (2.2 fidelity, the lead's ruling) R2 as built: the LM317's adjust pin also sources its own current into the node (50 uA
    // typical), so with R1 249R R2 is 22.75 V / (1.25 V / 249R + 50 uA) = 4487 ohm for 24 V at rest: 4.22k plus a 500R trimmer
    // set to 267R (the trimmer also takes up the reference's +/-4% and the adjust current's spread). With 4.53k the real rail
    // rested at 24.2 V. The time constant is 98.7 ms (was 99.7), the droop per sink current 0.95% less
    static constexpr double kSagR2 = 22.75 / (1.25 / 249 + 50e-6), kSagC = 22e-6, kSagVmax = 1.25, kSagRect = 5.0 / kLmPad, kSagRA = 2.2e3, kSagRR = 100e3, kSagCE = 1e-6, kSagRE = 1000;
    // (2.2.0, the coordinator's ruling 2026-12-15: one rail pair, +/-17.75 V, for every op-amp) 113k from the rail, 127k from -17.75 V
    // and 698k to ground (E192, 0.1%): 4.000 V at 24 V, 0.487 V per volt of droop, as 100k from the rail and 95k from -15 V gave
    static constexpr double kBiasG = 1 / 113e3 + 1 / 127e3 + 1 / 698e3, kBiasS = 1 / 113e3 / kBiasG, kBiasN = RND_RAIL / 127e3 / kBiasG;   // (RND_RAIL: the negative rail, 17.75 V)
    // the Sag pot's wiper (100k lin, a divider), as a fraction of the top
    // (2.2, second pass: 1 - (1 - x)^2, a specific-taper track on that law: with the straight law Sag 5 gave a third to a half of
    // Sag 10's extra breakup, so the first half of the travel did little)
    // and its second gang (on the law x^0.6) sets the converter's clamp, 0 to 1.4 V from an LM4040-2.5 through a divider: the
    // most droop, 6.3 V at Sag 10 and less below, so the top of the knob still deepens the droop of hard picking (one
    // 5.4 V clamp for every setting left the last half of the travel with nothing to do once the bias fault was fixed)
    static double sagLaw(double x) { const double u = 1 - clampd(x, 0, 1); return 1 - u * u; }
    inline void sagStep(double iOut) {
        if (nSag > 0) { if (--nSag == 0) { gSag = gSagT; gSagClamp = gSagCT; } else { gSag += dSag; gSagClamp += dSagC; } }
        const double dt = 1 / FSL, v = kSagRect * std::abs(iOut); RND_TK(16, v);
        iSense += dt / kSagCE * ((v > iSense ? (v - iSense) / kSagRA : 0.0) - iSense / kSagRR);   // iSense: the hold capacitor's voltage
        const double isink = std::min(gSag * iSense, kSagVmax * gSagClamp) / kSagRE;
        vSag += dt / kSagC * ((24.0 - vSag) / kSagR2 - isink);
        if (!sagOn && 24.0 - vSag < 1e-7) { sagRun = false; vSag = 24; iSense = 0; ga.Vb = gb.Vb = kPpBias; pp.Vp = 24; }
    }
#if RND_REFERENCE
    static inline double rail(double x, double lim) { return x / std::pow(1 + std::pow(std::abs(x) / lim, 8), 1.0 / 8); }
#else
    // the same law; while (x/lim)^8 is below half an ulp of 1 the divisor is exactly 1. The eighth root as three square roots:
    // IEEE 754 rounds sqrt exactly everywhere, where each libm's pow differs in its last bit (native against WebAssembly
    // parity: the speaker's rail took 0.4% of the samples a few ulps apart, and Glass's loop carried them up to -106 dB)
    static inline double rail(double x, double lim) {
        const double r = x / lim, r2 = r * r, r4 = r2 * r2, u = r4 * r4;
        return u < 1.1e-16 ? x : x / std::sqrt(std::sqrt(std::sqrt(1 + u)));
    }
#endif

    inline double amp(double vin) {
        // input pad into V1 (its gate conducts only if pushed past its source)
        // the pad's Thevenin resistance into V1's input capacitance (its Cgs, and its Cgd times the stage's gain: Miller, at its operating
        // point, about 40 pF) and kPadC: a pole near 50 kHz, as the netlist's J201 junctions and kPadC have it (hardware/verify/ac_check.py)
        RND_TK(0, vin); const double vpad = padLP.process(vin * kPad);
        if (glRsS != glRsT || glRsM != glRsT) glideRs1();
#if RND_REFERENCE
        const double g1 = jk::gateClamp(vpad + v1Vb, kPadR, v1.vs);
        const double d1 = v1.tick(g1, 0, 0) - v1Ref;                     // drain into the buffer through CB1, which holds the rest (v1Ref)
#else
        const double g1 = jk::gateClampFast(vpad + v1Vb, kPadR, v1.vs, padOpen);
        const double d1 = stageV1(g1) - v1Ref;   // (CB1, 10u into 10M: it holds the drain's rest, v1Ref; with the bias trim the rest no longer moves with Glass)
#if RND_OPTRACK
        // (hardware/verify/servo_check.py) V1's source, 2000 times a second, as doubles, to the file RND_TAPVS names: the servo's input
        { static const char* tp = std::getenv("RND_TAPVS"); static FILE* fo = tp ? std::fopen(tp, "wb") : nullptr; static long nT = 0;
          const long every = std::lround(FSI / 2000.0);
          if (fo && (nT++ % every) == 0) std::fwrite(&v1.vs, sizeof v1.vs, 1, fo); }
#endif
#endif
        RND_LAP(V1);
        // Volume, then the Top Boost stage and its follower; the wiper drives the gate (conducting when overdriven)
        if (sGlMkA != glMkA) { sGlMkA += aGlMk * (glMkA - sGlMkA); if (std::abs(sGlMkA - glMkA) < 1e-9) sGlMkA = glMkA; }
        if (sGlMkB != glMkB) { sGlMkB += aGlMk * (glMkB - sGlMkB); if (std::abs(sGlMkB - glMkB) < 1e-9) sGlMkB = glMkB; }
        if (sBootKG != bootKG || sBootWC != bootWC) {
            sBootKG += aGlMk * (bootKG - sBootKG); if (std::abs(sBootKG - bootKG) < 1e-9) sBootKG = bootKG;
            sBootWC += aGlMk * (bootWC - sBootWC); if (std::abs(sBootWC - bootWC) < 1e-9) sBootWC = bootWC; bootSet(); }
        // (2.2.0, the coordinator's ruling 2026-12-15, G) the wiper is buffered (an OPA192 half on the trimmed +/-18 V rails, 56 pF
        // C0G at the wiper: with the part's 6.4 pF, 62.4 pF in the network), and the buffer drives the Top Boost gate through a
        // 10k stopper: a conducting gate no longer loads the Volume network (it pulled the wiper and charged CV1, and the stage
        // blocked after hard picks), it draws its current from the buffer. kGSwing: the buffer's swing into the stopper
        const double vb = d1 * kVolBuf * sGlMkA, wOpen = vol.injV(vb); RND_TK(1, d1); RND_TK(2, vb); RND_TK(3, wOpen);
        vol.process(vb, 0.0);
        const double gu = swingLim(X[22] ? preLP.process(wOpen) : X[17] ? wOpen * X[17] : wOpen * volTop * d2Top, kGSwing); RND_TK(4, gu);
#if RND_REFERENCE
        const double gw = jk::gateClamp(gu, kGStop, tb.a.vs);
#else
        const int tbSw = (int) X[34]; const double gw = (tbSw & 2) ? gu : jk::gateClampFast(gu, kGStop, tb.a.vs, gOpen);
#endif
        RND_LAP(VOL);
#if RND_REFERENCE
        const double f = tb.tick(gw, 0, 0) - tb.vf0; tbGate((gu - gw) / kGStop);
#else
        double f = stageTB(gw) - tb.vf0; if (gw < gu && !X[75]) tbGate((gu - gw) / kGStop); if (X[57]) { tb.a.vc = bat(4, tb.a.vc); if (X[57] == 2 && batM(4)) tb.a.jc = tb.a.gc * tb.a.vc; } if (tbSw & 1) { tb.a.vc = tb.a.id * 0 + tbRestV; tb.a.jc = tb.a.gc * tbRestV; } { const double li = -X[35] * gu; if ((tbSw & 4) && li > 0) f = std::max(f, li); if ((tbSw & 8) && li < 0) f = std::min(f, li); } if (X[13]) f = -X[13] * gu; if (X[47]) { const double u = -57.87 * gu, T = u > 0 ? (X[49] ? X[49] : 7.72) : (X[50] ? X[50] : 15.17), q = u > 0 ? X[48] : X[47]; f = u / std::pow(1 + std::pow(std::abs(u) / T, q), 1 / q); } if (X[4]) f *= X[4]; if (X[22]) f = postSh.process(f);
#endif
        RND_LAP(TB);
        // Clip: the LED string pulls the node toward its knee
        double x = clipPath(f); RND_TK(6, x);
        if (probe) { probe[0] = v1.vd; probe[1] = tb.vf; probe[2] = x; }
        RND_LAP(CLIP);
        // tone stack (Body is its mid resistor), Master, then the phase inverter with the Glass feedback at its second gate
        const double st = stack.process(x) * (X[21] ? X[21] : 1);
        if (probe) probe[3] = st;
        RND_TK(7, st * masS * kMix); RND_TK(8, st * masS * kMix * sGlMkB); double vg = mixHP.process(st * masS * kMix * sGlMkB); if (X[57]) { const double xx = st * masS * kMix * sGlMkB; vg = xx - bat(1, xx - vg); } if (X[9]) vg = studyLP.process(vg); if (X[25]) vg = stLP2.process(vg); if (X[6]) vg *= X[6]; vg *= masTop;
        RND_LAP(STACK);
        // the loop (phase inverter -> power pair -> LM3886 -> speaker -> Glass)
        RND_TK(28, vg); RND_TK(29, tb.a.vc); RND_TK(30, v1.vs); RND_TK(35, f); const double vs = loop(vg); RND_TK(34, vs);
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

    inline double loop(double vg) {
        // Glass, delay-free (2.2): the feedback this sample is the speaker network's response to this sample's output, not the
        // last one's (a one-sample delay in the loop at the 384 kHz inner rate raised Glass 10 by 2.8 dB at 20 kHz against a 32x
        // engine; Zavalishin, "The Art of VA Filter Design", the instantaneous-response form). Everything from the LM3886's
        // input coupling to the Glass pickoff is linear (the rails are never reached), so its output is the networks' state
        // response plus their direct gain times this sample's input. That direct gain is tiny (two low-passes, the LM3886's
        // 16 kHz and the pickoff's 3.6-7 kHz pole, each pass under 2% of a sample's input at once), so the input is taken as
        // the last two samples' linear extrapolation: what is left of the loop's delay is that small share times the
        // extrapolation's second-order error. The networks advance once, with the real output, below.
        if (gFb > 0 || fbOn) {
            gFb = fbOn ? std::min(1.0, gFb + fbStep) : std::max(0.0, gFb - fbStep);   // switched in and out over 10 ms
            const double hh = 2 * hP1 - hP2, va = otLP.b0 * hh + otLP.z1, vsh = rail(spk.outV(va) * spkNorm, kRail);
#if RND_REFERENCE
            vfb = gFb * gFb * (3 - 2 * gFb) * fbN.outV(vsh);
#else
            vfb = gFb * gFb * (3 - 2 * gFb) * (fbP.b0 * vsh + fbP.z1);
#endif
        } else vfb = 0;
#if RND_REFERENCE
        if (X[36]) { const double xx = vfb; vfb = fbHP.process(vfb); if (X[57]) vfb = xx - bat(2, xx - vfb); } if (X[30]) vfb = fbLP.process(vfb);
        RND_TK(9, vfb); RND_TK(10, -kFbA * (X[6] ? X[6] : 1) * vfb); pi.solve(kPiBias + X[80] + vg, kPiBias - kFbA * (X[6] ? X[6] : 1) * vfb);
#else
        if (X[36]) { const double xx = vfb; vfb = fbHP.process(vfb); if (X[57]) vfb = xx - bat(2, xx - vfb); } if (X[30]) vfb = fbLP.process(vfb);
        RND_TK(9, vfb); RND_TK(10, -kFbA * (X[6] ? X[6] : 1) * vfb); pi.solveFast(kPiBias + X[80] + vg, kPiBias - kFbA * (X[6] ? X[6] : 1) * vfb);
#endif
        if (probe) { probe[4] = pi.d1(); probe[5] = pi.d2(); }
        RND_LAP(PI);
        RND_TK(11, -(pi.d1() - pi.q1) * kGainPP); RND_TK(12, -(pi.d2() - pi.q2) * kGainPP);
        double pA = pi.d1() - pi.q1, pB = pi.d2() - pi.q2;
        if (X[10]) { if (piLinK == 0) { JPair t = pi; t.solve(kPiBias, kPiBias); const double a0 = t.d1(); t.solve(kPiBias + 1e-3, kPiBias - 1e-3); piLinK = (t.d1() - a0) / 2e-3; } const double dd = vg + kFbA * (X[6] ? X[6] : 1) * vfb; pA = piLinK * dd; pB = -pA; if (X[10] > 1) { pA = X[10] * std::tanh(pA / X[10]); pB = -pA; } }
        if (X[7]) { pA *= X[7]; pB *= X[7]; }
        const double oa = cutA.process(pA * kGainPP), ob = cutB.process(pB * kGainPP); RND_TK(13, oa); RND_TK(14, ob);
        RND_LAP(CUT);
        // the J201 pair in place of the EL84s, its gates coupled and conducting like the valves' grids
        double gA, gB;
#if RND_REFERENCE
        if (!sagRun) { gA = ga.tick(oa, pp.s1i()); gB = gb.tick(ob, pp.s2i()); }
#else
        if (!sagRun) { gA = ga.tickAdaa(oa, pp.s1i()); gB = gb.tickAdaa(ob, pp.s2i()); }
#endif
        else {   // on the sag rail: the bias (VS / 6) moves the leaks and the buffers' reference together
            const double vb = vSag * kBiasS - kBiasN, off = vb - kPpBias; RND_TK(15, vb);
            ga.Vb = gb.Vb = vb; pp.Vp = vSag;
#if RND_REFERENCE
            gA = ga.tick(oa + off, pp.s1i()); gB = gb.tick(ob + off, pp.s2i());
#else
            gA = ga.tickAdaa(oa + off, pp.s1i()); gB = gb.tickAdaa(ob + off, pp.s2i());
#endif
        }
        RND_LAP(GATES);
#if RND_REFERENCE
        pp.solve(gA, gB);
#else
        RND_TK(31, gA); RND_TK(32, gB); RND_TK(38, ga.vc); RND_TK(39, gb.vc);
        pp.solveFast(gA, gB);
#endif
        RND_LAP(PP);
        // the limiter across the drains (the pair's drains are current sources into their 4.7k loads: Thevenin 2 Rd)
        const double vo = (pp.d1() - pp.d2()) - (pp.q1 - pp.q2), rth = 2 * pp.Rd;
#if RND_REFERENCE
        const double vl = vo - jk::diodeString(vo, rth + kLimR, jk::J201::Is, kLimN * jk::VT, jk::J201::Is, kLimN * jk::VT) * rth;
#else
        double il; if (!tLim->adaa(vo, adLim, il)) il = limiter(vo);
        const double vl = vo - il * rth;
#endif
        const double vprim = kPP * vl * (X[20] ? X[20] : 1);
        RND_TK(33, vl); RND_TK(36, vo); RND_TK(37, vSag); if (probe) probe[6] = vl;
        RND_LAP(LIM);
        // LM3886 in current drive: the speaker's own impedance shapes the response; the rails are never reached
        double hc = otHP.process(X[73] ? padLead.process(vprim) : vprim); if (X[57]) hc = vprim - bat(3, vprim - hc); hP2 = hP1; hP1 = hc;
        const double vamp = otLP.process(hc);
        const double ipre = sagRun ? (spk.portG() * vamp - spk.portJ()) * kAmpA : 0;   // its output current (the sense)
        const double xs = spk.process(vamp) * spkNorm, vs = rail(xs, kRail);
        if (probe) { probe[7] = xs; probe[8] = vs; probe[9] = vSag; }
        RND_LAP(SPK);
        if (sagRun) sagStep(xs != 0 ? ipre * vs / xs : ipre);
        RND_LAP(SAG);
        // the Glass network advances with this sample's speaker voltage (it always runs, so switching Glass in finds it current)
#if RND_REFERENCE
        fbN.process(vs);
#else
        // its coefficients follow the knob's per sample (a rebuild every millisecond while Glass glides stepped them: an HF
        // burst at Glass 10 -> 0); the state carries on
        fbP.b0 += aFbC * (fbT.b0 - fbP.b0); fbP.b1 += aFbC * (fbT.b1 - fbP.b1); fbP.a1 += aFbC * (fbT.a1 - fbP.a1);
        fbP.process(vs);   // the same network as one pole (the same trapezoidal rule)
#endif
        RND_LAP(FB);
        return vs;
    }

    // V1 and the Top Boost stage from their tables (BypassTable), the bypass capacitor advanced as tickFast does
    inline double stageV1(double vg) {
        // (2.2, DC on the controls) each of Glass's nodes reads its table at the gate less its own network's offset from the shared
        // capacitors' state (at rest every node gives Id0, so a move of Glass moves no DC); the antiderivative's previous input per
        // node from the previous sample's gate and state. Between nodes, both tables' antialiased outputs blended
        jk::CSStage& a = v1; double I, vd; const double e = a.gx * a.Vx, ep = e + v1pJx;
        const int j = glJ; const double uj = vg - (tV1c1[j] * a.jc + tV1c2[j] * (e + a.jx)), xj = adV1.on ? v1pVg - (tV1c1[j] * v1pJc + tV1c2[j] * ep) : uj;
        if (!tV1[j].adaaAt(xj, uj, I, vd)) { adV1.on = false; return a.tickFast(vg); }
        if (glW > 0) {
            const int k = j + 1; const double uk = vg - (tV1c1[k] * a.jc + tV1c2[k] * (e + a.jx)), xk = adV1.on ? v1pVg - (tV1c1[k] * v1pJc + tV1c2[k] * ep) : uk;
            double I2, vd2; if (!tV1[k].adaaAt(xk, uk, I2, vd2)) { adV1.on = false; return a.tickFast(vg); }
            I += glW * (I2 - I); vd += glW * (vd2 - vd);
        }
        adV1.on = true; v1pVg = vg; v1pJc = a.jc; v1pJx = a.jx;
        a.pid = a.id; a.id = I; a.vs = a.reffc * I + a.voffNow(); a.vd = vd;
        a.advanceNet(I); if (X[57]) { a.vc = bat(8, a.vc); a.vxc = bat(9, a.vxc); if (X[57] == 2 && batM(8)) { a.jc = a.gc * a.vc; a.jx = a.gx * a.vxc; } }
        return vd;
    }
    // (2.2.2) the Top Boost gate's current: the Volume wiper's buffer drives it through the 10k stopper, and it leaves by the source,
    // into the 10u there, beside the stage's own current. On a hard pick it lifts the source some tens of mV for as long as the
    // capacitor holds that (3.3k x 10u, 33 ms), so the stage runs leaner. 2.2.1 left it out: with Volume and Master at 10 it was up to
    // 0.6 dB off the netlist on six hard picks, and with it the two agree within 0.27 dB at the speaker and 0.05 after the
    // cabinet. (Added to the capacitor's companion after the stage's own step: vc += i rgc, and the companion's source by twice gc
    // times that.) Where the gate doesn't conduct, nothing changes
    inline void tbGate(double i) { jk::CSStage& a = tb.a; const double dv = i * a.rgc; a.vc += dv; a.jc += 2 * a.gc * dv; a.vs += i * a.reffc; }
    inline double stageTB(double vg) {
        if (X[82]) return tb.tick(vg, 0, 0); jk::CSStage& a = tb.a; const double voff = a.jc * a.rgc; double I, vf;
        if (!tTB->adaa(vg - voff, adTB, I, vf)) return tb.tickFast(vg);
        tb.pId = a.id; tb.pVf = tb.vf; a.id = I; a.vs = a.reffc * I + voff; tb.vf = vf; a.vd = 0;
        a.vc = (I + a.jc) * a.rgc; const double ic = a.gc * a.vc - a.jc; a.jc = a.gc * a.vc + ic;
        return vf;
    }

    // the op-amps' output swing, +/-16.5 V, rounded within 20 mV as the netlist's clamp is (u - k ln(1 + e^((u - 16.5)/k)) + k
    // ln(1 + e^((-u - 16.5)/k)), k = 20 mV): below 16 V it is u to under 1e-12 V, so nothing is computed there
    static inline double swing(double u, double lim = kSwing) { return swingLim(u, lim); }
    // Clip: the input coupling, then the node (at twice the inner rate where the cascade allows: the strings' knees are hard)
    inline double clipPath(double f) {
        double fi = clipIn.process(f); if (X[57]) fi = f - bat(0, f - fi); RND_TK(5, fi); RND_TK(48, f - fi);
        if (!clip2) return clipNl(fi);
        double a2, b2; cUp.up(fi, a2, b2); const double ya = clipNl(a2), yb = clipNl(b2); return cDn.down(ya, yb);
    }
    // node X at the stage's rate: the buffer's output fi through the capacitor's companion and the 22k (against the 1M: vth at
    // X's Thevenin resistance), the strings and the pot from X to ground. The tables' current is the mean over the step
    // (antiderivative antialiasing), so X is the source's mean less it; the strings taken out (clip_strings=0, measurement only), the same mean (one path)
    inline double clipNl(double fi) {
        if (X[26]) { clipVc = 0; clipIc = 0; } if (X[57]) { clipVc = bat(7, clipVc); if (X[57] == 2 && batM(7)) clipIc = 0; } const double vcs = clipVc + clipHc * clipIc, vth = (fi - vcs) * clipKth;
        if (!bootOn) {
            double i = 0, xm = vth;
#if RND_REFERENCE
            if (clipStrings) i = jk::diodeString(vth, clipRth + rClip, ledIsU, ledNvtU, ledIsD, ledNvtD);
#else
            xm = 0.5 * (vth + clipVp);
            if (clipStrings) {
                if (std::abs(vth) < kClipLim && std::abs(clipVp) < kClipLim) { double ya, yb; adLed.two(tLed[clipJ].cy, tLed[clipJ + 1].cy, vth, ya, yb); i = ya + clipW * (yb - ya); }
                else { adLed.reset(); i = clipLeds(vth); xm = vth; }
            }
#endif
            clipVp = clipVpv = vth;
            const double x = xm - i * clipRth, ic = (xm / clipKth - x) / clipRser;
            clipVc = vcs + clipHc * ic; clipIc = ic; bootXp = x; RND_TK(49, clipVc); RND_TK(50, ic); RND_TK(51, x); RND_TK(27, i);
            if (probe) probe[10] = i;
            return x;
        }
        // the bootstrap in (see kBootKG): the strings see ve = (1 + bootQ) vth + d through (1 + bootQ) Rth + the pot (clipSetR)
        const double d = bootQ * bootXp - sBootWC * bootP * bootR, ve = (1 + bootQ) * vth + d;
        double i = 0, xm = vth;
#if RND_REFERENCE
        if (clipStrings) i = jk::diodeString(ve, (1 + bootQ) * clipRth + rClip, ledIsU, ledNvtU, ledIsD, ledNvtD);
#else
        xm = 0.5 * (vth + clipVpv);
        if (clipStrings) {
            if (std::abs(ve) < kClipLim && std::abs(clipVp) < kClipLim) { double ya, yb; adLed.two(tLed[clipJ].cy, tLed[clipJ + 1].cy, ve, ya, yb); i = ya + clipW * (yb - ya); }
            else { adLed.reset(); i = clipLeds(ve); xm = vth; }
        }
#endif
        clipVp = ve; clipVpv = vth;
        const double x = xm - i * clipRth, ic = (xm / clipKth - x) / clipRser;
        clipVc = vcs + clipHc * ic; clipIc = ic; RND_TK(49, clipVc); RND_TK(50, ic); RND_TK(51, x);
        bootR = bootP * bootR - bootQG * (x + bootXp); bootXp = x;
        RND_TK(25, bootR); RND_TK(26, sBootWC * bootR); RND_TK(27, i);   // (27: the strings' current, the follower's output current, A)
        if (bootQ == 0 && std::abs(sBootWC * bootR) < 1e-15) { bootR = 0; bootOn = false; clipVp = vth; adLed.reset(); }
        if (probe) probe[10] = i;
        return x;
    }

        inline double cab(double x) { const double y = cab6.process(cab5.process(cab4.process(cab3.process(cab2.process(cab1.process(cab0.process(x))))))); return cabW >= 1 ? y : cabW <= 0 ? x : x + cabW * (y - x); }
    // 2x12 open back with Alnico Blues and a close mic, fitted (least squares, 1/6 octave, 90 Hz - 9 kHz) at the center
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
    inline double cabBase(double x) { const double y = cab4.process(cab2.process(cab1.process(cab0.process(x)))); return cabW >= 1 ? y : cabW <= 0 ? x : x + cabW * (y - x); }
    inline double cabInner(double x) { const double y = cab6.process(cab5.process(cab3.process(x))); return cabW >= 1 ? y : cabW <= 0 ? x : x + cabW * (y - x); }
#endif

    void update(const Params& np, bool force) {
        const bool tone = force || np.treble != p.treble || np.bass != p.bass || np.body != p.body || np.volume != p.volume || np.cut != p.cut
                       || np.master != p.master || np.glass != p.glass || np.clip != p.clip;
        // (2.2, review) what each knob rebuilds (a glide steps every 62.5 us): Volume its network; the stack's three knobs the
        // stack; Cut its shelves; Master its pot; Glass its networks and makeups; Clip its pot (the strings' tables' cell). The
        // LM3886's filters, the speaker and the cab are fixed (at prepare)
        const bool kVn = force || np.volume != p.volume, kSn = force || np.treble != p.treble || np.bass != p.bass || np.body != p.body,
                   kCn = force || np.cut != p.cut, kMn = force || np.master != p.master, kGn = force || np.glass != p.glass,
                   kKn = force || np.clip != p.clip;
        p = np;
        // the knobs as their 2.2 laws' positions (the knob maps, above)
        const double kvDrive = knobMap(kDriveKnob, p.drive);   // (the pedal's gangs are read on it)
        if (tone) {
          if (kVn) {
            // buffer -> 5.1k (the valve stage's own output resistance, scaled) -> 5n -> Volume 47k log, 1n across its top
            const double va = Pots::volumeA(p.volume);
            vol.clear(); vol.rs = 5.1e3;
            vol.C(0, 1, 5e-9);
            vol.R(1, 2, 47e3 * (1 - va) + 1);
            vol.C(1, 2, 1e-9);
            vol.R(2, -1, 47e3 * va + 1);
            vol.C(2, -1, kGWiperC);   // (G) the wiper's capacitance: 56 pF C0G and the buffer's 6.4 pF common-mode input
            vol.out = 2; vol.inj = 2; vol.build(FSI);
          }
          if (kKn) {   // Clip: the pot (its specific-taper law, 1M down to its 220R end) in series with the strings, always in
            // (2.2) no switch: the pot's switch (2.1.1's too) took the strings out under 0.05, cutting the current they carry
            // there in one sample: a click passing Clip 0 (at the 1M end, 17-18 dB over the note's masked threshold at 48 and 192 kHz alike, the same
            // step at every rate;
            // 2.1.1's, at its 100k, 27 dB over its surroundings). At 1M the strings change the amp by 0.14 dB or less, so Clip 0
            // is the pot's own end
            clipHi = p.clip >= 0.05;
            rClip = Pots::clipR(p.clip) + kStringRs; bootWC = bootLaw(kBootWC, clampd(p.clip / 10, 0, 1));
            clipSetR();
          }
          if (kSn) {
            // Top Boost stack, scaled (2.2): buffer -> 100R -> 500p -> treble 100k log; treble end B -> 124k -> node W; end B ->
            // 220n -> M -> 220n -> W; M -> 10k -> in; load 40k; W -> Bass (a 7.5k rheostat, custom law: 24R at 0, 500R at 2,
            // 7.5k at 10) -> Body (a 2.5k rheostat, custom law: 32R at 0, 330R at 3, 2.3k at 10) -> ground. Bass and Body are
            // the stack's resistance to ground below the bass cap, Bass the larger share of it: each spreads its effect over its
            // whole travel (2.0-2.2.0 had Body shunting the bass pot's wiper, so Bass did nearly all its work in its first
            // quarter and the treble pot's bottom shorted to Body at its top). The default (Bass 2, Body 3; Bass 4 on 2.2.0's
            // law) is the 2.2.0 stack within 0.01 dB. Each is a specific-taper rheostat made to its law (as Master's).
            const double tt = Pots::trebleT(p.treble);   // 0.28 at 5 (where 6 was)
            const double rBass = Pots::bassR(p.bass), rBody = Pots::bodyR(p.body);
            stack.clear(); stack.rs = 100;
            stack.C(0, 1, 500e-12 * (X[84] > 0 ? X[84] : 1));   // study: X84 = the 500p factor
            { double ra_ = 100e3 * (1 - tt), rb_ = 100e3 * tt;   // study: X83 = the new pot's factor (1 = 50k) with 49.9k on its top lug, the knob in old numbers
              if (X[83] > 0) { const double t_ = clampd(tt * 99.9 / 50, 0.002, 0.9995), P_ = 50e3 * X[83]; ra_ = 49.9e3 + P_ * (1 - t_); rb_ = P_ * t_; }
              stack.R(1, 5, ra_); stack.R(5, 2, rb_); }
            stack.R(2, 4, 124e3);
            stack.R(4, 6, rBass);
            stack.R(6, -1, rBody);
            stack.C(2, 3, 220e-9);
            stack.C(3, 4, 220e-9);
            stack.R(3, 0, 10e3);
            stack.R(5, -1, 40e3);
            stack.out = 5; stack.build(FSI);
          }
          if (kCn) {
            // Cut: 100k pot + 16.9n between the OPA2192 outputs, each through 22k (per side: a shelf)
            // (2.2: the network scaled by three, 7.32k and 50.8n per side for 22k and 16.9n, the same shelf at the default, so the
            // 100k pot covers four times the default's resistance; and a custom law, an even ratio per step, from 101k to 1k: Cut
            // did 12 of its 13 dB in its last quarter)
            const double rc = Pots::cutR(p.cut), ro = 7.32e3, C2 = 50.8e-9;
            cutA.firstOrder(1, rc / 2 * C2, 1, (rc / 2 + ro) * C2, Biquad::prewarp(1000, FSL));
            cutB.firstOrder(1, rc / 2 * C2, 1, (rc / 2 + ro) * C2, Biquad::prewarp(1000, FSL));
          }
            if (kMn) masA = Pots::masterA(p.master);
          if (force) {
            // LM3886 stage: input coupling (35 Hz) and the amp's 16 kHz bandwidth limit, into 2 x Alnico Blue (open back)
            otHP.hp1(X[29] ? X[29] : 35, FSL); if (X[73]) padLead.firstOrder(1, 1 / (2 * kPi * X[73]), 1, 1 / (2 * kPi * X[74]), TBiquad::prewarp(X[73], FSL)); otLP.lp2(X[24] ? X[24] : 16000, X[27] ? X[27] : 0.6, FSL); if (X[25]) stLP2.lp2(X[25], 0.6, FSL);
            spk.clear(); spk.rs = 70;
            { const double Re = 6.4, Le = 0.45e-3, fsr = 75, Qms = 5.0, Qes = 0.9, Res = Re * Qms / Qes, wr = 2 * kPi * fsr;
              spk.R(0, 1, Re); spk.L(1, 2, Le); spk.R(2, -1, Res); spk.L(2, -1, Res / (wr * Qms)); spk.C(2, -1, Qms / (wr * Res)); }
            spk.out = 0; spk.build(FSL);
            spkNorm = (70 + 8.0) / 8.0 / 70 * kLM;
          }
            // Glass: speaker -> 1.47k + 100k (a specific-taper track on the law below) -> node -> 100R || 470n; at full, half the feedback
            // that would make it ring (the valve-era 91k + 1M into 4.7k || 10n, scaled: the same divider at full and the same pole)
            const double gl = clampd(p.glass / 10, 0, 1);
          if (kGn) {
            { glRsT = Pots::glassRs1(p.glass); if (force) { glRsS = glRsM = glRsT; setRs1(glRsS); v1AtRest(); adV1.reset(); }
              const double mk = law11(kGlMakeDb, gl), sh = kGlShare;
              glMkA = std::pow(10.0, ((1 - sh) * mk - law11(kGlV1Db, gl)) / 20); glMkB = std::pow(10.0, sh * mk / 20); bootKG = bootLaw(kBootKG, gl);
              if (force) { sGlMkA = glMkA; sGlMkB = glMkB; sBootKG = bootKG; sBootWC = bootWC; bootSet(); } }
            fbOn = gl > 0.01;
          }
          if (kGn) {
            // (2.2, second pass) the law: what the feedback does, 20 log10(1 + 3 T) with T the loop gain re Glass 10's (about 1.07),
            // rises evenly with the knob (the speaker's resonance, where the current drive raises the loop gain about three times,
            // is damped evenly, and the level falls evenly). 2.2.0's even ratio of resistance per step put a cliff at each end:
            // the first number did three times the median's work on the resonance and the last moved the level 1.4 dB. The
            // pickoff is 100R || 470n (for 470R || 100n) so the law's 101k at Glass 0.4 fits the 100k pot. The default (2) is 0.2
            // dB from 2.2.0's loop gain.
            fbN.clear(); fbN.rs = Pots::glassR(p.glass); fbN.R(0, -1, kGlR); fbN.C(0, -1, kGlC); fbN.out = 0; fbN.build(FSL);
            { const double rs = fbN.rs, k = kGlR / (rs + kGlR), tau = rs * kGlR / (rs + kGlR) * kGlC, lag = kGateLag / FSL;
              fbT.firstOrder(k, k * lag, 1, tau, 2 * FSL); if (force) { fbP.b0 = fbT.b0; fbP.b1 = fbT.b1; fbP.a1 = fbT.a1; } }
          }
            if (force) { setCab(kCab); setMic(); }
        }
        // Sag: the pot divides the rectified sense voltage; 0 switches the converter out (and the rail is stiff again once
        // it has recovered)
        // (2.2.0) A glide's step reaches the pot's two gangs as a ramp over the step (62.5 us), sample by sample: set at once
        // every 62.5 us, the sink current stepped and the rail's slope with it, an HF burst at -85 dB re the note, 16.5 dB over the
        // steady HF of the settings passed through, on a Sag jump in the suite's knob walks (the pot moves continuously)
        sagOn = p.sag >= 0.05;
        {   const double gT = sagOn ? Pots::sagG(p.sag) : 0, cT = sagOn ? Pots::sagClamp(p.sag) : 0;
            const int n = inGlide && !force && !snapSmoothing ? glideStep * OS : 0;
            if (n > 0 && (gT != gSag || cT != gSagClamp)) { gSagT = gT; gSagCT = cT; dSag = (gT - gSag) / n; dSagC = (cT - gSagClamp) / n; nSag = n; }
            else { gSag = gSagT = gT; gSagClamp = gSagCT = cT; nSag = 0; } }
        if (sagOn) sagRun = true;
        // an effect switched in starts from rest (no stale tail from the last time it was on)
        const bool wasPedal = pedalOn, wasChorus = chorusOn, wasEcho = echoMix > 0 || sEcho > 0, wasRev = revMix > 0 || sRev > 0;
        // Drive 0: the relay takes the pedal out. While it crossfades out, the pedal keeps the setting it had (the relay
        // switches; it does not turn the pots): set to Drive 0 at once, its overdrive's low-pass jumped from 3 to 21 kHz
        // inside the crossfade, an HF burst of -45 dB re a chord switching it out from Drive 6
        pedalOn = p.drive >= 0.05; if (pedalOn) { pedal.set(kvDrive, p.fuzz, p.level); if (force) pedal.snap(); }
        if (sub) {   // (a pedal's core: the inner rate alone, no air)
            if (!force) { if (pedalOn && !wasPedal && pedM == 0) pedal.reset(); }
            else { pedM = pedalOn ? 1 : 0; masS = masM = Pots::masterA(p.master); inS = inM = p.inputVolts; }
            return;
        }
        chorusOn = p.chorus >= 0.05; chorus.set(p.chorus, p.rate, p.chorusFb);
        echoMix = p.delayMix >= 0.05 ? p.delayMix / 10 * 0.8 : 0; echo.set(p.delayMs, p.feedback, p.age);
        if (force) { echo.t = echo.tgt; echo.snapAge(); }   // (prepare: at the host's rate from the start, no glide)
        revMix = p.hallMix >= 0.05 ? p.hallMix / 10 * 0.9 : 0; reverb.set(p.decay, p.shimmer);
        if (!force) {
            if (pedalOn && !wasPedal && pedM == 0 && !pc) pedal.reset();
            if (chorusOn && !wasChorus && chM == 0) chorus.reset();
            if (echoMix > 0 && !wasEcho) echo.reset();
            if (revMix > 0 && !wasRev) reverb.reset();
        } else { pedM = pedalOn ? 1 : 0; chM = chorusOn ? 1 : 0; echo.snap(); reverb.snap(); sEcho = sEchoM = echoMix; sRev = sRevM = revMix; sOut = sOutM = std::pow(10.0, p.trimDb / 20); masS = masM = Pots::masterA(p.master); inS = inM = p.inputVolts;
        }
        swellOn = p.swell > 0.05;
        // the fade-in's time: 0.16 s per number from 2 up (1.6 s at 10); below 2 a cubic into it (2 ms at 0.1, 0.12 s at 1, the
        // same value and slope at 2): (2.2, review) at 16 ms Swell 0.1 already softened the picks (the suite's switch-in, shape
        // 2.4 dB on the puzzle lead at Volume 1.5)
        { const double sw = p.swell, t = sw >= 2 ? 0.16 * sw : ((-0.03875 * sw + 0.155) * sw + 0.005) * sw;
          swStep = swellOn ? 1.0 / (t * fs) : 1;
          // and how far the attenuator closes on an onset: all the way from 2 up, from nothing below (an ease-out): closed fully
          // at Swell 0.1, even for 2 ms, the picks of a clean lead lost their attack (shape 3.4-6.7 dB on the puzzle lead)
          if (swellOn) swDepth = 1 - std::pow(1 - std::min(1.0, sw / 2), 2); }
        gOut = std::pow(10.0, p.trimDb / 20);
        gAmp = kOut / kLM;
        { const int m = std::max(0, std::min(kCabN - 1, p.cabMode));
          for (int k = 0; k < kCabN; ++k) cabWt[k] = k == m ? 1.0 : 0.0;
          if (force) snapCab(); else if (m != cabPos) cabMoving = true;
          cabPos = m; }
    }
    // (2.2.0) "Speaker out" (Params::cabMode). The four paths, each computed every sample so none is cold when it fades in:
    //   Line           u                   (the speaker terminals: cabInner and cabBase bypassed by the blend cabW)
    //   Mic (classic)  u                   (cabW 1: the fitted cab, as in every version)
    //   Cab            Dcab(u)             (the classic curve with the capture mics' estimated signature removed)
    //   Mic (SM57)     D57(Dcab(u))        (Cab with the SM57's on-cone signature added)
    // Their weights cabWg (summing to 1) glide from where they are to the new position's one-hot target (two one-poles in a row,
    // 7.6 ms each, as the knobs' glide: no jump in the rate at the start; a reversal mid-glide leaves from the current weights).
    // The Line weight also sets cabW, the blend of the speaker terminals and the cab inside cabInner (at the inner rate, before
    // the converter: the cab's low-passes also take the ultrasonics down there) and cabBase. Settled on one position, that
    // path is the output, alone (Mic (classic): bit-identical to 2.2 without the switch). Each position has one fixed trim
    // (dB), loudness-matched to Mic (classic) on the four loudness DIs at the default (r25 cabtrim4.py).
    static constexpr int kCabN = 4;
    static constexpr double kCabTrimDb[kCabN] = {6.0, -2.9, 0.0, -5.9};   // Line, Cab, Mic (classic), Mic (SM57): +6.01, -2.90, -5.89 LU measured (per DI: Line 6.79 4.98 5.38 6.87; Cab -3.38 -1.63 -3.04 -3.56; SM57 -5.85 -6.12 -5.74 -5.86)
    static inline const double kCabTrimG[kCabN] = {std::pow(10.0, kCabTrimDb[0] / 20), std::pow(10.0, kCabTrimDb[1] / 20), 1.0, std::pow(10.0, kCabTrimDb[3] / 20)};
    // Dcab and D57 (MIC_MODEL.md 4.1, Rindu's 2x12): low shelf (f, dB, Q), high shelf (f, dB, Q), peak (f, dB, Q), peak (f, dB, Q);
    // at the base rate after cabBase, the peaks matched (mpeak), the shelves bilinear with a prewarp at their corner (MIC_MODEL
    // 4.2: within 0.9 dB of the analog prototypes to 10 kHz at 44.1 kHz, where the classic curve is already 15-40 dB down)
    static constexpr double kDcab[12] = {67.8582, -5.3653, 0.5251, 2954.2966, -2.6075, 1.0000, 493.6031, 5.2199, 0.6918, 7504.4931, -4.1339, 0.9771};
    static constexpr double kD57[12] = {299.7145, 4.0850, 0.9976, 2091.9377, 5.0617, 0.6058, 1088.5537, 3.6005, 1.0612, 7035.1611, 9.6935, 0.6506};
    Biquad dCab[4], d57[4];
    static void lowShelf(Biquad& b, double f, double db, double Q, double fs) {
        f = Biquad::nyq(f, fs); const double A = std::pow(10.0, db / 40), w = 2 * kPi * f, sA = std::sqrt(A);
        b.secondOrder(A * A * w * w, A * sA / Q * w, A, w * w, sA / Q * w, A, Biquad::prewarp(f, fs));
    }
    static void highShelf(Biquad& b, double f, double db, double Q, double fs) {
        f = Biquad::nyq(f, fs); const double A = std::pow(10.0, db / 40), w = 2 * kPi * f, sA = std::sqrt(A);
        b.secondOrder(A * w * w, A * sA / Q * w, A * A, A * w * w, sA / Q * w, 1, Biquad::prewarp(f, fs));
    }
    // (builder 11, review) a section whose corner nears Nyquist fades out (its dB to 0, smoothly from 0.35 to 0.45 of the host
    // rate) instead of being moved under it: clamped, D57's +9.7 dB 7 kHz peak sat at 3.6 kHz at an 8 kHz host. Nothing moves
    // at 22.05 kHz and up
    static double nyqFade(double f, double db, double fs) { const double r = f / fs, u = clampd((0.45 - r) / 0.10, 0, 1); return db * u * u * (3 - 2 * u); }
    void setMic() {
        auto set4 = [&](Biquad* b, const double* c) {
            lowShelf(b[0], c[0], nyqFade(c[0], c[1], fs), c[2], fs); highShelf(b[1], c[3], nyqFade(c[3], c[4], fs), c[5], fs);
            b[2].mpeak(c[6], nyqFade(c[6], c[7], fs), c[8], fs); b[3].mpeak(c[9], nyqFade(c[9], c[10], fs), c[11], fs);
        };
        set4(dCab, kDcab); set4(d57, kD57);
    }
    double cabWt[kCabN] = {0, 0, 1, 0}, cabWm[kCabN] = {0, 0, 1, 0}, cabWg[kCabN] = {0, 0, 1, 0}, cabW = 1, aCab = 0.003;
    int cabPos = 2; bool cabMoving = false;
    void snapCab() { for (int k = 0; k < kCabN; ++k) cabWg[k] = cabWm[k] = cabWt[k]; cabW = cabWg[0] >= 1 ? 0.0 : 1.0 - cabWg[0]; cabMoving = false; }
    void glideCab() {
        bool more = false;
        for (int k = 0; k < kCabN; ++k) {   // (both poles finish together, once both are within 1e-6 of the target, as the knobs' glide)
            if (snapSmoothing || (std::abs(cabWt[k] - cabWg[k]) < 1e-6 && std::abs(cabWt[k] - cabWm[k]) < 1e-6)) cabWg[k] = cabWm[k] = cabWt[k];
            else { cabWm[k] += aCab * (cabWt[k] - cabWm[k]); cabWg[k] += aCab * (cabWm[k] - cabWg[k]); more = true; }
        }
        cabMoving = more; cabW = cabWg[0] >= 1 ? 0.0 : cabWg[0] <= 0 ? 1.0 : 1.0 - cabWg[0];
        if (pc) pc->cabW = cabW;
    }
    // the switch's output from u (cabBase's: the cab's base-rate filters, or the speaker terminals, blended by cabW)
    inline double speakerOut(double u) {
        const double k = dCab[3].process(dCab[2].process(dCab[1].process(dCab[0].process(u))));
        const double s = d57[3].process(d57[2].process(d57[1].process(d57[0].process(k))));
        if (!cabMoving) return cabPos == 2 ? u : cabPos == 0 ? u * kCabTrimG[0] : cabPos == 1 ? k * kCabTrimG[1] : s * kCabTrimG[3];
        return (cabWg[0] * kCabTrimG[0] + cabWg[2]) * u + cabWg[1] * kCabTrimG[1] * k + cabWg[3] * kCabTrimG[3] * s;
    }
    double kOut = 0.001508 * 0.9226 * 3.96 * 1.02684;   // level-matched to v2.0 (and so to the valve design) at the center setting; x1.0268 (+0.23 dB) for the v2.2 cab
    // the pedal's core (xfadeInner): pc, the crossfade's position (0: this core, 1: the pedal's) and step; sub: this engine is a
    // pedal's core
    CorePtr pc; bool sub = false; double xw = 0, xStep = 1;
    int airK = 1; Oversampling airUp, airDnL, airDnR;   // (2.2.0) the air's own rate under 44.1 kHz (see prepareAt)
};
inline CorePtr::CorePtr(const CorePtr& o) : p(o.p ? std::make_unique<Engine>(*o.p) : nullptr) {}
inline CorePtr& CorePtr::operator=(const CorePtr& o) { if (this != &o) p = o.p ? std::make_unique<Engine>(*o.p) : nullptr; return *this; }
inline CorePtr::~CorePtr() = default;

// ---- the knobs' laws (Pots, declared above): the curves the pots' tracks are made to
inline double Pots::clipR(double k) {
    const auto& K = Engine::kClipLawK; const auto& R = Engine::kClipLawR;
    constexpr int n = Engine::kClipLawN; const double c = clampd(k, K[0], K[n - 1]); int i = 0; while (i < n - 2 && c > K[i + 1]) ++i;
    return R[i] * std::pow(R[i + 1] / R[i], (c - K[i]) / (K[i + 1] - K[i]));
}
inline double Pots::volumeA(double k) { if (X[37] && k > 4) k = 4 + (k - 4) * (X[37] - 4) / 6; return clampd(lawVolume(clampd(knobMap(kVolKnob, k) / 10, 0, 1)), 0.001, 0.999); }
inline double Pots::trebleT(double k) { return clampd(std::exp(std::log(0.005) * (1 - law11(kTrebleLaw, clampd(k / 10, 0, 1)))), 0.001, 0.999); }
inline double Pots::bassR(double k) { return Engine::bassLaw(clampd(knobMap(kBassKnob, k) / 10, 0, 1)); }
inline double Pots::bodyR(double k) { return Engine::bodyLaw(clampd(knobMap(kBodyKnob, k) / 10, 0, 1)); }
inline double Pots::cutR(double k) { return 101e3 * std::exp(-std::log(101.0) * law11(kCutLaw, clampd(k / 10, 0, 1))); }
inline double Pots::masterA(double k) { return clampd(taperMaster(clampd(k / 10, 0, 1)), 0.001, 1); }
inline double Pots::glassR(double k) { return Engine::glassR(clampd(k / 10, 0, 1)); }
inline double Pots::glassRs1(double k) { return Engine::glRs1(clampd(k / 10, 0, 1)); }
inline double Pots::sagG(double k) { return k >= 0.05 ? Engine::sagLaw(clampd(knobMap(kSagKnob, k) / 10, 0, 1)) : 0; }
inline double Pots::sagClamp(double k) { return k >= 0.05 ? std::pow(clampd(knobMap(kSagKnob, k) / 10, 0, 1), Engine::kSagClampLaw) : 0; }
inline double Pots::driveA(double k) { return Pedal::divide(clampd(knobMap(kDriveKnob, k) / 10, 0, 1)); }
inline double Pots::levelA(double k) { return law11(Pedal::kLevelLaw, clampd(k / 10, 0, 1)); }
inline double Pots::chorusRate(double k) { return Chorus::rateLaw(k); }
inline double Pots::chorusFb(double k) { return Chorus::fbLaw(k); }
inline double Pots::chorusWet(double k) { return Chorus::wetLaw(k); }

} // namespace rnd
