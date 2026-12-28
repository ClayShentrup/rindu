// state_tests — the plug-in's state hooks (PluginProcessor.cpp get/setStateInformation) on the processor itself:
//   a state of this version saved and reloaded gives back exactly the same knobs (no second migration), and saves the same bytes;
//   a 2.2 state (potLaws="2.2") has its Treble moved once to the number with the same network, and nothing else moved;
//   a 2.1 state (no potLaws attribute) is moved once to today's numbers (RinduMigrate.h) and then carries the attribute;
//   a knob a 2.1 state lacks reads as 2.1.1's default; the knobs new in 2.2 take their defaults;
//   the editor's 0.1-step knobs don't round a migrated value when it opens.
// SPDX-License-Identifier: AGPL-3.0-or-later
#include <juce_gui_basics/juce_gui_basics.h>
#include "../source/PluginProcessor.h"
#include "../source/PluginEditor.h"
#include "../source/dsp/RinduMigrate.h"

static int failures = 0;
static void check(bool ok, const char* name, const char* fmt, double value, double limit) {
    std::printf("  %s  %-60s ", ok ? "pass" : "FAIL", name);
    std::printf(fmt, value, limit); std::printf("\n");
    if (!ok) ++failures;
}
static float get(RinduProcessor& p, const char* id) { return p.apvts.getRawParameterValue(id)->load(); }
static void set(RinduProcessor& p, const char* id, float v) { auto* r = p.apvts.getParameter(id); r->setValueNotifyingHost(r->convertTo0to1(v)); }
static juce::MemoryBlock save(RinduProcessor& p) { juce::MemoryBlock m; p.getStateInformation(m); return m; }
static void load(RinduProcessor& p, const juce::MemoryBlock& m) { p.setStateInformation(m.getData(), (int)m.getSize()); }
static std::map<juce::String, float> all(RinduProcessor& p) {
    std::map<juce::String, float> m;
    for (auto* q : p.getParameters()) if (auto* r = dynamic_cast<juce::RangedAudioParameter*>(q)) m[r->getParameterID()] = get(p, r->getParameterID().toRawUTF8());
    return m;
}
// a state as 2.1.1 saved it: <Rindu><PARAM id=".." value=".."/>...</Rindu>, no potLaws
static juce::MemoryBlock legacy(const std::vector<std::pair<const char*, double>>& v) {
    juce::XmlElement x("Rindu");
    for (auto& [id, val] : v) { auto* c = x.createNewChildElement("PARAM"); c->setAttribute("id", id); c->setAttribute("value", val); }
    juce::MemoryBlock m; juce::AudioProcessor::copyXmlToBinary(x, m); return m;
}

