// static transfer curves of the AC30 phase inverter (long-tailed pair) and the EL84 push-pull power section, from the
// valve reference model (Koren 12AX7, Munro EL84): the shapes the JFET stages must reproduce
#define private public
#include "valve_reference.h"   // the valve engine of Kintsugi 1.x (Koren 12AX7, Munro EL84), kept as the reference
#undef private
#include <cstdio>
using namespace kin;
int main() {
  LTP pi; pi.B = 300; pi.RaA = pi.RaB = 100e3; pi.Rb = 1200; pi.Rt = 47e3; pi.build();
  FILE* f = std::fopen("ltp_valve.txt", "w");
  for (double v = -40; v <= 40.001; v += 0.1) { double a, b; pi.tick(v, a, b); std::fprintf(f, "%g %g %g\n", v, a, b); }
  std::fclose(f);
  // EL84 pair: grid-cathode drive -/+ around the cathode bias, plate supply fixed, output = primary volts into Raa (static solve)
  PushPull pp; pp.Raa = 4000; pp.Rk = 50; pp.Ck = 250e-6; pp.Vnl = 352; pp.Rsup = 150; pp.Cres = 32e-6; pp.Rscreen = 0; pp.perSide = 2; pp.solveDC(384000);
  const double vk = pp.vk, B = pp.B; f = std::fopen("pp_valve.txt", "w");
  for (double v = -30; v <= 30.001; v += 0.05) {
    PushPull q = pp; q.vk = vk; q.B = B; q.V = 0; q.Vp = 0; double out = 0;
    for (int it = 0; it < 4; ++it) { q.vk = vk; q.B = B; out = q.tick(v, -v); }   // static: hold bias and supply
    std::fprintf(f, "%g %g\n", v, out);
  }
  std::fclose(f); std::printf("EL84 bias: cathode %.2f V, supply %.1f V\n", vk, B);
}
