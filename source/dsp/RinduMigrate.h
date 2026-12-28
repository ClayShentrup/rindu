// (2.2) Opening a 2.1 setting: 2.1.1's knob laws (v2.1.1's Rindu.h update(), line for line) and the map from a 2.1.1 knob
// number to the 2.2 knob number that puts the 2.2 circuit where 2.1.1 had it. The 2.2 side is always read through 2.2's own
// laws (Pots, and the effects' laws below, which the tests check against the engine), so when a 2.2 law changes (a re-taper of
// Volume, Clip's track) the map follows it with a rebuild and nothing here changes.
//
// What each knob is matched on (every law on both sides is monotone, so each map is a bisection, to double precision; a value
// past 2.2's travel goes to the end of it, and the residual is reported by the tests):
//   Volume   the 47k pot's divide (va), above 5 by its effect (volumeEffect211, below)      Treble   the divide of the whole treble
//            network (tt), on 2.2's law, and the whole setting then goes on as a 2.2 one does (from22: 2.3's travel ends at
//            2.2's 6.78, so brighter settings open at 10, the end). A 2.1 session so opens as it would by way of 2.2
//   Cut      the shelf's time constant, the rheostat's resistance times the network's capacitor (2.2's network is 2.1.1's
//            scaled by three, 7.32k and 50.8n for 22k and 16.9n: the same shelf for a third of the resistance)
//   Master   the master pot's divide (its gain), less what the stack passes too much of with Bass above about 8 (masterFrom211)
//   Glass    the feedback network's DC divide, 470/(R + 470) in 2.1.1, 100/(R + 100) in 2.2 (the networks are the same one
//            scaled, so the pole lands with it); 0-0.1 is off in both and stays where it is
//   Clip     the pot's series resistance r (Pots::clipR); 2.1.1's switch open (under 0.05) lands at 2.2's 1M end, which has
//            no switch (the strings behind 1M: 0.14 dB or less from strings out)
//   Sag      by its effect: 2.1.1's k goes to u(k) (sagEffect211, below), then the sense divider (2.2's Pots::sagG against
//            u/10); below 0.05 off, as in both
//   Rate     the chorus LFO in Hz                            Repeats  the echo loop's gain (2.1.1 0.85 r/10, 2.2 0.93 r/10)
//   Echo     the wet mix, the same law in both (0.8 of k/10): unchanged
//   Reverb   by its effect, with Decay and Chorus (reverbFrom211: 2.1.1's hall was the louder one)
//   Decay    the reverb's T60 (2.1.1 1.5 + 1.05 k s, 2.2 1.6 (25/1.6)^(k/10) s; 2.1.1's 1.5 s is under 2.2's 1.6)
//   Bass and Body together: 2.2's stack sees only their sum (two rheostats in series to ground), so the pair has one degree
//            of freedom for the stack's shape. The sum is solved so the stack's response at 100 Hz and at 400 Hz, each
//            relative to 1 kHz, is as close to 2.1.1's as it gets (the larger of the two errors is the least; Treble matched
//            first). Body keeps its 2.1.1 number and Bass takes up the rest; where Bass would leave its travel, it stays at
//            its end and Body moves.
//   Output   raised or lowered by what the knobs can't carry (outputCorrection211)
// Kept as they were: Chorus (2.2's is another effect: two BBD lines swept against each other, not one), Swell (the same law
// from 2 up; below 2 2.2's closes only part way), Time (ms), Input volts. The knobs new in 2.2 (Drive, Fuzz, Level,
// Chorus feedback, Age, Shimmer, Speaker out) are not in a 2.1 setting and take their defaults (Drive 0: the pedal is out).
// All of it runs once, when the state is loaded: a host's automation of a knob then plays its 2.1.1 numbers on 2.2's laws, and the
// other knobs stay where the saved setting put them (they never follow an automated one).
// (2.3) from22, at the end: a 2.2 setting, whose Treble alone has moved.
// Used by the plug-in (PluginProcessor.cpp, by the state's potLaws) and the renderer (rindu_cli --from211, --from22).
// SPDX-License-Identifier: AGPL-3.0-or-later
#pragma once
#include "Rindu.h"
#include <complex>

