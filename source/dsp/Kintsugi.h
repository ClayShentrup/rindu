// Kintsugi — three clean amps (after the Vox AC30 Top Boost, Roland JC-120 and Orange AD30 clean circuits),
// each modelled from its circuit, plus the JC-120's BBD chorus, two delays and a long hall.
// Signals are in volts. Tubes: Koren 12AX7 (normankoren.com), Duncan Munro's datasheet EL84/6BQ5 (duncanamps.com).
// Header-only C++20, no dependencies.
#pragma once
#include <cmath>
#include <vector>
#include <array>
#include <algorithm>

namespace kin {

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

// ---------------------------------------------------------------- tubes
struct Koren12AX7 {
    static constexpr double MU = 100, EX = 1.4, KG1 = 1060, KP = 600, KVB = 300;
    static double ip(double vgk, double vpk) {   // plate current, amps
        if (vpk <= 0) return 0;
        const double a = KP * (1 / MU + vgk / std::sqrt(KVB + vpk * vpk));
        const double sp = a > 30 ? a : std::log1p(std::exp(a));
        const double e1 = vpk / KP * sp;
        return e1 > 0 ? 2 * std::pow(e1, EX) / KG1 : 0;
    }
    // grid conduction (Koren: diode + 2k): ~v/2k once conducting, quadratic onset
    static constexpr double IGR = 2000, IGC = 0.2;
    static double ig(double v) { return v > 0 ? v * v / (2000 * (v + 0.2)) : 0; }
    static double dig(double v) { return v > 0 ? (v * v + 0.4 * v) / (2000 * (v + 0.2) * (v + 0.2)) : 0; }
};

struct EL84 {   // Duncan Munro 6BQ5/EL84 (duncanamps.com/spice/valves/6bq5.inc, 2004)
    static double egs(double vg2k, double vgk, double vak) { return std::max(vg2k / 19 + vgk + vak / 1400, 0.0); }
    static double ia(double vg2k, double vgk, double vak) {
        if (vak <= 0) return 0;
        const double e = egs(vg2k, vgk, vak);
        return 3.2e-3 * e * std::sqrt(e) * 0.636 * std::atan(vak / 15);
    }
    static double dia(double vg2k, double vgk, double vak) {   // d ia / d vak
        if (vak <= 0) return 0;
        const double e = egs(vg2k, vgk, vak), at = 0.636 * std::atan(vak / 15);
        return 3.2e-3 * (1.5 * std::sqrt(e) / 1400 * at + e * std::sqrt(e) * 0.636 / 15 / (1 + vak * vak / 225));
    }
    // screen current: ~5.5 mA at the datasheet point (Va = Vg2 = 250, 48 mA), rising as the plate bottoms out
    static double is(double vg2k, double vgk, double vak) {
        const double e = egs(vg2k, vgk, vak), at = vak > 0 ? 0.636 * std::atan(vak / 15) : 0;
        return 2.0e-3 * e * std::sqrt(e) * (1.16 - at);
    }
    static double ig(double v) { return v > -1 ? 50e-6 * std::pow(v + 1, 1.5) : 0; }
    static double dig(double v) { return v > -1 ? 75e-6 * std::sqrt(v + 1) : 0; }
};

// ---------------------------------------------------------------- linear networks (tone stacks, speaker)
// nodal analysis, trapezoidal companions for C and L; one voltage source with series resistance into node 0
template <int N>
struct Network {
    // Solved once per rebuild into state-space form: the state is the trapezoidal history current of each C and L,
    // s' = A s + B vs and out = C s + D vs, so a sample costs K^2 + 2K multiplies (K reactive parts) instead of a full nodal solve.
    // The state survives a rebuild (a pot moving), matched part by part, so turning a knob does not discharge the capacitors.
    struct El { int a, b, type; double val, g = 0, s = 0; };   // type 0 R, 1 C, 2 L; s: history current
    static constexpr int KMAX = 6;
    std::vector<El> el, old;
    double rs = 1;
    int out = N - 1, K = 0, ri[KMAX] = {};
    double A[KMAX * KMAX] = {}, Bv[KMAX] = {}, Cv[KMAX] = {}, D = 0, st[KMAX] = {};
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
        stamp(0, -1, 1 / rs);
        K = 0;
        std::vector<bool> used(old.size(), false);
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
            double rhs[N] = {}; rhs[0] = vs / rs;
            if (kUnit >= 0) { const auto& e = el[(size_t)ri[kUnit]]; if (e.a >= 0) rhs[e.a] -= 1; if (e.b >= 0) rhs[e.b] += 1; }
            for (int i = 0; i < N; ++i) { double t = 0; for (int j = 0; j < N; ++j) t += MI[i * N + j] * rhs[j]; V[i] = t; }
        };
        auto next = [&](const double* V, int j, double sj) {
            const auto& e = el[(size_t)ri[j]];
            const double v = (e.a >= 0 ? V[e.a] : 0) - (e.b >= 0 ? V[e.b] : 0);
            return e.type == 1 ? -(2 * e.g * v + sj) : 2 * e.g * v + sj;
        };
        double V[N];
        nodes(1, -1, V); D = V[out];
        for (int j = 0; j < K; ++j) Bv[j] = next(V, j, 0);
        for (int k = 0; k < K; ++k) {
            nodes(0, k, V); Cv[k] = V[out];
            for (int j = 0; j < K; ++j) A[j * KMAX + k] = next(V, j, j == k ? 1 : 0);
        }
        for (int k = 0; k < K; ++k) st[k] = el[(size_t)ri[k]].s;
    }
    void reset() { for (auto& e : el) e.s = 0; for (auto& x : st) x = 0; }
    inline double process(double vs) {
        double y = D * vs, ns[KMAX];
        for (int k = 0; k < K; ++k) y += Cv[k] * st[k];
        for (int j = 0; j < K; ++j) { double t = Bv[j] * vs; for (int k = 0; k < K; ++k) t += A[j * KMAX + k] * st[k]; ns[j] = t; }
        for (int j = 0; j < K; ++j) st[j] = ns[j];
        return y;
    }
};

