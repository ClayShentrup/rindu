// SPDX-License-Identifier: AGPL-3.0-or-later
#include "PluginProcessor.h"
#include "PluginEditor.h"

RinduProcessor::RinduProcessor()
    : AudioProcessor(BusesProperties()
                         .withInput("Input", juce::AudioChannelSet::stereo(), true)
                         .withOutput("Output", juce::AudioChannelSet::stereo(), true)),
      apvts(*this, nullptr, "Rindu", createLayout()) {}

juce::AudioProcessorValueTreeState::ParameterLayout RinduProcessor::createLayout() {
    using namespace juce;
    AudioProcessorValueTreeState::ParameterLayout l;
    auto knob = [&](const char* id, const char* name, float def) {
        l.add(std::make_unique<AudioParameterFloat>(ParameterID{id, 1}, name, NormalisableRange<float>(0.f, 10.f, 0.1f), def));
    };
    knob("volume", "Volume", 3.f);
    knob("treble", "Treble", 6.f);
    knob("bass", "Bass", 4.f);
    knob("body", "Body", 3.f);
    knob("cut", "Cut", 3.f);
    knob("master", "Master", 7.f);
    knob("glass", "Glass", 2.f);
    knob("clip", "Clip", 0.f);
    knob("chorus", "Chorus", 3.f);
    knob("rate", "Chorus rate", 3.f);
    knob("echo", "Echo", 3.f);
    l.add(std::make_unique<AudioParameterFloat>(ParameterID{"time", 1}, "Echo time (ms)", NormalisableRange<float>(60.f, 1000.f, 1.f, 0.6f), 380.f));
    knob("repeats", "Repeats", 4.f);
    knob("hall", "Reverb", 4.f);
    knob("decay", "Reverb decay", 5.f);
    knob("swell", "Swell", 0.f);
    l.add(std::make_unique<AudioParameterFloat>(ParameterID{"output", 1}, "Output (dB)", NormalisableRange<float>(-24.f, 12.f, 0.1f), 0.f));
    l.add(std::make_unique<AudioParameterFloat>(ParameterID{"involts", 1}, "Input: volts at 0 dBFS", NormalisableRange<float>(0.1f, 4.f, 0.01f), 1.6f));
    knob("sag", "Sag", 0.f);   // v2.1 (added last, so hosts keep the earlier parameters' indices)
    // v2.2: the pedal in front, the chorus's feedback, the echo's age, the reverb's shimmer (added last, as above)
    knob("drive", "Drive", 0.f);
    knob("fuzz", "Fuzz", 0.f);
    knob("level", "Pedal level", 5.f);
    knob("chfb", "Chorus feedback", 0.f);
    knob("age", "Echo age", 3.f);
    knob("shimmer", "Shimmer", 0.f);
    return l;
}

rnd::Params RinduProcessor::readParams() const {
    auto v = [&](const char* id) { return (double)apvts.getRawParameterValue(id)->load(); };
    rnd::Params p;
    p.volume = v("volume"); p.treble = v("treble"); p.bass = v("bass"); p.body = v("body");
    p.cut = v("cut"); p.master = v("master"); p.glass = v("glass"); p.clip = v("clip");
    p.drive = v("drive"); p.fuzz = v("fuzz"); p.level = v("level");
    p.chorus = v("chorus"); p.rate = v("rate"); p.chorusFb = v("chfb");
    p.delayMix = v("echo"); p.delayMs = v("time"); p.feedback = v("repeats"); p.age = v("age");
    p.hallMix = v("hall"); p.decay = v("decay"); p.shimmer = v("shimmer"); p.swell = v("swell"); p.sag = v("sag");
    p.trimDb = v("output"); p.inputVolts = v("involts");
    return p;
}

void RinduProcessor::prepareToPlay(double sampleRate, int samplesPerBlock) {
    engine.setParams(readParams());
    engine.prepare(sampleRate);
    const size_t n = (size_t)juce::jmax(1, samplesPerBlock);
    mono.assign(n, 0.f); outL.assign(n, 0.f); outR.assign(n, 0.f);
    meterCoef = 1.0 - std::exp(-1.0 / (0.25 * sampleRate));
}

bool RinduProcessor::isBusesLayoutSupported(const BusesLayout& layouts) const {
    const auto out = layouts.getMainOutputChannelSet(), in = layouts.getMainInputChannelSet();
    if (out != juce::AudioChannelSet::mono() && out != juce::AudioChannelSet::stereo()) return false;
    return in == juce::AudioChannelSet::mono() || in == juce::AudioChannelSet::stereo();
}

void RinduProcessor::processBlock(juce::AudioBuffer<float>& buffer, juce::MidiBuffer&) {
    juce::ScopedNoDenormals noDenormals;
    const int n = buffer.getNumSamples();
    const int nin = getTotalNumInputChannels(), nout = getTotalNumOutputChannels();
    if ((int)mono.size() < n) { mono.resize((size_t)n); outL.resize((size_t)n); outR.resize((size_t)n); }
    for (int i = 0; i < n; ++i) {
        float s = 0;
        for (int c = 0; c < nin; ++c) s += buffer.getReadPointer(c)[i];
        mono[(size_t)i] = nin > 0 ? s / (float)nin : 0.f;
    }
    engine.setParams(readParams());
    engine.process(mono.data(), outL.data(), outR.data(), n);
    for (int i = 0; i < n; ++i) { const double a = 0.5 * (std::abs(outL[(size_t)i]) + std::abs(outR[(size_t)i])); meter += meterCoef * (a - meter); }
    level.store((float)meter);
    if (nout == 1) {
        for (int i = 0; i < n; ++i) buffer.getWritePointer(0)[i] = 0.5f * (outL[(size_t)i] + outR[(size_t)i]);
    } else {
        buffer.copyFrom(0, 0, outL.data(), n);
        buffer.copyFrom(1, 0, outR.data(), n);
        for (int c = 2; c < nout; ++c) buffer.clear(c, 0, n);
    }
}

