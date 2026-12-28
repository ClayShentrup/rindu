# the pedal map's five other cells turned (R, 2.2.1): the whole map is then read turned
for a in R 221; do for q in "5 10 0" "5 10 5" "4 10 0" "4 10 5" "4 10 10"; do set -- ${=q}; export HOTK="volume=$1 master=10 glass=10 treble=6.781 bass=10"
OUTSF=scr/outs.json ./run.sh fzscrT.py $a td$1 "fuzz=$2 clip=$3" | sed "s/^/V$1 T16: /"
OUTSF=scr/outs24.json PICKS="A2 ;D3 ;E4 ;E5 chord" ALLOUT=1 ./run.sh fzscrT.py $a tds$1 "fuzz=$2 clip=$3" | sed "s/^/V$1 Tsynthetic: /"; done; done > turn3.txt 2>&1
