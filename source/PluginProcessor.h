// SPDX-License-Identifier: AGPL-3.0-or-later
#pragma once
#include <juce_audio_processors/juce_audio_processors.h>
#include <atomic>
#include "dsp/Rindu.h"

class RinduProcessor : public juce::AudioProcessor {
public:
    RinduProcessor();
    ~RinduProcessor() override = default;

    void prepareToPlay(double sampleRate, int samplesPerBlock) override;
    void releaseResources() override {}
    bool isBusesLayoutSupported(const BusesLayout& layouts) const override;
    void processBlock(juce::AudioBuffer<float>&, juce::MidiBuffer&) override;

    juce::AudioProcessorEditor* createEditor() override;
    bool hasEditor() const override { return true; }

    const juce::String getName() const override { return "Rindu"; }
    bool acceptsMidi() const override { return false; }
    bool producesMidi() const override { return false; }
    bool isMidiEffect() const override { return false; }
    double getTailLengthSeconds() const override { return 30.0; }   // the longest reverb (25 s) and the echoes

    int getNumPrograms() override;
    int getCurrentProgram() override { return program; }
    void setCurrentProgram(int) override;
    const juce::String getProgramName(int) override;
    void changeProgramName(int, const juce::String&) override {}

    void getStateInformation(juce::MemoryBlock& destData) override;
    void setStateInformation(const void* data, int sizeInBytes) override;

    juce::AudioProcessorValueTreeState apvts;
    static juce::AudioProcessorValueTreeState::ParameterLayout createLayout();
    std::atomic<float> level{0.f};   // smoothed output level, drives the glow of the gold seams

private:
    rnd::Engine engine;
    std::vector<float> mono, outL, outR;
    int program = 0;
    double meter = 0, meterCoef = 0.001;
    rnd::Params readParams() const;
    // the parameters' values, looked up once (getRawParameterValue by name builds a juce::String, which allocates: not on the
    // audio thread)
    std::vector<std::atomic<float>*> raw; std::vector<double rnd::Params::*> field; std::atomic<float>* cabRaw = nullptr;   // (2.2.0) "Speaker out", the output switch (its index)
    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(RinduProcessor)
};