// ---------------------------------------------------------------- preamp triode stage (plate load, bypassed cathode)
// The plate voltage for a given grid-cathode voltage and cathode voltage comes from a table solved from the Koren model;
// the cathode voltage itself is a slow state (Rk || Ck), so bias shift with signal is modelled.
struct TriodeStage {
    double B = 290, Ra = 100e3, Rk = 1500, Ck = 25e-6, idle = 0;   // idle: a second triode sharing the cathode (AC30 V1)
    static constexpr int NG = 241, NK = 17;
    static constexpr double G0 = -14, G1 = 4, K1 = 8;
    std::vector<float> tab;
    double vk = 0, vkq = 0, vpq = 0, rout = 50e3, kc = 0;
    double solveVp(double vgk, double vk_) const {   // B - Ra ip(vgk, vp - vk) = vp
        double lo = vk_, hi = B;
        for (int it = 0; it < 50; ++it) { const double m = 0.5 * (lo + hi); if (B - Ra * Koren12AX7::ip(vgk, m - vk_) > m) lo = m; else hi = m; }
        return 0.5 * (lo + hi);
    }
    void build(double fs) {
        tab.resize(NG * NK);
        for (int k = 0; k < NK; ++k) for (int g = 0; g < NG; ++g)
            tab[k * NG + g] = (float)solveVp(G0 + (G1 - G0) * g / (NG - 1), K1 * k / (NK - 1));
        // DC operating point: vk = Rk (ip + idle current)
        double lo = 0, hi = 6;
        for (int it = 0; it < 60; ++it) {
            const double m = 0.5 * (lo + hi), vp = solveVp(-m, m);
            const double i = (B - vp) / Ra * (idle > 0 ? 2 : 1);
            if (i * Rk > m) lo = m; else hi = m;
        }
        vkq = 0.5 * (lo + hi); vk = vkq; vpq = solveVp(-vkq, vkq);
        // output resistance Ra || rp at the operating point
        const double d = 0.5, i1 = Koren12AX7::ip(-vkq, vpq - vkq + d), i0 = Koren12AX7::ip(-vkq, vpq - vkq - d);
        const double rp = 2 * d / std::max(i1 - i0, 1e-12);
        rout = Ra * rp / (Ra + rp);
        kc = 1 / (Ck * fs);
    }
    inline double plate(double vgk) const {   // bilinear lookup
        const double gx = clampd((vgk - G0) / (G1 - G0) * (NG - 1), 0, NG - 1.001), kx = clampd(vk / K1 * (NK - 1), 0, NK - 1.001);
        const int gi = (int)gx, ki = (int)kx; const double gf = gx - gi, kf = kx - ki;
        const float* r0 = &tab[ki * NG]; const float* r1 = r0 + NG;
        const double a = r0[gi] + gf * (r0[gi + 1] - r0[gi]), b = r1[gi] + gf * (r1[gi + 1] - r1[gi]);
        return a + kf * (b - a);
    }
    // vg: total grid voltage (DC 0); returns AC plate voltage
    inline double tick(double vg, double ig) {
        const double vgk = vg - vk, vp = plate(vgk);
        const double ip = std::max((B - vp) / Ra, 0.0);
        const double iid = idle > 0 ? std::max((B - plate(-vk)) / Ra, 0.0) : 0;
        vk += kc * (ip + iid + ig - vk / Rk);
        return vp - vpq;
    }
};

// DC-coupled cathode follower (AC30 Top Boost V2b): cathode voltage for a given grid (= previous plate) voltage, tabulated
struct CathodeFollower {
    double B = 290, Rk = 56e3; static constexpr int NV = 601; std::vector<float> tab; double q = 0, vq = 0;
    double solve(double vg) const {
        double lo = 0, hi = std::max(vg + 5, 1.0);
        for (int it = 0; it < 50; ++it) {
            const double m = 0.5 * (lo + hi), i = Koren12AX7::ip(vg - m, B - m) + Koren12AX7::ig(vg - m);
            if (i * Rk > m) lo = m; else hi = m;
        }
        return 0.5 * (lo + hi);
    }
    void build(double vgq) { tab.resize(NV); for (int i = 0; i < NV; ++i) tab[i] = (float)solve(B * i / (NV - 1)); vq = vgq; q = solve(vgq); }
    inline double tick(double vac) const {   // AC in (around the quiescent plate), AC out
        const double x = clampd((vq + vac) / B * (NV - 1), 0, NV - 1.001); const int i = (int)x; const double f = x - i;
        return tab[i] + f * (tab[i + 1] - tab[i]) - q;
    }
};

