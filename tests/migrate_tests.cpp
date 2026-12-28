// migrate_tests — opening a 2.1 setting in 2.2 (source/dsp/RinduMigrate.h): each knob lands where 2.1.1's circuit was.
//   rindu_migrate_tests            run everything (exit code 1 on any failure)
//   rindu_migrate_tests --table    also print the Bass/Body solve over its whole grid
// 1. The laws, null: for every mapped knob and 2.1.1 values 0, 0.05, 0.1, ... 10, 2.2's circuit value at the migrated knob equals
//    2.1.1's within 1e-9 relative, or 2.1.1's value lies past 2.2's travel and the knob is at its end (listed, with the residual).
// 2. The 2.2 side of the map is the engine's: Clip's r, Glass's pickoff, Cut's shelf, the effects' mixes, loop gain, rate and
//    T60, read from an engine's own state after update().
// 3. Bass and Body: 2.2's stack sees only their sum, so the stack's 100 Hz and 400 Hz responses (re 1 kHz) are matched as
//    closely as one resistance allows; the solve is checked against a dense scan, and the residuals are reported.
// The level tests (2.1.1's renderer against 2.2's) are tools/migrate_check.py; the state round trip is tests/state_tests.cpp.
// SPDX-License-Identifier: AGPL-3.0-or-later
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <complex>
#include <cstdio>
#include <cstring>
#include <functional>
#include <initializer_list>
#include <limits>
#include <memory>
#include <mutex>
#include <string>
#include <tuple>
#include <vector>
#define private public   // the cross-checks read the engine's own state; headers above are already included
#include "../source/dsp/RinduMigrate.h"
#undef private

using namespace rnd;
namespace mg = rnd::migrate;
static int failures = 0;
static void check(bool ok, const char* name, const char* fmt, double value, double limit) {
    std::printf("  %s  %-60s ", ok ? "pass" : "FAIL", name);
    std::printf(fmt, value, limit); std::printf("\n");
    if (!ok) ++failures;
}

