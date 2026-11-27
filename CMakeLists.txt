cmake_minimum_required(VERSION 3.22)
project(Rindu VERSION 2.1.0 LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_OSX_DEPLOYMENT_TARGET "11.0" CACHE STRING "")

add_subdirectory(JUCE)
add_subdirectory(clap-juce-extensions EXCLUDE_FROM_ALL)

juce_add_plugin(Rindu
    COMPANY_NAME "Rindu"
    COMPANY_WEBSITE "https://github.com/ClayShentrup/rindu"
    BUNDLE_ID com.rindu.amp
    PLUGIN_MANUFACTURER_CODE Rndu
    PLUGIN_CODE Rndu
    FORMATS VST3 AU Standalone
    PRODUCT_NAME "Rindu"
    DESCRIPTION "One amp for chime, glass and warmth: JFET and class AB, with chorus, echoes and hall"
    IS_SYNTH FALSE
    NEEDS_MIDI_INPUT FALSE
    NEEDS_MIDI_OUTPUT FALSE
    EDITOR_WANTS_KEYBOARD_FOCUS FALSE
    COPY_PLUGIN_AFTER_BUILD FALSE
    VST3_CATEGORIES Fx Distortion
    AU_MAIN_TYPE kAudioUnitType_Effect
    MICROPHONE_PERMISSION_ENABLED TRUE
    MICROPHONE_PERMISSION_TEXT "The standalone app needs audio input to hear your guitar.")

target_sources(Rindu PRIVATE source/PluginProcessor.cpp source/PluginEditor.cpp)
target_compile_definitions(Rindu PUBLIC JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0 JUCE_VST3_CAN_REPLACE_VST2=0)
target_link_libraries(Rindu
    PRIVATE juce::juce_audio_utils
    PUBLIC juce::juce_recommended_config_flags juce::juce_recommended_lto_flags juce::juce_recommended_warning_flags)

clap_juce_extensions_plugin(TARGET Rindu
    CLAP_ID "com.rindu.amp"
    CLAP_FEATURES audio-effect distortion stereo)

# tools
juce_add_console_app(rindu_screenshot PRODUCT_NAME "rindu_screenshot")
target_sources(rindu_screenshot PRIVATE tools/screenshot.cpp source/PluginProcessor.cpp source/PluginEditor.cpp)
target_compile_definitions(rindu_screenshot PRIVATE JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0 RINDU_NO_PLUGIN_ENTRY=1)
target_link_libraries(rindu_screenshot PRIVATE juce::juce_audio_utils juce::juce_gui_basics PUBLIC juce::juce_recommended_config_flags)

add_executable(rindu_cli tools/rindu_cli.cpp)

# the wordmark: Poiret One (SIL Open Font License, resources/OFL-PoiretOne.txt)
juce_add_binary_data(RinduFonts SOURCES resources/PoiretOne-Regular.ttf)
target_link_libraries(Rindu PRIVATE RinduFonts)
target_link_libraries(rindu_screenshot PRIVATE RinduFonts)

# tests: tests/rindu_tests.cpp (run with ctest, or rindu_tests --update to rewrite the goldens on purpose)
enable_testing()
add_executable(rindu_tests tests/rindu_tests.cpp)
add_test(NAME rindu_tests COMMAND rindu_tests)