// grid conduction, i = x^2 / (R (x + c)) (Koren's diode + series R), against a linear source i = alpha - beta x is a quadratic:
// (1 + R beta) x^2 + R (beta c - alpha) x - R alpha c = 0. Its positive root, in the cancellation-free form.
inline double gridRoot(double alpha, double beta, double R, double c) {
    const double qa = 1 + R * beta, qb = R * (beta * c - alpha), qc = -R * alpha * c;
    const double sq = std::sqrt(qb * qb - 4 * qa * qc);
    return qb >= 0 ? 2 * qc / (-qb - sq) : (-qb + sq) / (2 * qa);
}

// grid fed through a coupling capacitor: source (vs, Rs) -> C -> grid; grid leak Rg to ground; grid current to the cathode
template <class Tube>
struct CoupledGrid {
    double Rs = 50e3, C = 22e-9, Rg = 1e6, h = 0, vc = 0, ic = 0, ig = 0;
    void build(double fs) { h = 1 / (2 * C * fs); }
    void reset() { vc = ic = ig = 0; }
    inline double tick(double vs, double vk, double gridOn) {   // gridOn: vgk where conduction starts (0 for 12AX7 and EL34)
        const double veq = vs - vc - h * ic, req = Rs + h;
        double vg = veq * Rg / (req + Rg);
        ig = 0;
        if (vg - vk > gridOn) {
            if constexpr (requires { Tube::IGR; }) {
                const double beta = 1 / req + 1 / Rg, alpha = (veq - vk) / req - vk / Rg;
                const double x = gridRoot(alpha, beta, Tube::IGR, Tube::IGC);
                vg = vk + x; ig = Tube::ig(x);
            } else {
                double lo = vk + gridOn, hi = vg; vg = 0.5 * (lo + hi);
                for (int it = 0; it < 60; ++it) {
                    const double f = (veq - vg) / req - vg / Rg - Tube::ig(vg - vk), df = -1 / req - 1 / Rg - Tube::dig(vg - vk);
                    if (f > 0) lo = vg; else hi = vg;
                    double n = vg - f / df; if (!(n > lo && n < hi)) n = 0.5 * (lo + hi);
                    if (std::abs(n - vg) < 1e-7) { vg = n; break; }
                    vg = n;
                }
                ig = Tube::ig(vg - vk);
            }
        }
        const double i = (veq - vg) / req;
        vc += h * (i + ic); ic = i;
        return vg;
    }
};

// grid fed from a Thevenin source without a capacitor (after a pot): clamps by grid current
inline double gridClamp(double v, double rth, double vk) {
    if (v - vk <= 0) return v;
    return vk + gridRoot((v - vk) / rth, 1 / rth, Koren12AX7::IGR, Koren12AX7::IGC);
}

// ---------------------------------------------------------------- 12AX7 long-tailed-pair phase inverter (static, tabulated)
struct LTP {
    double B = 300, RaA = 100e3, RaB = 100e3, Rb = 1200, Rt = 47e3;
    static constexpr int NV = 801; static constexpr double V0 = -80, V1 = 80;
    std::vector<float> ta, tb; double qa = 0, qb = 0;
    static double vpFor(double vgk, double vk, double B, double Ra) {
        double lo = vk, hi = B;
        for (int it = 0; it < 45; ++it) { const double m = 0.5 * (lo + hi); if (B - Ra * Koren12AX7::ip(vgk, m - vk) > m) lo = m; else hi = m; }
        return 0.5 * (lo + hi);
    }
    double vb0 = 0;   // quiescent bias-node voltage (both grids sit here through 1M; grid 2 is AC-grounded by a cap)
    void tail(double ga, double gb, double& va, double& vb) const {   // grid voltages given; solve the tail current
        double lo = 0, hi = B / Rt;
        for (int it = 0; it < 45; ++it) {
            const double it_ = 0.5 * (lo + hi), vk = it_ * (Rt + Rb);
            const double pa = vpFor(ga - vk, vk, B, RaA), pb = vpFor(gb - vk, vk, B, RaB);
            const double sum = (B - pa) / RaA + (B - pb) / RaB;
            if (sum > it_) lo = it_; else hi = it_;
        }
        const double it_ = 0.5 * (lo + hi), vk = it_ * (Rt + Rb);
        va = vpFor(ga - vk, vk, B, RaA); vb = vpFor(gb - vk, vk, B, RaB);
    }
    void solve(double vin, double& va, double& vb) const { tail(vb0 + vin, vb0, va, vb); }
    void findBias() {   // grids return to the junction of Rb and Rt: vb0 = I * Rt with I solved self-consistently
        double lo = 0, hi = B;
        for (int it = 0; it < 50; ++it) {
            const double g = 0.5 * (lo + hi); double a, b; tail(g, g, a, b);
            const double i = (B - a) / RaA + (B - b) / RaB;
            if (i * Rt > g) lo = g; else hi = g;
        }
        vb0 = 0.5 * (lo + hi);
    }
    void build() {
        findBias();
        ta.resize(NV); tb.resize(NV);
        for (int i = 0; i < NV; ++i) { double a, b; solve(V0 + (V1 - V0) * i / (NV - 1), a, b); ta[i] = (float)a; tb[i] = (float)b; }
        solve(0, qa, qb);
    }
    inline void tick(double vin, double& oa, double& ob) const {   // AC outputs; oa inverts, ob follows
        const double x = clampd((vin - V0) / (V1 - V0) * (NV - 1), 0, NV - 1.001); const int i = (int)x; const double f = x - i;
        oa = ta[i] + f * (ta[i + 1] - ta[i]) - qa; ob = tb[i] + f * (tb[i + 1] - tb[i]) - qb;
    }
};

