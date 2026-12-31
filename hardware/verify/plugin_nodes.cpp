// Run the plugin's engine (Rindu.h) on a raw input at the 384 kHz inner rate (its amp() directly, no oversampling filters; the
// cab's inner-rate low-passes are part of amp() since v2.2 but come after every probed node) and
// write the nodes it reports through its probe: V1 drain, follower, Clip node, stack out, both phase-inverter drains, the power
// stage across its limiter, the speaker before and after the rails, and the power pair's rail (Sag).
// Settings: volume treble bass body cut master clip glass sag.
// (2.2 fidelity) plugin_nodes --fid WHAT: the engine's own numbers for verify_rindu.py fid, one row per line: j201 (the device's
// terminal current on a grid: vgs vds id), gate (a gate junction's current: v ig), rest (the operating point after prepare: name value), power (the power pair driven
// differentially about its bias, through the limiter: x, the exact Thevenin solve, the engine's table), rail (the LM3886's rail law).
#include <algorithm>
#include <array>
#include <cmath>
#include <complex>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <vector>
#define private public
#include "../../source/dsp/Rindu.h"
#undef private
static int fid(const char* what) {
  if (!std::strcmp(what, "j201")) {
    for (int g = 0; g <= 20; ++g) for (int k = 0; k <= 600; ++k) { const double vgs = -0.8 + 0.05 * g, vds = 0.05 * k; std::printf("%.4f %.4f %.17g\n", vgs, vds, jk::J201::id(vgs, vds)); }
    return 0;
  }
  if (!std::strcmp(what, "gate")) { for (int k = 0; k <= 2900; ++k) { const double v = -5 + 0.002 * k; std::printf("%.4f %.17g\n", v, jk::J201::ig(v)); } return 0; }
  rnd::Params p; p.clip = 0; p.glass = 0; p.sag = 0; rnd::Engine e; e.setParams(p); e.prepare(96000);
  if (!std::strcmp(what, "rest")) {
    jk::GainFollower t = e.tb; t.prepare(e.FSI);   // (the table path leaves the stage object's drain unset: its own operating point)
    std::printf("d1 %.9f\ns1 %.9f\nd2 %.9f\ns2 %.9f\nf %.9f\n", e.v1.vd, e.v1.vs, t.a.vd, t.a.vs, t.vf);
    std::printf("pd1 %.9f\npd2 %.9f\npt %.9f\nqd1 %.9f\nqd2 %.9f\nqt %.9f\nvsg %.9f\nb4s %.9f\n", e.pi.d1(), e.pi.d2(), e.pi.vt, e.pp.d1(), e.pp.d2(), e.pp.vt, e.vSag,
                e.vSag * rnd::Engine::kBiasS - rnd::Engine::kBiasN);
    return 0;
  }
  if (!std::strcmp(what, "power")) {
    rnd::JPair q = e.pp; q.settle(4); const double q1 = q.d1(), q2 = q.d2(); const double rth = 2 * q.Rd;
    for (int k = -600; k <= 600; ++k) {
      const double x = 0.01 * k; q.solve(4 + x / 2, 4 - x / 2); const double vo = (q.d1() - q.d2()) - (q1 - q2);
      const double vl = vo - jk::diodeString(vo, rth + rnd::Engine::kLimR, jk::J201::Is, rnd::Engine::kLimN * jk::VT, jk::J201::Is, rnd::Engine::kLimN * jk::VT) * rth;
      rnd::Adaa ad; double il = 0; if (!e.tLim->adaa(vo, ad, il)) il = e.limiter(vo);
      std::printf("%.4f %.12f %.12f\n", x, vl, vo - il * rth);
    }
    return 0;
  }
  if (!std::strcmp(what, "rail")) { for (int k = -2000; k <= 2000; ++k) std::printf("%.4f %.12f\n", 0.01 * k, rnd::Engine::rail(0.01 * k, rnd::Engine::kRail)); return 0; }
  std::fprintf(stderr, "plugin_nodes --fid: unknown %s\n", what); return 2;
}
int main(int argc, char** argv) {
  if (argc >= 3 && !std::strcmp(argv[1], "--fid")) return fid(argv[2]);
  rnd::Params p; p.volume = atof(argv[3]); p.treble = atof(argv[4]); p.bass = atof(argv[5]); p.body = atof(argv[6]);
  p.cut = atof(argv[7]); p.master = atof(argv[8]); p.clip = atof(argv[9]); p.glass = atof(argv[10]); p.sag = atof(argv[11]);
  rnd::Engine e; e.setParams(p); e.prepare(96000);   // 96 kHz x 4: the 384 kHz inner rate verify_rindu.py runs at (knobs first: set after prepare, Master would glide in tick(), which this skips)
  if (e.FSI != 384000) { std::fprintf(stderr, "inner rate %g, not 384 kHz\n", e.FSI); return 1; }
  FILE* f = std::fopen(argv[1], "rb"); std::vector<double> x; double t; while (std::fread(&t, 8, 1, f) == 1) x.push_back(t); std::fclose(f);
  FILE* o = std::fopen(argv[2], "wb"); double row[11] = {}; e.probe = row;
  for (double u : x) { e.amp(u); std::fwrite(row, 8, 11, o); }
  std::fclose(o);
}