int main(int argc, char** argv) {
    const bool table = argc > 1 && !std::strcmp(argv[1], "--table");

    std::printf("1. the laws: each 2.1.1 knob value lands on 2.1.1's circuit value (Sag: through its effect map; 1e-9 relative), or at the end of 2.2's travel\n");
    for (int w = 0; w < mg::NKnobs; ++w) {
        double worst = 0, clampWorst = 0, clampLo = 99, clampHi = -1, prev = -1, stepWorst = 0; int nClamp = 0, nonMono = 0, bad = 0, nStep = 0;
        for (int i = 0; i <= 200; ++i) {
            const double k = i * 0.05, n = mg::from211(w, k);
            if (n < prev - 1e-12) ++nonMono;
            prev = n;
            if ((w == mg::Glass && !mg::v211::glassOn(k)) || ((w == mg::Clip || w == mg::Sag) && k < 0.05) || ((w == mg::Echo || w == mg::Reverb) && k < 0.05)) {
                if (mg::now22(w, n) != 0 && w != mg::Glass && w != mg::Clip) ++bad;   // off stays off
                continue;
            }
            const double a = mg::target211(w, k), b = mg::now22(w, n), rel = std::abs(b - a) / std::max(std::abs(a), 1e-300);
            if (rel <= 1e-9) { worst = std::max(worst, rel); continue; }
            // past 2.2's travel: 2.1.1's value outside what 2.2 reaches between its floor (the switch, where there is one) and 10,
            // and the knob at the nearer end
            const double kmin = w == mg::Sag ? mg::kSwitchFloor : w == mg::Glass ? mg::kGlassFloor : 0;   // (2.2's Clip has no switch)
            const double e0 = mg::now22(w, kmin), e1 = mg::now22(w, 10), lo = std::min(e0, e1), hi = std::max(e0, e1);
            const bool past = a < lo * (1 - 1e-9) || a > hi * (1 + 1e-9);
            const bool atEnd = std::abs(a - e0) < std::abs(a - e1) ? n == kmin || n == 0 : n == 10;
            // or a step in 2.2's own law with 2.1.1's value inside it (Volume at 3: 0.06 below, 0.0600001 above)
            const double sa = mg::now22(w, std::max(0.0, n - 1e-9)), sb = mg::now22(w, std::min(10.0, n + 1e-9));
            if (!past && std::min(sa, sb) <= a && a <= std::max(sa, sb) && std::abs(sb - sa) > 1e-9 * std::abs(a)) {
                ++nStep; stepWorst = std::max(stepWorst, rel); std::printf("        2.2's %s law steps at %.6f: %.10g to %.10g (2.1.1's %.10g between)\n", mg::knobId(w), n, sa, sb, a);
                continue;
            }
            if (past && atEnd) {
                ++nClamp; clampLo = std::min(clampLo, k); clampHi = std::max(clampHi, k);
                clampWorst = std::max(clampWorst, std::abs(20 * std::log10(b / a)));
            } else { ++bad; worst = std::max(worst, rel); }
        }
        char name[96]; std::snprintf(name, sizeof name, "2.1.1 %s: the same circuit value, monotone", mg::knobId(w));
        check(worst <= 1e-9 && bad == 0 && nonMono == 0, name, "%.2g relative (limit %.0g)", worst, 1e-9);
        if (nClamp) std::printf("        past 2.2's travel: 2.1.1 %s %.2f-%.2f (%d of 201 values), at most %.2f dB off\n", mg::knobId(w), clampLo, clampHi, nClamp, clampWorst);
    }
    {   // (2.2, the coordinator's ruling 2026-12-16) Sag's effect map: 0 at 0 exactly, through its fitted knots, rising, and smooth
        // (its slope continuous: the largest jump of the finite-difference slope across the knots, against the slope's size)
        const double X[] = {0, 1, 2.5, 5, 7.5, 10}, Y[] = {0, 0.32, 0.76, 1.61, 2.58, 3.90};
        double knotErr = 0, slopeJump = 0, prev = -1; int nonMono = 0;
        for (int i = 0; i < 6; ++i) knotErr = std::max(knotErr, std::abs(mg::sagEffect211(X[i]) - Y[i]));
        for (int i = 0; i <= 10000; ++i) { const double u = mg::sagEffect211(i * 1e-3); if (u <= prev) ++nonMono; prev = u; }
        for (int i = 1; i < 5; ++i) {
            const double h = 1e-6, l = (mg::sagEffect211(X[i]) - mg::sagEffect211(X[i] - h)) / h, r = (mg::sagEffect211(X[i] + h) - mg::sagEffect211(X[i])) / h;
            slopeJump = std::max(slopeJump, std::abs(r - l) / std::max(l, r));
        }
        check(mg::sagEffect211(0) == 0 && knotErr < 1e-12 && nonMono == 0, "2.1.1 sag's effect map: 0 at 0, its knots, rising",
              "knots within %.1g, non-rising steps %.0f", knotErr, nonMono);
        check(slopeJump < 1e-4, "2.1.1 sag's effect map: smooth (its slope across the knots)", "slope jump %.1g (limit %.0g)", slopeJump, 1e-4);
    }
    {   // the switches: off stays off, on stays on
        bool ok = mg::from211(mg::Clip, 0) == 0 && mg::from211(mg::Clip, 0.1) > 0.1 && mg::from211(mg::Sag, 0) == 0 && mg::from211(mg::Sag, 0.1) >= 0.05
                  && mg::from211(mg::Glass, 0) == 0 && mg::from211(mg::Glass, 0.2) > 0.1 && mg::from211(mg::Echo, 0) == 0 && mg::from211(mg::Reverb, 0) == 0;
        check(ok, "Clip, Sag, Glass, Echo, Reverb: off stays off, on stays on (2.1.1's Clip switched in: past 2.2's 1M end, over 0.1)", "%.0f%.0f", 0, 0);
        // and still on after the plug-in's float parameter (JUCE: a float in 0..1, linear over 0-10) gives the number back:
        // every switched-in 2.1.1 value of Clip, Sag and Glass on a 0.01 grid (Clip: 2.2 has no switch, so past the pot's 1M end, over 0.1)
        auto viaFloat = [](double n) { const float v = (float)n, q = (v - 0.f) / (10.f - 0.f); return (double)(0.f + (10.f - 0.f) * q); };
        int offAfter = 0;
        for (int i = 1; i <= 1000; ++i) {
            const double k = i * 0.01;
            if (k >= 0.05 && viaFloat(mg::from211(mg::Clip, k)) <= 0.1) ++offAfter;
            if (k >= 0.05 && viaFloat(mg::from211(mg::Sag, k)) < 0.05) ++offAfter;
            if (mg::v211::glassOn(k) && !mg::v22::glassOn(viaFloat(mg::from211(mg::Glass, k)))) ++offAfter;
        }
        check(offAfter == 0, "switched in stays switched in through a float parameter (Sag 0.1 etc.)", "%.0f switched off%.0f", offAfter, 0);
    }
    {   // a 2.1.1 setting moved twice is not moved again by the second (the state carries potLaws; this is the map's own idempotence
        // where 2.1.1's and 2.2's laws agree: the mixes)
        bool ok = true; for (double k = 0; k <= 10; k += 0.5) ok &= std::abs(mg::from211(mg::Echo, k) - k) < 1e-12 && std::abs(mg::from211(mg::Reverb, k) - k) < 1e-12;
        check(ok, "Echo's and Reverb's mix laws: the same in both (Reverb then goes through its effect map, 5)", "%.0f%.0f", 0, 0);
    }

    std::printf("2. the 2.2 side is the engine's own\n");
    {
        Engine e; e.setSnapSmoothing(true); Params p; e.setParams(p); e.prepare(48000);
        double dClip = 0, dCut = 0, dEcho = 0, dRep = 0, dRev = 0, dT60 = 0, dRate = 0;
        for (int i = 0; i <= 100; ++i) {
            const double k = i * 0.1; Params q = p; q.clip = std::max(k, 0.05); q.cut = k; q.delayMix = k; q.feedback = k; q.hallMix = k; q.decay = k; q.rate = k;
            e.setParams(q);
            dClip = std::max(dClip, std::abs(e.rClip - (Pots::clipR(q.clip) + Engine::kStringRs)) / e.rClip);   // (the strings' bulk resistance joins the pot's)
            Biquad c; const double rc = Pots::cutR(k);
            c.firstOrder(1, rc / 2 * mg::v22::kCutC, 1, (rc / 2 + mg::v22::kCutRo) * mg::v22::kCutC, Biquad::prewarp(1000, e.FSL));
            dCut = std::max({dCut, std::abs(c.b0 - e.cutA.b0), std::abs(c.b1 - e.cutA.b1), std::abs(c.a1 - e.cutA.a1)});
            dEcho = std::max(dEcho, std::abs(e.echoMix - mg::v22::echoMix(k)));
            dRep = std::max(dRep, std::abs(e.echo.k - mg::v22::repeatsK(k)));
            dRev = std::max(dRev, std::abs(e.revMix - mg::v22::hallMix(k)));
            const double t60 = -3 * ((e.reverb.dl[0] + e.reverb.da[0]) / e.reverb.fs) / std::log10(e.reverb.g[0]);
            dT60 = std::max(dT60, std::abs(t60 - mg::v22::decayT60(k)) / t60);
            dRate = std::max(dRate, std::abs(e.chorus.rate - Pots::chorusRate(k)) / e.chorus.rate);
        }
        check(dClip < 1e-12, "Clip: Pots::clipR (plus the strings' bulk resistance) is the engine's rClip", "%.2g relative (limit %.0g)", dClip, 1e-12);
        check(mg::v22::kGlPick == Engine::kGlR, "Glass: the pickoff is the engine's (kGlR)", "%.0f ohm%.0f", mg::v22::kGlPick, 0);
        check(dCut < 1e-12, "Cut: the shelf is the engine's (7.32k, 50.8n)", "%.2g (limit %.0g)", dCut, 1e-12);
        check(dEcho < 1e-12, "Echo: the mix law is the engine's", "%.2g (limit %.0g)", dEcho, 1e-12);
        check(dRep < 1e-12, "Repeats: the loop gain law is the engine's", "%.2g (limit %.0g)", dRep, 1e-12);
        check(dRev < 1e-12, "Reverb: the mix law is the engine's", "%.2g (limit %.0g)", dRev, 1e-12);
        check(dT60 < 1e-9, "Decay: the T60 law is the engine's", "%.2g relative (limit %.0g)", dT60, 1e-9);
        check(dRate < 1e-12, "Rate: Pots::chorusRate is the engine's LFO", "%.2g relative (limit %.0g)", dRate, 1e-12);
        // Glass: with the divide matched, the built network's response (2.3: 127R and the trimmer, 390n with 10R) stays by 2.1.1's
        double dPole = 0;
        for (int i = 2; i <= 100; ++i) {
            const double k = i * 0.1, n = mg::from211(mg::Glass, k), r1 = mg::v211::glassR(k), r2 = Pots::glassR(n);
            for (double fr = 100; fr < 5100; fr *= std::pow(2.0, 1 / 3.0)) {
                const std::complex<double> s(0, 2 * kPi * fr), z1 = 1.0 / (1 / 470.0 + s * 100e-9), z2 = 1.0 / (1 / Engine::kGlP + 1.0 / (Engine::kGlZ + 1.0 / (s * Engine::kGlC)));
                dPole = std::max(dPole, std::abs(20 * std::log10(std::abs(Engine::kGlW * z2 / (r2 + z2) * (r1 + z1) / z1))));
            }
        }
        check(dPole < 0.5, "Glass: the pickoff's response, 100 Hz to 5 kHz, by 2.1.1's", "%.2f dB (limit %.1f)", dPole, 0.5);
        // Cut: the series resistors scale with the capacitor (the shelf's second time constant)
        const double dRo = std::abs(mg::v22::kCutRo * mg::v22::kCutC - mg::v211::kCutRo * mg::v211::kCutC) / (mg::v211::kCutRo * mg::v211::kCutC);
        check(dRo < 5e-4, "Cut: the shelf's other time constant (series R x C)", "%.2g relative (limit %.0g)", dRo, 5e-4);
    }

    std::printf("3. Bass and Body: the stack's 100 Hz and 400 Hz (re 1 kHz) as close to 2.1.1's as 2.2's one resistance allows\n");
    {
        // the C++ nodal solve against the python one (tools/stack_response.py, values printed by it): 2.1.1 at its default,
        // 2.2 at its default
        const mg::Shape s211 = mg::shape211(6, 4, 3), s22 = mg::shape22(5, 2, 3);
        const double dPy = std::max({std::abs(s211.d100 - 13.521491), std::abs(s211.d400 - 3.490269), std::abs(s22.d100 - 13.644852), std::abs(s22.d400 - 3.481198)});
        check(dPy < 2e-6, "nodal solve: as tools/stack_response.py (both defaults)", "%.2g dB apart (limit %.0g)", dPy, 2e-6);
        int n = 0, within = 0, notOpt = 0, notHeld = 0; double worstOpt = 0, worstReach = 0, worstAll = 0;
        struct Row { double t, b, d, nb, nd, e; }; std::vector<Row> clamps;
        double byBass[21] = {};
        for (int it = 0; it <= 10; ++it)
            for (int ib = 0; ib <= 20; ++ib)
                for (int id = 0; id <= 10; ++id) {
                    const double t = it, b = ib * 0.5, d = id;
                    const mg::BassBody r = mg::bassBodyFrom211(t, b, d); ++n;
                    // the best one resistance can do, by scan
                    const double tt = mg::v22::trebleT22(mg::from211(mg::Treble, t)), R0 = Pots::bassR(0) + Pots::bodyR(0), R1 = Pots::bassR(10) + Pots::bodyR(10);
                    double best = 1e9;
                    for (int j = 0; j <= 4000; ++j) {
                        const double h = 0.5 * R0 * std::pow(R1 / R0, j / 4000.0), r1 = mg::stackDb22(tt, h, h, 1000);
                        best = std::min(best, mg::shapeErr({mg::stackDb22(tt, h, h, 100) - r1, mg::stackDb22(tt, h, h, 400) - r1}, r.want));
                    }
                    if (r.err > best + 1e-4) ++notOpt;
                    worstOpt = std::max(worstOpt, r.err - best);
                    if (r.bass > 0 && r.bass < 10 && r.body != d) ++notHeld;
                    if (r.err <= 0.05) ++within;
                    worstAll = std::max(worstAll, r.err); byBass[ib] = std::max(byBass[ib], r.err);
                    const bool atEnd = (r.bass == 0 || r.bass == 10) && (r.body == 0 || r.body == 10);
                    if (!atEnd) worstReach = std::max(worstReach, r.err);
                    if (r.err > 0.05) clamps.push_back({t, b, d, r.bass, r.body, r.err});
                    if (table) std::printf("    2.1.1 T%4.1f B%4.1f D%4.1f -> 2.2 Bass %6.3f Body %6.3f  want %7.3f %7.3f  got %7.3f %7.3f  err %.3f dB\n",
                                           t, b, d, r.bass, r.body, r.want.d100, r.want.d400, r.got.d100, r.got.d400, r.err);
                }
        check(notOpt == 0, "the solve is the best one resistance can do (a 4001-point scan)", "%.2g dB over it at worst%.0f", worstOpt, 0);
        check(notHeld == 0, "Body keeps its 2.1.1 number wherever Bass can take the rest", "%.0f%.0f", notHeld, 0);
        double low = 0; for (int ib = 0; ib <= 10; ++ib) low = std::max(low, byBass[ib]);
        check(low < 0.1, "2.1.1 Bass 0-5 (any Treble, Body): within 0.1 dB on both numbers", "%.3f dB (limit %.1f)", low, 0.1);
        const mg::BassBody def = mg::bassBodyFrom211(6, 4, 3);
        check(def.err < 0.1, "2.1.1's default (Treble 6, Bass 4, Body 3)", "%.3f dB (limit %.1f)", def.err, 0.1);
        std::printf("        2.1.1's default -> 2.2 Bass %.3f, Body %.3f (2.2's default is Bass 2, Body 3)\n", def.bass, def.body);
        std::printf("        %d of %d settings (Treble 0-10, Bass 0-10 by 0.5, Body 0-10) within 0.05 dB on both numbers; worst %.2f dB\n", within, n, worstAll);
        std::printf("        the worse of the two errors by 2.1.1 Bass (over Treble and Body):\n         ");
        for (int ib = 0; ib <= 20; ib += 2) std::printf(" B%-4.0f%5.2f", ib * 0.5, byBass[ib]);
        std::printf("\n");
        int shown = 0;
        std::printf("        over 0.05 dB (%zu settings), the first and the worst:\n", clamps.size());
        std::sort(clamps.begin(), clamps.end(), [](const Row& a, const Row& b) { return a.e > b.e; });
        for (const auto& c : clamps) { if (shown++ >= 8) break; std::printf("          2.1.1 T%.0f B%.1f D%.0f -> 2.2 Bass %.2f Body %.2f: %.2f dB\n", c.t, c.b, c.d, c.nb, c.nd, c.e); }
    }

    std::printf("4. 2.1.1's presets, moved (for the notes)\n");
    {
        struct P { const char* n; double v, t, b, bo, c, m, g, cl, ch, ra, ec, ti, re, ha, de, sw, sa; };
        const P ps[] = {{"Kintsugi Station", 3, 6, 4, 3, 3, 7, 2, 0, 3, 3, 3, 250, 4, 3, 6, 0, 0}, {"Bare Chime", 2, 6, 4, 2, 2, 7, 0, 0, 0, 3, 0, 250, 4, 0, 6, 0, 0},
                        {"Glass and Water", 4, 6, 4, 7, 2, 5, 9, 0, 5, 3, 2, 330, 3, 3, 5, 0, 0}, {"Ember, Warm", 4, 5, 5, 9, 4, 9, 3, 0, 0, 3, 2, 380, 3, 2, 4, 0, 0},
                        {"Torn Chime", 7, 5, 4, 3, 4, 9, 0, 0, 2, 3, 3, 250, 4, 3, 5, 0, 4}, {"Long Sustain, Wide Water", 4, 6, 4, 5, 3, 7, 2, 7, 5, 2, 6, 380, 7, 7, 9, 0, 0},
                        {"Cascade", 2, 6, 4, 3, 3, 7, 2, 0, 6, 2, 6, 260, 6, 5, 8, 0, 0}, {"Swell and Cathedral", 4, 5, 4, 6, 3, 6, 7, 3, 3, 2, 5, 480, 6, 7, 10, 6, 0}};
        for (const auto& s : ps) {
            Params p; p.volume = s.v; p.treble = s.t; p.bass = s.b; p.body = s.bo; p.cut = s.c; p.master = s.m; p.glass = s.g; p.clip = s.cl;
            p.chorus = s.ch; p.rate = s.ra; p.delayMix = s.ec; p.delayMs = s.ti; p.feedback = s.re; p.hallMix = s.ha; p.decay = s.de; p.swell = s.sw; p.sag = s.sa;
            const double err = mg::bassBodyFrom211(p.treble, p.bass, p.body).err;
            mg::from211(p);
            std::printf("    %-25s vol %.2f tre %.2f bass %.2f body %.2f cut %.2f mas %.2f gla %.2f clip %.2f sag %.2f rate %.2f rep %.2f dec %.2f (stack %.3f dB)\n",
                        s.n, p.volume, p.treble, p.bass, p.body, p.cut, p.master, p.glass, p.clip, p.sag, p.rate, p.feedback, p.decay, err);
        }
    }

    std::printf("5. the maps of several knobs: Reverb (with Decay and Chorus), Master (with the stack's level), Output\n");
    {
        // Master: 2.1.1's own divide up to Bass 6 (any Treble, Body and Master) (0.05 dB) and within 0.5 dB up to 8, never up, and down by the stack's extra level above
        int up = 0; double most = 0, to6 = 0, to8 = 0;
        for (int it = 0; it <= 10; it += 2) for (int ib = 0; ib <= 20; ++ib) for (int id = 0; id <= 10; ++id) for (double m : {0.5, 2.0, 5.0, 7.0, 10.0}) {
            const mg::BassBody bb = mg::bassBodyFrom211(it, ib * 0.5, id);
            const double y = Pots::masterA(mg::masterFrom211(m, bb.level)), y0 = Pots::masterA(mg::from211(mg::Master, m));
            const double db = 20 * std::log10(y / y0); most = std::min(most, db);
            if (db > 1e-9) ++up;
            if (ib <= 12) to6 = std::max(to6, std::abs(db)); if (ib <= 16) to8 = std::max(to8, std::abs(db));
        }
        check(up == 0 && to6 < 0.05 && to8 < 0.5, "Master: never up; 2.1.1's own divide up to Bass 6, about it up to 8", "%.2g dB to 6, %.2f to 8", to6, to8);
        std::printf("        most it is turned down (Bass 10, Body 0): %.1f dB\n", most);
        // Reverb: 0 stays 0, on stays on, rising with 2.1.1's knob, at its end where 2.2 can't reach
        bool ok = mg::reverbFrom211(0, 6, 0) == 0 && mg::reverbFrom211(0.05, 0, 10) >= 0.05; int down = 0;
        for (int d = 0; d <= 10; ++d) for (int c = 0; c <= 10; ++c) { double prev = -1; for (int i = 0; i <= 200; ++i) { const double n = mg::reverbFrom211(i * 0.05, d, c); if (n < prev || n > 10) ++down; prev = n; } }
        check(ok && down == 0, "Reverb: off stays off, on stays on, rising, within the knob", "%.0f falling steps%.0f", down, 0);
    }
    {   // the whole map is continuous: 4000 settings drawn over every knob's travel, each knob nudged by 1e-6: no 2.2 value moves by more
        // than its share (a switch in 2.1.1, under 0.05 or Glass's 0.1, is a step by design and is not nudged across)
        unsigned s = 1; auto rnd01 = [&] { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s / 4294967296.0; };
        double Params::*const f[] = {&Params::volume, &Params::treble, &Params::bass, &Params::body, &Params::cut, &Params::master, &Params::glass, &Params::clip,
                                     &Params::sag, &Params::chorus, &Params::rate, &Params::delayMix, &Params::feedback, &Params::hallMix, &Params::decay};
        double worstOut = 0, lo = 99, hi = -99;
        for (int n = 0; n < 4000; ++n) {
            Params a = mg::v211::pluginDefaults(); for (auto m : f) a.*m = 0.11 + 9.88 * rnd01();
            Params x = a; mg::from211(x); lo = std::min(lo, x.trimDb); hi = std::max(hi, x.trimDb);
            for (auto m : f) { Params b = a; b.*m += 1e-6; mg::from211(b); worstOut = std::max(worstOut, std::abs(b.trimDb - x.trimDb) / 1e-6); }
        }
        // (the steepest is Volume at 0.3, the 10% pot's own divide under 2.2's Volume 0: 29 dB a number there)
        check(worstOut < 40, "Output's correction: continuous in every 2.1.1 knob", "%.3g dB a number at the steepest (limit %.0f)", worstOut, 40);
        std::printf("        over 4000 settings the correction runs from %+.2f to %+.2f dB: a 2.1 session's Output is clamped only above %+.1f dB\n", lo, hi, 12 - hi);
        Params a = mg::v211::pluginDefaults(); a.chorus = a.delayMix = a.hallMix = 0; Params b = a; a.trimDb = -2; b.trimDb = 11.9; mg::from211(a); mg::from211(b);
        check(std::abs(a.trimDb - (-2 + mg::kOutputOffset211)) < 0.05 && b.trimDb == 12, "Output: the default amp's offset (from -2 dB), clamped at +12 (from +11.9)", "%.6g dB%.0f", a.trimDb, 0);
    }

    std::printf(failures ? "\n%d FAILED\n" : "\nall passed\n", failures);
    return failures ? 1 : 0;
}
