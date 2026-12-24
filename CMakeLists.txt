cmake_minimum_required(VERSION 3.22)
project(Rindu VERSION 2.2.1 LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_OSX_DEPLOYMENT_TARGET "11.0" CACHE STRING "")

add_subdirectory(JUCE)
add_subdirectory(clap-juce-extensions EXCLUDE_FROM_ALL)
# Rootstock, the shared amp framework (header-only; its own tests build only when it is the top-level project). The engine
# includes it by path, so the tools and the WebAssembly build need no include flag; linking states the dependency.
add_subdirectory(extern/rootstock)

juce_add_plugin(Rindu
    COMPANY_NAME "Rindu"
    COMPANY_WEBSITE "https://github.com/ClayShentrup/rindu"
    BUNDLE_ID com.rindu.amp
    PLUGIN_MANUFACTURER_CODE Rndu
    PLUGIN_CODE Rndu
    FORMATS VST3 AU Standalone
    PRODUCT_NAME "Rindu"
    DESCRIPTION "One amp for chime, glass and warmth: JFET and class AB, with a JFET drive in front, BBD chorus, aging delay and ambient reverb"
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
    PRIVATE juce::juce_audio_utils rootstock::dsp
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
# the reference engine (tests/reference/, tools/reference_check.py): the same source with -DRND_REFERENCE=1 (8x oversampling
# and every original numerical path), and the CPU benchmark (tools/rindu_bench.cpp; rindu_bench_profile prints the stages)
add_executable(rindu_cli_ref tools/rindu_cli.cpp)
target_compile_definitions(rindu_cli_ref PRIVATE RND_REFERENCE=1)
# the converged engine (2.2): the same source at 32x oversampling, the ground truth the reference set (tests/reference/) is
# rendered from and the sanity suite's convergence and standard checks compare against (spec cli_32x)
add_executable(rindu_cli_ref32 tools/rindu_cli.cpp)
target_compile_definitions(rindu_cli_ref32 PRIVATE RND_OS=32)
# the op-amp audit's renderer (hardware/verify/opaudit.py): every op-amp position's input and output, min and max, at exit
add_executable(rindu_cli_optrack tools/rindu_cli.cpp)
target_compile_definitions(rindu_cli_optrack PRIVATE RND_OPTRACK=1)
# the same renderer with the op-amps' rails at the bottom of their tolerance (hardware/verify/swing_check.py)
add_executable(rindu_cli_railmin tools/rindu_cli.cpp)
target_compile_definitions(rindu_cli_railmin PRIVATE RND_RAIL=17.58)
add_executable(rindu_bench tools/rindu_bench.cpp)
add_executable(rindu_bench_ref tools/rindu_bench.cpp)
target_compile_definitions(rindu_bench_ref PRIVATE RND_REFERENCE=1)
add_executable(rindu_bench_profile tools/rindu_bench.cpp)
target_compile_definitions(rindu_bench_profile PRIVATE RND_PROFILE=1)

# the wordmark: Poiret One (SIL Open Font License, resources/OFL-PoiretOne.txt)
juce_add_binary_data(RinduFonts SOURCES resources/PoiretOne-Regular.ttf)
target_link_libraries(Rindu PRIVATE RinduFonts)
target_link_libraries(rindu_screenshot PRIVATE RinduFonts)

# tests: tests/rindu_tests.cpp (run with ctest, or rindu_tests --update to rewrite the goldens on purpose)
enable_testing()
add_executable(rindu_tests tests/rindu_tests.cpp)
add_test(NAME rindu_tests COMMAND rindu_tests)
# the same tests on the reference engine, against its own goldens (tests/golden/reference): it stays buildable as it was
add_executable(rindu_tests_reference tests/rindu_tests.cpp)
target_compile_definitions(rindu_tests_reference PRIVATE RND_REFERENCE=1)
add_test(NAME rindu_tests_reference COMMAND rindu_tests_reference)
if(MSVC)   # main() holds dozens of engines (38 kB each) as locals, over Windows' 1 MB default stack; the plug-in's engine is on the heap
  target_link_options(rindu_tests PRIVATE /STACK:16777216)
  target_link_options(rindu_tests_reference PRIVATE /STACK:16777216)
endif()
# (2.2, the coordinator's guard) rindu_cli refuses a setting it cannot parse whole: a shell that did not split a variable
# ("volume=10 master=10" as one word) or trailing text is an error, not a silent render at the first knob
add_test(NAME rindu_cli_strict_unsplit COMMAND rindu_cli none.wav none_out.wav "volume=10 master=10")
set_tests_properties(rindu_cli_strict_unsplit PROPERTIES PASS_REGULAR_EXPRESSION "not one number in volume")
add_test(NAME rindu_cli_strict_trailing COMMAND rindu_cli none.wav none_out.wav volume=10x)
set_tests_properties(rindu_cli_strict_trailing PROPERTIES PASS_REGULAR_EXPRESSION "not one number in volume")
add_test(NAME rindu_cli_strict_move COMMAND rindu_cli none.wav none_out.wav "clip@1.5=8 drive=3")
set_tests_properties(rindu_cli_strict_move PROPERTIES PASS_REGULAR_EXPRESSION "not one number in clip")
# (2.2.0, the coordinator's ruling 2026-12-16) the gate renderer is not instrumented: no RND_OPTRACK, the rails at 17.75 V
# (Rindu.h kInstrumented; the plug-in has a static_assert on the same flag)
add_test(NAME rindu_cli_not_instrumented COMMAND rindu_cli none.wav none_out.wav)
set_tests_properties(rindu_cli_not_instrumented PROPERTIES PASS_REGULAR_EXPRESSION "cannot read none.wav" FAIL_REGULAR_EXPRESSION "instrumented build")
# (2.2) opening a 2.1 session: the knob maps against 2.1.1's laws and the engine (tests/migrate_tests.cpp), and the plug-in's
# state hooks, a 2.2 state's round trip and a 2.1 state's migration (tests/state_tests.cpp, the processor itself); the renders
# against 2.1.1's own renderer are tools/migrate_check.py
add_executable(rindu_migrate_tests tests/migrate_tests.cpp)
add_test(NAME rindu_migrate_tests COMMAND rindu_migrate_tests)
juce_add_console_app(rindu_state_tests PRODUCT_NAME "rindu_state_tests")
target_sources(rindu_state_tests PRIVATE tests/state_tests.cpp source/PluginProcessor.cpp source/PluginEditor.cpp)
target_compile_definitions(rindu_state_tests PRIVATE JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0 RINDU_NO_PLUGIN_ENTRY=1)
target_link_libraries(rindu_state_tests PRIVATE juce::juce_audio_utils juce::juce_gui_basics RinduFonts PUBLIC juce::juce_recommended_config_flags)
add_test(NAME rindu_state_tests COMMAND rindu_state_tests)
# (2.2, the coordinator's rule 2026-12-16) named settings re-read in the same change: the brief's points (tools/named_points.py,
# about a minute, no DIs) and, where the four guitar DIs are (RINDU_DIS at configure time), every shipped preset's knob effects
# (tools/preset_effects.py). Registered only when the Python (RINDU_PYTHON, else the one found) has numpy, scipy, soundfile and
# pyloudnorm; CI runs named_points after its own pip install, and the release gate runs both as gates of their own
find_package(Python3 COMPONENTS Interpreter)
set(RINDU_PYTHON "$ENV{RINDU_PYTHON}")
if(NOT RINDU_PYTHON AND Python3_FOUND)
  set(RINDU_PYTHON "${Python3_EXECUTABLE}")
endif()
if(RINDU_PYTHON)
  execute_process(COMMAND "${RINDU_PYTHON}" -c "import numpy, scipy, soundfile, pyloudnorm" RESULT_VARIABLE RINDU_PY_OK OUTPUT_QUIET ERROR_QUIET)
  if(RINDU_PY_OK EQUAL 0)
    add_test(NAME rindu_named_points COMMAND "${RINDU_PYTHON}" ${CMAKE_SOURCE_DIR}/tools/named_points.py check --cli $<TARGET_FILE:rindu_cli>)
    if(DEFINED ENV{RINDU_DIS})
      add_test(NAME rindu_preset_effects COMMAND "${RINDU_PYTHON}" ${CMAKE_SOURCE_DIR}/tools/preset_effects.py check --cli $<TARGET_FILE:rindu_cli> --dis "$ENV{RINDU_DIS}")
    endif()
  endif()
endif()
