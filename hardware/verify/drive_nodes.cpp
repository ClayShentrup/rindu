// Run the plugin's pedal (Rindu.h rnd::Pedal) on a raw input at the 384 kHz inner rate and write the nodes it reports through
// its probe: the first stage's follower, the overdrive and fuzz outputs (after their tone filters), the pedal's output, and the
// three gates. Settings: drive fuzz level.
#include "../../source/dsp/Rindu.h"
#include <cstdio>
#include <cstdlib>
#include <vector>
int main(int argc, char** argv) {
  rnd::Pedal p; p.prepare(384000); p.set(rnd::knobMap(rnd::kDriveKnob, atof(argv[3])), atof(argv[4]), atof(argv[5])); p.reset();   // (the knob through Rindu.h's map, as the engine reads it)
  FILE* f = std::fopen(argv[1], "rb"); std::vector<double> x; double t; while (std::fread(&t, 8, 1, f) == 1) x.push_back(t); std::fclose(f);
  FILE* o = std::fopen(argv[2], "wb"); double row[7] = {}; p.probe = row;
  for (double u : x) { p.tick(u); std::fwrite(row, 8, 7, o); }
  std::fclose(o);
}
