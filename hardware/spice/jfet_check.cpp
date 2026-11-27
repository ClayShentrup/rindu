// J201 (SPICE NJF level 1, the vendor model's Beta/Vto/Lambda/Is/N): drain current and a common-source stage, checked against ngspice
#include <cmath>
#include <cstdio>
struct J201 {
  static constexpr double BETA = 1.304e-3, VTO = -0.5961, LAMBDA = 2.8e-3, IS = 114.5e-15, VT = 0.025852;
  static double id(double vgs, double vds) {
    const double vov = vgs - VTO; if (vov <= 0) return 0;
    if (vds < vov) return BETA * vds * (2 * vov - vds) * (1 + LAMBDA * vds);
    return BETA * vov * vov * (1 + LAMBDA * vds);
  }
  static double ig(double vgs) { return IS * (std::exp(std::fmin(vgs / VT, 80.0)) - 1); }
};
// common source, source held at vs (bypassed): solve vd = vdd - Rd * id(vg - vs, vd - vs) by bisection
double stage(double vg, double vs, double vdd, double rd) {
  double lo = vs, hi = vdd;
  for (int i = 0; i < 80; ++i) { const double m = 0.5 * (lo + hi); if (vdd - rd * J201::id(vg - vs, m - vs) > m) lo = m; else hi = m; }
  return 0.5 * (lo + hi);
}
int main() { const double vdd = 24, rd = 22e3, rs = 100;
  // DC operating point with Rs: vs = Rs * id
  double lo = 0, hi = 1; for (int i = 0; i < 80; ++i) { const double m = 0.5 * (lo + hi); const double vd = stage(0, m, vdd, rd); if (rs * J201::id(-m, vd - m) > m) lo = m; else hi = m; }
  const double vs = 0.5 * (lo + hi); std::printf("op: vs %.5f vd %.5f\n", vs, stage(0, vs, vdd, rd));
  FILE* f = std::fopen("jfet_cpp.txt", "w"); for (double vg = -3; vg <= 1.0001; vg += 0.004) std::fprintf(f, "%g %g\n", vg, stage(vg, vs, vdd, rd)); std::fclose(f); }
