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

// one of the three voices: a glazed bowl with a gold rim when chosen
class VoiceStone : public juce::Component {
public:
    VoiceStone(juce::String name, juce::String sub, int index) : name(std::move(name)), sub(std::move(sub)), index(index) {}
    std::function<int()> current;
    std::function<void(int)> choose;
    void paint(juce::Graphics&) override;
    void mouseUp(const juce::MouseEvent& e) override { if (e.mouseWasClicked() && choose) choose(index); }
    void mouseEnter(const juce::MouseEvent&) override { hover = true; repaint(); }
    void mouseExit(const juce::MouseEvent&) override { hover = false; repaint(); }
    juce::String name, sub;
private:
    int index; bool hover = false;
};

class Toggle : public juce::Component {
public:
    explicit Toggle(juce::String label) : label(std::move(label)) {}
    std::function<bool()> isOn;
    std::function<void()> onClick;
    void paint(juce::Graphics&) override;
    void mouseUp(const juce::MouseEvent& e) override { if (e.mouseWasClicked() && onClick) onClick(); }
private:
    juce::String label;
};

class Panel : public juce::Component, private juce::AudioProcessorValueTreeState::Listener, private juce::AsyncUpdater, private juce::Timer {
public:
    Panel(juce::AudioProcessorValueTreeState& state, std::atomic<float>* level);
    ~Panel() override;
    void paint(juce::Graphics&) override;
    void resized() override;
    void mouseEnter(const juce::MouseEvent& e) override;
    void mouseExit(const juce::MouseEvent& e) override;
    static constexpr int W = 980, H = 560;
    void setStill(bool s) { still = s; }   // for screenshots: no animation
    void setGlow(double g) { glow = g; }
private:
    juce::AudioProcessorValueTreeState& apvts;
    std::atomic<float>* level;
    KnobLook look;
    struct Knob { juce::String id, label, help; std::unique_ptr<juce::Slider> s; std::unique_ptr<juce::AudioProcessorValueTreeState::SliderAttachment> a; int row = 0, col = 0; };
    std::vector<Knob> knobs;
    std::vector<std::unique_ptr<VoiceStone>> stones;
    std::unique_ptr<Toggle> bright;
    juce::String help;
    juce::Image ground, seamsDim, seamsGlow;
    double glow = 0, phase = 0; bool still = false;
    std::vector<juce::Path> seams;
    void buildArt();
    juce::Point<int> knobCentre(int row, int col) const;
    int voice() const { return (int)apvts.getRawParameterValue("voice")->load(); }
    bool knobActive(const juce::String& id) const;
    void parameterChanged(const juce::String&, float) override { triggerAsyncUpdate(); }
    void handleAsyncUpdate() override;
    void timerCallback() override;
};

} // namespace kui

class KintsugiEditor : public juce::AudioProcessorEditor {
public:
    explicit KintsugiEditor(KintsugiProcessor&);
    void resized() override;
    void paint(juce::Graphics& g) override { g.fillAll(kui::kNight); }
    kui::Panel& getPanel() { return panel; }
private:
    kui::Panel panel;
    juce::TooltipWindow tooltips{this, 700};
};
