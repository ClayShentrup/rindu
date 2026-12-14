// Rindu's factory presets, shared by the plug-in (PluginProcessor.cpp), the offline renderer (tools/rindu_cli --presets, which
// the sanity suite renders every one of) and the tests. Values are the plug-in's parameters (IDs as in createLayout()).
// SPDX-License-Identifier: AGPL-3.0-or-later
#pragma once
#include <utility>
#include <vector>
namespace rnd {
struct Preset { const char* name; std::vector<std::pair<const char*, float>> v; };
// volume treble bass body cut master glass clip sag | drive fuzz level | chorus rate feedback | echo time repeats age |
// reverb decay shimmer | swell | output (dB: each preset within about 3 LU of Kintsugi Station on a guitar DI, so switching
// presets doesn't jump the level; 2.2.0 spread them over 16 LU). (2.2 voicing) Volume 4 is now 3.9: the same gain on the remapped
// Volume law (kVolMap), so these presets keep their sound; Honey and Fuzz's Drive 6 / Fuzz 5 is 5.6 / 1.5 (the same gain on the remapped
// Drive law, and the same distortion, 9.0 % at -18 dBFS, with the heavier 2.2 fuzz). Swell and Cathedral +4.5 dB: its swell keeps a
// busy phrase (the sanity suite's DI) under the presets' median, 11.0 dB at +1.5 on 2.2's Clip and Volume laws (it was 7.8):
// at +4.5 it is 8.0 dB under (limit 9), and on the four real DIs the suite plays -0.7 to +4.7 LU of Kintsugi
// Station (the puzzle lead +2.4), inside the presets' spread there (Tape and Embers +2.9 to +4.5)
#define RND_PRESET(n, vo, tr, ba, bo, cu, ma, gl, cl, sa, dr, fz, lv, ch, ra, cf, ec, ti, re, ag, rv, de, sh, sw, ou) \
    Preset{n, {{"volume", vo}, {"treble", tr}, {"bass", ba}, {"body", bo}, {"cut", cu}, {"master", ma}, {"glass", gl}, {"clip", cl}, {"sag", sa}, \
               {"drive", dr}, {"fuzz", fz}, {"level", lv}, {"chorus", ch}, {"rate", ra}, {"chfb", cf}, {"echo", ec}, {"time", ti}, \
               {"repeats", re}, {"age", ag}, {"hall", rv}, {"decay", de}, {"shimmer", sh}, {"swell", sw}, {"output", ou}}}
inline const std::vector<Preset>& presets() {
    // every preset names every knob (a missing one would keep whatever the last preset left)
    static const std::vector<Preset> p = {
        RND_PRESET("Kintsugi Station",    3, 5, 2, 3, 2, 7, 2, 0, 0,   0, 0, 5,   3, 3, 0,   3, 380, 4, 3,   4, 5, 0,   0, 0),
        RND_PRESET("Dimension Wash",      3, 5, 2, 3, 2, 7, 3, 0, 0,   0, 0, 5,   4, 2, 0,   2, 420, 3, 2,   6, 7, 0,   0, 0),
        RND_PRESET("Blue Cascade",        3, 5, 2, 3, 2, 7, 2, 0, 0,   0, 0, 5,   5, 3, 2,   6, 440, 6, 2,   6, 8, 2,   0, -1),
        RND_PRESET("Underwater Glass",    3.9, 5, 2, 5.56, 1.1, 6, 7, 0, 0,   0, 0, 5,   8, 2.5, 6,   3, 300, 4, 4,   4, 6, 0,   0, 0),
        RND_PRESET("Tape and Embers",     3.9, 3.6, 3.67, 6.57, 2.7, 8, 2, 0, 1.67,   1.93, 0, 5,   2, 2, 0,   4, 360, 5, 9,   3, 5, 0,   0, -7),
        RND_PRESET("Honey and Fuzz",      3, 5, 2, 4.66, 2.7, 7, 2, 0, 0,   3.94, 1.5, 5,   3, 3, 0,   4, 480, 5, 6,   5, 6, 0,   0, -3),
        RND_PRESET("Swell and Cathedral", 3.9, 3.6, 2, 5.56, 2, 6, 6, 3, 0,   0, 0, 5,   3, 2, 0,   5, 520, 6, 3,   8, 9, 4,   6, 4.5),
        RND_PRESET("Bare Chime",          1.75, 5, 2, 2, 1.1, 7, 0, 0, 0,   0, 0, 5,   0, 3, 0,   0, 380, 4, 3,   0, 5, 0,   0, 4),
    };
    return p;
}
#undef RND_PRESET
}
