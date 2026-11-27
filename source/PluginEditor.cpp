// SPDX-License-Identifier: AGPL-3.0-or-later
#include "PluginEditor.h"

namespace kui {

static juce::Font serif(float h, bool italic = false) {
    return juce::Font(juce::FontOptions("Georgia", h, italic ? juce::Font::italic : juce::Font::plain));
}
static juce::Font sans(float h, bool bold = false) {
    return juce::Font(juce::FontOptions(h, bold ? juce::Font::bold : juce::Font::plain));
}
static void spaced(juce::Graphics& g, juce::Colour col, const juce::String& s, juce::Rectangle<float> r, juce::Justification j, float extra) {
    // letter-spaced capitals, drawn glyph by glyph
    float w = 0; for (auto c : s) w += juce::GlyphArrangement::getStringWidth(g.getCurrentFont(), juce::String::charToString(c)) + extra;
    float x = j.testFlags(juce::Justification::horizontallyCentred) ? r.getCentreX() - w / 2 : (j.testFlags(juce::Justification::right) ? r.getRight() - w : r.getX());
    for (auto c : s) {
        auto t = juce::String::charToString(c);
        g.setColour(juce::Colours::black.withAlpha(0.75f * col.getFloatAlpha()));
        g.drawText(t, juce::Rectangle<float>(x + 0.8f, r.getY() + 1.2f, 40, r.getHeight()), juce::Justification::centredLeft, false);
        g.setColour(col);
        g.drawText(t, juce::Rectangle<float>(x, r.getY(), 40, r.getHeight()), juce::Justification::centredLeft, false);
        x += juce::GlyphArrangement::getStringWidth(g.getCurrentFont(), t) + extra;
    }
}

// ------------------------------------------------------------------ knobs
void KnobLook::drawRotarySlider(juce::Graphics& g, int x, int y, int w, int h, float pos, float start, float end, juce::Slider& s) {
    const float alpha = s.isEnabled() ? 1.f : 0.33f;
    const auto b = juce::Rectangle<float>((float)x, (float)y, (float)w, (float)h).reduced(9);
    const float r = juce::jmin(b.getWidth(), b.getHeight()) / 2, cx = b.getCentreX(), cy = b.getCentreY();
    const float ang = start + pos * (end - start);
    // shadow
    g.setColour(juce::Colours::black.withAlpha(0.45f * alpha));
    g.fillEllipse(cx - r + 1.5f, cy - r + 3.5f, 2 * r, 2 * r);
    // glazed body
    juce::ColourGradient body(kLacquer.brighter(0.25f).withAlpha(alpha), cx - r * 0.45f, cy - r * 0.55f, kNight.withAlpha(alpha), cx + r * 0.6f, cy + r * 0.8f, true);
    g.setGradientFill(body); g.fillEllipse(cx - r, cy - r, 2 * r, 2 * r);
    // glaze highlight
    g.setColour(juce::Colours::white.withAlpha(0.07f * alpha));
    g.fillEllipse(cx - r * 0.62f, cy - r * 0.78f, r * 0.9f, r * 0.55f);
    // gold rim
    g.setColour(kGold.withAlpha(0.85f * alpha)); g.drawEllipse(cx - r, cy - r, 2 * r, 2 * r, 1.4f);
    // value arc: faint track, then gold with a soft glow
    juce::Path track; track.addCentredArc(cx, cy, r + 6, r + 6, 0, start, end, true);
    g.setColour(kMist.withAlpha(0.18f * alpha)); g.strokePath(track, juce::PathStrokeType(2.f, juce::PathStrokeType::curved, juce::PathStrokeType::rounded));
    if (pos > 0.001f) {
        juce::Path arc; arc.addCentredArc(cx, cy, r + 6, r + 6, 0, start, ang, true);
        g.setColour(kGold.withAlpha(0.18f * alpha)); g.strokePath(arc, juce::PathStrokeType(7.f, juce::PathStrokeType::curved, juce::PathStrokeType::rounded));
        g.setColour(kGoldHi.withAlpha(0.95f * alpha)); g.strokePath(arc, juce::PathStrokeType(2.2f, juce::PathStrokeType::curved, juce::PathStrokeType::rounded));
    }
    // pointer
    const float s0 = r * 0.30f, s1 = r * 0.84f, sn = std::sin(ang), cs = -std::cos(ang);
    g.setColour(kGoldHi.withAlpha(alpha));
    g.drawLine(cx + s0 * sn, cy + s0 * cs, cx + s1 * sn, cy + s1 * cs, 2.6f);
    g.setColour(kGold.withAlpha(0.9f * alpha)); g.fillEllipse(cx - 2.5f, cy - 2.5f, 5, 5);
}

// ------------------------------------------------------------------ voice stones
void VoiceStone::paint(juce::Graphics& g) {
    const bool on = current && current() == index;
    const auto b = getLocalBounds().toFloat();
    const float r = 30, cx = b.getCentreX(), cy = 36;
    if (on) {   // halo
        juce::ColourGradient halo(kGold.withAlpha(0.35f), cx, cy, kGold.withAlpha(0.f), cx + r * 1.9f, cy, true);
        g.setGradientFill(halo); g.fillEllipse(cx - r * 1.9f, cy - r * 1.9f, r * 3.8f, r * 3.8f);
    }
    g.setColour(juce::Colours::black.withAlpha(0.5f)); g.fillEllipse(cx - r + 1, cy - r + 3, 2 * r, 2 * r);
    // each glaze its own tint: chime = celadon blue, glass = clear ice, ember = amber
    const juce::Colour tint = index == 0 ? juce::Colour(0xff3b6c8f) : index == 1 ? juce::Colour(0xff8fb2c9) : juce::Colour(0xffb5712e);
    juce::ColourGradient glaze(tint.brighter(on ? 0.5f : 0.15f), cx - r * 0.4f, cy - r * 0.5f, kNight, cx + r * 0.7f, cy + r * 0.9f, true);
    g.setGradientFill(glaze); g.fillEllipse(cx - r, cy - r, 2 * r, 2 * r);
    g.setColour(juce::Colours::white.withAlpha(on ? 0.14f : 0.07f)); g.fillEllipse(cx - r * 0.6f, cy - r * 0.8f, r * 0.85f, r * 0.5f);
    // a gold mend across the bowl
    juce::Path m; m.startNewSubPath(cx - r * 0.95f, cy - r * 0.12f);
    m.lineTo(cx - r * 0.35f, cy + r * 0.05f); m.lineTo(cx - r * 0.05f, cy - r * 0.22f); m.lineTo(cx + r * 0.38f, cy + r * 0.18f); m.lineTo(cx + r * 0.96f, cy + r * 0.02f);
    g.setColour((on ? kGoldHi : kGold.withAlpha(0.55f))); g.strokePath(m, juce::PathStrokeType(on ? 2.f : 1.3f));
    g.setColour(on ? kGold : kGold.withAlpha(hover ? 0.75f : 0.4f)); g.drawEllipse(cx - r, cy - r, 2 * r, 2 * r, on ? 2.f : 1.2f);
    g.setFont(serif(19.f, true)); g.setColour(on ? kGoldHi : kIvory.withAlpha(hover ? 0.95f : 0.7f));
    g.drawText(name, juce::Rectangle<float>(0, cy + r + 6, b.getWidth(), 22), juce::Justification::centred);
    g.setFont(sans(10.5f)); g.setColour(kMist.withAlpha(on ? 1.f : 0.75f));
    g.drawText(sub, juce::Rectangle<float>(0, cy + r + 28, b.getWidth(), 14), juce::Justification::centred);
}

void Toggle::paint(juce::Graphics& g) {
    const bool on = isOn && isOn();
    const auto b = getLocalBounds().toFloat();
    const float cx = b.getCentreX(), cy = 36, r = 12;
    if (on) { juce::ColourGradient halo(kGold.withAlpha(0.45f), cx, cy, kGold.withAlpha(0.f), cx + 30, cy, true); g.setGradientFill(halo); g.fillEllipse(cx - 30, cy - 30, 60, 60); }
    g.setColour(on ? kGoldHi : kNight); g.fillEllipse(cx - r, cy - r, 2 * r, 2 * r);
    g.setColour(kGold); g.drawEllipse(cx - r, cy - r, 2 * r, 2 * r, 1.5f);
    g.setFont(sans(11.5f));
    spaced(g, kIvory.withAlpha(0.85f), label.toUpperCase(), juce::Rectangle<float>(0, 76, b.getWidth(), 16), juce::Justification::horizontallyCentred, 2.2f);
    g.setFont(sans(10.f)); g.setColour(kMist);
    g.drawText(on ? "on" : "off", juce::Rectangle<float>(0, 92, b.getWidth(), 14), juce::Justification::centred);
}

// ------------------------------------------------------------------ panel
static const char* kIdleHelp = "Hover over anything to hear what it does.";

Panel::Panel(juce::AudioProcessorValueTreeState& state, std::atomic<float>* lvl) : apvts(state), level(lvl) {
    help = kIdleHelp;
    struct Def { const char* id; const char* label; int row, col; const char* help; };
    const Def defs[] = {
        {"volume", "volume", 0, 0, "Volume: how hard the first valve is driven. Chime breaks up early: under 3 it rings like glass, past 5 its edges tear. Glass stays clean all the way up; Ember sits in between."},
        {"treble", "treble", 0, 1, "Treble: the top of the tone stack. Each voice has its own circuit: the Top Boost's treble and bass lean on each other, so move them slowly."},
        {"middle", "middle", 0, 2, "Middle: only Glass has one (its three-band stack). Chime and Ember have no middle control in their circuits, so here it rests."},
        {"bass", "bass", 0, 3, "Bass: the low end of the tone stack. On Chime, high bass with high volume blooms into a soft growl."},
        {"cut", "cut", 0, 4, "Cut (Chime): a capacitor across the phase inverter that files the sharpest edge off the treble after the tone stack. Up = darker."},
        {"master", "master", 0, 4, "Master (Ember): how hard the four EL84 power valves are pushed. Higher = more compression and a warm, rounded edge."},
        {"output", "output", 0, 5, "Output: the final level, in decibels. Doesn't change the tone."},
        {"chorus", "chorus", 1, 0, "Chorus: the bucket-brigade chorus of the solid-state stereo amp. Dry in the left speaker, chorus in the right, so the room itself does the swirling. 0 = off."},
        {"rate", "rate", 1, 1, "Rate: how fast the chorus moves, from a slow tide (0.1 Hz) to a shimmer (3 Hz)."},
        {"echo", "echoes", 1, 2, "Echoes: two delays, left and right, feeding each other, filtered and gently wobbling, stacked the way Robin Guthrie stacks them."},
        {"time", "time", 1, 3, "Time: the left echo's time (60-900 ms). The right one is half again as long, so the repeats fall between each other."},
        {"repeats", "repeats", 1, 4, "Repeats: how long the echoes keep answering each other. Past 8 they hang in the air for a long time."},
        {"hall", "hall", 1, 5, "Hall: a large, slowly moving hall, for the space after the note."},
        {"decay", "decay", 1, 6, "Decay: how long the hall rings, from 1.5 to 12 seconds."},
        {"swell", "swell", 1, 7, "Swell: fades every new note in, like a volume pedal under your foot. 0 = off; higher = slower, longer swells."},
    };
    for (auto& d : defs) {
        Knob k; k.id = d.id; k.label = d.label; k.help = d.help; k.row = d.row; k.col = d.col;
        k.s = std::make_unique<juce::Slider>(juce::Slider::RotaryHorizontalVerticalDrag, juce::Slider::NoTextBox);
        k.s->setLookAndFeel(&look);
        k.s->setRotaryParameters(juce::MathConstants<float>::pi * 1.22f, juce::MathConstants<float>::pi * 2.78f, true);
        k.s->setPopupDisplayEnabled(true, true, this);
        k.s->addMouseListener(this, false);
        addAndMakeVisible(*k.s);
        k.a = std::make_unique<juce::AudioProcessorValueTreeState::SliderAttachment>(apvts, d.id, *k.s);
        if (auto* prm = apvts.getParameter(d.id)) k.s->setDoubleClickReturnValue(true, prm->convertFrom0to1(prm->getDefaultValue()));
        knobs.push_back(std::move(k));
    }
    const char* names[3] = {"Chime", "Glass", "Ember"};
    const char* subs[3] = {"british valves, top boost", "solid state, stereo chorus", "warm valve clean"};
    const char* vhelp[3] = {
        "Chime: a 1960s British Top Boost circuit, modelled part by part: two preamp valves, a cathode follower, and four EL84s with no negative feedback. Chime and jangle.",
        "Glass: a 1970s Japanese solid-state stereo amp. Clean to the rails, bright and exact; its chorus is the one so many records were made with.",
        "Ember: a British valve clean. Two preamp stages, a two-knob tone stack and four EL84s under a master: round, warm and a little smoky when pushed."};
    for (int i = 0; i < 3; ++i) {
        auto st = std::make_unique<VoiceStone>(names[i], subs[i], i);
        st->current = [this] { return voice(); };
        st->choose = [this](int v) { if (auto* prm = apvts.getParameter("voice")) prm->setValueNotifyingHost(prm->convertTo0to1((float)v)); };
        st->setHelpText(vhelp[i]);
        st->addMouseListener(this, false);
        addAndMakeVisible(*st);
        stones.push_back(std::move(st));
    }
    bright = std::make_unique<Toggle>("bright");
    bright->isOn = [this] { return apvts.getRawParameterValue("bright")->load() > 0.5f; };
    bright->onClick = [this] { if (auto* prm = apvts.getParameter("bright")) prm->setValueNotifyingHost(prm->getValue() > 0.5f ? 0.f : 1.f); };
    bright->setHelpText("Bright (Glass): a small capacitor across the volume control that lets the highest strings sparkle, most at low volume.");
    bright->addMouseListener(this, false);
    addAndMakeVisible(*bright);
    for (auto id : {"voice", "bright"}) apvts.addParameterListener(id, this);
    buildArt();
    setSize(W, H);
    handleAsyncUpdate();
    startTimerHz(30);
}

Panel::~Panel() {
    for (auto id : {"voice", "bright"}) apvts.removeParameterListener(id, this);
    for (auto& k : knobs) k.s->setLookAndFeel(nullptr);
}

bool Panel::knobActive(const juce::String& id) const {
    const int v = voice();
    if (id == "middle") return v == 1;
    if (id == "cut") return v == 0;
    if (id == "master") return v == 2;
    return true;
}

void Panel::handleAsyncUpdate() {
    const int v = voice();
    for (auto& k : knobs) {
        if (k.id == "cut") k.s->setVisible(v == 0);
        else if (k.id == "master") k.s->setVisible(v == 2);
        k.s->setEnabled(knobActive(k.id));
    }
    bright->setVisible(v == 1);
    for (auto& s : stones) s->repaint();
    bright->repaint();
    repaint();
}

void Panel::timerCallback() {
    if (still) return;
    const double target = juce::jlimit(0.0, 1.0, (double)(level ? level->load() : 0.f) * 14.0);
    glow += (target > glow ? 0.35 : 0.06) * (target - glow);
    phase += 0.035;
    repaint(0, 0, W, 478);
}

juce::Point<int> Panel::knobCentre(int row, int col) const {
    if (row == 0) return {96 + (int)std::lround(col * 784.0 / 5.0), 222};
    return {96 + col * 112, 398};
}

void Panel::resized() {
    for (auto& k : knobs) {
        const auto c = knobCentre(k.row, k.col); const int d = k.row == 0 ? 92 : 84;
        k.s->setBounds(c.x - d / 2, c.y - d / 2, d, d);
    }
    const auto bc = knobCentre(0, 4);
    bright->setBounds(bc.x - 50, bc.y - 36, 100, 112);
    for (int i = 0; i < 3; ++i) stones[(size_t)i]->setBounds(600 + i * 128, 22, 124, 112);
}

// the ground, and the mend: a few cracks crossing the lacquer, seeded so the panel is always the same panel
void Panel::buildArt() {
    const int iw = W * 2, ih = H * 2;   // drawn at 2x for sharp edges
    ground = juce::Image(juce::Image::ARGB, iw, ih, true);
    {
        juce::Graphics g(ground); g.addTransform(juce::AffineTransform::scale(2.f));
        juce::ColourGradient base(kDeep, 0, 0, kNight, 0, (float)H, false);
        base.addColour(0.45, kLacquer.darker(0.35f));
        g.setGradientFill(base); g.fillAll();
        // soft pools of light in the lacquer
        auto pool = [&](float x, float y, float r, float a) { juce::ColourGradient p(kLacquer.brighter(0.4f).withAlpha(a), x, y, kLacquer.withAlpha(0.f), x + r, y, true); g.setGradientFill(p); g.fillEllipse(x - r, y - r, 2 * r, 2 * r); };
        pool(240, 110, 320, 0.22f); pool(800, 300, 380, 0.12f); pool(120, 460, 260, 0.10f);
        // fine grain
        juce::Random rg(7);
        for (int i = 0; i < 9000; ++i) { g.setColour(juce::Colours::white.withAlpha(rg.nextFloat() * 0.035f)); g.fillRect(rg.nextFloat() * W, rg.nextFloat() * H, 0.6f, 0.6f); }
        for (int i = 0; i < 4000; ++i) { g.setColour(juce::Colours::black.withAlpha(rg.nextFloat() * 0.08f)); g.fillRect(rg.nextFloat() * W, rg.nextFloat() * H, 0.7f, 0.7f); }
        // vignette
        juce::ColourGradient v(juce::Colours::transparentBlack, W / 2.f, H / 2.f, juce::Colours::black.withAlpha(0.55f), 0, 0, true);
        g.setGradientFill(v); g.fillAll();
    }
    // cracks
    seams.clear();
    juce::Random r(1225);
    std::function<void(juce::Point<float>, float, int, float)> crack = [&](juce::Point<float> p, float a, int steps, float width) {
        const float a0 = a;
        juce::Path path; path.startNewSubPath(p);
        for (int i = 0; i < steps; ++i) {
            a += (r.nextFloat() - 0.5f) * 0.55f + (a0 - a) * 0.08f;   // wander, but keep the heading
            const float len = 7 + r.nextFloat() * 15;
            p += {std::cos(a) * len, std::sin(a) * len};
            path.lineTo(p);
            if (r.nextFloat() < 0.035f && steps > 20) crack(p, a + (r.nextBool() ? 0.8f : -0.8f), steps / 4, width * 0.6f);
            if (p.x < -20 || p.y < -20 || p.x > W + 20 || p.y > H + 20) break;
        }
        seams.push_back(path.createPathWithRoundedCorners(5.f));
        juce::ignoreUnused(width);
    };
    crack({-10.f, 310.f}, -0.06f, 90, 1.f);          // across the whole panel, between the amp and the air
    crack({520.f, -10.f}, 1.75f, 22, 1.f);           // falling from the top edge
    crack({(float)W + 10, 470.f}, 3.30f, 34, 1.f);   // in from the lower right
    seamsDim = juce::Image(juce::Image::ARGB, iw, ih, true);
    seamsGlow = juce::Image(juce::Image::ARGB, iw, ih, true);
    {
        juce::Graphics g(seamsDim); g.addTransform(juce::AffineTransform::scale(2.f));
        for (auto& s : seams) {
            g.setColour(juce::Colours::black.withAlpha(0.55f)); g.strokePath(s, juce::PathStrokeType(3.2f, juce::PathStrokeType::mitered, juce::PathStrokeType::rounded), juce::AffineTransform::translation(0.6f, 1.2f));
            juce::ColourGradient gold(kGoldLo, 0, 0, kGoldHi, (float)W, (float)H, false); gold.addColour(0.5, kGold);
            g.setGradientFill(gold); g.strokePath(s, juce::PathStrokeType(1.9f, juce::PathStrokeType::mitered, juce::PathStrokeType::rounded));
        }
    }
    {
        juce::Graphics g(seamsGlow); g.addTransform(juce::AffineTransform::scale(2.f));
        for (float w : {16.f, 10.f, 6.f, 3.f}) {
            g.setColour(kGold.withAlpha(w > 9 ? 0.05f : (w > 5 ? 0.10f : 0.22f)));
            for (auto& s : seams) g.strokePath(s, juce::PathStrokeType(w, juce::PathStrokeType::curved, juce::PathStrokeType::rounded));
        }
        g.setColour(kGoldHi.withAlpha(0.9f));
        for (auto& s : seams) g.strokePath(s, juce::PathStrokeType(1.4f, juce::PathStrokeType::mitered, juce::PathStrokeType::rounded));
    }
}

void Panel::paint(juce::Graphics& g) {
    const juce::Rectangle<float> all(0, 0, (float)W, (float)H);
    g.drawImage(ground, all);
    g.drawImage(seamsDim, all);
    const float breathe = 0.5f + 0.5f * (float)std::sin(phase);
    const float op = juce::jlimit(0.f, 1.f, (float)(0.18 + 0.82 * glow) * (0.86f + 0.14f * breathe));
    g.setOpacity(op); g.drawImage(seamsGlow, all); g.setOpacity(1.f);

    // title
    juce::ColourGradient gold(kGoldHi, 40, 30, kGoldLo, 330, 110, false); gold.addColour(0.55, kGold);
    g.setGradientFill(gold); g.setFont(serif(64.f, true));
    g.drawText("kintsugi", juce::Rectangle<float>(44, 14, 400, 80), juce::Justification::centredLeft);
    g.setFont(sans(11.5f));
    spaced(g, kMist, "THREE AMPS, MENDED WITH GOLD", juce::Rectangle<float>(50, 92, 400, 16), juce::Justification::left, 2.6f);

    // section marks
    auto mark = [&](const juce::String& s, float y) {
        g.setFont(sans(11.f, true));
        spaced(g, kGold.withAlpha(0.9f), s, juce::Rectangle<float>(50, y, 300, 14), juce::Justification::left, 3.4f);
        g.setColour(kGold.withAlpha(0.28f)); g.drawHorizontalLine((int)y + 7, 168.f, (float)W - 50);
    };
    mark("THE AMP", 148);
    mark("THE AIR", 320);

    // knob labels
    for (auto& k : knobs) {
        if (!k.s->isVisible()) continue;
        const auto c = knobCentre(k.row, k.col); const bool on = knobActive(k.id);
        const float y = (float)c.y + (k.row == 0 ? 46.f : 42.f);
        g.setFont(sans(11.5f));
        spaced(g, kIvory.withAlpha(on ? 0.9f : 0.35f), k.label.toUpperCase(), juce::Rectangle<float>((float)c.x - 60, y, 120, 16), juce::Justification::horizontallyCentred, 2.2f);
        g.setFont(serif(12.5f, true));
        juce::String val = k.id == "time" ? juce::String((int)k.s->getValue()) + " ms" : (k.id == "output" ? juce::String(k.s->getValue(), 1) + " dB" : juce::String(k.s->getValue(), 1));
        if (!on) val = k.id == "middle" ? "glass only" : "";
        g.setColour(juce::Colours::black.withAlpha(0.7f)); g.drawText(val, juce::Rectangle<float>((float)c.x - 59.2f, y + 17.2f, 120, 15), juce::Justification::centred);
        g.setColour(on ? kGold.withAlpha(0.9f) : kMist.withAlpha(0.45f)); g.drawText(val, juce::Rectangle<float>((float)c.x - 60, y + 16, 120, 15), juce::Justification::centred);
    }

    // help band
    const juce::Rectangle<float> band(0, 478, (float)W, 82);
    g.setColour(kNight.withAlpha(0.72f)); g.fillRect(band);
    g.setColour(kGold.withAlpha(0.35f)); g.drawHorizontalLine(478, 0, (float)W);
    g.setFont(serif(15.f, true)); g.setColour(kIvory.withAlpha(0.92f));
    g.drawFittedText(help, juce::Rectangle<int>(50, 490, W - 330, 58), juce::Justification::centredLeft, 3);
    g.setFont(serif(12.5f, true)); g.setColour(kGold.withAlpha(0.75f));
    g.drawText("for kintsugi station", juce::Rectangle<float>((float)W - 270, 500, 220, 18), juce::Justification::centredRight);
    g.setFont(sans(10.5f));
    spaced(g, kMist.withAlpha(0.8f), "CHRISTMAS 2026", juce::Rectangle<float>((float)W - 270, 522, 220, 14), juce::Justification::right, 2.4f);
}

void Panel::mouseEnter(const juce::MouseEvent& e) {
    for (auto& k : knobs) if (e.eventComponent == k.s.get()) { help = k.help; repaint(0, 478, W, 82); return; }
    if (auto* c = dynamic_cast<juce::SettableTooltipClient*>(e.eventComponent)) { help = c->getTooltip(); }
    for (auto& s : stones) if (e.eventComponent == s.get()) help = s->getHelpText();
    if (e.eventComponent == bright.get()) help = bright->getHelpText();
    repaint(0, 478, W, 82);
}
void Panel::mouseExit(const juce::MouseEvent&) { help = kIdleHelp; repaint(0, 478, W, 82); }

} // namespace kui

KintsugiEditor::KintsugiEditor(KintsugiProcessor& p) : AudioProcessorEditor(&p), panel(p.apvts, &p.level) {
    addAndMakeVisible(panel);
    setSize(kui::Panel::W, kui::Panel::H);
}
void KintsugiEditor::resized() { panel.setBounds(getLocalBounds()); }
