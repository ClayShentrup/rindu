// JfetKit: the vendor J201 model (onsemi/Fairchild, the same .model ngspice runs: hardware/spice/j201.lib) and the circuit
// blocks the UH-20 and Rindu are built from (shared with ClayShentrup/unterholz-uh20), each solved from that model. Signals are in volts. SPDX-License-Identifier: AGPL-3.0-or-later
#pragma once
#include <cmath>
#include <vector>
#include <algorithm>
#include <limits>
// the J201's channel: Rootstock's Parker-Skellern model (ngspice JFET level 2, the smooth-cutoff card j201::kSmooth)
#include "~/rindu-222/extern/rootstock/include/rootstock/dsp/jfet.h"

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


// kT/q at ngspice's default temperature, 27 C = 300.15 K (k/q = 8.6173303e-5 V/K), the temperature the netlists run at: the
// J201's gate junctions, the power stage's limiter and the Clip LEDs. (2.2 fidelity, item 2) Until then 0.025852, kT/q at 300 K:
// every junction in the engine ran 0.05% steeper than ngspice's (the limiter's knee 0.05% low; a gate's conduction 0.05% early)
constexpr double VT = 0.0258649170;

// (2.2 fidelity, item 4) THE J201'S FAST PATH, Rindu's own copy. Rootstock's FastParkerSkellern (extern/rootstock, read-only here)
// tabulates the Parker-Skellern knee h(a), a = Vds/Vsat, every 1/4 from a = 4 to a = 46 and sets h = 1 (with zero slope) past it:
// a truncation of up to 5e-7 of the current and a C1 join that a stage near saturation reads as harmonics (the UH-20's fid05: 30 dB
// over the true ones at a clean speaker). This is the same device with the knee run on to a = infinity: from a = 4 it is tabulated
// in t = 1 / (sqrt(1 + Z) a) over (0, 1/(4 sqrt(1 + Z))] in 64 cells, where h = 2 / (sqrt((1+t)^2 + Z t^2) + sqrt((1-t)^2 + Z t^2))
// is smooth and exactly 1 at t = 0 (within 4e-12 for the measured knee), and the u table's cells are 1/16 (were 1/8: their error,
// periodic in the cell, 6.4e-7 of S, is now 4e-8). The equivalent of Rootstock 4f500b1 (branch fid05-jfet-tables), written here.
// Everything else (the card, the u table's construction, gm and gds as the exact slopes of what is computed) is Rootstock's.
template <class Card>
class FastPS {
public:
    static constexpr double kBeta = Card::beta, kVto = Card::vto, kLambda = Card::lambda, kVst = Card::vst, kZ = Card::z;
    static constexpr double kInvVst = 1 / Card::vst, kK = Card::xi * (Card::vbi - Card::vto), kInvK = 1 / kK;
    static_assert(Card::z > 0, "the fast knee needs Z > 0");
    FastPS() {
        rootBeta_ = std::sqrt(kBeta); invRootBetaK_ = 1 / (rootBeta_ * kK);
        auto knot = [&](double u, double& S, double& dS, double& q, double& dq) {   // S and q = 1/sp with exact slopes (d/du)
            double sp, sg; rootstock::dsp::jfet_detail::softplusAndLogistic(u, sp, sg);
            const double g = kVst * sp, dg = kVst * sg, r = g * kInvK, P = (1 + 2 * r) / ((1 + r) * (1 + r));
            const double dPdr = -2 * r / ((1 + r) * (1 + r) * (1 + r)), rootP = std::sqrt(P);
            S = rootBeta_ * rootP * g; dS = rootBeta_ * (rootP * dg + g * 0.5 / rootP * dPdr * dg * kInvK);
            q = 1 / sp; dq = -sg / (sp * sp);
        };
        double S0, dS0, q0, dq0; knot(kU0, S0, dS0, q0, dq0); sTail_ = S0;
        for (int k = 0; k < kCells; ++k) {
            const double ua = kU0 + double(k) / kSteps, h = 1.0 / kSteps; double S1, dS1, q1, dq1; knot(ua + h, S1, dS1, q1, dq1);
            hermite(S0, dS0 * h, S1, dS1 * h, cells_[k]); hermite(q0, dq0 * h, q1, dq1 * h, cells_[k] + 4);
            S0 = S1; dS0 = dS1; q0 = q1; dq0 = dq1;
        }
        const double c = std::sqrt(1 + kZ);
        auto hk = [&](double a, double& d) {
            const double x = c * a, p = std::sqrt((x + 1) * (x + 1) + kZ), m = std::sqrt((x - 1) * (x - 1) + kZ);
            d = 0.5 * c * ((x + 1) / p - (x - 1) / m); return 2 * x / (p + m);
        };
        for (int k = 0; k < kFine; ++k) {   // a in [0, 4], every 1/64
            const double a0 = double(k) / kFineSteps, st = 1 / kFineSteps; double d0, d1; const double y0 = hk(a0, d0), y1 = hk(a0 + st, d1);
            hermite(y0, d0 * st, y1, d1 * st, fine_[k]);
        }
        c_ = c; tScale_ = kTail * c * kA1;   // the tail in t = 1 / (c a): cells per unit t, t over (0, 1/(c a1)]
        auto ht = [&](double t, double& d) {
            const double P = std::sqrt((1 + t) * (1 + t) + kZ * t * t), M = std::sqrt((1 - t) * (1 - t) + kZ * t * t), s = P + M;
            d = -2 / (s * s) * (((1 + t) + kZ * t) / P + (kZ * t - (1 - t)) / M); return 2 / s;
        };
        for (int k = 0; k < kTail; ++k) {
            const double t0 = double(k) / tScale_, t1 = double(k + 1) / tScale_, w = 1 / tScale_; double d0, d1; const double y0 = ht(t0, d0), y1 = ht(t1, d1);
            hermite(y0, d0 * w, y1, d1 * w, tail_[k]);
        }
    }
    double id(double vgs, double vds) const noexcept { return eval(vgs, vds).id; }
    rootstock::dsp::JfetEval eval(double vgs, double vds) const noexcept {
        if (vds >= 0) return forward(vgs, vds);
        const rootstock::dsp::JfetEval f = forward(vgs - vds, -vds);
        return {-f.id, -f.gm, f.gm + f.gds};
    }
private:
    static constexpr int kSteps = 16, kCells = 1280, kFine = 256, kTail = 64;
    static constexpr double kU0 = -40, kFineSteps = 64, kA1 = 4;
    static void hermite(double y0, double m0, double y1, double m1, double* c) { c[0] = y0; c[1] = m0; c[2] = 3 * (y1 - y0) - 2 * m0 - m1; c[3] = 2 * (y0 - y1) + m0 + m1; }
    inline void knee(double a, double& h, double& dh) const noexcept {   // h(a) and dh/da for any a >= 0
        if (a < kA1) {
            const double t = a * kFineSteps, fl = std::floor(t), f = t - fl, f2 = f * f; const double* c = fine_[(int)fl];
            h = (c[0] + c[1] * f) + f2 * (c[2] + c[3] * f); dh = ((c[1] + 2 * c[2] * f) + 3 * c[3] * f2) * kFineSteps; return;
        }
        const double t = 1 / (c_ * a), s = t * tScale_, fl = std::floor(s); int i = (int)fl; if (i >= kTail) i = kTail - 1;
        const double f = s - i, f2 = f * f; const double* c = tail_[i];
        h = (c[0] + c[1] * f) + f2 * (c[2] + c[3] * f);
        dh = -((c[1] + 2 * c[2] * f) + 3 * c[3] * f2) * tScale_ * c_ * t * t;   // dh/dt dt/da, dt/da = -c t^2
    }
    rootstock::dsp::JfetEval forward(double vgs, double vds) const noexcept {
        constexpr double kT = kInvVst * kSteps, kT0 = (-kVto * kInvVst - kU0) * kSteps;
        const double t = vgs * kT + kT0, l = 1 + kLambda * vds; double S, dS, q, dq;
        if (t >= 0 && t < kCells) {
            const double fl = std::floor(t), f = t - fl, f2 = f * f; const double* c = cells_[(int)fl];
            S = (c[0] + c[1] * f) + f2 * (c[2] + c[3] * f); dS = ((c[1] + 2 * c[2] * f) + 3 * c[3] * f2) * kSteps;
            q = (c[4] + c[5] * f) + f2 * (c[6] + c[7] * f); dq = ((c[5] + 2 * c[6] * f) + 3 * c[7] * f2) * kSteps;
        } else if (t >= kCells) {   // u >= 40: the exact forms
            const double u = (vgs - kVto) * kInvVst, g = kVst * u, r = g * kInvK, P = (1 + 2 * r) / ((1 + r) * (1 + r));
            const double rootP = std::sqrt(P), dPdr = -2 * r / ((1 + r) * (1 + r) * (1 + r));
            S = rootBeta_ * rootP * g; dS = rootBeta_ * kVst * (rootP + g * 0.5 / rootP * dPdr * kInvK); q = 1 / u; dq = -q * q;
        } else {   // u < -40 (Id < 1e-40 A): a C1 quadratic to zero over two units of u
            const double w = t * (1.0 / kSteps) + 2; if (w <= 0) return {0, 0, 0};
            const double s = 0.25 * sTail_ * w * w, ds = 0.5 * sTail_ * w, i0 = s * s;
            return {i0 * l, l * 2 * s * ds * kInvVst, kLambda * i0};
        }
        const double is = q * kInvVst + kInvK, a = vds * is, S2 = S * S; double h, dh; knee(a, h, dh);
        const double r = S * invRootBetaK_, w = 1 - 2 * r + 4 * r * r, wr = -2 + 8 * r, e = 1 - h;
        const double H = h * (1 + e * w), Hh = 1 + w * (e - h), Hr = h * e * wr, i0 = S2 * H;
        const double Sv = dS * kInvVst, hv = dh * vds * dq * (kInvVst * kInvVst);
        const double dI0 = 2 * S * Sv * H + S2 * (Hh * hv + Hr * Sv * invRootBetaK_);
        return {i0 * l, l * dI0, l * S2 * Hh * dh * is + kLambda * i0};
    }
    alignas(64) double cells_[kCells][8]; double fine_[kFine][4], tail_[kTail][4];
    double rootBeta_ = 0, invRootBetaK_ = 0, sTail_ = 0, c_ = 1, tScale_ = 1;
};

