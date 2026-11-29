// Run the plugin's engine (Rindu.h) on a raw input at the 384 kHz inner rate (its amp() directly, no oversampling filters; the
// cab's inner-rate low-passes are part of amp() since v2.2 but come after every probed node) and
// write the nodes it reports through its probe: V1 drain, follower, Clip node, stack out, both phase-inverter drains, the power
// stage across its limiter, the speaker before and after the rails, and the power pair's rail (Sag).
// Settings: volume treble bass body cut master clip glass sag.
#define private public
#include "../../source/dsp/Rindu.h"
#undef private
#include <cstdio>
#include <cstdlib>
#include <vector>
int main(int argc, char** argv) {
  rnd::Params p; p.volume = atof(argv[3]); p.treble = atof(argv[4]); p.bass = atof(argv[5]); p.body = atof(argv[6]);
  p.cut = atof(argv[7]); p.master = atof(argv[8]); p.clip = atof(argv[9]); p.glass = atof(argv[10]); p.sag = atof(argv[11]);
  rnd::Engine e; e.setParams(p); e.prepare(96000);   // 96 kHz x 4: the 384 kHz inner rate verify_rindu.py runs at (knobs first: set after prepare, Master would glide in tick(), which this skips)
  if (e.FSI != 384000) { std::fprintf(stderr, "inner rate %g, not 384 kHz\n", e.FSI); return 1; }
  FILE* f = std::fopen(argv[1], "rb"); std::vector<double> x; double t; while (std::fread(&t, 8, 1, f) == 1) x.push_back(t); std::fclose(f);
  FILE* o = std::fopen(argv[2], "wb"); double row[11] = {}; e.probe = row;
  for (double u : x) { e.amp(u); std::fwrite(row, 8, 11, o); }
  std::fclose(o);
}
