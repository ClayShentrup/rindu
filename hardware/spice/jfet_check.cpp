// The engine's J201 (source/dsp/JfetKit.h: since 2.2 the smooth-cutoff Parker-Skellern channel, rootstock::dsp::j201::kSmooth)
// in a common-source stage (24 V, 22k drain, 100R source bypassed: V1), its DC transfer written to jfet_cpp.txt for
// jfet_check.py to compare with ngspice's J201X (j201_ps.lib) on the same stage. Also the raw drain current on a grid
// (jfet_cpp_id.txt). Build: clang++ -std=c++20 -O2 jfet_check.cpp -o jfet_check. SPDX-License-Identifier: AGPL-3.0-or-later
#include <cmath>
#include <cstdio>
#include "../../source/dsp/JfetKit.h"
using jk::J201;
// common source, source held at vs (bypassed): solve vd = vdd - Rd * id(vg - vs, vd - vs) by bisection
double stage(double vg, double vs, double vdd, double rd) {
  double lo = vs, hi = vdd;
  for (int i = 0; i < 100; ++i) { const double m = 0.5 * (lo + hi); if (vdd - rd * J201::id(vg - vs, m - vs) > m) lo = m; else hi = m; }
  return 0.5 * (lo + hi);
}
int main() { const double vdd = 24, rd = 22e3, rs = 100;
  // DC operating point with Rs: vs = Rs * id
  double lo = 0, hi = 1; for (int i = 0; i < 100; ++i) { const double m = 0.5 * (lo + hi); const double vd = stage(0, m, vdd, rd); if (rs * J201::id(-m, vd - m) > m) lo = m; else hi = m; }
  const double vs = 0.5 * (lo + hi); std::printf("op: vs %.6f vd %.6f\n", vs, stage(0, vs, vdd, rd));
  FILE* f = std::fopen("jfet_cpp.txt", "w"); for (int k = 0; k <= 1000; ++k) { const double vg = -3 + 0.004 * k; std::fprintf(f, "%.6f %.12g\n", vg, stage(vg, vs, vdd, rd)); } std::fclose(f);
  FILE* g = std::fopen("jfet_cpp_id.txt", "w");
  for (double vds : {0.05, 0.3, 1.0, 10.0}) for (int k = 0; k <= 90; ++k) { const double vgs = -1.3 + 0.02 * k; std::fprintf(g, "%g %.6f %.15g\n", vds, vgs, J201::id(vgs, vds)); }
  std::fclose(g); }
