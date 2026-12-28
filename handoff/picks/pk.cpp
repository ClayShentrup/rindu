// the pick tool: build it against any version of the source with -I REPO: bank of picks x gains, terminals out, float32
#include "source/dsp/Rindu.h"
#include "tools/cli_params.h"
#include <iostream>
#include <sstream>
#include <memory>
struct Seg { int n, on; std::vector<float> x; };
int main(int, char** argv) {
    FILE* f = std::fopen(argv[1], "rb"); int ns; std::fread(&ns, 4, 1, f); std::vector<Seg> S(ns);
    for (auto& s : S) { std::fread(&s.n, 4, 1, f); std::fread(&s.on, 4, 1, f); s.x.resize(s.n); std::fread(s.x.data(), 4, s.n, f); }
    std::string line;
    while (std::getline(std::cin, line)) {
        auto a = line.find(';'), b = line.find(';', a + 1); std::vector<double> g; std::string t;
        for (std::stringstream q(line.substr(a + 1, b - a - 1)); std::getline(q, t, ',');) g.push_back(std::stod(t));
        rnd::Params p; p.cabMode = 0; for (std::stringstream q(line.substr(b + 1)); q >> t;) applyKnob(p, t);
        auto e = std::make_unique<rnd::Engine>(); e->setParams(p); e->prepare(48000); std::vector<float> o;
        for (auto& s : S) for (double db : g) {
            e->reset(); const double k = std::pow(10.0, db / 20); o.clear();
            for (int i = 0; i < s.n; ++i) { double l, r; e->tick(k * s.x[i], l, r); o.push_back((float)l); }
            std::fwrite(o.data(), 4, o.size(), stdout);
        }
        std::fflush(stdout); std::fprintf(stderr, "guard %d | %s\n", e->guardTrips(), line.substr(b + 1).c_str());
    }
}