// The J201. Its channel (2.2): Rootstock's Parker-Skellern model with the measured-knee card (rootstock::dsp::j201::kMeasured,
// ngspice NJF level 2: hardware/spice/j201_ps.lib, J201MX): the vendor level-1 card's Beta, Vto and Lambda, so the bias points
// and small-signal gains are level 1's, but its current turns off smoothly below Vto, at 60 mV a decade, as a real JFET does
// (level 1's square law stopped dead at Vto, its curvature jumping from 2 Beta to 0: harmonics falling only as 1/k^3, which
// folded back audibly at the hottest settings), and its triode knee is the J201's own (Z = 8, fitted to the Vishay datasheet's
// measured output curves: 92% of saturation at Vds = Vgt, where level 1's knee was a corner). Its gate junction is the vendor card's,
// unchanged (diffusion + recombination, the depletion capacitances), at 27 C (VT).
// The exact model is the reference (rootstock::dsp::ParkerSkellern, matched to ngspice); the engine runs the fast path above
// (FastPS: tables built exactly once, about 92 kB), as one shared instance outside every engine object (the browser player
// copies engines).
inline const rootstock::dsp::ParkerSkellern kJ201Channel{rootstock::dsp::j201::kMeasured};
inline const FastPS<rootstock::dsp::j201::Measured> kJ201Fast{};
struct J201 {
    static constexpr double Beta = 1.304e-3, Vto = -0.5961, Lambda = 2.8e-3, Is = 114.5e-15, N = 1, Isr = 1.091e-12, Nr = 2, M = 0.3876, Pb = 0.5;
    // (2.2 fidelity, item 2) THE CARD'S OHMIC RESISTANCES. j201_ps.lib's J201MX (the netlist's J201, as the vendor card) has
    // Rd = Rs = 1 ohm in series with the channel (Rd d di 1, Rs s si 1). chId / chIdd are the channel at its intrinsic nodes; id /
    // idd take the TERMINALS' voltages: I = chId(vgs - RS I, vds - (RD + RS) I), one Newton step from the channel's current at the
    // terminals (the step contracts by gm RS + gds (RD + RS), about 1e-3, and the residual's curvature in I is the channel's times
    // RS^2: the step leaves under 1e-16 A), with the terminal slopes gm / (1 + gm RS + gds (RD + RS)) and gds / (the same). The
    // per-sample pair solver (Rindu.h JPair) folds RS and RD into its own source and drain resistances instead (exact, at no
    // cost); every other caller (the stages' tables, operating points, the exact solves) reads these. The gate junctions stay
    // referred to the terminals except where a solver says otherwise (RS times a gate's microamps). Until then the channel took
    // the terminals' voltages (the UH-20's stages ran 0.02-0.09 % over ngspice's gain without them)
    static constexpr double RD = 1.0, RS = 1.0, RDS = RD + RS;
    static inline double chId(double vgs, double vds) { return kJ201Fast.id(vgs, vds); }
    static inline double chIdd(double vgs, double vds, double& gm, double& gds) {
        const rootstock::dsp::JfetEval e = kJ201Fast.eval(vgs, vds); gm = e.gm; gds = e.gds; return e.id;
    }
    // drain current at the terminals (both signs of vds, as SPICE: the drain and source swap below 0), with its partial
    // derivatives (gm = d id / d vgs, gds = d id / d vds), for Newton
    static inline double idd(double vgs, double vds, double& gm, double& gds) {
        double g0, d0; const double i0 = chIdd(vgs, vds, g0, d0);
        double g1, d1; const double i1 = chIdd(vgs - RS * i0, vds - RDS * i0, g1, d1);
        const double k = 1 / (1 + RS * g1 + RDS * d1);
        gm = g1 * k; gds = d1 * k; return i0 + (i1 - i0) * k;
    }
    static inline double id(double vgs, double vds) { double gm, gds; return idd(vgs, vds, gm, gds); }
    static constexpr double Cgd0 = 4.06e-12, Cgs0 = 3.002e-12, Fc = 0.5;
    // junction depletion capacitance at reverse bias v (SPICE form, linear above Fc*Pb)
    static double cj(double c0, double v) {
        if (v < Fc * Pb) return c0 / std::pow(1 - v / Pb, M);
        const double f2 = std::pow(1 - Fc, 1 + M), f3 = 1 - Fc * (1 + M);
        return c0 / f2 * (f3 + M * v / Pb);
    }
    // gate-junction current (gate to source), diffusion + recombination terms as in SPICE
    // (2.2 fidelity, item 2) the junction factor runs on past Pb, as ngspice's diode has it (measured: ngspice-47's J201XGS at
    // 0.6 V is 1.3594049e-3 A, the factor held at 0.99 Pb gave 2.2e-8 A less); until then it was held from 0.99 Pb up
    static double ig(double v) {
        const double diff = Is * (std::exp(std::min(v / (N * VT), 80.0)) - 1);
        const double fac = std::pow((1 - v / Pb) * (1 - v / Pb) + 0.005, M / 2);
        return diff + Isr * (std::exp(std::min(v / (Nr * VT), 80.0)) - 1) * fac;
    }
    // the same gate current with its exact derivative; one exponential (N = 1 and Nr = 2: the diffusion term's exponential is
    // the square of the recombination term's) and one power
    // the recombination term's junction factor fac(v) = ((1 - v/Pb)^2 + 0.005)^(M/2) and its slope, exact
    static inline double facExact(double v, double& dfac) {
        const double t = 1 - v / Pb, q = t * t + 0.005;
        const double fac = std::pow(q, M / 2); dfac = -fac * M * t / (Pb * q); return fac;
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
// (2026-12-16) gate clamps that took more than 20 Newton steps (a slow descent from the junction's exponential: tests check this stays 0)
inline long& slowGateSolves() { static long n = 0; return n; }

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
        // (2026-12-16, from UH-20's 15ed38d) a Newton step under tol is converged even when it lands on the bracket's edge: x has
        // just become that edge, and the strict test below sent the converged root to the bracket's middle, so the search began
        // again (UH-20's power pair: 80 iterations, unconverged). Kept, clamped into the bracket
        if (d != 0 && std::abs(n - x) < tol) return std::clamp(n, lo, hi);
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
// (2026-12-16, from UH-20's 15ed38d) an upper bound on the clamped gate: above 0 V, Ig >= Is (e^(v / N VT) - 1) (the recombination
// term is positive there), and where that reaches (vth - vs) / rth >= (vth - g) / rth the residual below is <= 0. The bracket's top
// is this bound instead of vth, so a solve that starts high starts at most a little above the root rather than volts into the
// junction's exponential (vth itself when the source sits at or above it)
inline double gateHi(double vth, double rth, double vs) {
    if (!(vth > vs)) return vth;
    return std::min(vth, vs + J201::N * VT * std::min(std::log1p((vth - vs) / (rth * J201::Is)), 80.0));
}
inline double gateClamp(double vth, double rth, double vs) {
    if (!(fin(vth) && fin(vs))) return kNaN;
    if (J201::ig(vth - vs) * rth < 1e-9) return vth;
    // (vth - g)/rth - Ig(g - vs) falls as g rises
    const double hi = gateHi(vth, rth, vs);
    return solve1([&](double g) { return (vth - g) / rth - J201::ig(g - vs); }, std::min(vth, vs) - 1, hi, std::min(hi, vs + 0.5), 1e-10, 1e-7);
}

// the same clamp with its opening test precomputed (vopen = J201::openBelow(rth)) and the exact slope in the solve
inline double gateClampFast(double vth, double rth, double vs, double vopen) {
    if (vth - vs < vopen) return vth;
    if (!(fin(vth) && fin(vs))) return kNaN;
    const double gr = 1 / rth;
    // (2026-12-16, from UH-20's 15ed38d) the bracket's top is gateHi's bound (see gateClamp), not vth
    double lo = std::min(vth, vs) - 1, hi = gateHi(vth, rth, vs), g = std::clamp(std::min(hi, vs + 0.5), lo, hi);
    for (int it = 0; it < 80; ++it) {   // (vth - g)/rth - Ig(g - vs) falls as g rises
        if (it == 20) ++slowGateSolves();
        double di; const double fx = (vth - g) * gr - J201::igd(g - vs, di);
        if (std::abs(fx) < 1e-16) return g;
        if (fx > 0) lo = g; else hi = g;
        if (hi - lo < 1e-10) return 0.5 * (lo + hi);
        const double d = -gr - di;
        double nx = g - fx / d;
        // (2026-12-16) SPICE's junction limiting (pnjlim): from the shallow side Newton throws the junction past the root into the
        // exponential, and from there it comes back one N VT a step (the fuzz gate overdriven by 8 V: 20-26 steps). A forward step
        // past 2 N VT is taken as the logarithm of its ratio instead
        if (const double nvt = J201::N * VT, vj = g - vs; nx - g > 2 * nvt && nx - vs > 0.6) nx = vj > 0 ? g + nvt * std::log(1 + (nx - g) / nvt) : vs + nvt * std::log((nx - vs) / nvt);
        // a converged step is kept even on the bracket's edge (as solve1)
        if (std::abs(nx - g) < 1e-10) return std::clamp(nx, lo, hi);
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
    // (2.2, Rindu's V1: no DC through Glass's rheostat) a second source network, used when R0 > 0 (Rs1 is then unused): the source
    // to the bypassed node (Rs2 || Cs) through R0, which carries the DC; and from the source a branch Rp in series with Cx to a fixed
    // node Vx (the source's resting voltage, an AC ground: hardware/README.md step 1). Rp carries no DC; at audio the source sees
    // R0 || Rp. Still linear in the stage's current: vs = reffc I + voff(), with the two capacitors' companions as state
    double R0 = 0, Rp = 1e9, Cx = 0, Vx = 0, gx = 0, jx = 0, vxc = 0;   // (vxc: Cx's voltage)
    double na1 = 0, nd1 = 0, na2 = 0, nd2 = 0, nc1 = 0, nc2 = 0;   // the network's coefficients (constants())
    void prepare(double fs) { gc = Cs > 0 ? 2 * Cs * fs : 0; gx = Cx > 0 ? 2 * Cx * fs : 0; settle(); constants(); }
    // the source's Thevenin offset from the capacitors' state (vs = reffc I + voffNow())
    inline double voffNow() const { return R0 > 0 ? nc1 * jc + nc2 * (gx * Vx + jx) : jc * rgc; }
    // after the current I is known: the source, the bypassed node and the branch's node, and both companions advanced
    inline void advanceNet(double I) {
        if (R0 > 0) {
            const double s = reffc * I + voffNow(), sb = na1 * s + jc * nd1, sx = na2 * s + (gx * Vx + jx) * nd2;
            vc = sb; const double ic = gc * vc - jc; jc = gc * vc + ic;
            vxc = sx - Vx; const double ix = gx * vxc - jx; jx = gx * vxc + ix;
        } else { vc = (I + jc) * rgc; const double ic = gc * vc - jc; jc = gc * vc + ic; }
    }
    // small-signal input capacitance at the operating point (Miller): Cgs bootstrapped by an unbypassed source resistor,
    // Cgd multiplied by (1 + gain to the drain); rload: the AC load on the drain besides Rd (0 = none)
    double inputCapacitance(double rload = 0, double vg = 0) const {   // vg: the gate's DC rest (0, or a bias at the pad's ground leg)
        // gm at the operating point (the gate at its DC rest, 0 V), from the channel model: the square law's 2 sqrt(Beta id) no
        // longer holds near cutoff
        double gm0, gds0; J201::idd(vg - vs, vd - vs, gm0, gds0); const double gm = std::max(gm0, 1e-9), rdl = rload > 0 ? Rd * rload / (Rd + rload) : Rd;
        const double rsu = R0 > 0 ? R0 * Rp / (R0 + Rp) : Cs > 0 ? Rs1 : Rs1 + Rs2, a = gm * rdl / (1 + gm * rsu), as = gm * rsu / (1 + gm * rsu);
        return J201::cj(J201::Cgs0, vg - vs) * (1 - as) + J201::cj(J201::Cgd0, vg - vd) * (1 + a);
    }
    void settle() {   // DC operating point (capacitor open, no load current)
        double lo = 0, hi = Vdd / Rd;
        for (int it = 0; it < 80; ++it) { const double m = 0.5 * (lo + hi), s = m * (R0 > 0 ? R0 + Rs2 : Rs1 + Rs2), d = Vdd - Rd * m;
            if (J201::id(-s, d - s) > m) lo = m; else hi = m; }
        id = 0.5 * (lo + hi); vs = id * (Rs1 + Rs2); vd = Vdd - Rd * id; vd0 = vd; vc = id * Rs2; jc = -gc * vc - 0; jc = gc * vc + (id - vc / Rs2) * 0;
        jc = gc * vc;   // capacitor at rest: i_c = gc*v - jc = 0
        if (R0 > 0) atRest(id);
    }
    // (the R0 network) the stage at rest at current i, whatever its gate: both capacitors at rest
    void atRest(double i) { id = i; vs = i * (R0 + Rs2); vd = Vdd - Rd * i; vd0 = vd; vc = i * Rs2; jc = gc * vc; vxc = vs - Vx; jx = gx * vxc; }
    // vg: gate voltage; G, J: the drain load's port (i = G vd - J). Returns the drain voltage.
    inline double poison() { id = vd = vs = vc = jc = kNaN; if (R0 > 0) jx = kNaN; return kNaN; }
    inline double tick(double vg, double G, double J) {
        if (!(fin(vg) && fin(J) && fin(jc) && fin(jx))) return poison();
        const double gr = 1 / Rs2, reff = R0 > 0 ? reffc : Rs1 + 1 / (gr + gc), voff = R0 > 0 ? voffNow() : jc / (gr + gc);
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
        if (R0 > 0) { advanceNet(I); return vd; }
        return advance(I, gr);
    }
    // the same stage with the exact slope (one model evaluation a step instead of two) and its constants worked out once
    // (prepare() and settle() set them: grc = 1/Rs2 + gc)
    double grc = 1, rgc = 1, reffc = 0, gdc = 1, rgd = 1, pid = 0;
    void constants() {
        grc = 1 / Rs2 + gc; rgc = 1 / grc; reffc = Rs1 + rgc; gdc = 1 / Rd; rgd = Rd; pid = id;
        if (R0 > 0) {   // KCL at the bypassed node and the branch's node, each linear in the source: sb = na1 s + jc nd1, sx = na2 s + (gx Vx + jx) nd2
            const double g0 = 1 / R0, gp = 1 / std::max(Rp, 1e-3); nd1 = 1 / (g0 + 1 / Rs2 + gc); na1 = g0 * nd1; nd2 = 1 / (gp + gx); na2 = gp * nd2;
            const double G = (1 - na1) * g0 + (1 - na2) * gp; reffc = 1 / G; nc1 = nd1 * g0 / G; nc2 = nd2 * gp / G;
        }
    }
    inline double tickFast(double vg) {   // no drain load (G = J = 0)
        if (!(fin(vg) && fin(jc) && fin(jx))) return poison();
        const double voff = voffNow(), vdk = Vdd;   // vd = Vdd - Rd I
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
        advanceNet(I);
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
    double Cd = 0, Gd = 0, Jd = 0;   // study: a capacitor from the drain to ground (F), its companion model
    CSStage a;                     // the gain stage (its Rd, source network, Vdd)
    double Rf = 10e3;              // follower source resistor
    double Vr = 0;                 // (2.2 fidelity) where Rf returns (0: ground; a Thevenin return when the follower drives an AC load)
    double vf = 0, vf0 = 0;        // follower source voltage
    void prepare(double fs) {
        a.prepare(fs);
        // DC: follower gate current is tiny at rest but solve the pair anyway
        double x[3] = {a.id, a.vd, 0}; { double lo = 0, hi = a.Vdd; for (int it = 0; it < 80; ++it) { const double m = 0.5 * (lo + hi); if (J201::id(a.vd - m, a.Vdd - m) > (m - Vr) / Rf) lo = m; else hi = m; } x[2] = 0.5 * (lo + hi); }
        vf = vf0 = x[2]; Gd = Cd * fs; Jd = Gd * a.vd;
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
            f[1] = ((a.Vdd - x[1]) / a.Rd - x[0] - ig - (Gd * x[1] - Jd)) * 1e4;
            f[2] = (J201::id(x[1] - x[2], a.Vdd - x[2]) + ig - (x[2] - Vr) / Rf - (G * x[2] - J)) * 1e4;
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
            auto Sof = [&](double v) { sL = solve1([&](double t) { return J201::id(v - t, a.Vdd - t) + J201::ig(v - t) - (t - Vr) / Rf - (G * t - J); }, -5.0, a.Vdd, sL, 1e-10, 1e-6); return sL; };
            x[1] = solve1([&](double v) { return (a.Vdd - v) / a.Rd - Iof(v) - J201::ig(v - Sof(v)) - (Gd * v - Jd); }, voff, a.Vdd, std::clamp(vd, voff, a.Vdd), 1e-10, 1e-6);
            x[0] = Iof(x[1]); x[2] = Sof(x[1]);
        }
        a.id = std::max(x[0], 0.0); a.vd = x[1]; vf = x[2]; a.vs = reff * a.id + voff; Jd = Gd * a.vd;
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
            f[2] = (i2 + ig - (x[2] - Vr) * rRf) * 1e4;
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

} // namespace jk
