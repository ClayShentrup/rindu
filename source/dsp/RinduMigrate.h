// (2.2) Opening a 2.1 setting: 2.1.1's knob laws (v2.1.1's Rindu.h update(), line for line) and the map from a 2.1.1 knob
// number to the 2.2 knob number that puts the 2.2 circuit where 2.1.1 had it. The 2.2 side is always read through 2.2's own
// laws (Pots, and the effects' laws below, which the tests check against the engine), so when a 2.2 law changes (a re-taper of
// Volume, Clip's track) the map follows it with a rebuild and nothing here changes.
//
// What each knob is matched on (every law on both sides is monotone, so each map is a bisection, to double precision; a value
// past 2.2's travel goes to the end of it, and the residual is reported by the tests):
//   Volume   the 47k pot's divide (va), above 5 by its effect (volumeEffect211, below)      Treble   the treble pot's wiper fraction (tt)
//   Cut      the shelf's time constant, the rheostat's resistance times the network's capacitor (2.2's network is 2.1.1's
//            scaled by three, 7.32k and 50.8n for 22k and 16.9n: the same shelf for a third of the resistance)
//   Master   the master pot's divide (its gain)
//   Glass    the feedback network's DC divide, 470/(R + 470) in 2.1.1, 100/(R + 100) in 2.2 (the networks are the same one
//            scaled, so the pole lands with it); 0-0.1 is off in both and stays where it is
//   Clip     the pot's series resistance r (Pots::clipR); 2.1.1's switch open (under 0.05) lands at 2.2's 1M end, which has
//            no switch (the strings behind 1M: 0.14 dB or less from strings out)
//   Sag      by its effect: 2.1.1's k goes to u(k) (sagEffect211, below), then the sense divider (2.2's Pots::sagG against
//            u/10); below 0.05 off, as in both
//   Rate     the chorus LFO in Hz                            Repeats  the echo loop's gain (2.1.1 0.85 r/10, 2.2 0.93 r/10)
//   Echo, Reverb   the wet mixes, the same law in both (0.8 and 0.9 of k/10): unchanged
//   Decay    the reverb's T60 (2.1.1 1.5 + 1.05 k s, 2.2 1.6 (25/1.6)^(k/10) s; 2.1.1's 1.5 s is under 2.2's 1.6)
//   Bass and Body together: 2.2's stack sees only their sum (two rheostats in series to ground), so the pair has one degree
//            of freedom for the stack's shape. The sum is solved so the stack's response at 100 Hz and at 400 Hz, each
//            relative to 1 kHz, is as close to 2.1.1's as it gets (the larger of the two errors is the least; Treble matched
//            first). Body keeps its 2.1.1 number and Bass takes up the rest; where Bass would leave its travel, it stays at
//            its end and Body moves.
// Kept as they were: Chorus (2.2's is another effect: two BBD lines swept against each other, not one), Swell (the same law
// from 2 up; below 2 2.2's closes only part way), Time (ms), Output (dB), Input volts. The knobs new in 2.2 (Drive, Fuzz, Level,
// Chorus feedback, Age, Shimmer, Speaker out) are not in a 2.1 setting and take their defaults (Drive 0: the pedal is out).
// Used by the plug-in (a state without potLaws="2.2", PluginProcessor.cpp) and the renderer (rindu_cli --from211).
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
constexpr double kGlPick = 100;   // Glass's pickoff resistor (Engine::kGlR, private there: the tests check it is the same)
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
    const double tt = Pots::trebleT(treble), ra = Pots::bassR(bass), rb = Pots::bodyR(body), r1 = stackDb22(tt, ra, rb, 1000);
    return {stackDb22(tt, ra, rb, 100) - r1, stackDb22(tt, ra, rb, 400) - r1};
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
        case Volume: return Pots::volumeA(k);   case Treble: return Pots::trebleT(k);   case Cut: return v22::cutTau(k);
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
struct BassBody { double bass, body, err; Shape want, got; };
inline BassBody bassBodyFrom211(double treble211, double bass211, double body211) {
    const Shape want = shape211(treble211, bass211, body211);
    const double treble = from211(Treble, treble211), tt = Pots::trebleT(treble);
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
    return o;
}

// (2.2) a 2.1 session's Output, raised so it opens at 2.1.1's level: 2.2's own default setting sits 0.63 dB under 2.1.1's on the
// same DI (measured, 15 s each of two real DIs: -0.73 and -0.53 dB rms; tools/migrate_check.py), from the Clip node's strings staying
// in at Clip 0, the power section's gain staging matched within 0.5 dB, and the cab's new voice. (1.07 until 2026-12-22: measured before
// kMix 0.28.) A plain gain after the amp, shown on the Output knob; clamped at Output's +12 dB top (a 2.1 session above +11.37 dB opens
// at +12, up to 0.63 dB quieter than it was)
inline constexpr double kOutputOffset211 = 0.63;
// a whole 2.1.1 setting moved to 2.2 (the fields 2.1 had; the rest are left as they are)
inline void from211(Params& p) {
    p.trimDb = clampd(p.trimDb + kOutputOffset211, -24, 12);
    const BassBody bb = bassBodyFrom211(p.treble, p.bass, p.body);
    p.bass = bb.bass; p.body = bb.body;
    double* v[NKnobs] = {&p.volume, &p.treble, &p.cut, &p.master, &p.glass, &p.clip, &p.sag, &p.rate, &p.delayMix, &p.feedback, &p.hallMix, &p.decay};
    for (int w = 0; w < NKnobs; ++w) *v[w] = from211(w, *v[w]);
}

}  // namespace rnd::migrate