// ---------------------------------------------------------------- EL84 push-pull, cathode biased, no NFB, tube rectifier
struct PushPull {
    double Raa = 4000, Rk = 50, Ck = 250e-6, Vnl = 360, Rsup = 150, Cres = 32e-6, Rscreen = 0, preI = 0.006;
    int perSide = 2;
    double vk = 0, B = 0, V = 0, Vp = 0, kc = 0, kb = 0;
    double ia = 0, ib = 0, isc = 0;
    void solveDC(double fs) {
        kc = 1 / (Ck * fs); kb = 1 / (Cres * fs);
        // operating point by relaxation
        vk = 10; B = Vnl - 0.25 * Rsup;
        for (int it = 0; it < 4000; ++it) {
            const double vs = B - Rscreen * isc / (2 * perSide) - vk;
            const double a = EL84::ia(vs, -vk, B - vk), s = EL84::is(vs, -vk, B - vk);
            isc = 2 * perSide * s;
            const double itot = 2 * perSide * (a + s);
            vk += 0.01 * (itot * Rk - vk);
            B += 0.01 * (Vnl - Rsup * (itot + preI) - B);
        }
        V = Vp = 0;
    }
    // vga, vgb: total grid voltages (DC 0). Returns the primary voltage (a-a), volts
    inline double tick(double vga, double vgb) {
        const double vs = B - Rscreen * isc / (2 * perSide) - vk, n = perSide, h = Raa / 2;
        double v = 2 * V - Vp, lo = -2 * B, hi = 2 * B;   // start from the straight-line prediction of the last two samples
        for (int it = 0; it < 60; ++it) {   // f rises with v: Newton inside a shrinking bracket, halving when a step leaves it
            const double vaa = B - v / 2 - vk, vab = B + v / 2 - vk;
            const double Ia = n * EL84::ia(vs, vga - vk, vaa), Ib = n * EL84::ia(vs, vgb - vk, vab);
            const double f = v - h * (Ia - Ib);
            const double df = 1 + h * n * 0.5 * (EL84::dia(vs, vga - vk, vaa) + EL84::dia(vs, vgb - vk, vab));
            if (f < 0) lo = v; else hi = v;
            double nv = v - f / df; if (!(nv > lo && nv < hi)) nv = 0.5 * (lo + hi);
            if (std::abs(nv - v) < 1e-6) { v = nv; break; }
            v = nv;
        }
        Vp = V; V = v;
        const double vaa = B - v / 2 - vk, vab = B + v / 2 - vk;
        ia = n * EL84::ia(vs, vga - vk, vaa); ib = n * EL84::ia(vs, vgb - vk, vab);
        isc = n * (EL84::is(vs, vga - vk, vaa) + EL84::is(vs, vgb - vk, vab));
        const double itot = ia + ib + isc;
        vk += kc * (itot - vk / Rk);
        B += kb * ((Vnl - B) / Rsup - itot - preI);
        return v;
    }
};

// ---------------------------------------------------------------- effects (base rate)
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
    int voice = 0;             // 0 AC30 Top Boost, 1 JC-120, 2 Orange AD30 clean
    double volume = 5, treble = 6, middle = 5, bass = 4, cut = 3, master = 5;
    bool bright = false;
    double chorus = 0, rate = 4;           // chorus depth 0..10 (0 = off), rate 0..10
    double delayMix = 0, delayMs = 250, feedback = 4;   // 0..10, ms, 0..10
    double hallMix = 0, decay = 5;         // 0..10, 0..10 (1.5 s .. 12 s)
    double swell = 0;                      // 0 off .. 10 (1.6 s)
    double inputVolts = 1.6, trimDb = 0;
    bool cabOn = true;                     // false: speaker/mic filters off (measurement only)
    bool operator==(const Params&) const = default;
};

