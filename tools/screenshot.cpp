// Renders the plugin panel to a PNG (for the README): kintsugi_screenshot out.png [scale] [voice] [glow]
#include <juce_gui_basics/juce_gui_basics.h>
#include "../source/PluginProcessor.h"
#include "../source/PluginEditor.h"
int main(int argc, char** argv) {
    juce::ScopedJuceInitialiser_GUI gui;
    const juce::File out(juce::File::getCurrentWorkingDirectory().getChildFile(argc > 1 ? argv[1] : "screenshot.png"));
    const float scale = argc > 2 ? (float)std::atof(argv[2]) : 2.0f;
    KintsugiProcessor proc;
    if (argc > 3) if (auto* p = proc.apvts.getParameter("voice")) p->setValueNotifyingHost(p->convertTo0to1((float)std::atoi(argv[3])));
    proc.level.store(argc > 4 ? (float)std::atof(argv[4]) : 0.03f);
    std::unique_ptr<juce::AudioProcessorEditor> ed(proc.createEditor());
    auto* ke = dynamic_cast<KintsugiEditor*>(ed.get());
    if (ke) { ke->getPanel().setStill(true); ke->getPanel().setGlow(argc > 4 ? std::atof(argv[4]) : 0.4); }
    auto img = ed->createComponentSnapshot(ed->getLocalBounds(), true, scale);
    out.deleteFile();
    juce::FileOutputStream os(out);
    juce::PNGImageFormat().writeImageToStream(img, os);
    std::printf("wrote %s (%dx%d)\n", out.getFullPathName().toRawUTF8(), img.getWidth(), img.getHeight());
    return 0;
}
