#!/bin/bash
# null.sh REPO : builds the netlist harnesses from REPO and compares netlist and engine at eight amp and four pedal settings (new Treble numbers).
# Needs ngspice on the PATH, a C++20 compiler and python3 with numpy, scipy, soundfile. One thread; up to a few minutes a setting.
# For one setting only: ONLY="drive=5" or ONLY="volume=3 treble=7". Read the line "speaker ... residual" and the levels under it.
set -e; cd "$1"; export OMP_NUM_THREADS=1; CXX=${CXX:-c++}; PY=${PYTHON:-python3}
F="-O3 -DNDEBUG -std=gnu++20 -include cstring -include cstdlib"
for n in plugin_nodes drive_nodes; do $CXX $F hardware/verify/$n.cpp -o hardware/verify/$n; "$PY" tools/amp_sanity.py --stamp hardware/verify/$n --spec tests/sanity/rindu.json | tail -1; done
cd hardware/verify
amp=("volume=3 treble=7" "volume=6.69 treble=7 cut=4 master=9" "volume=6.69 treble=7 cut=4 master=9 sag=10" "volume=10 treble=10 bass=10 body=10 master=10 clip=10" "volume=10 treble=10 bass=10 body=10 master=10 clip=10 glass=10 sag=10" "volume=6.5 treble=10 bass=0 master=6 glass=10" "volume=10 treble=0 bass=0 master=10 glass=10" "volume=10 treble=10 bass=10 master=10 glass=10 clip=5")
ped=("drive=5" "drive=10 fuzz=0" "drive=10 fuzz=5" "drive=10 fuzz=10")
for k in "${amp[@]}"; do [ -n "$ONLY" ] && [ "$ONLY" != "$k" ] || "$PY" verify_rindu.py $k; done
for k in "${ped[@]}"; do [ -n "$ONLY" ] && [ "$ONLY" != "$k" ] || "$PY" verify_drive.py $k; done