namespace rnd::migrate {

// ---- 2.1.1's laws: the circuit value at knob k (0-10), as v2.1.1's update() set it
namespace v211 {
inline double taperA(double x) { return x <= 0.5 ? 0.2 * x : 0.1 + 1.8 * (x - 0.5); }   // the 10% log pot
inline double taperMaster(double x) { return x >= 0.7 ? taperA(x) : 0.46 * std::pow(10.0, 2.5 * (x - 0.7)) * std::min(1.0, x / 0.1); }
inline double volumeA(double k) { return clampd(taperA(k / 10), 0.001, 0.999); }
inline double trebleT(double k) { return clampd(taperA(clampd(k / 10, 0.002, 0.998)), 0.001, 0.999); }
inline double bassB(double k) { return clampd(taperA(clampd(k / 10, 0.002, 0.998)), 0.001, 0.999); }   // the bass pot's wiper
inline double bodyR(double k) { return 330 + 10e3 * taperA(clampd(k / 10, 0, 1)); }
inline double cutR(double k) { return 100e3 * (1 - clampd(k / 10, 0, 1)) + 1000; }
constexpr double kCutC = 16.9e-9, kCutRo = 22e3;   // the shelf's capacitor and series resistors (per side)
inline double cutTau(double k) { return cutR(k) * kCutC; }
inline double masterA(double k) { return clampd(taperMaster(k / 10), 0.001, 1); }
inline double glassR(double k) { return 9.1e3 + 100e3 * taperA(1 - clampd(k / 10, 0, 1)); }   // into 470R || 100n
inline double glassDiv(double k) { return 470 / (glassR(k) + 470); }
inline bool glassOn(double k) { return clampd(k / 10, 0, 1) > 0.01; }
inline double clipR(double k) { return 220 + 100e3 * taperA(1 - clampd(k / 10, 0, 1)); }
inline bool clipOn(double k) { return k >= 0.05; }
inline double sagG(double k) { return k >= 0.05 ? clampd(k / 10, 0, 1) : 0; }
inline double chorusRateHz(double k) { return 0.1 + 0.29 * k; }
inline double echoMix(double k) { return k / 10 * 0.8; }
inline double repeatsK(double k) { return k / 10 * 0.85; }
inline double hallMix(double k) { return k / 10 * 0.9; }
inline double decayT60(double k) { return 1.5 + 1.05 * k; }
// 2.1.1's own defaults: the plug-in's parameters (a state missing one) and the renderer's Params (rindu_cli --from211)
inline Params pluginDefaults() {
    Params p; p.volume = 3; p.treble = 6; p.bass = 4; p.body = 3; p.cut = 3; p.master = 7; p.glass = 2; p.clip = 0;
    p.chorus = 3; p.rate = 3; p.delayMix = 3; p.delayMs = 250; p.feedback = 4; p.hallMix = 3; p.decay = 6; p.swell = 0; p.sag = 0;
    return p;
}
inline Params cliDefaults() {
    Params p; p.volume = 3; p.treble = 6; p.bass = 4; p.body = 3; p.cut = 3; p.master = 7; p.glass = 2; p.clip = 0;
    p.chorus = 0; p.rate = 4; p.delayMix = 0; p.delayMs = 250; p.feedback = 4; p.hallMix = 0; p.decay = 5; p.swell = 0; p.sag = 0;
    return p;
}
}  // namespace v211

// ---- 2.2's, in the same terms (the effects' laws as Engine::update() and Echo/Reverb set them; tests/migrate_tests.cpp checks
// each against an engine's own state, so a change there fails the tests rather than drifting)
namespace v22 {
// (2.3) Treble's divide over the whole network, 49.9k in the pot's top lead included: what 2.2's 100k pot gave as its wiper fraction
inline double trebleDiv(double k) { return Pots::trebleT(k) * kTreblePot / (kTrebleTop + kTreblePot); }
// 2.2's own Treble law (2.2.0 to 2.2.1: a 100k pot alone), kept here for opening its settings (from22)
inline double trebleT22(double k) {
    constexpr double L[11] = {0.0, 0.3889, 0.5353, 0.64, 0.7191, 0.7597, 0.8305, 0.8793, 0.9223, 0.9612, 1.0};
    return clampd(std::exp(std::log(0.005) * (1 - law11(L, clampd(k / 10, 0, 1)))), 0.001, 0.999);
}
constexpr double kGlPick = 100;   // Glass's pickoff in its law (Engine::kGlR, private there: the tests check it is the same; the built network, 2.3's, has the same divide at 1 kHz)
inline double glassDiv(double k) { return kGlPick / (Pots::glassR(k) + kGlPick); }
inline bool glassOn(double k) { return clampd(k / 10, 0, 1) > 0.01; }
constexpr double kCutC = 50.8e-9, kCutRo = 7.32e3;   // Cut's network (update()'s locals: the tests check the shelf against the engine's)
inline double cutTau(double k) { return Pots::cutR(k) * kCutC; }
inline double echoMix(double k) { return k >= 0.05 ? k / 10 * 0.8 : 0; }
inline double repeatsK(double k) { return 0.93 * clampd(k / 10, 0, 1); }
inline double hallMix(double k) { return k >= 0.05 ? k / 10 * 0.9 : 0; }
inline double decayT60(double k) { return 1.6 * std::pow(25 / 1.6, clampd(k / 10, 0, 1)); }
}  // namespace v22

// ---- the tone stack, solved exactly (nodal analysis of the networks in update(), as tools/stack_response.py)
struct Part { int a, b; bool cap; double v; };
inline std::complex<double> solveNet(const Part* parts, int np, int n, int out, double f, double rs = 100) {
    using C = std::complex<double>; const C s(0, 2 * kPi * f); C Y[8][9] = {};
    Y[0][0] += 1 / rs; Y[0][n] = 1 / rs;
    for (int i = 0; i < np; ++i) {
        const C y = parts[i].cap ? s * parts[i].v : C(1 / parts[i].v);
        const int a = parts[i].a, b = parts[i].b;
        if (a >= 0) { Y[a][a] += y; if (b >= 0) Y[a][b] -= y; }
        if (b >= 0) { Y[b][b] += y; if (a >= 0) Y[b][a] -= y; }
    }
    for (int c = 0; c < n; ++c) {   // Gaussian elimination, partial pivoting
        int pr = c; for (int r = c + 1; r < n; ++r) if (std::abs(Y[r][c]) > std::abs(Y[pr][c])) pr = r;
        if (pr != c) for (int k = 0; k <= n; ++k) std::swap(Y[c][k], Y[pr][k]);
        for (int r = c + 1; r < n; ++r) { const C m = Y[r][c] / Y[c][c]; for (int k = c; k <= n; ++k) Y[r][k] -= m * Y[c][k]; }
    }
    C x[8];
    for (int r = n - 1; r >= 0; --r) { C a = Y[r][n]; for (int k = r + 1; k < n; ++k) a -= Y[r][k] * x[k]; x[r] = a / Y[r][r]; }
    return x[out];
}
// 2.1.1's stack (tt the treble wiper, bb the bass wiper, rBody), 2.2's (tt, then rBass + rBody to ground)
inline double stackDb211(double tt, double bb, double rBody, double f) {
    const Part p[] = {{0, 1, true, 500e-12}, {1, 5, false, 100e3 * (1 - tt)}, {5, 2, false, 100e3 * tt}, {2, 4, false, 100e3 * (1 - bb)},
                      {4, -1, false, 100e3 * bb + 1}, {2, 3, true, 220e-9}, {3, 4, true, 220e-9}, {4, -1, false, rBody},
                      {3, 0, false, 10e3}, {5, -1, false, 40e3}};
    return 20 * std::log10(std::abs(solveNet(p, 10, 6, 5, f)));
}
inline double stackDb22(double tt, double rBass, double rBody, double f) {
    const Part p[] = {{0, 1, true, 500e-12}, {1, 5, false, 100e3 * (1 - tt)}, {5, 2, false, 100e3 * tt}, {2, 4, false, 124e3},
                      {4, 6, false, rBass}, {6, -1, false, rBody}, {2, 3, true, 220e-9}, {3, 4, true, 220e-9},
                      {3, 0, false, 10e3}, {5, -1, false, 40e3}};
    return 20 * std::log10(std::abs(solveNet(p, 10, 7, 5, f)));
}
// the two numbers Bass and Body are matched on: the response at 100 Hz and at 400 Hz, each relative to 1 kHz (dB)
struct Shape { double d100, d400; };
inline Shape shape211(double treble, double bass, double body) {
    const double tt = v211::trebleT(treble), bb = v211::bassB(bass), rb = v211::bodyR(body), r1 = stackDb211(tt, bb, rb, 1000);
    return {stackDb211(tt, bb, rb, 100) - r1, stackDb211(tt, bb, rb, 400) - r1};
}
inline Shape shape22(double treble, double bass, double body) {
    const double tt = v22::trebleT22(treble), ra = Pots::bassR(bass), rb = Pots::bodyR(body), r1 = stackDb22(tt, ra, rb, 1000);
    return {stackDb22(tt, ra, rb, 100) - r1, stackDb22(tt, ra, rb, 400) - r1};
}
// the loudness a stack passes (dB): the third octaves 198 Hz to 4 kHz weighted as a guitar reaches it (the mean spectrum of four
// guitar recordings at 2.1.1's default output, K-weighted, less 2.1.1's own default stack, so a stack's response puts them back)
template <class Db> inline double stackLoudness(Db&& db) {
    static constexpr double W[] = {0.068, 0.139, 0.585, 1, 0.840, 0.596, 0.811, 0.224, 0.0855, 0.141, 0.315, 0.221, 0.111, 0.046};
    double s = 0; for (int i = 0; i < 14; ++i) s += W[i] * std::pow(10.0, db(1000 * std::pow(2.0, (i - 7) / 3.0)) / 10);
    return 10 * std::log10(s);
}
inline double shapeErr(const Shape& a, const Shape& b) { return std::max(std::abs(a.d100 - b.d100), std::abs(a.d400 - b.d400)); }

// ---- the maps
enum Knob { Volume, Treble, Cut, Master, Glass, Clip, Sag, Rate, Echo, Repeats, Reverb, Decay, NKnobs };
inline const char* knobId(int w) {
    static const char* ids[] = {"volume", "treble", "cut", "master", "glass", "clip", "sag", "rate", "echo", "repeats", "hall", "decay"};
    return ids[w];
}
// the matched quantity at knob k, 2.1.1's and 2.2's
inline double old211(int w, double k) {
    switch (w) {
        case Volume: return v211::volumeA(k);   case Treble: return v211::trebleT(k);   case Cut: return v211::cutTau(k);
        case Master: return v211::masterA(k);   case Glass: return v211::glassDiv(k);   case Clip: return v211::clipR(k);
        case Sag: return v211::sagG(k);         case Rate: return v211::chorusRateHz(k); case Echo: return v211::echoMix(k);
        case Repeats: return v211::repeatsK(k); case Reverb: return v211::hallMix(k);   case Decay: return v211::decayT60(k);
    }
    return 0;
}
inline double now22(int w, double k) {
    switch (w) {
        case Volume: return Pots::volumeA(k);   case Treble: return v22::trebleT22(k);   case Cut: return v22::cutTau(k);
        case Master: return Pots::masterA(k);   case Glass: return v22::glassDiv(k);    case Clip: return Pots::clipR(k);
        case Sag: return Pots::sagG(k);         case Rate: return Pots::chorusRate(k);  case Echo: return v22::echoMix(k);
        case Repeats: return v22::repeatsK(k);  case Reverb: return v22::hallMix(k);    case Decay: return v22::decayT60(k);
    }
    return 0;
}
template <int N> inline double effectMap(const double (&X)[N], const double (&Y)[N], double k) {   // the knots joined by a monotone cubic
    double d[N - 1], m[N];
    for (int i = 0; i < N - 1; ++i) d[i] = (Y[i + 1] - Y[i]) / (X[i + 1] - X[i]);
    m[0] = d[0]; m[N - 1] = d[N - 2];
    for (int i = 1; i < N - 1; ++i) {   // the weighted harmonic mean (monotone for rising data)
        const double h0 = X[i] - X[i - 1], h1 = X[i + 1] - X[i], w1 = 2 * h1 + h0, w2 = h1 + 2 * h0;
        m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i]);
    }
    int i = 0;
    while (i < N - 2 && k > X[i + 1]) ++i;
    const double h = X[i + 1] - X[i], t = (k - X[i]) / h, t2 = t * t, t3 = t2 * t;
    return (2 * t3 - 3 * t2 + 1) * Y[i] + (t3 - 2 * t2 + t) * h * m[i] + (-2 * t3 + 3 * t2) * Y[i + 1] + (t3 - t2) * h * m[i + 1];
}
// Sag is carried by what it does, not by its divider. 2.2's Sag is a real supply (the rectifier, the reservoir and the sense
// divider); 2.1.1's was a behavioral sag, and the same divider does two to five times more in 2.2. So a 2.1.1 Sag k is first
// moved to the 2.1.1-scale number u(k) whose 2.2 rendering changes the loudness by what 2.1.1's k did (from Sag 0), and u goes
// through the divider match below. u is a minimax fit (the largest loudness-change error, least) over the four DIs x 2.1.1's
// factory presets and six Volume / Master pairs, with a quarter of the cells held out (2026-12-16; worst 0.23 dB fitted, 0.27 dB
// held out, at Sag 10). The knots are the fit; between them a monotone cubic (Fritsch-Carlson), so u is smooth, rises with k
// and is 0 at 0.
inline double sagEffect211(double k) {
    static constexpr double X[] = {0, 1, 2.5, 5, 7.5, 10}, Y[] = {0, 0.32, 0.76, 1.61, 2.58, 3.90};
    return effectMap(X, Y, clampd(k, 0, 10));
}
// Volume, above 5: the power section is driven 3.8 dB softer in 2.2 and the stages limit elsewhere, so the same divide is a different
// step in loudness where the amp is hot. A 2.1.1 Volume k is first moved to the 2.1.1-scale number u(k) whose 2.2 rendering changes the
// loudness from Volume 3 by what 2.1.1's k did, and u goes through the divider match. Fitted knot by knot: the least worst loudness
// error over 12 tone contexts x 4 DIs with the worst shape held within 0.05 dB of its own minimum there; 8 other contexts held out
// (2026-12-16; worst 0.65 dB fitted, 0.63 dB held out, both at 9). Up to 5 the divide itself is right (0.19 dB): u = k
inline double volumeEffect211(double k) {
    static constexpr double X[] = {4, 5, 5.5, 6, 6.5, 7, 8, 9, 10}, Y[] = {4, 5, 5.496, 6.061, 6.57, 7.069, 8.124, 9.168, 10};
    k = clampd(k, 0, 10);
    return k <= 5 ? k : effectMap(X, Y, k);
}
// the circuit value a 2.1.1 knob number is carried to: 2.1.1's own, except Sag's and Volume's, which go through their effect maps first (Sag's
// u may sit under 2.1.1's switch, so the divide is taken from u directly)
inline double target211(int w, double k) {
    return w == Sag ? clampd(sagEffect211(k) / 10, 0, 1) : old211(w, w == Volume ? volumeEffect211(k) : k);
}
// the 2.2 knob number for a 2.1.1 knob number (one knob; Bass and Body below)
// the lowest knob numbers a migrated, switched-in Sag and Glass may land on (past Sag's switch at 0.05 and Glass's "on" above
// 0.1, with a margin the plug-in's float parameters keep; see below)
inline constexpr double kSwitchFloor = 0.0501, kGlassFloor = 0.1001;
inline double from211(int w, double k) {
    k = clampd(k, 0, 10);
    if (w == Glass && !v211::glassOn(k)) return k;          // off in both
    if (w == Clip && !v211::clipOn(k)) return k;            // 2.1.1's switch open: 2.2's pot end (1M from 0 to 0.1)
    if (w == Sag && k < 0.05) return k;                     // the switch: off stays off
    if ((w == Echo || w == Reverb) && k < 0.05) return 0;   // (2.2 switches the mix out under 0.05)
    const double y = target211(w, k);
    double n = Pots::knobFor([w](double x) { return now22(w, x); }, y);
    // a setting that was switched in stays switched in (a 2.2 law whose start lies above 2.1.1's value lands just past the
    // switch). The plug-in keeps a knob as a float in 0..1, and 0.05 comes back from that round trip as 0.0499999970 (under
    // the switch), so the floor sits a ten-thousandth past it: a float-safe margin, no audible change (Sag's gain
    // moves by 1e-5)
    if (w == Glass) n = std::max(n, kGlassFloor);
    if (w == Sag) n = std::max(n, kSwitchFloor);
    return n;
}
// Bass and Body: the stack's sum solved (the larger of the two errors, least: a scan over log R, then a golden section in the
// best cell and its neighbours; the errors need not be monotone in R, so the larger is not always unimodal over the whole
// travel), then split (Body held where Bass can take the rest)
struct BassBody { double bass, body, err; Shape want, got; double level; };   // level: stackLevel's difference, 2.2 less 2.1.1 (dB)
inline BassBody bassBodyFrom211(double treble211, double bass211, double body211) {
    const Shape want = shape211(treble211, bass211, body211);
    const double treble = from211(Treble, treble211), tt = v22::trebleT22(treble);
    const double ra0 = Pots::bassR(0), ra1 = Pots::bassR(10), rb0 = Pots::bodyR(0), rb1 = Pots::bodyR(10);
    auto err = [&](double lr) {
        const double h = 0.5 * std::exp(lr), r1 = stackDb22(tt, h, h, 1000);   // (only the sum matters)
        return shapeErr({stackDb22(tt, h, h, 100) - r1, stackDb22(tt, h, h, 400) - r1}, want);
    };
    const double l0 = std::log(ra0 + rb0), l1 = std::log(ra1 + rb1); constexpr int kScan = 256;
    int jb = 0; double eb = 1e300;
    for (int j = 0; j <= kScan; ++j) { const double e = err(l0 + (l1 - l0) * j / kScan); if (e < eb) { eb = e; jb = j; } }
    double a = l0 + (l1 - l0) * std::max(0, jb - 1) / kScan, b = l0 + (l1 - l0) * std::min(kScan, jb + 1) / kScan;
    const double g = 0.5 * (std::sqrt(5.0) - 1);
    double c = b - g * (b - a), d = a + g * (b - a), fc = err(c), fd = err(d);
    for (int i = 0; i < 80; ++i) {
        if (fc < fd) { b = d; d = c; fd = fc; c = b - g * (b - a); fc = err(c); }
        else { a = c; c = d; fc = fd; d = a + g * (b - a); fd = err(d); }
    }
    double lr = 0.5 * (a + b);
    for (const double e : {l0, l1, l0 + (l1 - l0) * jb / kScan}) if (err(e) < err(lr)) lr = e;   // (an end or the scan's point, if better)
    const double R = std::exp(lr);
    BassBody o; o.want = want;
    o.body = clampd(body211, 0, 10);
    const double rest = R - Pots::bodyR(o.body);
    if (rest < ra0) { o.bass = 0; o.body = Pots::knobFor([](double x) { return Pots::bodyR(x); }, R - ra0); }
    else if (rest > ra1) { o.bass = 10; o.body = Pots::knobFor([](double x) { return Pots::bodyR(x); }, R - ra1); }
    else o.bass = Pots::knobFor([](double x) { return Pots::bassR(x); }, rest);
    o.got = shape22(treble, o.bass, o.body); o.err = shapeErr(o.got, want);
    const double t1 = v211::trebleT(treble211), bb1 = v211::bassB(bass211), rb1_ = v211::bodyR(body211), ra2 = Pots::bassR(o.bass), rb2 = Pots::bodyR(o.body);
    o.level = stackLoudness([&](double f) { return stackDb22(tt, ra2, rb2, f); }) - stackLoudness([&](double f) { return stackDb211(t1, bb1, rb1_, f); });
    return o;
}