int main() {
    juce::ScopedJuceInitialiser_GUI gui;
    namespace mg = rnd::migrate;

    {   // this version's own state: round trip
        RinduProcessor a;
        const std::pair<const char*, float> v[] = {{"volume", 4.637f}, {"treble", 6.123f}, {"bass", 2.37f}, {"body", 5.56f}, {"glass", 7.1234f}, {"clip", 3.3f}, {"sag", 2.2f},
                                                   {"drive", 1.93f}, {"time", 412.f}, {"decay", 7.333f}, {"rate", 6.385f}, {"cabmode", 1.f}, {"output", -3.5f}};
        for (auto& [id, val] : v) set(a, id, val);
        const auto m1 = save(a);
        auto xml = juce::AudioProcessor::getXmlFromBinary(m1.getData(), (int)m1.getSize());
        check(xml && xml->getStringAttribute("potLaws") == "2.3", "a state is saved with potLaws=\"2.3\"", "%.0f%.0f", 0, 0);
        // the same knob set: each parameter within a float's step of its normalized value (JUCE keeps a parameter as a float in
        // 0..1, so a value set by number moves by an ulp on its way through; nothing moves more), and from then on bit-exact
        RinduProcessor b; load(b, m1);
        auto norm = [](RinduProcessor& p, const char* id) { return p.apvts.getParameter(id)->getValue(); };
        double worst = 0;
        for (auto& [id, val] : all(a)) worst = std::max(worst, (double)std::abs(norm(b, id.toRawUTF8()) - norm(a, id.toRawUTF8())));
        check(worst <= 2.4e-7, "state reloaded: every parameter the same (normalized)", "%.2g apart at worst (limit %.1g, 4 float ulps at 1)", worst, 2.4e-7);
        double kept = 0; for (auto& [id, val] : v) kept = std::max(kept, (double)std::abs(get(b, id) - val) / std::max(1.f, std::abs(val)));
        check(kept < 1e-6, "state reloaded: the values set (off the 0.1 steps) kept", "%.2g relative (limit %.0g)", kept, 1e-6);
        const auto m2 = save(b);
        check(m1 == m2, "state reloaded and saved: the same bytes (no second migration)", "%.0f%.0f", 0, 0);
        RinduProcessor c; load(c, m2); load(c, save(c)); int diff2 = 0;
        for (auto& [id, val] : all(b)) if (get(c, id.toRawUTF8()) != val) { ++diff2; std::printf("        %s: %.9g then %.9g\n", id.toRawUTF8(), val, get(c, id.toRawUTF8())); }
        check(diff2 == 0, "state reloaded twice more: bit-identical knobs", "%.0f differ%.0f", diff2, 0);
    }

    {   // a 2.1 state: migrated once, then carries the attribute
        // 2.1.1's "Long Sustain, Wide Water" preset as a session would hold it, Sag set too
        const std::vector<std::pair<const char*, double>> old = {{"volume", 4}, {"treble", 6}, {"bass", 4}, {"body", 5}, {"cut", 3}, {"master", 7},
            {"glass", 2}, {"clip", 7}, {"chorus", 5}, {"rate", 2}, {"echo", 6}, {"time", 380}, {"repeats", 7}, {"hall", 7}, {"decay", 9},
            {"swell", 0}, {"output", -2}, {"involts", 1.6}, {"sag", 3}};
        rnd::Params p = mg::v211::pluginDefaults();
        p.volume = 4; p.treble = 6; p.bass = 4; p.body = 5; p.cut = 3; p.master = 7; p.glass = 2; p.clip = 7; p.chorus = 5; p.rate = 2;
        p.delayMix = 6; p.delayMs = 380; p.feedback = 7; p.hallMix = 7; p.decay = 9; p.swell = 0; p.sag = 3; p.trimDb = -2;
        const rnd::Params p211 = p; mg::from211(p);
        RinduProcessor a; load(a, legacy(old));
        const std::pair<const char*, double> want[] = {{"volume", p.volume}, {"treble", p.treble}, {"bass", p.bass}, {"body", p.body}, {"cut", p.cut},
            {"master", p.master}, {"glass", p.glass}, {"clip", p.clip}, {"chorus", p.chorus}, {"rate", p.rate}, {"echo", p.delayMix},
            {"time", p.delayMs}, {"repeats", p.feedback}, {"hall", p.hallMix}, {"decay", p.decay}, {"swell", p.swell}, {"sag", p.sag},
            {"output", p.trimDb}, {"involts", 1.6}};
        double worst = 0; for (auto& [id, val] : want) worst = std::max(worst, std::abs(get(a, id) - val));
        check(worst < 2e-6, "2.1 state: every knob at its new number (RinduMigrate.h)", "%.2g off at worst (float; limit %.0g)", worst, 2e-6);
        // on the circuit: the parameters are floats, so the circuit lands within a float's precision of 2.1.1's
        const double dv = std::abs(rnd::Pots::volumeA(get(a, "volume")) / mg::v211::volumeA(p211.volume) - 1);
        const double dc = std::abs(rnd::Pots::clipR(get(a, "clip")) / mg::v211::clipR(p211.clip) - 1);
        check(dv < 1e-5 && dc < 1e-5, "2.1 state: Volume's divide and Clip's r as 2.1.1's", "%.2g relative (limit %.0g)", std::max(dv, dc), 1e-5);
        const std::pair<const char*, float> fresh[] = {{"drive", 0.f}, {"fuzz", 0.f}, {"level", 5.f}, {"chfb", 0.f}, {"age", 3.f}, {"shimmer", 0.f}, {"cabmode", 2.f}};
        bool def = true; for (auto& [id, val] : fresh) def &= get(a, id) == val;
        check(def, "2.1 state: the knobs new in 2.2 at their defaults (Drive 0)", "%.0f%.0f", 0, 0);
        const auto m = save(a);
        auto xml = juce::AudioProcessor::getXmlFromBinary(m.getData(), (int)m.getSize());
        check(xml && xml->getStringAttribute("potLaws") == "2.3", "2.1 state, saved again: carries potLaws=\"2.3\"", "%.0f%.0f", 0, 0);
        RinduProcessor b; load(b, m); int diff = 0;
        for (auto& [id, val] : all(a)) if (get(b, id.toRawUTF8()) != val) ++diff;
        check(diff == 0, "2.1 state, saved and reopened: not migrated a second time", "%.0f differ%.0f", diff, 0);
        // (2.2) the Output correction shows on the knob, once: the same after a save and two reopens
        { RinduProcessor c; load(c, save(b)); load(c, save(c)); const double o = get(c, "output"), want = p.trimDb;
          check(std::abs(get(a, "output") - want) < 2e-6 && std::abs(o - want) < 2e-6, "2.1 state: Output corrected once (shown; saved and reopened twice)",
                "%.6g dB after reopening (want %.6g)", o, want); }
        // the editor opening on it doesn't round the knobs to its 0.1 steps
        { std::unique_ptr<juce::AudioProcessorEditor> ed(a.createEditor()); }
        int moved = 0; for (auto& [id, val] : want) if (std::abs(get(a, id) - val) > 2e-6) ++moved;
        check(moved == 0, "2.1 state: opening the editor leaves the migrated knobs as they are", "%.0f moved%.0f", moved, 0);
    }

    {   // (2.2) a 2.1 state with Output near the top: the correction is clamped at Output's +12 dB (the session opens that much quieter
        // than it was), and below the top it is exact. The effects off, then 2.1.1's untouched session (its chorus takes it down)
        auto dry = [](double out) { return legacy({{"volume", 3}, {"chorus", 0}, {"echo", 0}, {"hall", 0}, {"output", out}}); };
        rnd::Params p = mg::v211::pluginDefaults(); const rnd::Params u = p; p.chorus = p.delayMix = p.hallMix = 0;
        auto corr = [](rnd::Params q) { const double o = q.trimDb; mg::from211(q); return q.trimDb - o; };
        const double c0 = corr(p), cu = corr(u);
        RinduProcessor a; load(a, dry(11.9)); RinduProcessor b; load(b, dry(10.9)); RinduProcessor c; load(c, dry(12)); RinduProcessor d; load(d, legacy({{"volume", 3}}));
        const double oa = get(a, "output"), ob = get(b, "output"), oc = get(c, "output"), od = get(d, "output");
        std::printf("        Output opened, effects off: +11.9 -> %.9g, +10.9 -> %.9g, +12 -> %.9g; 2.1.1's untouched session -> %.9g\n", oa, ob, oc, od);
        check(c0 > 0.1 && oa == 12 && oc == 12 && std::abs(ob - (10.9 + c0)) < 1e-5 && std::abs(od - cu) < 1e-5,
              "2.1 state's Output: +11.9 and +12 open at +12 (clamped), +10.9 and 0 at their corrections (float, 1e-5)", "%.6g dB from +11.9%.0f", oa, 0);
    }
    {   // a 2.1 state missing knobs (Sag came in 2.1, Treble left out here): those read as 2.1.1's defaults, then migrate
        RinduProcessor a; load(a, legacy({{"volume", 3}, {"bass", 4}, {"body", 3}}));
        rnd::Params p = mg::v211::pluginDefaults(); mg::from211(p);
        const double d = std::max({std::abs(get(a, "treble") - p.treble), std::abs(get(a, "sag") - p.sag), std::abs(get(a, "bass") - p.bass)});
        check(d < 2e-6, "2.1 state missing knobs: 2.1.1's defaults, migrated", "%.2g off (limit %.0g)", d, 2e-6);
    }

    {   // a 2.1 state with Sag 0.1 (past 2.2's travel, so it lands at the switch): still switched in after JUCE's float round
        // trip, and after a save and reload (Clip 0.1: 2.2 has no switch, so past the pot's 1M end, over 0.1)
        RinduProcessor a; load(a, legacy({{"volume", 3}, {"sag", 0.1}, {"clip", 0.1}}));
        RinduProcessor b; load(b, save(a));
        const float s = std::min(get(a, "sag"), get(b, "sag")), c = std::min(get(a, "clip"), get(b, "clip"));
        check(s >= 0.05f, "2.1 state, Sag 0.1: still switched in (>= 0.05)", "%.9g (limit %.2f)", s, 0.05);
        check(c > 0.1f, "2.1 state, Clip 0.1: past 2.2's 1M end (> 0.1)", "%.9g (limit %.2f)", c, 0.1);
        check(rnd::Pots::sagG((double)get(a, "sag")) > 0, "2.1 state, Sag 0.1: the engine's Sag law on (sagG > 0)", "%.9g (limit > %.0f)", rnd::Pots::sagG((double)get(a, "sag")), 0);
    }

    {   // a 2.1 state opened into an instance already running with the 2.2-only knobs moved (and Output, which the state
        // leaves out here): every knob the state lacks back at its default, not this instance's (Output: 2.1.1's default 0, plus
        // the 2.1 session's correction, RinduMigrate.h outputCorrection211)
        RinduProcessor a; rnd::Params q = mg::v211::pluginDefaults(); q.volume = 4; q.bass = 4; q.body = 3; q.sag = 3; mg::from211(q);
        const std::pair<const char*, float> moved[] = {{"drive", 6.f}, {"fuzz", 4.f}, {"level", 8.f}, {"chfb", 5.f}, {"age", 9.f}, {"shimmer", 7.f},
                                                       {"cabmode", 0.f}, {"output", -6.f}, {"involts", 2.5f}};
        for (auto& [id, val] : moved) set(a, id, val);
        load(a, legacy({{"volume", 4}, {"bass", 4}, {"body", 3}, {"sag", 3}}));
        const std::pair<const char*, float> fresh[] = {{"drive", 0.f}, {"fuzz", 0.f}, {"level", 5.f}, {"chfb", 0.f}, {"age", 3.f}, {"shimmer", 0.f},
                                                       {"cabmode", 2.f}, {"output", (float)q.trimDb}, {"involts", 1.6f}};
        int kept = 0; for (auto& [id, val] : fresh) if (std::abs(get(a, id) - val) > 1e-5f) { ++kept; std::printf("        %s: %.9g (default %.9g)\n", id, get(a, id), val); }
        check(kept == 0, "2.1 state into a running instance: missing knobs at their defaults", "%.0f kept%.0f", kept, 0);
    }

    {   // (2.3) a 2.2 state: Treble alone moved, once, to the number with the same network; 2.2's 6.78 and up open at 10
        auto state22 = [](double treble) {
            juce::XmlElement x("Rindu"); x.setAttribute("potLaws", "2.2");
            const std::pair<const char*, double> v[] = {{"volume", 4.5}, {"treble", treble}, {"bass", 2.37}, {"body", 5.56}, {"cut", 1.7}, {"master", 6.4}, {"clip", 3.3},
                                                        {"sag", 2.2}, {"glass", 4}, {"drive", 1.5}, {"fuzz", 2.4}, {"level", 6.1}, {"cabmode", 1}, {"output", -3.5}};
            for (auto& [id, val] : v) { if (treble < 0 && !std::strcmp(id, "treble")) continue; auto* c = x.createNewChildElement("PARAM"); c->setAttribute("id", id); c->setAttribute("value", val); }
            juce::MemoryBlock m; juce::AudioProcessor::copyXmlToBinary(x, m); return m;
        };
        double off = 0, net = 0, others = 0, again = 0;
        for (double t = 0; t <= 10.001; t += 0.1) {
            RinduProcessor a; load(a, state22(t));
            off = std::max(off, std::abs(get(a, "treble") - mg::trebleFrom22(t)));
            const double was = std::min(mg::v22::trebleT22(t), mg::v22::trebleDiv(10));   // (past the end: the end)
            net = std::max(net, std::abs(20 * std::log10(mg::v22::trebleDiv(get(a, "treble")) / was)));
            const std::pair<const char*, double> same[] = {{"volume", 4.5}, {"bass", 2.37}, {"body", 5.56}, {"cut", 1.7}, {"master", 6.4}, {"clip", 3.3}, {"sag", 2.2}, {"glass", 4},
                                                           {"drive", 1.5}, {"fuzz", 2.4}, {"level", 6.1}, {"output", -3.5}};
            for (auto& [id, val] : same) others = std::max(others, std::abs((double)get(a, id) - val));
            RinduProcessor b; load(b, save(a)); again = std::max(again, (double)std::abs(get(b, "treble") - get(a, "treble")));
        }
        check(off < 2e-6, "2.2 state, Treble 0-10: at its new number", "%.2g off at worst (limit %.0g)", off, 2e-6);
        check(net < 1e-4, "2.2 state, Treble 0-10: the same divide in the network", "%.2g dB at worst (limit %.0g)", net, 1e-4);
        check(others < 2e-6, "2.2 state: every other knob where it was", "%.2g off at worst (limit %.0g)", others, 2e-6);
        check(again < 2e-6, "2.2 state, saved and reopened: not moved again", "%.2g off at worst (limit %.0g)", again, 2e-6);
        RinduProcessor d, e, f, fresh; load(d, state22(5)); load(e, state22(8)); load(f, state22(-1));
        check(std::abs(get(d, "treble") - 7) < 2e-6 && get(fresh, "treble") == 7, "2.2's default Treble 5 opens at today's default, 7", "%.9g%.0f", get(d, "treble"), 0);
        check(get(e, "treble") == 10, "2.2's Treble 8 opens at the end, 10", "%.9g%.0f", get(e, "treble"), 0);
        check(std::abs(get(f, "treble") - 7) < 2e-6, "2.2 state without a Treble: the default", "%.9g%.0f", get(f, "treble"), 0);
    }

    {   // a state saved by a 2.2 build from before the potLaws attribute (it holds 2.2-only knobs): a 2.2 state, so only Treble moves
        juce::XmlElement x("Rindu");
        const std::pair<const char*, double> v[] = {{"volume", 4.5}, {"treble", 3.6}, {"bass", 2.37}, {"body", 5.56}, {"clip", 3.3}, {"sag", 2.2}, {"glass", 4},
                                                    {"drive", 1.5}, {"cabmode", 1}};
        for (auto& [id, val] : v) { auto* c = x.createNewChildElement("PARAM"); c->setAttribute("id", id); c->setAttribute("value", val); }
        juce::MemoryBlock m; juce::AudioProcessor::copyXmlToBinary(x, m);
        RinduProcessor a; load(a, m);
        double worst = 0; for (auto& [id, val] : v) worst = std::max(worst, std::abs((double)get(a, id) - (std::strcmp(id, "treble") ? val : mg::trebleFrom22(val))));
        check(worst < 2e-6, "2.2 state without potLaws (holds Drive etc.): only Treble moved", "%.2g off at worst (limit %.0g)", worst, 2e-6);
    }

    std::printf(failures ? "\n%d FAILED\n" : "\nall passed\n", failures);
    return failures ? 1 : 0;
}
