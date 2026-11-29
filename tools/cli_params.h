// the knobs by name, for rindu_cli and rindu_bench: key=value pairs (the plug-in's parameter IDs, and the older names)
#pragma once
#include "../source/dsp/Rindu.h"
#include <cstdio>
#include <cstdlib>
#include <map>
#include <string>

// one key=value into p (unknown keys reported on stderr)
inline void applyKnob(rnd::Params& p, const std::string& a) {
    std::map<std::string, double*> m = {{"volume", &p.volume}, {"treble", &p.treble}, {"body", &p.body}, {"bass", &p.bass}, {"glass", &p.glass},
        {"clip", &p.clip}, {"cut", &p.cut}, {"master", &p.master}, {"sag", &p.sag},
        {"drive", &p.drive}, {"fuzz", &p.fuzz}, {"level", &p.level},
        {"chorus", &p.chorus}, {"rate", &p.rate}, {"chfb", &p.chorusFb},
        {"echo", &p.delayMix}, {"time", &p.delayMs}, {"repeats", &p.feedback}, {"age", &p.age},
        {"reverb", &p.hallMix}, {"hall", &p.hallMix}, {"decay", &p.decay}, {"shimmer", &p.shimmer}, {"swell", &p.swell},
        {"delaymix", &p.delayMix}, {"delayms", &p.delayMs}, {"feedback", &p.feedback}, {"hallmix", &p.hallMix},   // 2.1 names
        {"involts", &p.inputVolts}, {"trim", &p.trimDb}, {"output", &p.trimDb}};
    const auto eq = a.find('='); if (eq == std::string::npos) return;
    const std::string k = a.substr(0, eq); const double v = std::atof(a.c_str() + eq + 1);
    if (k == "cab") p.cabOn = v > 0.5;
    else if (k == "cal_b" || k == "cal_g" || k == "cal_m") {   // Clip's three laws in dB, given directly (tools/clip_calibrate.py)
        p.calOn = true; (k == "cal_b" ? p.calB : k == "cal_g" ? p.calG : p.calM) = v;
    }
    else if (m.count(k)) *m[k] = v; else std::fprintf(stderr, "unknown param %s\n", k.c_str());
}
inline rnd::Params parseParams(int argc, char** argv, int from) {
    rnd::Params p;
    for (int i = from; i < argc; ++i) applyKnob(p, argv[i]);
    return p;
}