// (2.3) a 2.2 Treble number moved to today's: the same divide, so the same network and the same sound; 2.2's 6.78 and up open at 10
inline double trebleFrom22(double k) { return Pots::knobFor([](double x) { return v22::trebleDiv(x); }, v22::trebleT22(k)); }
// a whole 2.2 setting: Treble's is the only law that has changed since
inline void from22(Params& p) { p.treble = trebleFrom22(p.treble); }

// Master, which sits straight after the stack, takes the level the stack passes too much of (Bass above about 8, where 2.1.1's Bass
// collapsed the lows and 2.2's only shape for it is 10 dB louder), so the stages after it see 2.1.1's level. Down only, past a dead band
// of 0.1 dB (so up to about Bass 8 Master is 2.1.1's own divide)
inline double masterFrom211(double master211, double stackLevel) {
    const double y = old211(Master, clampd(master211, 0, 10)) * std::pow(10.0, -std::max(0.0, stackLevel - 0.1) / 20);
    return Pots::knobFor([](double x) { return Pots::masterA(x); }, y);
}
// Reverb, by its effect. 2.1.1's hall came back louder than 2.2's for the same mix, by an amount that grew with Decay, and a chorus in
// front took 3.9 dB off it (2.1.1's hall heard the two speakers' sum, and the chorus's delayed side combs against the dry one; 2.2's
// hears them apart). So the wet mix is multiplied by this many dB, a smooth law fitted to the loudness the reverb adds (mean of four
// guitar recordings, Reverb 1-10, Decay 0-10, Chorus 0-7, 2026-12-22; 0.31 dB rms where 2.2's knob reaches). What the law can't follow:
// 2.1.1's eight-line hall rang on single notes (at Decay 9 a B3 held 69 % of one recording's tail), up to 5 dB either way with the
// part played
inline double reverbGainDb211(double decay, double chorus) {
    const double d = clampd(decay, 0, 10) / 10, c = clampd(chorus, 0, 1);   // (the chorus's share fades in over its first number)
    return 1.50 + d * (8.53 - 5.54 * d) - 3.91 * c * c * (3 - 2 * c);
}
// the mix wanted (2.2's knob number, unclamped: over 10 is past the knob's end)
inline double reverbWant211(double reverb, double decay, double chorus) { return clampd(reverb, 0, 10) * std::pow(10.0, reverbGainDb211(decay, chorus) / 20); }
inline double reverbFrom211(double reverb, double decay, double chorus) {
    if (reverb < 0.05) return 0;
    return clampd(reverbWant211(reverb, decay, chorus), kSwitchFloor, 10);
}
// 2.2's default setting sits this far under 2.1.1's (LU, mean of the four recordings' -0.66, -0.50, -0.47 and +0.03)
inline constexpr double kOutputOffset211 = 0.40;
// Output: what the knobs can't carry, one sum of smooth terms in the old settings (dB)
inline double outputCorrection211(const Params& o, double stackLevel) {
    // the chorus: 2.2 adds its voice to the dry signal on both speakers, 2.1.1 played it alone on the right (no louder than off)
    static constexpr double CX[] = {0, 1, 3, 5, 7.5, 10}, CY[] = {0, 0.44, 1.035, 1.62, 1.98, 2.155};
    // 2.2's voice comes through a bucket brigade's compander, which closes on a signal about 30 dB under the default's (Master under 2)
    const double lev = 20 * std::log10(v211::masterA(o.master) / v211::masterA(7)) + std::min(10.0, 20 * std::log10(v211::volumeA(o.volume) / v211::volumeA(3)));
    double db = kOutputOffset211 - effectMap(CX, CY, clampd(o.chorus, 0, 10)) / (1 + std::pow(10.0, (-30.5 - lev) / 8.4));
    // the reverb past the end of its knob: the loudness of the missing wet level (1.72: the wet power over the dry's at the end)
    if (const double e = 20 * std::log10(std::max(1.0, reverbWant211(o.hallMix, o.decay, o.chorus) / 10)); e > 0)
        db += 10 * std::log10((1 + 1.72 * std::pow(10.0, e / 10)) / 2.72);
    // Volume and Glass both high: 2.2's Glass keeps more level there (its voicing at V1 and the makeup after the stack), the less so the higher
    // Master and Clip; and Treble above 5, where 2.2 loses less level than 2.1.1 did for the same tone. Four numbers, least squares over 139
    // amp settings drawn at random, the mean of the four recordings (0.29 dB rms left)
    const auto ease = [](double x, double a, double b) { const double t = clampd((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
    db -= 3.36 * ease(o.volume, 4, 9) * ease(o.glass, 2, 10) * (1 - 0.052 * clampd(o.master, 0, 10)) * (1 - 0.68 * ease(o.clip, 0, 10)) + 0.42 * ease(o.treble, 5, 10);
    db += 0.3 * ease(o.cut, 5, 10);   // Cut above 5: 2.2 loses this much more with the same shelf (2.2's Cut ends at 2.1.1's 9.8)
    // Volume under 2.2's own floor (2.1.1's 0 to 0.65 divide by more than 2.2's 0 does): the rest of the divide, down to Volume 0.3. Under
    // that it fades to nothing at Volume 0, where 2.1.1 was silent: a session saved with Volume down and brought up by automation or by hand
    // then opens at its own Output, not 22 dB under it
    { const double k = clampd(o.volume, 0, 10), d0 = Pots::volumeA(0), k1 = std::max(k, 0.3);
      db += std::min(0.0, 20 * std::log10(v211::volumeA(k1) / d0)) * std::min(1.0, k / 0.3); }
    // the stack passing less than 2.1.1's (Bass and Body high): Master only turns down, so Output takes it
    db += std::max(0.0, -stackLevel - 0.1);
    return db;
}
// a whole 2.1.1 setting moved to 2.2 (the fields 2.1 had; the rest are left as they are)
inline void from211(Params& p) {
    const Params o = p; const BassBody bb = bassBodyFrom211(o.treble, o.bass, o.body);
    p.trimDb = clampd(o.trimDb + outputCorrection211(o, bb.level), -24, 12);
    double* v[NKnobs] = {&p.volume, &p.treble, &p.cut, &p.master, &p.glass, &p.clip, &p.sag, &p.rate, &p.delayMix, &p.feedback, &p.hallMix, &p.decay};
    for (int w = 0; w < NKnobs; ++w) *v[w] = from211(w, *v[w]);
    p.bass = bb.bass; p.body = bb.body; p.master = masterFrom211(o.master, bb.level); p.hallMix = reverbFrom211(o.hallMix, o.decay, o.chorus);
    from22(p);   // (2.3) Treble on from 2.2's number
}

}  // namespace rnd::migrate
