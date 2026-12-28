// SPDX-License-Identifier: AGPL-3.0-or-later
#include "PluginEditor.h"
#include "BinaryData.h"

namespace kui {

static juce::Font deco(float h) {   // Poiret One: the wordmark
    static juce::Typeface::Ptr tf = juce::Typeface::createSystemTypefaceFor(BinaryData::PoiretOneRegular_ttf, BinaryData::PoiretOneRegular_ttfSize);
    return juce::Font(juce::FontOptions(tf).withHeight(h));
}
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

// ------------------------------------------------------------------ panel
static const char* kIdleHelp = "Hover over anything to hear what it does.";
static constexpr int kBand = 550;   // the help band's top

Panel::Panel(juce::AudioProcessorValueTreeState& state, std::atomic<float>* lvl) : apvts(state), level(lvl) {
    help = kIdleHelp;
    struct Def { const char* id; const char* label; int row, col; const char* help; };
    const Def defs[] = {
        {"volume", "volume", 0, 0, "Volume: how hard the first JFET stages are driven. Up to about 4 it rings clean even when you dig in; around 5 a hard pick starts to break up, by 6 its edges tear, and it still cleans up when you play softly. 0 is quiet, not off (Master at 0 is off)."},
        {"treble", "treble", 0, 1, "Treble: the top of the Top Boost tone stack. Treble and bass lean on each other, so move them slowly."},
        {"bass", "bass", 0, 2, "Bass: fills in the low mids and thickens the note, more than it adds deep lows. High bass with high volume blooms into a soft growl."},
        {"body", "body", 0, 3, "Body: the tone stack's mid resistor, made variable. Low = the scooped chime of a Top Boost (about 3 is the classic); up = fuller, flatter, thicker mids, the warm British clean."},
        {"cut", "cut", 0, 4, "Cut: a capacitor across the phase inverter's two sides that files the sharpest edge off the treble after the tone stack. Darker and darker toward 10, evenly from about 2 up."},
        {"master", "master", 0, 5, "Master: how hard the power stage is pushed (a JFET pair built to bend like four EL84 tubes). Higher = more compression and a warm, rounded edge."},
        {"sag", "sag", 0, 6, "Sag: the power stage's supply gives under the playing, like a tube rectifier. Dig in and the notes break up sooner, squeeze and ring on longer, and the amp sits lower while you play hard; play softly and it stays as it was. Half way is already a lot. 0 = a stiff supply, switched out."},
        {"glass", "glass", 0, 7, "Glass: feedback from the speaker back into the phase inverter. 0 = loose and blooming, the speaker shaping the sound like a tube amp with no feedback; up = tighter lows and a flatter, steadier, cleaner response, toward solid-state glass."},
        {"clip", "clip", 0, 8, "Clip: red LEDs clip the peaks before the tone stack, the diode-clipping idea of Marshall's split-channel JCM800 heads (1982), carried into the Silver Jubilee (1987), which used LEDs. Flatter tops, more squash and sustain, thicker because they clip unevenly (a red LED and two diodes one way, a red LED and one diode the other). Up = lower peaks, so the amp also gets a little quieter. At 0 they sit behind the pot's whole 1M and barely touch the sound."},
        {"output", "output", 0, 9, "Output: the final level, in decibels. Doesn't change the tone."},
        {"chorus", "chorus", 1, 0, "Chorus: two bucket-brigade lines swept in opposite directions by one LFO, so their wobbles cancel and the sound just widens. Low = the steady, wide shimmer of a Dimension; up = deeper and wetter, toward a classic deep chorus. 0 = off."},
        {"rate", "rate", 1, 1, "Rate: how fast the chorus sweeps, from a slow tide (0.08 Hz) to a vibrato-like flutter (6 Hz). About 3 is the Dimension's own pace."},
        {"chfb", "feedback", 1, 2, "Feedback: sends each chorus line back into itself, so the sweep starts to ring: a resonant, flanging shimmer. 0 = a plain chorus."},
        {"echo", "echo", 1, 3, "Echo: the level of two echoes, left and right, the right half again as long, answering each other: repeats stacked the way Robin Guthrie stacks them. 0 = off."},
        {"time", "time", 1, 4, "Time: the left echo's time, 60 ms to 1 s (the right is half again as long). A move glides, like tape changing speed."},
        {"repeats", "repeats", 1, 5, "Repeats: how long the echoes keep answering each other. Near 10 they hang in the air for a long time."},
        {"age", "age", 1, 6, "Age: 0 = a 1980s rack digital delay, dark and gently modulated; up = toward tape: darker and darker repeats, wow and flutter, a warm bass bump, and repeats that saturate."},
        {"hall", "reverb", 1, 7, "Reverb: the level of a long, slowly swirling ambient reverb, stereo in and out. 0 = off."},
        {"decay", "decay", 1, 8, "Decay: how long the reverb rings, from 1.6 to 25 seconds. The highs fade first, so long tails stay soft."},
        {"shimmer", "shimmer", 1, 9, "Shimmer: octaves gather in the reverb's tail, a soft halo above the note. 0 = none."},
        {"swell", "swell", 1, 10, "Swell: fades every new note in, like a volume pedal under your foot. 0 = off; higher = slower, longer swells."},
        {"drive", "drive", 2, 0, "Drive: a JFET overdrive pedal in front of the amp. Low is a light push and thickening; up is a warm, singing overdrive. 0 = the pedal is switched out and the amp is as it is."},
        {"fuzz", "fuzz", 2, 1, "Fuzz: blends from the overdrive (0) to a smooth, singing JFET fuzz (10): hard playing squares off and sustains, and soft notes and tails ring on through it. In between, the two together. It gets a little louder as it comes up."},
        {"level", "level", 2, 2, "Level: the pedal's output into the amp. About 5 is the amp's own level; higher pushes the amp itself harder. With the amp all the way up and Fuzz all the way up, keep Clip at 5 or lower and turn the pedal's Level down to about 2."},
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
        // (2.2) the 0-10 knobs' parameters are continuous (a 2.1 session's settings land between the 0.1 steps); turning one steps 0.1
        if (std::strcmp(d.id, "time") != 0 && std::strcmp(d.id, "output") != 0) k.s->setRange(0.0, 10.0, 0.1);
        else if (!std::strcmp(d.id, "output")) k.s->setRange(-24.0, 12.0, 0.1);   // (its parameter is continuous: a 2.1 session's offset)
        knobs.push_back(std::move(k));
    }
    cab = std::make_unique<Selector>(juce::StringArray{"Line", "Cab", "Mic (classic)", "Mic (SM57)"});
    cab->index = [this] { return juce::jlimit(0, 3, (int)std::lround(apvts.getRawParameterValue("cabmode")->load())); };
    cab->onPick = [this](int i) { if (auto* prm = apvts.getParameter("cabmode")) { prm->beginChangeGesture(); prm->setValueNotifyingHost(prm->convertTo0to1((float)i)); prm->endChangeGesture(); } };
    cab->help = "Speaker out: Line is the speaker terminals, for your own cabinet IR (the speaker still loads the power stage, so the feel and Glass stay). Cab estimates the cabinet heard from in front, no mic. Mic (classic) is the original sound. Mic (SM57) is Cab with a modeled SM57 on the cone. The chorus, echo and reverb come after it, so an IR after Rindu filters them too.";
    cab->setMouseCursor(juce::MouseCursor::PointingHandCursor);
    cab->addMouseListener(this, false);
    addAndMakeVisible(*cab);
    apvts.addParameterListener("cabmode", this);
    buildArt();
    setSize(W, H);
    handleAsyncUpdate();
    startTimerHz(30);
}

Panel::~Panel() {
    apvts.removeParameterListener("cabmode", this);
    for (auto& k : knobs) k.s->setLookAndFeel(nullptr);
}

void Panel::handleAsyncUpdate() { repaint(); }

void Selector::paint(juce::Graphics& g) {
    const bool hover = isMouseOver(); const int i = index ? index() : 2;
    auto b = getLocalBounds().toFloat().reduced(1);
    g.setColour(kGold.withAlpha(0.10f)); g.fillRoundedRectangle(b, b.getHeight() / 2);
    g.setColour(kGold.withAlpha(hover ? 0.85f : 0.6f)); g.drawRoundedRectangle(b, b.getHeight() / 2, 1.f);
    const float dx = b.getX() + 12, dy = b.getCentreY();
    juce::ColourGradient glow(kGoldHi.withAlpha(0.55f), dx, dy, kGoldHi.withAlpha(0.f), dx + 9, dy, true); g.setGradientFill(glow); g.fillEllipse(dx - 9, dy - 9, 18, 18);
    g.setColour(kGoldHi); g.fillEllipse(dx - 3, dy - 3, 6, 6);
    g.setFont(sans(10.5f, true));
    spaced(g, kIvory.withAlpha(0.9f), names[i].toUpperCase(), b.withTrimmedLeft(22).withTrimmedRight(16), juce::Justification::left, 2.0f);
    juce::Path caret; const float cx = b.getRight() - 12, cy = dy; caret.addTriangle(cx - 3.5f, cy - 2, cx + 3.5f, cy - 2, cx, cy + 2.5f);
    g.setColour(kGold.withAlpha(hover ? 0.9f : 0.6f)); g.fillPath(caret);
}
void Selector::mouseUp(const juce::MouseEvent& e) {
    if (!e.mouseWasClicked()) return;
    juce::PopupMenu m; const int cur = index ? index() : 2;
    m.addSectionHeader("Speaker out");
    for (int i = 0; i < names.size(); ++i) m.addItem(i + 1, names[i], true, i == cur);
    juce::Component::SafePointer<Selector> self(this);
    m.showMenuAsync(juce::PopupMenu::Options().withTargetComponent(this), [self](int r) { if (self != nullptr && r > 0 && self->onPick) { self->onPick(r - 1); self->repaint(); } });
}

void Panel::timerCallback() {
    if (still) return;
    const double target = juce::jlimit(0.0, 1.0, (double)(level ? level->load() : 0.f) * 14.0);
    glow += (target > glow ? 0.35 : 0.06) * (target - glow);
    phase += 0.035;
    repaint(0, 0, W, kBand);
}

// rows: 0 the amp, 1 the air (chorus | echo | reverb | swell, a small gap between the groups), 2 the pedal, in the header
static int knobSize(int row) { return row == 0 ? 84 : 72; }
juce::Point<int> Panel::knobCentre(int row, int col) const {
    if (row == 0) return {96 + (int)std::lround(col * 784.0 / 9.0), 258};
    if (row == 1) { const int group = col < 3 ? 0 : (col < 7 ? 1 : (col < 10 ? 2 : 3)); return {70 + col * 79 + group * 14, 438}; }
    return {646 + col * 104, 86};
}

void Panel::resized() {
    for (auto& k : knobs) {
        const auto c = knobCentre(k.row, k.col); const int d = knobSize(k.row);
        k.s->setBounds(c.x - d / 2, c.y - d / 2, d, d);
    }
    if (cab) cab->setBounds(W - 50 - 150, 180, 150, 22);   // at the end of the amp's rule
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
    crack({-10.f, 344.f}, -0.10f, 90, 1.f);          // across the whole panel, between the amp and the air
    crack({560.f, -10.f}, 1.66f, 12, 1.f);           // falling from the top edge, between the name and the pedal
    crack({(float)W + 10, 532.f}, 3.19f, 30, 1.f);   // in from the lower right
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
    g.setGradientFill(gold); g.setFont(deco(92.f));
    g.drawText("rindu", juce::Rectangle<float>(42, 4, 460, 100), juce::Justification::centredLeft);
    g.setFont(sans(11.5f));
    spaced(g, kMist, "THREE LOVES, ONE AMP", juce::Rectangle<float>(50, 104, 400, 16), juce::Justification::left, 2.6f);

    // section marks
    auto mark = [&](const juce::String& s, float y, float end) {
        g.setFont(sans(11.f, true));
        spaced(g, kGold.withAlpha(0.9f), s, juce::Rectangle<float>(50, y, 300, 14), juce::Justification::left, 3.4f);
        g.setColour(kGold.withAlpha(0.28f)); g.drawHorizontalLine((int)y + 7, 168.f, end);
    };
    mark("THE AMP", 184, cab ? (float)cab->getX() - 12 : (float)W - 50);   // (the rule stops short of the output switch)
    mark("THE AIR", 364, (float)W - 50);
    {   // the pedal, in the header's right side
        g.setFont(sans(11.f, true));
        spaced(g, kGold.withAlpha(0.9f), "THE PEDAL", juce::Rectangle<float>(600, 22, 300, 14), juce::Justification::left, 3.4f);
        g.setColour(kGold.withAlpha(0.28f)); g.drawHorizontalLine(29, 726.f, (float)W - 50);
        // the air's groups
        g.setFont(sans(9.5f));
        const char* grp[4] = {"CHORUS", "ECHO", "REVERB", ""}; const int first[4] = {0, 3, 7, 10}, last[4] = {2, 6, 9, 10};
        for (int i = 0; i < 3; ++i) {
            const float x0 = (float)knobCentre(1, first[i]).x - 30, x1 = (float)knobCentre(1, last[i]).x + 30;
            spaced(g, kMist.withAlpha(0.75f), grp[i], juce::Rectangle<float>(x0, 386, x1 - x0, 12), juce::Justification::horizontallyCentred, 2.4f);
        }
    }

    // knob labels
    for (auto& k : knobs) {
        if (!k.s->isVisible()) continue;
        const auto c = knobCentre(k.row, k.col); const bool on = true;
        const float y = (float)c.y + (k.row == 0 ? 46.f : 38.f);
        g.setFont(sans(k.row == 0 ? 11.5f : 10.5f));
        spaced(g, kIvory.withAlpha(on ? 0.9f : 0.35f), k.label.toUpperCase(), juce::Rectangle<float>((float)c.x - 60, y, 120, 16), juce::Justification::horizontallyCentred, 2.2f);
        g.setFont(serif(12.5f, true));
        juce::String val = k.id == "time" ? juce::String((int)k.s->getValue()) + " ms" : (k.id == "output" ? juce::String(k.s->getValue(), 1) + " dB" : juce::String(k.s->getValue(), 1));
        g.setColour(juce::Colours::black.withAlpha(0.7f)); g.drawText(val, juce::Rectangle<float>((float)c.x - 59.2f, y + 17.2f, 120, 15), juce::Justification::centred);
        g.setColour(on ? kGold.withAlpha(0.9f) : kMist.withAlpha(0.45f)); g.drawText(val, juce::Rectangle<float>((float)c.x - 60, y + 16, 120, 15), juce::Justification::centred);
    }

    // help band
    const juce::Rectangle<float> band(0, (float)kBand, (float)W, (float)(H - kBand));
    g.setColour(kNight.withAlpha(0.72f)); g.fillRect(band);
    g.setColour(kGold.withAlpha(0.35f)); g.drawHorizontalLine(kBand, 0, (float)W);
    g.setFont(serif(15.f, true)); g.setColour(kIvory.withAlpha(0.92f));
    g.drawFittedText(help, juce::Rectangle<int>(50, kBand + 12, W - 330, 64), juce::Justification::centredLeft, 3);
    g.setFont(serif(12.5f, true)); g.setColour(kGold.withAlpha(0.75f));
    g.drawText("for kintsugi station", juce::Rectangle<float>((float)W - 270, (float)kBand + 24, 220, 18), juce::Justification::centredRight);
    g.setFont(sans(10.5f));
    spaced(g, kMist.withAlpha(0.8f), "CHRISTMAS 2026", juce::Rectangle<float>((float)W - 270, (float)kBand + 46, 220, 14), juce::Justification::right, 2.4f);
}

void Panel::mouseEnter(const juce::MouseEvent& e) {
    for (auto& k : knobs) if (e.eventComponent == k.s.get()) { help = k.help; repaint(0, kBand, W, H - kBand); return; }
    if (cab && e.eventComponent == cab.get()) { help = cab->help; cab->repaint(); repaint(0, kBand, W, H - kBand); return; }
    if (auto* c = dynamic_cast<juce::SettableTooltipClient*>(e.eventComponent)) { help = c->getTooltip(); }
    repaint(0, kBand, W, H - kBand);
}
void Panel::mouseExit(const juce::MouseEvent& e) { if (cab && e.eventComponent == cab.get()) cab->repaint(); help = kIdleHelp; repaint(0, kBand, W, H - kBand); }

} // namespace kui

RinduEditor::RinduEditor(RinduProcessor& p) : AudioProcessorEditor(&p), panel(p.apvts, &p.level) {
    addAndMakeVisible(panel);
    setSize(kui::Panel::W, kui::Panel::H);
}
void RinduEditor::resized() { panel.setBounds(getLocalBounds()); }
