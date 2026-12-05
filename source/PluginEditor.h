// SPDX-License-Identifier: AGPL-3.0-or-later
#pragma once
#include <juce_audio_processors/juce_audio_processors.h>
#include <juce_gui_basics/juce_gui_basics.h>
#include "PluginProcessor.h"

namespace kui {

// palette: lacquered indigo, ivory, and the gold of the mend
const juce::Colour kNight{0xff0a1328}, kDeep{0xff12224a}, kLacquer{0xff1a3266}, kIvory{0xffeee6d3}, kMist{0xff8d9bbd},
                   kGold{0xffd9b25f}, kGoldHi{0xfff6dc97}, kGoldLo{0xff8a6a2c};

class KnobLook : public juce::LookAndFeel_V4 {
public:
    void drawRotarySlider(juce::Graphics&, int x, int y, int w, int h, float pos, float start, float end, juce::Slider&) override;
};

// (2.2.0) "Speaker out", the output switch: a small lit pill at the end of the amp's rule naming the position; a click opens
// the four positions
class Selector : public juce::Component {
public:
    explicit Selector(juce::StringArray positions) : names(std::move(positions)) {}
    std::function<int()> index;
    std::function<void(int)> onPick;
    juce::String help;
    void paint(juce::Graphics&) override;
    void mouseUp(const juce::MouseEvent& e) override;
    juce::StringArray names;
};

class Panel : public juce::Component, private juce::AudioProcessorValueTreeState::Listener, private juce::AsyncUpdater, private juce::Timer {
public:
    Panel(juce::AudioProcessorValueTreeState& state, std::atomic<float>* level);
    ~Panel() override;
    void paint(juce::Graphics&) override;
    void resized() override;
    void mouseEnter(const juce::MouseEvent& e) override;
    void mouseExit(const juce::MouseEvent& e) override;
    static constexpr int W = 980, H = 640;
    void setStill(bool s) { still = s; }   // for screenshots: no animation
    void setGlow(double g) { glow = g; }
private:
    juce::AudioProcessorValueTreeState& apvts;
    std::atomic<float>* level;
    KnobLook look;
    struct Knob { juce::String id, label, help; std::unique_ptr<juce::Slider> s; std::unique_ptr<juce::AudioProcessorValueTreeState::SliderAttachment> a; int row = 0, col = 0; };
    std::vector<Knob> knobs;
    std::unique_ptr<Selector> cab;
    juce::String help;
    juce::Image ground, seamsDim, seamsGlow;
    double glow = 0, phase = 0; bool still = false;
    std::vector<juce::Path> seams;
    void buildArt();
    juce::Point<int> knobCentre(int row, int col) const;
    void parameterChanged(const juce::String&, float) override { triggerAsyncUpdate(); }
    void handleAsyncUpdate() override;
    void timerCallback() override;
};

} // namespace kui

class RinduEditor : public juce::AudioProcessorEditor {
public:
    explicit RinduEditor(RinduProcessor&);
    void resized() override;
    void paint(juce::Graphics& g) override { g.fillAll(kui::kNight); }
    kui::Panel& getPanel() { return panel; }
private:
    kui::Panel panel;
    juce::TooltipWindow tooltips{this, 700};
};
