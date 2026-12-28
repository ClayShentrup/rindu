# the fuzz map: 16 picks, then the 12 synthetic at four outputs. redu2.sh AMP..
for a in $@; do
for q in "10 10 0" "10 10 5" "10 10 10" "8 10 5" "6 10 0" "6 10 5" "5 10 0" "5 10 5" "5 10 10" "4 10 0" "4 10 5" "4 10 10" "10 0 0" "10 0 5" "10 0 10"; do set -- ${=q}; export HOTK="volume=$1 master=10 glass=10 treble=6.781 bass=10"
OUTSF=scr/outs.json ./run.sh fzscr4.py $a rd$1 "fuzz=$2 clip=$3" | sed "s/^/V$1 16: /"
OUTSF=scr/outs24.json PICKS="A2 ;D3 ;E4 ;E5 chord" ALLOUT=1 ./run.sh fzscr4.py $a rds$1 "fuzz=$2 clip=$3" | sed "s/^/V$1 synthetic: /"; done; done