// ---------------------------------------------------------------- the amp
class Engine {
public:
    void prepare(double sampleRate) {
        fs = sampleRate; FSI = fs * OS;
        aaup.set(19000, FSI); aadn.set(19000, FSI);
        // AC30 Top Boost (OS/065): V1 220k, shared cathode 1.5k || 25u; TB gain 100k, 1.5k || 25u; CF 56k
        acV1.B = 290; acV1.Ra = 220e3; acV1.Rk = 1500; acV1.Ck = 25e-6; acV1.idle = 1; acV1.build(FSI);
        acTB.B = 290; acTB.Ra = 100e3; acTB.Rk = 1500; acTB.Ck = 25e-6; acTB.build(FSI); acCF.B = 290; acCF.Rk = 56e3; acCF.build(acTB.vpq);
        acLTP.B = 300; acLTP.RaA = acLTP.RaB = 100e3; acLTP.Rb = 1200; acLTP.Rt = 47e3; acLTP.build();
        acPP.Raa = 4000; acPP.Rk = 50; acPP.Ck = 250e-6; acPP.Vnl = 352; acPP.Rsup = 150; acPP.Cres = 32e-6; acPP.Rscreen = 0; acPP.perSide = 2; acPP.solveDC(FSI);
        // Orange AD30 (Trace Elliott cd0115): two 100k / 1.5k || 22u stages, LTP 82k/100k 820R + 39k, cathode-biased EL84s 355 V
        orV1.B = 300; orV1.Ra = 100e3; orV1.Rk = 1500; orV1.Ck = 22e-6; orV1.build(FSI);
        orV2.B = 300; orV2.Ra = 100e3; orV2.Rk = 1500; orV2.Ck = 22e-6; orV2.build(FSI);
        orLTP.B = 330; orLTP.RaA = 82e3; orLTP.RaB = 100e3; orLTP.Rb = 820; orLTP.Rt = 39e3; orLTP.build();
        orPP.Raa = 4000; orPP.Rk = 60; orPP.Ck = 200e-6; orPP.Vnl = 392; orPP.Rsup = 150; orPP.Cres = 32e-6; orPP.Rscreen = 150; orPP.perSide = 2; orPP.solveDC(FSI);
        for (auto* g : {&acGa, &acGb, &orGa, &orGb}) { g->Rs = 40e3; g->C = 0.15e-6; g->Rg = 220e3; g->build(FSI); }
        acCc.Rs = acV1.rout; acCc.C = 47e-9; acCc.Rg = 500e3; acCc.build(FSI);
        orCc.Rs = orV1.rout; orCc.C = 2.2e-9; orCc.Rg = 1e6; orCc.build(FSI);
        chorus.prepare(fs); delay.prepare(fs); hall.prepare(fs);
        mixHP.hp1(3, FSI);
        reset(); update(p, true);
    }
    void reset() {
        aaup.reset(); aadn.reset();
        acV1.vk = acV1.vkq; acTB.vk = acTB.vkq; orV1.vk = orV1.vkq; orV2.vk = orV2.vkq;
        for (auto* g : {&acGa, &acGb, &orGa, &orGb}) g->reset();
        acCc.reset(); orCc.reset();
        acStack.reset(); jcStack.reset(); orStack.reset(); acSpk.reset(); orSpk.reset(); acVol.reset();
        for (auto* b : {&jcIn, &jcBright, &cab0, &cab1, &cab2, &cab3, &cab4, &cab5, &cab6, &acCutA, &acCutB, &mixHP, &otHP, &otLP}) b->reset();
        acPP.solveDC(FSI); orPP.solveDC(FSI);
        chorus.reset(); delay.reset(); hall.reset();
        swEnvF = swEnvS = 0; swGain = 1; swArmed = true;
        tbV = 0;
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
            double y;
            if (p.voice == 0) y = ac30(u); else if (p.voice == 1) y = jc120(u); else y = orange(u);
            y = aadn.process(y);
            if (k == 0) ydec = y;
        }
        double amp = ydec * gVoice;
        // swell: an onset restarts a slow fade-in
        if (swellOn) {
            const double a = std::abs(x);
            swEnvF += (a > swEnvF ? 0.3 : 0.002) * (a - swEnvF);
            swEnvS += 0.0005 * (a - swEnvS);
            if (swArmed && swEnvF > 0.004 && swEnvF > 2.2 * swEnvS + 0.002) { swGain = 0; swArmed = false; }
            if (!swArmed && swEnvF < 1.3 * swEnvS) swArmed = true;
            swGain = std::min(1.0, swGain + swStep);
            amp *= swGain * swGain * (3 - 2 * swGain);
        }
        double L = amp, R = amp;
        if (chorusOn) { const double w = chorus.tick(amp, chRate, chDepth); R = w; }   // JC: dry left, chorus right
        if (delayMix > 0) { double dl, dr; delay.tick(L, R, p.delayMs, fbk, dl, dr); L += delayMix * dl; R += delayMix * dr; }
        if (hallMix > 0) { double hl, hr; hall.tick(0.5 * (L + R), hl, hr); L += hallMix * hl; R += hallMix * hr; }
        oL = L * gOut; oR = R * gOut;
    }

