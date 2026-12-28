#!/bin/zsh
# b222.sh [targets]: build (one compiler at a time) and stamp in ~/rindu-222
PY="STUDIO/.venv/bin/python"; cd ~/rindu-222; mkdir -p build
F=(-O3 -DNDEBUG -std=gnu++20 -arch arm64 -include cstring -include cstdlib); T=(${@:-cli nodes}); S=()
for t in $T; do case $t in
 cli) nice -n 10 clang++ $F tools/rindu_cli.cpp -o build/rindu_cli || exit 1; S+=(build/rindu_cli);;
 ref) nice -n 10 clang++ $F -DRND_REFERENCE=1 tools/rindu_cli.cpp -o build/rindu_cli_ref || exit 1; S+=(build/rindu_cli_ref);;
 ref32) nice -n 10 clang++ $F -DRND_OS=32 tools/rindu_cli.cpp -o build/rindu_cli_ref32 || exit 1; S+=(build/rindu_cli_ref32);;
 opt) nice -n 10 clang++ $F -DRND_OPTRACK=1 tools/rindu_cli.cpp -o build/rindu_cli_optrack || exit 1; S+=(build/rindu_cli_optrack);;
 railmin) nice -n 10 clang++ $F -DRND_RAIL=17.58 tools/rindu_cli.cpp -o build/rindu_cli_railmin || exit 1; S+=(build/rindu_cli_railmin);;
 bench) nice -n 10 clang++ $F tools/rindu_bench.cpp -o build/rindu_bench || exit 1; S+=(build/rindu_bench);;
 tests) nice -n 10 clang++ $F tests/rindu_tests.cpp -o build/rindu_tests || exit 1;;
 nodes) for n in plugin_nodes drive_nodes; do nice -n 10 clang++ $F hardware/verify/$n.cpp -o hardware/verify/$n || exit 1; S+=(hardware/verify/$n); done;;
esac; done
for b in $S; do "$PY" tools/amp_sanity.py --stamp $b --spec tests/sanity/rindu.json | tail -1; done
