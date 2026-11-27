// SPDX-License-Identifier: AGPL-3.0-or-later
#include "PluginProcessor.h"
#include "PluginEditor.h"

KintsugiProcessor::KintsugiProcessor()
    : AudioProcessor(BusesProperties()
                         .withInput("Input", juce::AudioChannelSet::stereo(), true)
                         .withOutput("Output", juce::AudioChannelSet::stereo(), true)),
      apvts(*this, nullptr, "Kintsugi", createLayout()) {}

juce::AudioProcessorValueTreeState::ParameterLayout KintsugiProcessor::createLayout() {
    using namespace juce;
    AudioProcessorValueTreeState::ParameterLayout l;
    auto knob = [&](const char* id, const char* name, float def) {
        l.add(std::make_unique<AudioParameterFloat>(ParameterID{id, 1}, name, NormalisableRange<float>(0.f, 10.f, 0.1f), def));
    };
    l.add(std::make_unique<AudioParameterChoice>(ParameterID{"voice", 1}, "Voice", StringArray{"Chime", "Glass", "Ember"}, 0));
    knob("volume", "Volume", 2.f);
    knob("treble", "Treble", 6.f);
    knob("middle", "Middle", 5.f);
    knob("bass", "Bass", 4.f);
    knob("cut", "Cut (Chime)", 2.f);
    knob("master", "Master (Ember)", 5.f);
    l.add(std::make_unique<AudioParameterBool>(ParameterID{"bright", 1}, "Bright (Glass)", false));
    knob("chorus", "Chorus", 3.f);
    knob("rate", "Chorus rate", 3.f);
    knob("echo", "Echoes", 3.f);
    l.add(std::make_unique<AudioParameterFloat>(ParameterID{"time", 1}, "Echo time (ms)", NormalisableRange<float>(60.f, 900.f, 1.f, 0.6f), 250.f));
    knob("repeats", "Repeats", 4.f);
    knob("hall", "Hall", 3.f);
    knob("decay", "Hall decay", 6.f);
    knob("swell", "Swell", 0.f);
    l.add(std::make_unique<AudioParameterFloat>(ParameterID{"output", 1}, "Output (dB)", NormalisableRange<float>(-24.f, 12.f, 0.1f), 0.f));
    l.add(std::make_unique<AudioParameterFloat>(ParameterID{"involts", 1}, "Input: volts at 0 dBFS", NormalisableRange<float>(0.1f, 4.f, 0.01f), 1.6f));
    return l;
}

kin::Params KintsugiProcessor::readParams() const {
    auto v = [&](const char* id) { return (double)apvts.getRawParameterValue(id)->load(); };
    kin::Params p;
    p.voice = (int)v("voice"); p.volume = v("volume"); p.treble = v("treble"); p.middle = v("middle"); p.bass = v("bass");
    p.cut = v("cut"); p.master = v("master"); p.bright = v("bright") > 0.5;
    p.chorus = v("chorus"); p.rate = v("rate"); p.delayMix = v("echo"); p.delayMs = v("time"); p.feedback = v("repeats");
    p.hallMix = v("hall"); p.decay = v("decay"); p.swell = v("swell");
    p.trimDb = v("output"); p.inputVolts = v("involts");
    return p;
}

void KintsugiProcessor::prepareToPlay(double sampleRate, int samplesPerBlock) {
    engine.setParams(readParams());
    engine.prepare(sampleRate);
    const size_t n = (size_t)juce::jmax(1, samplesPerBlock);
    mono.assign(n, 0.f); outL.assign(n, 0.f); outR.assign(n, 0.f);
    meterCoef = 1.0 - std::exp(-1.0 / (0.25 * sampleRate));
}

bool KintsugiProcessor::isBusesLayoutSupported(const BusesLayout& layouts) const {
    const auto out = layouts.getMainOutputChannelSet(), in = layouts.getMainInputChannelSet();
    if (out != juce::AudioChannelSet::mono() && out != juce::AudioChannelSet::stereo()) return false;
    return in == juce::AudioChannelSet::mono() || in == juce::AudioChannelSet::stereo();
}

void KintsugiProcessor::processBlock(juce::AudioBuffer<float>& buffer, juce::MidiBuffer&) {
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
const std::vector<Preset>& presets() {
    static const std::vector<Preset> p = {
        {"Kintsugi Station", {{"voice", 0}, {"volume", 2}, {"treble", 6}, {"bass", 4}, {"cut", 2}, {"chorus", 3}, {"rate", 3}, {"echo", 3}, {"time", 250}, {"repeats", 4}, {"hall", 3}, {"decay", 6}, {"swell", 0}}},
        {"Bare Chime", {{"voice", 0}, {"volume", 2}, {"treble", 6}, {"bass", 4}, {"cut", 2}, {"chorus", 0}, {"echo", 0}, {"hall", 0}, {"swell", 0}}},
        {"Glass and Water", {{"voice", 1}, {"volume", 5}, {"treble", 6}, {"middle", 5}, {"bass", 4}, {"chorus", 5}, {"rate", 3}, {"echo", 2}, {"time", 330}, {"repeats", 3}, {"hall", 3}, {"decay", 5}, {"swell", 0}}},
        {"Ember, Warm", {{"voice", 2}, {"volume", 3}, {"treble", 5}, {"bass", 5}, {"master", 5}, {"chorus", 0}, {"echo", 2}, {"time", 380}, {"repeats", 3}, {"hall", 2}, {"decay", 4}, {"swell", 0}}},
        {"Cascade", {{"voice", 0}, {"volume", 2}, {"treble", 6}, {"bass", 4}, {"cut", 3}, {"chorus", 6}, {"rate", 2}, {"echo", 6}, {"time", 260}, {"repeats", 6}, {"hall", 5}, {"decay", 8}, {"swell", 0}}},
        {"Swell and Cathedral", {{"voice", 1}, {"volume", 5}, {"treble", 5}, {"middle", 5}, {"bass", 4}, {"chorus", 3}, {"rate", 2}, {"echo", 5}, {"time", 480}, {"repeats", 6}, {"hall", 7}, {"decay", 10}, {"swell", 6}}},
        {"Torn Chime", {{"voice", 0}, {"volume", 6}, {"treble", 5}, {"bass", 4}, {"cut", 4}, {"chorus", 2}, {"echo", 3}, {"time", 250}, {"repeats", 4}, {"hall", 3}, {"decay", 5}, {"swell", 0}}},
    };
    return p;
}
}
int KintsugiProcessor::getNumPrograms() { return (int)presets().size(); }
const juce::String KintsugiProcessor::getProgramName(int i) { return juce::isPositiveAndBelow(i, (int)presets().size()) ? presets()[(size_t)i].name : ""; }
void KintsugiProcessor::setCurrentProgram(int i) {
    if (!juce::isPositiveAndBelow(i, (int)presets().size())) return;
    program = i;
    for (auto& [id, val] : presets()[(size_t)i].v)
        if (auto* prm = apvts.getParameter(id)) prm->setValueNotifyingHost(prm->convertTo0to1(val));
}

juce::AudioProcessorEditor* KintsugiProcessor::createEditor() { return new KintsugiEditor(*this); }

void KintsugiProcessor::getStateInformation(juce::MemoryBlock& destData) {
    if (auto xml = apvts.copyState().createXml()) copyXmlToBinary(*xml, destData);
}
void KintsugiProcessor::setStateInformation(const void* data, int sizeInBytes) {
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

#ifndef KINTSUGI_NO_PLUGIN_ENTRY
juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter() { return new KintsugiProcessor(); }
#endif