private:
    static constexpr int OS = 8;
    Params p;
    double fs = 48000, FSI = 384000;
    Butter8 aaup, aadn;
    // AC30
    TriodeStage acV1, acTB; CathodeFollower acCF; LTP acLTP; PushPull acPP; CoupledGrid<EL84> acGa, acGb; CoupledGrid<Koren12AX7> acCc;
    Network<6> acStack; Network<3> acSpk; Network<3> acVol; Biquad acCutA, acCutB; double tbV = 0, acRw = 1;
    // JC-120
    Biquad jcIn, jcBright; Network<6> jcStack;
    // Orange
    TriodeStage orV1, orV2; LTP orLTP; PushPull orPP; CoupledGrid<EL84> orGa, orGb; CoupledGrid<Koren12AX7> orCc;
    Network<8> orStack; Network<3> orSpk;
    // cab / mic
    Biquad cab0, cab1, cab2, cab3, cab4, cab5, cab6, mixHP, otHP, otLP;
    double gVoice = 1, gOut = 1, spkNorm = 1, volA = 0.5, orMas = 0.5, jcVol = 0.5, jcPow = 1;
    // effects
    BBDChorus chorus; DualDelay delay; Hall hall;
    bool chorusOn = false, swellOn = false; double chRate = 0.5, chDepth = 1.5, delayMix = 0, fbk = 0, hallMix = 0;
    double swEnvF = 0, swEnvS = 0, swGain = 1, swStep = 0; bool swArmed = true;

    // speaker impedance (pentode output ~ current drive): V = I (Ro || Z), normalised to the nominal 8 ohm
    void buildSpeaker(Network<3>& n, double Ro, double Re, double Le, double fsr, double Qms, double Qes) {
        n.clear(); n.rs = Ro;
        const double Res = Re * Qms / Qes, w = 2 * kPi * fsr;
        n.R(0, 1, Re); n.L(1, 2, Le);
        n.R(2, -1, Res); n.L(2, -1, Res / (w * Qms)); n.C(2, -1, Qms / (w * Res));
        n.out = 0; n.build(FSI);
    }

    inline double ac30(double vin) {
        // V1: 68k stopper, 1M leak, guitar straight in
        const double g1 = gridClamp(vin * 1e6 / 1.068e6, 68e3 * 1e6 / 1.068e6, acV1.vk);
        const double p1 = acV1.tick(g1, g1 > acV1.vk ? Koren12AX7::ig(g1 - acV1.vk) : 0);
        // .047u into the 500k log volume; wiper to the Top Boost gain triode
        const double w = acVol.process(p1);
        const double g2 = gridClamp(w, acRw, acTB.vk);
        const double p2 = acTB.tick(g2, g2 > acTB.vk ? Koren12AX7::ig(g2 - acTB.vk) : 0);
        // DC-coupled cathode follower (its grid conducts if the plate swings above the cathode)
        const double cf = acCF.tick(p2);
        // treble / bass stack, then the mixer (220k into the LTP grid)
        const double st = acStack.process(cf);
        const double vg = mixHP.process(st * 0.45);
        double oa, ob; acLTP.tick(vg, oa, ob);
        oa = acCutA.process(oa); ob = acCutB.process(ob);
        const double ga = acGa.tick(oa, acPP.vk, -1), gb = acGb.tick(ob, acPP.vk, -1);
        const double v = acPP.tick(ga, gb);
        return cab(acSpk.process(otLP.process(otHP.process(v))) * spkNorm);
    }

    inline double jc120(double vin) {
        // 2SK117 input stage (gain ~ 6, square-law trace), 100kB volume with bright cap, TMB stack, discrete SS power amp
        double v = jcIn.process(vin) * 6.0; v = v - 0.02 * v * v / (1 + 0.05 * v * v);
        v = jcBright.process(v) * jcVol;
        const double st = jcStack.process(v) * 9.0 * jcPow;
        const double rail = 31.0;
        const double y = st / std::pow(1 + std::pow(std::abs(st) / rail, 8), 1.0 / 8);   // clean until the rails, then firm
        return cab(y);
    }

    inline double orange(double vin) {
        const double g1 = gridClamp(vin * 1e6 / 1.068e6, 68e3 * 1e6 / 1.068e6, orV1.vk);
        const double p1 = orV1.tick(g1, g1 > orV1.vk ? Koren12AX7::ig(g1 - orV1.vk) : 0);
        // 2n2 coupling into the gain pot (1M log assumed), wiper to V1B
        const double cg = orCc.tick(p1, 1e9, 1e9) * volA;
        const double g2 = gridClamp(cg, 250e3, orV2.vk);
        const double p2 = orV2.tick(g2, g2 > orV2.vk ? Koren12AX7::ig(g2 - orV2.vk) : 0);
        const double st = orStack.process(p2);
        double oa, ob; orLTP.tick(mixHP.process(st), oa, ob);
        const double ga = orGa.tick(oa * orMas, orPP.vk, -1), gb = orGb.tick(ob * orMas, orPP.vk, -1);
        const double v = orPP.tick(ga, gb);
        return cab(orSpk.process(otLP.process(otHP.process(v))) * spkNorm);
    }

    inline double cab(double x) { if (!p.cabOn) return x; return cab6.process(cab5.process(cab4.process(cab3.process(cab2.process(cab1.process(cab0.process(x))))))); }
    // speaker + microphone, fitted (least squares, 1/6 octave, 90 Hz - 9 kHz) to captures of the real amps playing the same DI:
    // HP2 (f, Q), four peaks (f, dB, Q), two LP2 (f, Q). Residual 1.2 dB (AC30), 1.6 dB (JC-120), 1.3 dB (Orange) rms.
    static constexpr double kCabAC30[18] = {40.2862, 0.9493, 243.1136, 20.0000, 0.5747, 834.6443, 18.1364, 0.5414, 5722.2849, 18.2746, 1.1239, 1118.7529, -9.1734, 6.0000, 2491.7666, 1.5688, 3802.9039, 2.5000};
    static constexpr double kCabJC[18] = {57.1131, 2.0000, 316.8474, 11.8680, 0.3000, 847.8182, -4.0307, 0.6247, 7000.0000, -17.0659, 5.0000, 1344.5587, 1.3114, 5.9999, 6109.9878, 2.5000, 3915.0330, 2.4329};
    static constexpr double kCabOrange[18] = {217.7746, 2.0000, 136.0147, 12.1694, 1.3666, 749.5076, 12.4787, 0.5639, 2295.7069, 5.3914, 2.8490, 1089.5262, -11.6551, 6.0000, 3533.8636, 2.5000, 5643.9430, 2.5000};
    void setCab(const double* c) {
        cab0.hp2(c[0], c[1], FSI); cab1.peak(c[2], c[3], c[4], FSI); cab2.peak(c[5], c[6], c[7], FSI);
        cab3.peak(c[8], c[9], c[10], FSI); cab4.peak(c[11], c[12], c[13], FSI); cab5.lp2(c[14], c[15], FSI); cab6.lp2(c[16], c[17], FSI);
    }

    void update(const Params& np, bool force) {
        const bool voiceChanged = force || np.voice != p.voice;
        const bool toneChanged = force || voiceChanged || np.treble != p.treble || np.bass != p.bass || np.middle != p.middle || np.volume != p.volume || np.cut != p.cut || np.bright != p.bright || np.master != p.master;
        p = np;
        if (toneChanged) {
            const double t = clampd(p.treble / 10, 0.002, 0.998), b = clampd(p.bass / 10, 0.002, 0.998), m = clampd(p.middle / 10, 0.002, 0.998);
            if (p.voice == 0) {
                // Brilliant channel (1971 VSL Top Boost sheet): V1 plate -> C3 500p -> VR2 470k log (C45 100p across the top
                // section) -> wiper straight to the Top Boost triode grid
                volA = clampd(taperA(p.volume / 10), 0.001, 0.999);
                acVol.clear(); acVol.rs = acV1.rout;
                acVol.C(0, 1, 500e-12);                       // 1 = pot top
                acVol.R(1, 2, 470e3 * (1 - volA) + 1);        // 2 = wiper
                acVol.C(1, 2, 100e-12);
                acVol.R(2, -1, 470e3 * volA + 1);
                acVol.out = 2; acVol.build(FSI);
                acRw = (470e3 * (1 - volA)) * 470e3 * volA / 470e3 + 1;
                // Top Boost stack (OS/065): CF -> 50p -> treble 1M log; treble end B -> bass 1M log -> gnd;
                // end B -> .022 -> M -> .022 -> bass wiper; bass wiper -> 10k -> gnd; M -> 100k -> CF; load = mixer 220k + LTP
                const double tt = clampd(taperA(t), 0.001, 0.999), bb = clampd(taperA(b), 0.001, 0.999);
                acStack.clear(); acStack.rs = 1000;   // 0 = CF cathode
                acStack.C(0, 1, 50e-12);              // 1 = treble end A
                acStack.R(1, 5, 1e6 * (1 - tt));      // 5 = treble wiper (out)
                acStack.R(5, 2, 1e6 * tt);            // 2 = treble end B
                acStack.R(2, 4, 1e6 * (1 - bb));      // 4 = bass wiper
                acStack.R(4, -1, 1e6 * bb + 1);
                acStack.C(2, 3, 22e-9);               // 3 = M
                acStack.C(3, 4, 22e-9);
                acStack.R(4, -1, 10e3);
                acStack.R(3, 0, 100e3);
                acStack.R(5, -1, 400e3);
                acStack.out = 5; acStack.build(FSI);
                // Cut: 250k pot + 4.7n between the phase-inverter outputs
                const double rc = 250e3 * (1 - clampd(p.cut / 10, 0, 1)) + 1000, ro = 40e3, C2 = 2 * 4.7e-9;
                acCutA.firstOrder(1, rc / 2 * C2, 1, (rc / 2 + ro) * C2, Biquad::prewarp(1000, FSI));
                acCutB.firstOrder(1, rc / 2 * C2, 1, (rc / 2 + ro) * C2, Biquad::prewarp(1000, FSI));   // same filter, its own state
                // output transformer, 2 x Celestion Alnico Blue (15 ohm each, open back)
                otHP.hp1(35, FSI); otLP.lp2(16000, 0.6, FSI);
                buildSpeaker(acSpk, 70, 6.4, 0.45e-3, 75, 5.0, 0.9);
                spkNorm = (70 + 8.0) / 8.0 / 70;   // V = I (Ro||Z) with I = v / Ro -> normalise to Z = 8
                setCab(kCabAC30);
                gVoice = 0.001508;
            } else if (p.voice == 1) {
                jcIn.hp1(20, FSI);
                jcVol = clampd(p.volume / 10, 0.001, 1);
                jcBright.firstOrder(1, p.bright ? 22e3 * 1500e-12 * (1 + 3 * (1 - jcVol)) : 0, 1, p.bright ? 22e3 * 1500e-12 : 0, Biquad::prewarp(2000, FSI));
                // Fender-topology TMB at JC impedances: 1500p treble cap, 50kB treble, 18k slope, .47u bass cap, .15u mid cap,
                // 100kA bass rheostat, 5kB (+100R) mid rheostat
                const double bb = clampd(taperA(b), 0.001, 0.999);
                jcStack.clear(); jcStack.rs = 2000;    // 0 = source
                jcStack.C(0, 1, 1500e-12);             // 1 = treble top
                jcStack.R(1, 4, 50e3 * (1 - t) + 1);   // 4 = treble wiper (out)
                jcStack.R(4, 2, 50e3 * t + 1);         // 2 = treble bottom / bass top
                jcStack.R(0, 3, 18e3);                 // 3 = slope node
                jcStack.C(3, 2, 0.47e-6);
                jcStack.C(3, 5, 0.15e-6);              // 5 = mid top
                jcStack.R(2, 5, 100e3 * bb + 1);
                jcStack.R(5, -1, 5e3 * m + 100);
                jcStack.R(4, -1, 1e6);
                jcStack.out = 4; jcStack.build(FSI);
                jcPow = 0.6 + 0.08 * p.master;
                otHP.hp1(10, FSI); otLP.lp2(30000, 0.7, FSI);
                setCab(kCabJC);
                gVoice = 0.052101;
            } else {
                volA = clampd(taperA(p.volume / 10), 0.001, 0.999);
                orMas = clampd(taperA(p.master / 10), 0.001, 1);
                // two-band passive EQ (James topology; AD30 values not published, inferred): bass 1M log with 22n / 220n,
                // treble 250k lin with 470p / 4n7, both wipers into the LTP through 47k
                const double bb = clampd(taperA(b), 0.001, 0.999);
                orStack.clear(); orStack.rs = orV2.rout;   // 0 = V2 plate
                orStack.R(0, 1, 47e3);                     // 1 = bass pot top
                orStack.R(1, 2, 1e6 * (1 - bb) + 1); orStack.C(1, 2, 22e-9);   // 2 = bass wiper
                orStack.R(2, 3, 1e6 * bb + 1); orStack.C(2, 3, 220e-9);         // 3 = bass pot bottom
                orStack.R(3, -1, 4700);
                orStack.C(0, 4, 470e-12);                  // 4 = treble top
                orStack.R(4, 5, 250e3 * (1 - t) + 1);      // 5 = treble wiper
                orStack.R(5, 6, 250e3 * t + 1);            // 6 = treble bottom
                orStack.C(6, -1, 4.7e-9);
                orStack.R(2, 7, 47e3); orStack.R(5, 7, 47e3);   // 7 = out
                orStack.R(7, -1, 1e6);
                orStack.out = 7; orStack.build(FSI);
                otHP.hp1(35, FSI); otLP.lp2(15000, 0.6, FSI);
                // 2 x Celestion Vintage 30 (16 ohm each, closed back)
                buildSpeaker(orSpk, 70, 6.2, 0.55e-3, 85, 4.0, 0.7);
                spkNorm = (70 + 8.0) / 8.0 / 70;
                setCab(kCabOrange);
                gVoice = 0.008154;
            }
        }
        chorusOn = p.chorus > 0.05;
        chDepth = 0.25 * p.chorus;              // up to +/- 2.5 ms around 3.3 ms
        chRate = 0.1 + 0.29 * p.rate;           // 0.1 .. 3 Hz
        delayMix = p.delayMix / 10 * 0.8;
        fbk = p.feedback / 10 * 0.85;
        hallMix = p.hallMix / 10 * 0.9;
        hall.set(1.5 + 1.05 * p.decay, 1.0 + 0.06 * p.decay);
        swellOn = p.swell > 0.05;
        swStep = swellOn ? 1.0 / (0.16 * p.swell * fs) : 1;
        gOut = std::pow(10.0, p.trimDb / 20);
    }

};

} // namespace kin
