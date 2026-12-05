// SPDX-License-Identifier: AGPL-3.0-or-later
#include "PluginProcessor.h"
#include "PluginEditor.h"
#include "Presets.h"

RinduProcessor::RinduProcessor()
    : AudioProcessor(BusesProperties()
                         .withInput("Input", juce::AudioChannelSet::stereo(), true)
                         .withOutput("Output", juce::AudioChannelSet::stereo(), true)),
      apvts(*this, nullptr, "Rindu", createLayout()) {
    const std::pair<const char*, double rnd::Params::*> ids[] = {
        {"volume", &rnd::Params::volume}, {"treble", &rnd::Params::treble}, {"bass", &rnd::Params::bass}, {"body", &rnd::Params::body},
        {"cut", &rnd::Params::cut}, {"master", &rnd::Params::master}, {"glass", &rnd::Params::glass}, {"clip", &rnd::Params::clip},
        {"drive", &rnd::Params::drive}, {"fuzz", &rnd::Params::fuzz}, {"level", &rnd::Params::level},
        {"chorus", &rnd::Params::chorus}, {"rate", &rnd::Params::rate}, {"chfb", &rnd::Params::chorusFb},
        {"echo", &rnd::Params::delayMix}, {"time", &rnd::Params::delayMs}, {"repeats", &rnd::Params::feedback}, {"age", &rnd::Params::age},
        {"hall", &rnd::Params::hallMix}, {"decay", &rnd::Params::decay}, {"shimmer", &rnd::Params::shimmer}, {"swell", &rnd::Params::swell},
        {"sag", &rnd::Params::sag}, {"output", &rnd::Params::trimDb}, {"involts", &rnd::Params::inputVolts}};
    for (const auto& [id, f] : ids) { raw.push_back(apvts.getRawParameterValue(id)); field.push_back(f); jassert(raw.back() != nullptr); }
    cabRaw = apvts.getRawParameterValue("cabmode"); jassert(cabRaw != nullptr);
}

juce::AudioProcessorValueTreeState::ParameterLayout RinduProcessor::createLayout() {
    using namespace juce;
    AudioProcessorValueTreeState::ParameterLayout l;
    auto knob = [&](const char* id, const char* name, float def) {
        l.add(std::make_unique<AudioParameterFloat>(ParameterID{id, 1}, name, NormalisableRange<float>(0.f, 10.f, 0.1f), def));
    };
    knob("volume", "Volume", 3.f);
    knob("treble", "Treble", 5.f);
    knob("bass", "Bass", 2.f);
    knob("body", "Body", 3.f);
    knob("cut", "Cut", 2.f);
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
    // v2.2.0: "Speaker out", the output switch (Line / Cab / Mic (classic) / Mic (SM57); default Mic (classic), the sound of
    // every earlier version; last, as above)
    l.add(std::make_unique<AudioParameterChoice>(ParameterID{"cabmode", 1}, "Speaker out", StringArray{"Line", "Cab", "Mic (classic)", "Mic (SM57)"}, 2));
    return l;
}

rnd::Params RinduProcessor::readParams() const {
    rnd::Params p;
    for (size_t i = 0; i < raw.size(); ++i) p.*field[i] = (double)raw[i]->load();
    p.cabMode = juce::jlimit(0, 3, (int)std::lround(cabRaw->load()));
    return p;
}

void RinduProcessor::prepareToPlay(double sampleRate, int samplesPerBlock) {
    engine.setParams(readParams());
    engine.prepare(sampleRate);
    setLatencySamples(engine.latencySamples());   // (2.2) the swell's 0.25 ms lookahead, always in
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
    // the guitar is input channel 1 (2.2.0: averaging the channels put a guitar on input 1 of a stereo track, or of the
    // standalone app, in 6 dB low)
    if (nin > 0) std::copy(buffer.getReadPointer(0), buffer.getReadPointer(0) + n, mono.begin());
    else std::fill(mono.begin(), mono.begin() + n, 0.f);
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

// ------------------------------------------------------------------ presets (source/Presets.h)
using rnd::presets;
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