// ------------------------------------------------------------------ presets
namespace {
struct Preset { const char* name; std::vector<std::pair<const char*, float>> v; };
// volume treble bass body cut master glass clip sag | drive fuzz level | chorus rate feedback | echo time repeats age |
// reverb decay shimmer | swell
#define PRESET(n, vo, tr, ba, bo, cu, ma, gl, cl, sa, dr, fz, lv, ch, ra, cf, ec, ti, re, ag, rv, de, sh, sw) \
    Preset{n, {{"volume", vo}, {"treble", tr}, {"bass", ba}, {"body", bo}, {"cut", cu}, {"master", ma}, {"glass", gl}, {"clip", cl}, {"sag", sa}, \
               {"drive", dr}, {"fuzz", fz}, {"level", lv}, {"chorus", ch}, {"rate", ra}, {"chfb", cf}, {"echo", ec}, {"time", ti}, \
               {"repeats", re}, {"age", ag}, {"hall", rv}, {"decay", de}, {"shimmer", sh}, {"swell", sw}}}
const std::vector<Preset>& presets() {
    // every preset names every knob (a missing one would keep whatever the last preset left)
    static const std::vector<Preset> p = {
        PRESET("Kintsugi Station",     3, 6, 4, 3, 3, 7, 2, 0, 0,   0, 0, 5,   3, 3, 0,   3, 380, 4, 3,   4, 5, 0,   0),
        PRESET("Dimension Wash",       3, 6, 4, 3, 3, 7, 3, 0, 0,   0, 0, 5,   4, 2, 0,   2, 420, 3, 2,   6, 7, 0,   0),
        PRESET("Blue Cascade",         3, 6, 4, 3, 3, 7, 2, 0, 0,   0, 0, 5,   5, 3, 2,   6, 440, 6, 2,   6, 8, 2,   0),
        PRESET("Underwater Glass",     4, 6, 4, 6, 2, 6, 7, 0, 0,   0, 0, 5,   8, 2.5, 6, 3, 300, 4, 4,   4, 6, 0,   0),
        PRESET("Tape and Embers",      4, 5, 5, 7, 4, 8, 2, 0, 2,   3, 0, 5,   2, 2, 0,   4, 360, 5, 9,   3, 5, 0,   0),
        PRESET("Honey and Fuzz",       3, 6, 4, 5, 4, 7, 2, 0, 0,   6, 5, 5,   3, 3, 0,   4, 480, 5, 6,   5, 6, 0,   0),
        PRESET("Swell and Cathedral",  4, 5, 4, 6, 3, 6, 6, 3, 0,   0, 0, 5,   3, 2, 0,   5, 520, 6, 3,   8, 9, 4,   6),
        PRESET("Bare Chime",           2, 6, 4, 2, 2, 7, 0, 0, 0,   0, 0, 5,   0, 3, 0,   0, 380, 4, 3,   0, 5, 0,   0),
    };
    return p;
}
}
int RinduProcessor::getNumPrograms() { return (int)presets().size(); }
const juce::String RinduProcessor::getProgramName(int i) { return juce::isPositiveAndBelow(i, (int)presets().size()) ? presets()[(size_t)i].name : ""; }
void RinduProcessor::setCurrentProgram(int i) {
    if (!juce::isPositiveAndBelow(i, (int)presets().size())) return;
    program = i;
    for (auto& [id, val] : presets()[(size_t)i].v)
        if (auto* prm = apvts.getParameter(id)) prm->setValueNotifyingHost(prm->convertTo0to1(val));
}

juce::AudioProcessorEditor* RinduProcessor::createEditor() { return new RinduEditor(*this); }

void RinduProcessor::getStateInformation(juce::MemoryBlock& destData) {
    if (auto xml = apvts.copyState().createXml()) copyXmlToBinary(*xml, destData);
}
void RinduProcessor::setStateInformation(const void* data, int sizeInBytes) {
    if (auto xml = getXmlFromBinary(data, sizeInBytes))
        if (xml->hasTagName(apvts.state.getType())) {
            apvts.replaceState(juce::ValueTree::fromXml(*xml));
            // replaceState skips a parameter whose rounded value already matches (a switch left at 0.48 reads as "off"),
            // so write every stored value back explicitly
            for (auto* p : getParameters())
                if (auto* rp = dynamic_cast<juce::RangedAudioParameter*>(p))
                    if (auto* v = apvts.getRawParameterValue(rp->getParameterID()))
                        rp->setValueNotifyingHost(rp->convertTo0to1(v->load()));
        }
}

#ifndef RINDU_NO_PLUGIN_ENTRY
juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter() { return new RinduProcessor(); }
#endif
