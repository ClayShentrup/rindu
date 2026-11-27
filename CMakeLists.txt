cmake_minimum_required(VERSION 3.22)
project(Kintsugi VERSION 1.0.0 LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_OSX_DEPLOYMENT_TARGET "11.0" CACHE STRING "")

add_subdirectory(JUCE)
add_subdirectory(clap-juce-extensions EXCLUDE_FROM_ALL)

juce_add_plugin(Kintsugi
    COMPANY_NAME "Kintsugi"
    COMPANY_WEBSITE "https://github.com/ClayShentrup/kintsugi"
    BUNDLE_ID com.kintsugi.amp
    PLUGIN_MANUFACTURER_CODE Kntg
    PLUGIN_CODE Kntg
    FORMATS VST3 AU Standalone
    PRODUCT_NAME "Kintsugi"
    DESCRIPTION "Three clean amps mended with gold: chime, glass and ember, with chorus, echoes and hall"
    IS_SYNTH FALSE
    NEEDS_MIDI_INPUT FALSE
    NEEDS_MIDI_OUTPUT FALSE
    EDITOR_WANTS_KEYBOARD_FOCUS FALSE
    COPY_PLUGIN_AFTER_BUILD FALSE
    VST3_CATEGORIES Fx Distortion
    AU_MAIN_TYPE kAudioUnitType_Effect
    MICROPHONE_PERMISSION_ENABLED TRUE
    MICROPHONE_PERMISSION_TEXT "The standalone app needs audio input to hear your guitar.")

target_sources(Kintsugi PRIVATE source/PluginProcessor.cpp source/PluginEditor.cpp)
target_compile_definitions(Kintsugi PUBLIC JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0 JUCE_VST3_CAN_REPLACE_VST2=0)
target_link_libraries(Kintsugi
    PRIVATE juce::juce_audio_utils
    PUBLIC juce::juce_recommended_config_flags juce::juce_recommended_lto_flags juce::juce_recommended_warning_flags)

clap_juce_extensions_plugin(TARGET Kintsugi
    CLAP_ID "com.kintsugi.amp"
    CLAP_FEATURES audio-effect distortion stereo)

# tools
juce_add_console_app(kintsugi_screenshot PRODUCT_NAME "kintsugi_screenshot")
target_sources(kintsugi_screenshot PRIVATE tools/screenshot.cpp source/PluginProcessor.cpp source/PluginEditor.cpp)
target_compile_definitions(kintsugi_screenshot PRIVATE JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0 KINTSUGI_NO_PLUGIN_ENTRY=1)
target_link_libraries(kintsugi_screenshot PRIVATE juce::juce_audio_utils juce::juce_gui_basics PUBLIC juce::juce_recommended_config_flags)

add_executable(kintsugi_cli tools/kintsugi_cli.cpp)

# tests: tests/kintsugi_tests.cpp (run with ctest, or kintsugi_tests --update to rewrite the goldens on purpose)
enable_testing()
add_executable(kintsugi_tests tests/kintsugi_tests.cpp)
add_test(NAME kintsugi_tests COMMAND kintsugi_tests)
