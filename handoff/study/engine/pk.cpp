// study harness: bank of picks x gains through the engine, base-rate output and every node tap, to stdout (float32)
#include "source/dsp/Rindu.h"
#include "tools/cli_params.h"
#include <iostream>
#include <sstream>
#include <chrono>
#include <memory>
struct Seg { int n, on; std::vector<float> x; };
int main(int argc, char** argv) {   // pk BANK ; stdin lines: "nodes;g,g,..;k=v k=v" -> per line, per seg, per gain: [out, node...] interleaved float32
    FILE* f = std::fopen(argv[1], "rb"); int ns; std::fread(&ns, 4, 1, f); std::vector<Seg> S(ns);
    for (auto& s : S) { std::fread(&s.n, 4, 1, f); std::fread(&s.on, 4, 1, f); s.x.resize(s.n); std::fread(s.x.data(), 4, s.n, f); }
    std::string line; auto& T = rnd::tapAll();
    while (std::getline(std::cin, line)) {
        auto a = line.find(';'), b = line.find(';', a + 1); std::vector<int> nd; std::vector<double> g; std::string t;
        for (std::stringstream q(line.substr(0, a)); std::getline(q, t, ',');) if (!t.empty()) nd.push_back(std::stoi(t));
        for (std::stringstream q(line.substr(a + 1, b - a - 1)); std::getline(q, t, ',');) g.push_back(std::stod(t));
        rnd::Params p; p.cabMode = 0; for (double& x : rnd::X) x = 0;
        for (std::stringstream q(line.substr(b + 1)); q >> t;) { if (t[0] == 'X') rnd::X[std::stoi(t.substr(1))] = std::stod(t.substr(t.find('=') + 1)); else applyKnob(p, t); }
        auto t0 = std::chrono::steady_clock::now(); long nsamp = 0;
        const bool fresh = std::getenv("FRESH"); auto ep = std::make_unique<rnd::Engine>(); ep->setParams(p); ep->prepare(48000); T.on = !nd.empty(); float all[rnd::Tap::N]; std::vector<float> o;
        for (auto& s : S) for (double db : g) {
            if (fresh) { ep = std::make_unique<rnd::Engine>(); ep->setParams(p); ep->prepare(48000); } rnd::Engine& e = *ep; e.reset(); const double k = std::pow(10.0, db / 20); o.clear(); o.reserve(s.n * (1 + nd.size())); if (T.on) T.take(all);
            if (rnd::X[57]) { rnd::X[57] = 1; for (int q = 0; q < 12; ++q) rnd::bS[q] = rnd::bN[q] = 0; const double kr = rnd::X[58] ? std::pow(10.0, rnd::X[58] / 20) : k;   // the averages from 50 to 250 ms after the onset (or its end), at this level or at X58 dBFS
                for (int i = 0; i < s.n; ++i) { double l, r; const int bw = (int) rnd::X[76], b0 = bw == 1 ? 0 : bw == 2 ? 960 : bw == 3 ? 4800 : 2400, b1 = bw == 1 ? 960 : bw == 2 ? 4800 : bw == 3 ? 1 << 30 : 12000; rnd::batOn = i > s.on + b0 && i < s.on + b1 && i < s.n - 240; e.tick(kr * s.x[i], l, r); }
                rnd::batOn = false; for (int q = 0; q < 12; ++q) rnd::bH[q] = rnd::bN[q] ? rnd::bS[q] / rnd::bN[q] : 0; if (std::getenv("BATSHOW")) { std::fprintf(stderr, "BAT %g:", db); for (int q = 0; q < 10; ++q) std::fprintf(stderr, " %.4f", rnd::bH[q]); std::fprintf(stderr, "\n"); }
                rnd::X[57] = 2; e.reset(); if (T.on) T.take(all); }
            for (int i = 0; i < s.n; ++i) { double l, r; e.tick(k * s.x[i], l, r); o.push_back((float)l); if (T.on) { T.take(all); for (int j : nd) o.push_back(all[j]); } }
            std::fwrite(o.data(), 4, o.size(), stdout); nsamp += s.n;
        }
        std::fflush(stdout); std::fprintf(stderr, "%.1f s audio in %.1f s, guard %d | %s\n", nsamp / 48000.0, std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count(), ep->guardTrips(), line.c_str());
    }
}
