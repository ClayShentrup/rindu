// JfetKit: the vendor J201 model (onsemi/Fairchild, the same .model ngspice runs: hardware/spice/j201.lib) and the circuit
// blocks the UH-20 and Rindu are built from (shared with ClayShentrup/unterholz-uh20), each solved from that model. Signals are in volts. SPDX-License-Identifier: AGPL-3.0-or-later
#pragma once
#include <cmath>
#include <vector>
#include <algorithm>
#include <limits>
// the J201's channel: Rootstock's Parker-Skellern model (ngspice JFET level 2, the smooth-cutoff card j201::kSmooth)
#include "../../extern/rootstock/include/rootstock/dsp/jfet.h"

namespace jk {
// (2.2.0, the Rootstock review's principle) NaN stays visible. Every solver here is a bracketed Newton whose bisection fallback
// turns a NaN input or state into a finite answer (every comparison with NaN is false, so the bracket closes on one end): a
// stuck NaN upstream would come out as a finite value, a silent DC the divergence guard never sees. So each runtime solve
// checks its inputs and states first: one not finite, and the stage's states and its output are NaN, until the guard resets
// the engine (guard_trips counts it). Finite inputs take exactly the path they always did
inline bool fin(double a) { return std::abs(a) < HUGE_VAL; }   // false for NaN and +/-Inf
constexpr double kNaN = std::numeric_limits<double>::quiet_NaN();
// (2.2) exp in plain arithmetic: Cody-Waite reduction by ln 2 and a degree-13 Taylor polynomial (|r| <= 0.35: error under
// 2e-17 relative before rounding), scaled by ldexp. Every IEEE double machine without fused multiply-add computes it to the
// same bit, where each platform's libm differs in the last bit; the native renderer and the WebAssembly engine must agree
// (tools/web_parity.mjs, the strict check), and the gates' exponentials run on every sample a gate conducts
inline double dexp(double x) {
    if (!(x < 709.0)) return x != x ? x : HUGE_VAL;
    if (x < -745.0) return 0.0;
    const double k = std::nearbyint(x * 1.4426950408889634);
    const double r = (x - k * 0.693147180369123816490) - k * 1.90821492927058770002e-10;
    double p = 1.0 / 6227020800.0;
    for (double c : {1.0 / 479001600.0, 1.0 / 39916800.0, 1.0 / 3628800.0, 1.0 / 362880.0, 1.0 / 40320.0, 1.0 / 5040.0, 1.0 / 720.0,
                     1.0 / 120.0, 1.0 / 24.0, 1.0 / 6.0, 0.5, 1.0, 1.0}) p = p * r + c;
    return std::ldexp(p, (int)k);
}

// ---------------------------------------------------------------- linear networks (state-space, solved once per knob move)
template <int N>
struct Network {
    // Solved once per rebuild into state-space form: the state is the trapezoidal history current of each C and L,
    // s' = A s + B vs and out = C s + D vs, so a sample costs K^2 + 2K multiplies (K reactive parts) instead of a full nodal solve.
    // The state survives a rebuild (a pot moving), matched part by part, so turning a knob does not discharge the capacitors.
    struct El { int a, b, type; double val, g = 0, s = 0; };   // type 0 R, 1 C, 2 L; s: history current
    static constexpr int KMAX = 6;
    std::vector<El> el, old; std::vector<char> used;
    double rs = 1;
    int out = N - 1, K = 0, ri[KMAX] = {};
    double A[KMAX * KMAX] = {}, Bv[KMAX] = {}, Cv[KMAX] = {}, D = 0, st[KMAX] = {}, sp[KMAX] = {};   // sp: the state a sample before
    double P0[KMAX] = {}, PD = 0, rOut = 0;   // node-0 voltage = PD vs + P0.st (for the current drawn); Thevenin resistance at out
    // current injection at node 'inj' (into the node): its effect on the state, the output, node 0 and the node itself
    int inj = -1; double Ei[KMAX] = {}, Yi = 0, Pi = 0, Zi = 0, Vi_vs = 0, Qi[KMAX] = {};
    void clear() { for (int k = 0; k < K; ++k) el[(size_t)ri[k]].s = st[k]; old = el; el.clear(); }
    void R(int a, int b, double r) { el.push_back({a, b, 0, r}); }
    void C(int a, int b, double c) { el.push_back({a, b, 1, c}); }
    void L(int a, int b, double l) { el.push_back({a, b, 2, l}); }
    void build(double fs) {
        double M[N * N] = {}, MI[N * N];
        auto stamp = [&](int a, int b, double g) {
            if (a >= 0) M[a * N + a] += g;
            if (b >= 0) M[b * N + b] += g;
            if (a >= 0 && b >= 0) { M[a * N + b] -= g; M[b * N + a] -= g; }
        };
        if (rs > 0) stamp(0, -1, 1 / rs);
        K = 0;
        used.assign(old.size(), 0);   // (a member: its capacity is kept, so a rebuild on the audio thread doesn't allocate)
        for (size_t n = 0; n < el.size(); ++n) {
            auto& e = el[n];
            e.g = e.type == 0 ? 1 / e.val : (e.type == 1 ? 2 * e.val * fs : 1 / (2 * e.val * fs));
            stamp(e.a, e.b, e.g);
            if (e.type == 0) continue;
            ri[K++] = (int)n; e.s = 0;
            for (size_t o = 0; o < old.size(); ++o)
                if (!used[o] && old[o].type == e.type && old[o].a == e.a && old[o].b == e.b && old[o].val == e.val) { e.s = old[o].s; used[o] = true; break; }
        }
        old.clear();
        double Ag[N * 2 * N];
        for (int i = 0; i < N; ++i) for (int j = 0; j < N; ++j) { Ag[i * 2 * N + j] = M[i * N + j]; Ag[i * 2 * N + N + j] = (i == j); }
        for (int k = 0; k < N; ++k) {
            int pr = k; for (int i = k + 1; i < N; ++i) if (std::abs(Ag[i * 2 * N + k]) > std::abs(Ag[pr * 2 * N + k])) pr = i;
            if (pr != k) for (int j = 0; j < 2 * N; ++j) std::swap(Ag[k * 2 * N + j], Ag[pr * 2 * N + j]);
            const double piv = Ag[k * 2 * N + k];
            for (int j = 0; j < 2 * N; ++j) Ag[k * 2 * N + j] /= piv;
            for (int i = 0; i < N; ++i) if (i != k) { const double f = Ag[i * 2 * N + k]; if (f != 0) for (int j = 0; j < 2 * N; ++j) Ag[i * 2 * N + j] -= f * Ag[k * 2 * N + j]; }
        }
        for (int i = 0; i < N; ++i) for (int j = 0; j < N; ++j) MI[i * N + j] = Ag[i * 2 * N + N + j];
        // node voltages for a unit source or a unit history current, then each part's next history current
        auto nodes = [&](double vs, int kUnit, double* V) {
            double rhs[N] = {}; if (rs > 0) rhs[0] = vs / rs;
            if (kUnit == -2) { rhs[inj] += 1; }
            else if (kUnit >= 0) { const auto& e = el[(size_t)ri[kUnit]]; if (e.a >= 0) rhs[e.a] -= 1; if (e.b >= 0) rhs[e.b] += 1; }
            for (int i = 0; i < N; ++i) { double t = 0; for (int j = 0; j < N; ++j) t += MI[i * N + j] * rhs[j]; V[i] = t; }
        };
        auto next = [&](const double* V, int j, double sj) {
            const auto& e = el[(size_t)ri[j]];
            const double v = (e.a >= 0 ? V[e.a] : 0) - (e.b >= 0 ? V[e.b] : 0);
            return e.type == 1 ? -(2 * e.g * v + sj) : 2 * e.g * v + sj;
        };
        double V[N];
        nodes(1, -1, V); D = V[out]; PD = V[0];
        { double rhs[N] = {}; rhs[out] = 1; double Vi[N]; for (int i = 0; i < N; ++i) { double t = 0; for (int j = 0; j < N; ++j) t += MI[i * N + j] * rhs[j]; Vi[i] = t; } rOut = Vi[out]; }
        for (int j = 0; j < K; ++j) Bv[j] = next(V, j, 0);
        if (inj >= 0) Vi_vs = V[inj];
        for (int k = 0; k < K; ++k) {
            nodes(0, k, V); Cv[k] = V[out]; P0[k] = V[0]; if (inj >= 0) Qi[k] = V[inj];
            for (int j = 0; j < K; ++j) A[j * KMAX + k] = next(V, j, j == k ? 1 : 0);
        }
        if (inj >= 0) { nodes(0, -2, V); Yi = V[out]; Pi = V[0]; Zi = V[inj]; for (int j = 0; j < K; ++j) Ei[j] = next(V, j, 0); }
        for (int k = 0; k < K; ++k) st[k] = el[(size_t)ri[k]].s;
    }
    void reset() { for (auto& e : el) e.s = 0; for (auto& x : st) x = 0; for (auto& x : sp) x = 0; }
    // start at the DC operating point for a source held at vsDC: capacitors charged (open), inductors carrying their current
    // (short); a capacitor's history current is then -g v, an inductor's +i
    void initDC(double vsDC, double iInjDC = 0) {
        double M[N * N] = {}, rhs[N] = {};
        auto stamp = [&](int a, int b, double g) {
            if (a >= 0) M[a * N + a] += g;
            if (b >= 0) M[b * N + b] += g;
            if (a >= 0 && b >= 0) { M[a * N + b] -= g; M[b * N + a] -= g; }
        };
        if (rs > 0) { stamp(0, -1, 1 / rs); rhs[0] = vsDC / rs; }
        for (int i = 0; i < N; ++i) M[i * N + i] += 1e-12;
        for (auto& e : el) { if (e.type == 0) stamp(e.a, e.b, 1 / e.val); else if (e.type == 2) stamp(e.a, e.b, 1e6); }
        if (inj >= 0) rhs[inj] += iInjDC;
        for (int k = 0; k < N; ++k) {   // Gaussian elimination with partial pivoting
            int pr = k; for (int i = k + 1; i < N; ++i) if (std::abs(M[i * N + k]) > std::abs(M[pr * N + k])) pr = i;
            if (pr != k) { for (int j = 0; j < N; ++j) std::swap(M[k * N + j], M[pr * N + j]); std::swap(rhs[k], rhs[pr]); }
            for (int i = k + 1; i < N; ++i) { const double f = M[i * N + k] / M[k * N + k]; for (int j = k; j < N; ++j) M[i * N + j] -= f * M[k * N + j]; rhs[i] -= f * rhs[k]; }
        }
        double V[N]; for (int i = N - 1; i >= 0; --i) { double t = rhs[i]; for (int j = i + 1; j < N; ++j) t -= M[i * N + j] * V[j]; V[i] = t / M[i * N + i]; }
        for (int k = 0; k < K; ++k) {
            const auto& e = el[(size_t)ri[k]]; const double v = (e.a >= 0 ? V[e.a] : 0) - (e.b >= 0 ? V[e.b] : 0);
            st[k] = e.type == 1 ? -e.g * v : v * 1e6;   // inductor: its DC current through the short
        }
    }
    // current drawn from the source vs (through rs) this sample, before process(): i = (vs - V0)/rs, linear in vs
    inline double portG() const { return (1 - PD) / rs; }                      // d i / d vs
    inline double portJ() const { double v = 0; for (int k = 0; k < K; ++k) v += P0[k] * st[k]; return v / rs; }   // i = portG vs - portJ
    // with an injection node: its voltage before this sample's injection, its resistance, and the step with injection i
    inline double injV(double vs) const { double v = Vi_vs * vs; for (int k = 0; k < K; ++k) v += Qi[k] * st[k]; return v; }
    inline double portJi(double i) const { return portJ() + Pi * i / rs; }   // port current with injection: G vs - portJi(i)
    inline double outV(double vs, double i = 0) const { double y = D * vs + Yi * i; for (int k = 0; k < K; ++k) y += Cv[k] * st[k]; return y; }
    inline double process(double vs, double i) {
        double y = D * vs + Yi * i, ns[KMAX];
        for (int k = 0; k < K; ++k) y += Cv[k] * st[k];
        for (int j = 0; j < K; ++j) { double t = Bv[j] * vs + Ei[j] * i; for (int k = 0; k < K; ++k) t += A[j * KMAX + k] * st[k]; ns[j] = t; }
        for (int j = 0; j < K; ++j) { sp[j] = st[j]; st[j] = ns[j]; }
        return y;
    }
    inline double process(double vs) {
        double y = D * vs, ns[KMAX];
        for (int k = 0; k < K; ++k) y += Cv[k] * st[k];
        for (int j = 0; j < K; ++j) { double t = Bv[j] * vs; for (int k = 0; k < K; ++k) t += A[j * KMAX + k] * st[k]; ns[j] = t; }
        for (int j = 0; j < K; ++j) { sp[j] = st[j]; st[j] = ns[j]; }
        return y;
    }
    // (2.2) take the state of the same network built at another rate: each capacitor's and inductor's voltage and current at
    // the last sample, from its two last history currents (a capacitor's history is -(g v + i), so v = -(s + s_prev) / 2g; an
    // inductor's g v + i), carried into this network's history currents (its g = 2C fs or 1/(2L fs))
    void takeState(const Network& o) {
        for (int k = 0; k < K && k < o.K; ++k) {
            const auto& e = el[(size_t)ri[k]]; const double go = o.el[(size_t)o.ri[k]].g, g = e.g;
            if (e.type == 1) { const double v = -(o.st[k] + o.sp[k]) / (2 * go), i = -o.st[k] - go * v; st[k] = -(g * v + i); sp[k] = -(2 * g * v + st[k]); }
            else { const double v = (o.st[k] - o.sp[k]) / (2 * go), i = o.st[k] - go * v; st[k] = g * v + i; sp[k] = st[k] - 2 * g * v; }
        }
    }
};


constexpr double VT = 0.025852;   // kT/q at 27 C

// The J201. Its channel (2.2): Rootstock's Parker-Skellern model with the measured-knee card (rootstock::dsp::j201::kMeasured,
// ngspice NJF level 2: hardware/spice/j201_ps.lib, J201MX): the vendor level-1 card's Beta, Vto and Lambda, so the bias points
// and small-signal gains are level 1's, but its current turns off smoothly below Vto, at 60 mV a decade, as a real JFET does
// (level 1's square law stopped dead at Vto, its curvature jumping from 2 Beta to 0: harmonics falling only as 1/k^3, which
// folded back audibly at the hottest settings), and its triode knee is the J201's own (Z = 8, fitted to the Vishay datasheet's
// measured output curves: 92% of saturation at Vds = Vgt, where level 1's knee was a corner). Its gate junction is the vendor card's,
// unchanged (diffusion + recombination, the depletion capacitances); the 1-ohm drain/source resistances are left out.
// The exact model is the reference (rootstock::dsp::ParkerSkellern, matched to ngspice); the engine runs Rootstock's fast path,
// FastParkerSkellern (tables built exactly once, about 60 kB, within 4.5e-7 of the exact current), as one shared instance
// outside every engine object (the browser player copies engines).
inline const rootstock::dsp::ParkerSkellern kJ201Channel{rootstock::dsp::j201::kMeasured};
inline const rootstock::dsp::FastParkerSkellern<rootstock::dsp::j201::Measured> kJ201Fast{};
struct J201 {
    static constexpr double Beta = 1.304e-3, Vto = -0.5961, Lambda = 2.8e-3, Is = 114.5e-15, N = 1, Isr = 1.091e-12, Nr = 2, M = 0.3876, Pb = 0.5;
    // drain current (both signs of vds, as SPICE: the drain and source swap below 0)
    static inline double id(double vgs, double vds) { return kJ201Fast.id(vgs, vds); }
    // the same drain current with its exact partial derivatives (gm = d id / d vgs, gds = d id / d vds), for Newton
    static inline double idd(double vgs, double vds, double& gm, double& gds) {
        const rootstock::dsp::JfetEval e = kJ201Fast.eval(vgs, vds); gm = e.gm; gds = e.gds; return e.id;
    }
    static constexpr double Cgd0 = 4.06e-12, Cgs0 = 3.002e-12, Fc = 0.5;
    // junction depletion capacitance at reverse bias v (SPICE form, linear above Fc*Pb)
    static double cj(double c0, double v) {
        if (v < Fc * Pb) return c0 / std::pow(1 - v / Pb, M);
        const double f2 = std::pow(1 - Fc, 1 + M), f3 = 1 - Fc * (1 + M);
        return c0 / f2 * (f3 + M * v / Pb);
    }
    // gate-junction current (gate to source), diffusion + recombination terms as in SPICE
    static double ig(double v) {
        const double diff = Is * (std::exp(std::min(v / (N * VT), 80.0)) - 1);
        const double fac = std::pow((1 - std::min(v, 0.99 * Pb) / Pb) * (1 - std::min(v, 0.99 * Pb) / Pb) + 0.005, M / 2);
        return diff + Isr * (std::exp(std::min(v / (Nr * VT), 80.0)) - 1) * fac;
    }
    // the same gate current with its exact derivative; one exponential (N = 1 and Nr = 2: the diffusion term's exponential is
    // the square of the recombination term's) and one power
    // the recombination term's junction factor fac(v) = ((1 - v/Pb)^2 + 0.005)^(M/2) and its slope, exact
    static inline double facExact(double v, double& dfac) {
        const bool lin = v >= 0.99 * Pb; const double t = 1 - (lin ? 0.99 * Pb : v) / Pb, q = t * t + 0.005;
        const double fac = std::pow(q, M / 2); dfac = lin ? 0 : -fac * M * t / (Pb * q); return fac;
    }
    // ... and from a table under reverse bias (-32 V < v < 0, where a gate rests): cubic Hermite cells of 1/64 V on the exact
    // values and slopes, within 2e-9 of fac (so within 2e-20 A of the gate current), at no cost of a power
    struct FacTable {
        static constexpr int NC = 32 * 64; static constexpr double lo = -32.0, h = 1.0 / 64, rh = 64;
        double y[NC + 1], m[NC + 1];
        FacTable() { for (int i = 0; i <= NC; ++i) { double d; y[i] = facExact(lo + i * h, d); m[i] = d * h; } }
    };
    static const FacTable facT;
    static inline double fac(double v, double& dfac) {
        if (!(v < 0 && v > -32)) return facExact(v, dfac);
        const FacTable& T = facT;
        const double p = (v - FacTable::lo) * FacTable::rh; int i = (int)p; if (i >= FacTable::NC) i = FacTable::NC - 1;
        const double t = p - i, t2 = t * t, t3 = t2 * t, y0 = T.y[i], y1 = T.y[i + 1], m0 = T.m[i], m1 = T.m[i + 1];
        dfac = ((6 * t2 - 6 * t) * (y0 - y1) + (3 * t2 - 4 * t + 1) * m0 + (3 * t2 - 2 * t) * m1) * FacTable::rh;
        return (2 * t3 - 3 * t2 + 1) * y0 + (t3 - 2 * t2 + t) * m0 + (-2 * t3 + 3 * t2) * y1 + (t3 - t2) * m1;
    }
    static inline double igd(double v, double& dv) {
        static_assert(N == 1 && Nr == 2, "igd squares the recombination exponential");
        const double u = v / (Nr * VT), e2 = dexp(std::min(u, 40.0)), e1 = u < 40 ? e2 * e2 : dexp(80.0);
        double dfac; const double fac = J201::fac(v, dfac);
        dv = (u < 40 ? Is * e1 / VT + Isr * e2 / (Nr * VT) * fac : 0) + Isr * (e2 - 1) * dfac;
        return Is * (e1 - 1) + Isr * (e2 - 1) * fac;
    }
    // the gate-source voltage below which the gate, fed from a source resistance rth, carries less than 1 nV's worth of
    // current (ig(v) rth < 1e-9): the test gateClamp() opens with, found once (to adjacent doubles) so it needs no exponential.
    // ig is negative below 0 V and rises with v above it.
    static double openBelow(double rth) {
        double lo = 0, hi = 1.0;
        for (int it = 0; it < 200; ++it) { const double m = 0.5 * (lo + hi); if (m <= lo || m >= hi) break; if (ig(m) * rth < 1e-9) lo = m; else hi = m; }
        return hi;   // the smallest double at which the test fails
    }
};

inline const J201::FacTable J201::facT{};

// drain voltage of a common-source stage (drain resistor Rd to Vdd) for a given gate-source voltage and source voltage
inline double drainVoltage(double vgs, double vs, double vdd, double rd) {
    double lo = vs, hi = vdd;
    for (int it = 0; it < 60; ++it) { const double m = 0.5 * (lo + hi); if (vdd - rd * J201::id(vgs, m - vs) > m) lo = m; else hi = m; }
    return 0.5 * (lo + hi);
}
// source voltage of a stage whose source resistor Rs is NOT bypassed (or of a source follower, rd = 0): vs = Rs * Id
inline void unbypassed(double vg, double vdd, double rd, double rs, double& vd, double& vs) {
    double lo = 0, hi = std::max(vg + 1.0, 0.0) + 1.0;   // vs is between 0 and just above the gate
    hi = std::max(hi, 1.0);
    for (int it = 0; it < 70; ++it) {
        const double m = 0.5 * (lo + hi), d = rd > 0 ? drainVoltage(vg - m, m, vdd, rd) : vdd;
        if (rs * J201::id(vg - m, d - m) > m) lo = m; else hi = m;
    }
    vs = 0.5 * (lo + hi); vd = rd > 0 ? drainVoltage(vg - vs, vs, vdd, rd) : vdd;
}

// ---------------------------------------------------------------- solvers
inline long& unconverged() { static long n = 0; return n; }   // solves that ran out of iterations (tests check this stays 0)
inline long* unconvergedBy() { static long n[4] = {}; return n; }   // 0 stage, 1 pair, 2 gate clamp, 3 other

// Newton for n <= 4 unknowns with a numeric Jacobian and limited voltage steps; returns the final residual norm
template <int n, class F> double newton(F&& f, double* x, const double* scale, int maxIt = 40, double tol = 1e-11, bool count = true) {
    double r[n], r2[n], Jm[n * n], nrm = 0;
    for (int it = 0; it < maxIt; ++it) {
        f(x, r); nrm = 0; for (int i = 0; i < n; ++i) nrm = std::max(nrm, std::abs(r[i]));
        if (nrm < tol) return nrm;
        for (int j = 0; j < n; ++j) { double y[n]; for (int k = 0; k < n; ++k) y[k] = x[k]; const double h = 1e-7 * scale[j]; y[j] += h; f(y, r2); for (int i = 0; i < n; ++i) Jm[i * n + j] = (r2[i] - r[i]) / h; }
        double a[n * (n + 1)];   // Gaussian elimination on [J | -r]
        for (int i = 0; i < n; ++i) { for (int j = 0; j < n; ++j) a[i * (n + 1) + j] = Jm[i * n + j]; a[i * (n + 1) + n] = -r[i]; }
        for (int k = 0; k < n; ++k) {
            int p = k; for (int i = k + 1; i < n; ++i) if (std::abs(a[i * (n + 1) + k]) > std::abs(a[p * (n + 1) + k])) p = i;
            if (p != k) for (int j = 0; j <= n; ++j) std::swap(a[k * (n + 1) + j], a[p * (n + 1) + j]);
            if (a[k * (n + 1) + k] == 0) return nrm;
            for (int i = k + 1; i < n; ++i) { const double q = a[i * (n + 1) + k] / a[k * (n + 1) + k]; for (int j = k; j <= n; ++j) a[i * (n + 1) + j] -= q * a[k * (n + 1) + j]; }
        }
        double dx[n]; for (int i = n - 1; i >= 0; --i) { double t = a[i * (n + 1) + n]; for (int j = i + 1; j < n; ++j) t -= a[i * (n + 1) + j] * dx[j]; dx[i] = t / a[i * (n + 1) + i]; }
        double lim = 1; for (int i = 0; i < n; ++i) { const double m = std::abs(dx[i]) / (2 * scale[i]); if (m > lim) lim = m; }
        for (int i = 0; i < n; ++i) x[i] += dx[i] / lim;
    }
    if (count) ++unconverged();
    f(x, r); nrm = 0; for (int i = 0; i < n; ++i) nrm = std::max(nrm, std::abs(r[i]));
    return nrm;
}

// J dx = -r by Gaussian elimination with partial pivoting (false if singular)
template <int n> inline bool gaussStep(const double* Jm, const double* r, double* dx) {
    double a[n * (n + 1)];
    for (int i = 0; i < n; ++i) { for (int j = 0; j < n; ++j) a[i * (n + 1) + j] = Jm[i * n + j]; a[i * (n + 1) + n] = -r[i]; }
    for (int k = 0; k < n; ++k) {
        int p = k; for (int i = k + 1; i < n; ++i) if (std::abs(a[i * (n + 1) + k]) > std::abs(a[p * (n + 1) + k])) p = i;
        if (p != k) for (int j = 0; j <= n; ++j) std::swap(a[k * (n + 1) + j], a[p * (n + 1) + j]);
        if (a[k * (n + 1) + k] == 0) return false;
        for (int i = k + 1; i < n; ++i) { const double q = a[i * (n + 1) + k] / a[k * (n + 1) + k]; for (int j = k; j <= n; ++j) a[i * (n + 1) + j] -= q * a[k * (n + 1) + j]; }
    }
    for (int i = n - 1; i >= 0; --i) { double t = a[i * (n + 1) + n]; for (int j = i + 1; j < n; ++j) t -= a[i * (n + 1) + j] * dx[j]; dx[i] = t / a[i * (n + 1) + i]; }
    return true;
}

// Accepting a Newton step without evaluating the residual after it. After a full (unlimited) step the residual of an equation
// id(v) - (linear terms) = 0 is exactly the Taylor remainder of id along the step dv (the linear parts cancel), and id's
// gradient is Lipschitz: the smooth J201's Hessian has a spectral norm of at most 3.26 Beta wherever vgs <= 0.5 V and
// 0 < vds <= 30 V (Rootstock's bound for the Parker-Skellern card with level 1's sharp knee, docs/techniques/smooth-jfet-cutoff.md;
// the measured card's knee, spread over volts, curves less; level 1's was
// (1 + sqrt 5) Beta = 3.24 Beta, in triode). Taken as |residual| <= 3.26 Beta |dv|^2 (twice the Taylor bound's margin), that is
// under 4.3e-16 A, inside the 1e-15 A that newton()'s tol = 1e-11 (on residuals scaled by 1e4) asks for, whenever
// |dv|^2 < 1e-13 V^2. jfetInBound is that region (a gate above 0.5 V conducts hard; the solves then check the residual). For a gate junction between -50 and 0 V, ig'' < 3e-9 A/V^2 (diffusion
// 1.7e-10, recombination 2.4e-9 with its fac term < 6, the fac derivatives 4e-11), so its remainder there is under 1e-21 A.
constexpr double kSmallStep2 = 1e-13;
constexpr double kHessBeta = 3.26;   // the bound above, in units of Beta
inline bool jfetInBound(double vgs, double vds) { return vds > 0 && vds <= 30 && vgs <= 0.5; }

// the same Newton with the exact Jacobian: fj(x, r, J) fills the residual and its Jacobian in one pass (one model evaluation a
// step instead of n + 1); the same step limit and the same stopping rule (residual norm under tol)
template <int n, class FJ> double newtonJ(FJ&& fj, double* x, const double* scale, int maxIt = 40, double tol = 1e-11) {
    double r[n], Jm[n * n], nrm = 0;
    for (int it = 0; it < maxIt; ++it) {
        fj(x, r, Jm); nrm = 0; for (int i = 0; i < n; ++i) nrm = std::max(nrm, std::abs(r[i]));
        if (nrm < tol) return nrm;
        double a[n * (n + 1)];
        for (int i = 0; i < n; ++i) { for (int j = 0; j < n; ++j) a[i * (n + 1) + j] = Jm[i * n + j]; a[i * (n + 1) + n] = -r[i]; }
        for (int k = 0; k < n; ++k) {
            int p = k; for (int i = k + 1; i < n; ++i) if (std::abs(a[i * (n + 1) + k]) > std::abs(a[p * (n + 1) + k])) p = i;
            if (p != k) for (int j = 0; j <= n; ++j) std::swap(a[k * (n + 1) + j], a[p * (n + 1) + j]);
            if (a[k * (n + 1) + k] == 0) return nrm;
            for (int i = k + 1; i < n; ++i) { const double q = a[i * (n + 1) + k] / a[k * (n + 1) + k]; for (int j = k; j <= n; ++j) a[i * (n + 1) + j] -= q * a[k * (n + 1) + j]; }
        }
        double dx[n]; for (int i = n - 1; i >= 0; --i) { double t = a[i * (n + 1) + n]; for (int j = i + 1; j < n; ++j) t -= a[i * (n + 1) + j] * dx[j]; dx[i] = t / a[i * (n + 1) + i]; }
        double lim = 1; for (int i = 0; i < n; ++i) { const double m = std::abs(dx[i]) / (2 * scale[i]); if (m > lim) lim = m; }
        for (int i = 0; i < n; ++i) x[i] += dx[i] / lim;
    }
    fj(x, r, Jm); nrm = 0; for (int i = 0; i < n; ++i) nrm = std::max(nrm, std::abs(r[i]));
    return nrm;
}

// bracketed Newton for a strictly monotone residual f on [lo, hi] (f(lo), f(hi) of opposite signs); x is the start
template <class F> inline double solve1(F&& f, double lo, double hi, double x, double tol, double h) {
    double flo = f(lo); const bool inc = flo < 0;   // increasing if f(lo) < 0
    if (flo != flo || x != x || lo != lo || hi != hi) return kNaN;   // (2.2.0: a NaN input or warm start stays NaN; see fin)
    x = std::clamp(x, lo, hi);
    for (int it = 0; it < 80; ++it) {
        const double fx = f(x);
        if (std::abs(fx) < 1e-16) return x;
        if ((fx < 0) == inc) lo = x; else hi = x;
        if (hi - lo < tol) return 0.5 * (lo + hi);
        const double d = (f(x + h) - fx) / h;
        double n = d != 0 ? x - fx / d : 0.5 * (lo + hi);
        if (!(n > lo && n < hi)) n = 0.5 * (lo + hi);
        if (std::abs(n - x) < tol) return n;
        x = n;
    }
    ++unconverged(); ++unconvergedBy()[3];
    return x;
}

// a string of diodes/LEDs (saturation current is, emission voltage nvt) in series with rt, from a source voc: the exact current
// (Lambert's W: x = voc + k - nvt W(z), k = rt is, ln z = ln(k/nvt) + (voc + k)/nvt). Asymmetric strings take (isUp, nvtUp) for
// positive voc and (isDn, nvtDn) for negative.
inline double lambertW(double lnz) {
    double w;
    if (lnz < -2) { const double z = std::exp(lnz); w = z * (1 - z); }
    else if (lnz < 1.5) w = 0.567 * std::exp(0.6 * lnz);
    else w = lnz - std::log(lnz);
    for (int it = 0; it < 5; ++it) w = std::max(w * (1 + lnz - std::log(w)) / (1 + w), 1e-300);
    return w;
}
// the same W, its iteration stopped once a step changes w by less than a few parts in 1e16 (the fixed five steps above
// only repeat it from there)
inline double lambertWc(double lnz) {
    double w;
    if (lnz < -2) { const double z = std::exp(lnz); w = z * (1 - z); }
    else if (lnz < 1.5) w = 0.567 * std::exp(0.6 * lnz);
    else w = lnz - std::log(lnz);
    for (int it = 0; it < 5; ++it) {
        const double nw = std::max(w * (1 + lnz - std::log(w)) / (1 + w), 1e-300);
        const bool done = std::abs(nw - w) <= 4e-16 * nw; w = nw; if (done) break;
    }
    return w;
}
// diodeString() for a fixed series resistance. The string's voltage x solves x + rt is (exp(x / nvt) - 1) = |voc|, convex and
// rising: Newton from the last call's x (signals move little between oversampled samples) converges from either side, and
// a step under 1e-8 V leaves an error under 1e-15 V (the next error is at most step^2 / (2 nvt), nvt >= 0.1 V here). If it has not converged in
// six steps (a jump from far away), the exact W solution takes over. Each step costs one exponential.
struct DiodeString {
    double rt = 1, isU = 0, nvtU = 1, isD = 0, nvtD = 1, kU = 0, kD = 0, lU = 0, lD = 0, xU = 0, xD = 0;
    void set(double r, double iu, double nu, double id_, double nd) {
        rt = r; isU = iu; nvtU = nu; isD = id_; nvtD = nd; kU = rt * isU; kD = rt * isD; lU = std::log(kU / nvtU); lD = std::log(kD / nvtD);
    }
    void reset() { xU = xD = 0; }
    inline double operator()(double voc) {
        const bool up = voc >= 0; const double is = up ? isU : isD, nvt = up ? nvtU : nvtD, av = std::abs(voc), k = up ? kU : kD;
        double& xl = up ? xU : xD; const double rn = 1 / nvt, kn = k * rn;
        double x = std::min(xl, av); bool ok = false;
        for (int it = 0; it < 6; ++it) {
            const double e = std::exp(x * rn), dx = -(x + k * (e - 1) - av) / (1 + kn * e);
            x = std::min(x + dx, av);
            if (std::abs(dx) < 1e-8) { ok = true; break; }
        }
        if (!ok) x = std::min(av + k - nvt * lambertWc((up ? lU : lD) + (av + k) / nvt), av);
        x = std::max(x, 0.0); xl = x;
        // the current from the loop equation itself: its absolute error is that of x (under 1e-15 V across rt)
        const double i = (av - x) / rt;
        return up ? i : -i;
    }
};
inline double diodeString(double voc, double rt, double isUp, double nvtUp, double isDn, double nvtDn) {
    const bool up = voc >= 0; const double is = up ? isUp : isDn, nvt = up ? nvtUp : nvtDn, av = std::abs(voc), k = rt * is;
    const double x = std::min(av + k - nvt * lambertW(std::log(k / nvt) + (av + k) / nvt), av);
    const double i = x / nvt < 30 ? is * std::expm1(x / nvt) : (av - x) / rt;
    return up ? i : -i;
}

// ---------------------------------------------------------------- gate conduction
// a gate fed from a Thevenin source (vth, rth): the J201 gate junction conducts once forward-biased against the source.
// Solve (vth - vg)/rth = Ig(vg - vs) by bracketed Newton (monotone; always converges).
inline double gateClamp(double vth, double rth, double vs) {
    if (!(fin(vth) && fin(vs))) return kNaN;
    if (J201::ig(vth - vs) * rth < 1e-9) return vth;
    // (vth - g)/rth - Ig(g - vs) falls as g rises
    return solve1([&](double g) { return (vth - g) / rth - J201::ig(g - vs); }, std::min(vth, vs) - 1, vth, std::min(vth, vs + 0.5), 1e-10, 1e-7);
}

// the same clamp with its opening test precomputed (vopen = J201::openBelow(rth)) and the exact slope in the solve
inline double gateClampFast(double vth, double rth, double vs, double vopen) {
    if (vth - vs < vopen) return vth;
    if (!(fin(vth) && fin(vs))) return kNaN;
    const double gr = 1 / rth;
    double lo = std::min(vth, vs) - 1, hi = vth, g = std::clamp(std::min(vth, vs + 0.5), lo, hi);
    for (int it = 0; it < 80; ++it) {   // (vth - g)/rth - Ig(g - vs) falls as g rises
        double di; const double fx = (vth - g) * gr - J201::igd(g - vs, di);
        if (std::abs(fx) < 1e-16) return g;
        if (fx > 0) lo = g; else hi = g;
        if (hi - lo < 1e-10) return 0.5 * (lo + hi);
        const double d = -gr - di;
        double nx = g - fx / d;
        if (!(nx > lo && nx < hi)) nx = 0.5 * (lo + hi);
        if (std::abs(nx - g) < 1e-10) return nx;
        g = nx;
    }
    ++unconverged(); ++unconvergedBy()[2];
    return g;
}

// ---------------------------------------------------------------- circuit blocks, solved exactly every sample
// Common-source J201 stage. Drain: Rd to Vdd, loaded by a linear network (its port current i = G vd - J). Source: Rs1 in series
// with (Rs2 || Cs) to ground (Cs = 0: Rs1 + Rs2 unbypassed). Both node voltages are linear in the drain current, so the
// stage reduces to one equation in Id, solved by bracketed Newton every sample.
struct CSStage {
    double Vdd = 18, Rd = 47e3, Rs1 = 0, Rs2 = 2200, Cs = 22e-6;
    double gc = 0, jc = 0, vc = 0;      // bypass capacitor companion (trapezoidal), its voltage
    double id = 0, vd = 0, vs = 0, vd0 = 0;
    void prepare(double fs) { gc = Cs > 0 ? 2 * Cs * fs : 0; settle(); constants(); }
    // small-signal input capacitance at the operating point (Miller): Cgs bootstrapped by an unbypassed source resistor,
    // Cgd multiplied by (1 + gain to the drain); rload: the AC load on the drain besides Rd (0 = none)
    double inputCapacitance(double rload = 0) const {
        // gm at the operating point (the gate at its DC rest, 0 V), from the channel model: the square law's 2 sqrt(Beta id) no
        // longer holds near cutoff
        const double gm = std::max(kJ201Channel.eval(-vs, vd - vs).gm, 1e-9), rdl = rload > 0 ? Rd * rload / (Rd + rload) : Rd;
        const double rsu = Cs > 0 ? Rs1 : Rs1 + Rs2, a = gm * rdl / (1 + gm * rsu), as = gm * rsu / (1 + gm * rsu);
        return J201::cj(J201::Cgs0, -vs) * (1 - as) + J201::cj(J201::Cgd0, -vd) * (1 + a);
    }
    void settle() {   // DC operating point (capacitor open, no load current)
        double lo = 0, hi = Vdd / Rd;
        for (int it = 0; it < 80; ++it) { const double m = 0.5 * (lo + hi), s = m * (Rs1 + Rs2), d = Vdd - Rd * m;
            if (J201::id(-s, d - s) > m) lo = m; else hi = m; }
        id = 0.5 * (lo + hi); vs = id * (Rs1 + Rs2); vd = Vdd - Rd * id; vd0 = vd; vc = id * Rs2; jc = -gc * vc - 0; jc = gc * vc + (id - vc / Rs2) * 0;
        jc = gc * vc;   // capacitor at rest: i_c = gc*v - jc = 0
    }
    // vg: gate voltage; G, J: the drain load's port (i = G vd - J). Returns the drain voltage.
    inline double poison() { id = vd = vs = vc = jc = kNaN; return kNaN; }
    inline double tick(double vg, double G, double J) {
        if (!(fin(vg) && fin(J) && fin(jc))) return poison();
        const double gr = 1 / Rs2, reff = Rs1 + 1 / (gr + gc), voff = jc / (gr + gc);
        const double gd = 1 / Rd + G, vdk = (Vdd / Rd + J) / gd;   // vd = vdk - Id/gd
        auto f = [&](double I) { const double s = reff * I + voff, d = vdk - I / gd; return J201::id(vg - s, d - s) - I; };
        double lo = 0, hi = std::max(Vdd / Rd + J, 1e-9) + 1e-6, I = std::clamp(id, lo, hi);
        for (int it = 0; it < 60; ++it) {
            const double fv = f(I); if (fv > 0) lo = I; else hi = I;
            const double h = 1e-9 + 1e-6 * I, df = (f(I + h) - fv) / h;
            double n = df != 0 ? I - fv / df : 0.5 * (lo + hi); if (!(n > lo && n < hi)) n = 0.5 * (lo + hi);
            if (std::abs(n - I) < 1e-13) { I = n; break; }
            I = n;
        }
        id = I; vs = reff * I + voff; vd = vdk - I / gd;
        return advance(I, gr);
    }
    // the same stage with the exact slope (one model evaluation a step instead of two) and its constants worked out once
    // (prepare() and settle() set them: grc = 1/Rs2 + gc)
    double grc = 1, rgc = 1, reffc = 0, gdc = 1, rgd = 1, pid = 0;
    void constants() { grc = 1 / Rs2 + gc; rgc = 1 / grc; reffc = Rs1 + rgc; gdc = 1 / Rd; rgd = Rd; pid = id; }
    inline double tickFast(double vg) {   // no drain load (G = J = 0)
        if (!(fin(vg) && fin(jc))) return poison();
        const double voff = jc * rgc, vdk = Vdd;   // vd = Vdd - Rd I
        // started from the last two samples' currents, extrapolated; the stopping rule (a step under 1e-13 A) is tick()'s
        double lo = 0, hi = Vdd / Rd + 1e-6, I = std::clamp(2 * id - pid, lo, hi); pid = id;
        for (int it = 0; it < 60; ++it) {
            const double s = reffc * I + voff, d = vdk - rgd * I; double gm, gds;
            const double fv = J201::idd(vg - s, d - s, gm, gds) - I; if (fv > 0) lo = I; else hi = I;
            const double df = -gm * reffc - gds * (rgd + reffc) - 1;
            double n = I - fv / df; const bool full = n > lo && n < hi; if (!full) n = 0.5 * (lo + hi);
            if (std::abs(n - I) < 1e-13) { I = n; break; }
            // a full step this small: the next one is under 3.26 Beta |dv|^2 / |f'| (|f'| >= 1; see kSmallStep2), here under 1e-16 A,
            // a thousandth of the 1e-13 A step that ends the loop, so stop at n
            const double dI = n - I, ns = reffc * n + voff;
            if (full && kHessBeta * J201::Beta * (reffc * reffc + (rgd + reffc) * (rgd + reffc)) * dI * dI < 1e-16
                && jfetInBound(vg - s, d - s) && jfetInBound(vg - ns, vdk - rgd * n - ns)) { I = n; break; }
            I = n;
        }
        id = I; vs = reffc * I + voff; vd = vdk - rgd * I;
        vc = (I + jc) * rgc;
        const double ic = gc * vc - jc; jc = gc * vc + ic;
        return vd;
    }
    inline double advance(double I, double gr) {
        // bypass node: vc = (I + jc)/(gr + gc); then advance the companion
        vc = (I + jc) / (gr + gc);
        const double ic = gc * vc - jc; jc = gc * vc + ic;
        return vd;
    }
};

// Source follower: drain at Vdd, Rs to ground, loaded by a network port. One equation in vs.
struct SourceFollower {
    double Vdd = 18, Rs = 10e3, vs = 0, vs0 = 0;
    void settle(double vgDC) { double lo = 0, hi = Vdd; for (int it = 0; it < 80; ++it) { const double m = 0.5 * (lo + hi); if (J201::id(vgDC - m, Vdd - m) > m / Rs) lo = m; else hi = m; } vs = vs0 = 0.5 * (lo + hi); }
    inline double tick(double vg, double G, double J) {
        if (!(fin(vg) && fin(J) && fin(vs))) return vs = kNaN;
        auto f = [&](double s) { return J201::id(vg - s, Vdd - s) - s / Rs - (G * s - J); };
        double lo = -1, hi = Vdd, s = std::clamp(vs, lo, hi);
        for (int it = 0; it < 60; ++it) {
            const double fv = f(s); if (fv > 0) lo = s; else hi = s;
            const double h = 1e-7, df = (f(s + h) - fv) / h;
            double n = df != 0 ? s - fv / df : 0.5 * (lo + hi); if (!(n > lo && n < hi)) n = 0.5 * (lo + hi);
            if (std::abs(n - s) < 1e-11) { s = n; break; }
            s = n;
        }
        vs = s; return s;
    }
};

// A gain stage DC-coupled into a source follower (the cathode-follower pair): the follower's gate IS the gain stage's drain,
// and that gate conducts once it rises above the follower's source, loading the drain. Unknowns: gain-stage current I,
// drain voltage vd, follower source vs; solved together by damped Newton (numeric Jacobian) every sample.
struct GainFollower {
    CSStage a;                     // the gain stage (its Rd, source network, Vdd)
    double Rf = 10e3;              // follower source resistor
    double vf = 0, vf0 = 0;        // follower source voltage
    void prepare(double fs) {
        a.prepare(fs);
        // DC: follower gate current is tiny at rest but solve the pair anyway
        double x[3] = {a.id, a.vd, 0}; { double lo = 0, hi = a.Vdd; for (int it = 0; it < 80; ++it) { const double m = 0.5 * (lo + hi); if (J201::id(a.vd - m, a.Vdd - m) > m / Rf) lo = m; else hi = m; } x[2] = 0.5 * (lo + hi); }
        vf = vf0 = x[2];
        pId = a.id; pVd = a.vd; pVf = vf;
    }
    inline double poison() { a.poison(); return vf = kNaN; }
    inline double tick(double vg, double G, double J) {
        if (!(fin(vg) && fin(J) && fin(a.jc) && fin(vf))) return poison();
        const double gr = 1 / a.Rs2, reff = a.Rs1 + 1 / (gr + a.gc), voff = a.jc / (gr + a.gc);
        double I = a.id, vd = a.vd, sf = vf;
        auto F = [&](const double* x, double* f) {
            const double vs = reff * x[0] + voff, ig = J201::ig(x[1] - x[2]);
            f[0] = (J201::id(vg - vs, x[1] - vs) - x[0]) * 1e4;
            f[1] = ((a.Vdd - x[1]) / a.Rd - x[0] - ig) * 1e4;
            f[2] = (J201::id(x[1] - x[2], a.Vdd - x[2]) + ig - x[2] / Rf - (G * x[2] - J)) * 1e4;
        };
        double x[3] = {I, vd, sf}; const double sc[3] = {1e-4, 1.0, 1.0};
        // (2.2) a root with the follower's source above its drain (the rail) is not the circuit's: the model's reverse-conduction
        // branch has one, and Newton from a hard-driven gate could land on it (the reference engine at Volume 8 / Master 10: the
        // follower at 28 V on a 24 V rail, the stage blocked). The physical solution has both nodes at or under the rail
        if (!(newton<3>(F, x, sc, 12, 1e-11, false) < 1e-11 && x[0] >= 0 && x[1] <= a.Vdd + 1e-6 && x[2] <= a.Vdd)) {
            // robust path: for a drain voltage, J3's current and the follower's source are each a monotone 1-D solve; the drain
            // node's KCL then falls as the drain voltage rises (both bracketed under the rail)
            double iL = I, sL = std::min(sf, a.Vdd);
            // (2.2) a drain at or under the source carries no forward current: I = 0 there. (Bracketed from -5 V, the current's
            // solve had no root below the source and ran to its 4 mA edge, which turned the drain's KCL the wrong way round and
            // sent the drain to the rail: the reference engine's 1 ppm convergence failures at Torn chime and everything on 10)
            auto Iof = [&](double v) { if (J201::id(vg - voff, v - voff) <= 0) return iL = 0.0; iL = solve1([&](double i) { const double vs = reff * i + voff; return J201::id(vg - vs, v - vs) - i; }, 0.0, 4e-3, iL, 1e-14, 1e-11); return iL; };
            auto Sof = [&](double v) { sL = solve1([&](double t) { return J201::id(v - t, a.Vdd - t) + J201::ig(v - t) - t / Rf - (G * t - J); }, -5.0, a.Vdd, sL, 1e-10, 1e-6); return sL; };
            x[1] = solve1([&](double v) { return (a.Vdd - v) / a.Rd - Iof(v) - J201::ig(v - Sof(v)); }, voff, a.Vdd, std::clamp(vd, voff, a.Vdd), 1e-10, 1e-6);
            x[0] = Iof(x[1]); x[2] = Sof(x[1]);
        }
        a.id = std::max(x[0], 0.0); a.vd = x[1]; vf = x[2]; a.vs = reff * a.id + voff;
        a.vc = (a.id + a.jc) / (gr + a.gc); const double ic = a.gc * a.vc - a.jc; a.jc = a.gc * a.vc + ic;
        return vf;
    }
    // the same equations solved by Newton with their exact Jacobian (one model evaluation a step instead of four), started
    // from the last two samples' solutions extrapolated, with no load on the follower (G = J = 0). Its stopping rule is
    // newton()'s (residuals under 1e-11, scaled by 1e4), met either by evaluating it or, after a full step small enough, by the
    // bound above (kSmallStep2). The robust path is tick()'s.
    inline double tickFast(double vg) {
        if (!(fin(vg) && fin(a.jc) && fin(vf))) return poison();
        const double reff = a.reffc, voff = a.jc * a.rgc, rRd = 1 / a.Rd, rRf = 1 / Rf;
        double x[3] = {2 * a.id - pId, 2 * a.vd - pVd, 2 * vf - pVf};
        pId = a.id; pVd = a.vd; pVf = vf;
        bool ok = false;
        for (int it = 0; it <= 12; ++it) {
            const double vs = reff * x[0] + voff, vgs1 = vg - vs, vds1 = x[1] - vs, vgs2 = x[1] - x[2], vds2 = a.Vdd - x[2];
            double gm1, gd1, gm2, gd2, dg, f[3], Jm[9];
            const double ig = J201::igd(vgs2, dg);
            const double i1 = J201::idd(vgs1, vds1, gm1, gd1), i2 = J201::idd(vgs2, vds2, gm2, gd2);
            f[0] = (i1 - x[0]) * 1e4;
            f[1] = ((a.Vdd - x[1]) * rRd - x[0] - ig) * 1e4;
            f[2] = (i2 + ig - x[2] * rRf) * 1e4;
            if (std::max(std::abs(f[0]), std::max(std::abs(f[1]), std::abs(f[2]))) < 1e-11) { ok = x[0] >= 0; break; }
            if (it == 12) break;
            Jm[0] = (-(gm1 + gd1) * reff - 1) * 1e4; Jm[1] = gd1 * 1e4; Jm[2] = 0;
            Jm[3] = -1e4; Jm[4] = (-rRd - dg) * 1e4; Jm[5] = dg * 1e4;
            Jm[6] = 0; Jm[7] = (gm2 + dg) * 1e4; Jm[8] = (-gm2 - gd2 - dg - rRf) * 1e4;
            // J is tridiagonal with a strictly negative diagonal that stays so through elimination (the off-diagonal products
            // only add negative terms): no pivoting needed
            double d[3];
            { const double w1 = Jm[3] / Jm[0], a1 = Jm[4] - w1 * Jm[1], r1 = -f[1] + w1 * f[0];
              const double w2 = Jm[7] / a1, a2 = Jm[8] - w2 * Jm[5], r2 = -f[2] - w2 * r1;
              d[2] = r2 / a2; d[1] = (r1 - Jm[5] * d[2]) / a1; d[0] = (-f[0] - Jm[1] * d[1]) / Jm[0]; }
            const double lim = std::max(1.0, std::max(std::abs(d[0]) * 0.5e4, std::max(std::abs(d[1]), std::abs(d[2])) * 0.5));
            for (int k = 0; k < 3; ++k) x[k] += d[k] / lim;
            if (lim == 1) {   // a full step: accept it without another evaluation if the bound guarantees the stopping rule
                const double dv0s = -reff * d[0], dv0d = d[1] - reff * d[0], dv2g = d[1] - d[2], dv2d = -d[2];
                const double nvs = reff * x[0] + voff, ng = x[1] - x[2];
                if (dv0s * dv0s + dv0d * dv0d < kSmallStep2 && dv2g * dv2g + dv2d * dv2d < kSmallStep2 && x[0] >= 0
                    && jfetInBound(vgs1, vds1) && jfetInBound(vg - nvs, x[1] - nvs) && jfetInBound(vgs2, vds2) && jfetInBound(ng, a.Vdd - x[2])
                    && vgs2 <= 0 && vgs2 >= -50 && ng <= 0 && ng >= -50) { ok = true; break; }
            }
        }
        if (ok) {
            a.id = std::max(x[0], 0.0); a.vd = x[1]; vf = x[2]; a.vs = reff * a.id + voff;
            a.vc = (a.id + a.jc) * a.rgc; const double ic = a.gc * a.vc - a.jc; a.jc = a.gc * a.vc + ic;
            return vf;
        }
        return tick(vg, 0, 0);
    }
    double pId = 0, pVd = 0, pVf = 0;   // the previous sample's solution, for tickFast's predictor
};

// A J201 common-source stage with any source network (driven by the source current, Network with rs = 0, inj = 0) and any
// drain load given as a current function load(vd). Unknowns: drain current I, drain voltage vd; solved by Newton every sample.
struct JStage {
    double Vdd = 18, Rd = 47e3, id = 0, vd = 0, vs = 0, vd0 = 0;
    Network<3> src;
    void build(double fs) { src.rs = 0; src.inj = 0; src.out = 0; src.build(fs); }
    double vsFor(double I) const { return src.injV(0) + src.Zi * I; }
    void settle() {   // DC: capacitors open, no drain load current
        double lo = 0, hi = Vdd / Rd;
        for (int it = 0; it < 70; ++it) { const double m = 0.5 * (lo + hi); src.initDC(0, m); const double sv = vsFor(m), d = Vdd - Rd * m;
            if (J201::id(-sv, d - sv) > m) lo = m; else hi = m; }
        id = 0.5 * (lo + hi); src.initDC(0, id); vs = vsFor(id); vd = vd0 = Vdd - Rd * id;
    }
    template <class L> inline double tick(double vg, L&& load) {
        if (!(fin(vg) && fin(id) && fin(vd) && fin(src.injV(0)))) { id = vs = kNaN; return vd = kNaN; }
        {   // fast path: Newton on (I, vd) from last sample's solution
            double x[2] = {id, vd}; const double sc[2] = {1e-4, 1.0};
            auto F = [&](const double* y, double* r) { const double sv = vsFor(y[0]); r[0] = (J201::id(vg - sv, y[1] - sv) - y[0]) * 1e4; r[1] = ((Vdd - y[1]) / Rd - y[0] - load(y[1])) * 1e4; };
            if (newton<2>(F, x, sc, 12, 1e-11, false) < 1e-11 && x[0] >= 0) { id = x[0]; vd = x[1]; vs = vsFor(id); src.process(0, id); return vd; }
        }
        // robust path: drain node for a given current: (Vdd - vd)/Rd - I - load(vd) falls as vd rises
        double vdLast = vd;
        auto vdOf = [&](double I) {
            vdLast = solve1([&](double v) { return (Vdd - v) / Rd - I - load(v); }, -60.0, Vdd + 60, vdLast, 1e-10, 1e-6);
            return vdLast;
        };
        // stage law: id(vg - vs(I), vd(I) - vs(I)) - I falls as I rises
        const double imax = std::max(4 * J201::Beta * J201::Vto * J201::Vto, Vdd / Rd) * 4 + 1e-3;
        const double I = solve1([&](double i) { const double sv = vsFor(i), d = vdOf(i); return J201::id(vg - sv, d - sv) - i; }, 0.0, imax, id, 1e-14, 1e-11);
        id = std::max(I, 0.0); vd = vdOf(id); vs = vsFor(id); src.process(0, id);
        return vd;
    }
};

// J201 long-tailed pair: both sources on a tail resistor to Vn, drains on Rd from Vp; drain 2 carries a load (port G, J).
// Unknowns: tail voltage, the two drain currents. Output: drain 2 (non-inverting from gate 1, inverting from gate 2).
struct LongTailPair {
    double Vp = 15, Vn = -15, Rd = 22e3, Rt = 30e3, vt = 0, i1 = 0, i2 = 0, d2 = 0, d20 = 0;
    void settle() {
        double x[3] = {-0.2, 2.5e-4, 2.5e-4}; const double sc[3] = {1.0, 1e-4, 1e-4};
        auto F = [&](const double* y, double* r) { const double d1 = Vp - Rd * y[1], dd = Vp - Rd * y[2];
            r[0] = (J201::id(-y[0], d1 - y[0]) - y[1]) * 1e4; r[1] = (J201::id(-y[0], dd - y[0]) - y[2]) * 1e4; r[2] = (y[1] + y[2] - (y[0] - Vn) / Rt) * 1e4; };
        newton<3>(F, x, sc, 200); vt = x[0]; i1 = x[1]; i2 = x[2]; d2 = d20 = Vp - Rd * i2;
    }
    inline double tick(double g1, double g2, double G, double J) {
        if (!(fin(g1) && fin(g2) && fin(J) && fin(vt))) { vt = i1 = i2 = kNaN; return d2 = kNaN; }
        const double gd = 1 / Rd + G, imax = 4e-3;
        {   // fast path
            double x[3] = {vt, i1, i2}; const double sc[3] = {1.0, 1e-4, 1e-4};
            auto F = [&](const double* y, double* r) { const double d1 = Vp - Rd * y[1], dd = (Vp / Rd + J - y[2]) / gd;
                r[0] = (J201::id(g1 - y[0], d1 - y[0]) - y[1]) * 1e4; r[1] = (J201::id(g2 - y[0], dd - y[0]) - y[2]) * 1e4; r[2] = (y[1] + y[2] - (y[0] - Vn) / Rt) * 1e4; };
            if (newton<3>(F, x, sc, 12, 1e-11, false) < 1e-11 && x[1] >= 0 && x[2] >= 0) { vt = x[0]; i1 = x[1]; i2 = x[2]; d2 = (Vp / Rd + J - i2) / gd; return d2; }
        }
        // each side's current for a given tail voltage (monotone in the current), then the tail (monotone in vt)
        auto I1 = [&](double t) { i1 = solve1([&](double i) { return J201::id(g1 - t, Vp - Rd * i - t) - i; }, 0.0, imax, i1, 1e-14, 1e-11); return i1; };
        auto I2 = [&](double t) { i2 = solve1([&](double i) { const double dd = (Vp / Rd + J - i) / gd; return J201::id(g2 - t, dd - t) - i; }, 0.0, imax, i2, 1e-14, 1e-11); return i2; };
        vt = solve1([&](double t) { return I1(t) + I2(t) - (t - Vn) / Rt; }, Vn, Vp, vt, 1e-10, 1e-6);
        I1(vt); I2(vt); d2 = (Vp / Rd + J - i2) / gd;
        return d2;
    }
};

} // namespace jk
