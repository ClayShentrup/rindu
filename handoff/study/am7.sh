# amp alone at Treble's new top (old 6.9 = 50k + 47k): 16 picks, then the 12 synthetic at all outputs
r(){ export HOTK="$1"; OUTSF=scr/outs.json ./run.sh fzscr4.py R a7 "drive=0 fuzz=0 clip=0" | sed "s/^/[$1] 16: /"; OUTSF=scr/outs24.json PICKS="A2 ;D3 ;E4 ;E5 chord" ALLOUT=1 ./run.sh fzscr4.py R a7s "drive=0 fuzz=0 clip=0" | sed "s/^/[$1] synthetic: /"; }
T=6.9
for h in "volume=10 master=6 glass=10" "volume=6.5 master=5 glass=10" "volume=10 master=5 glass=5" "volume=6.5 master=6 glass=10" "volume=7 master=6 glass=10" "volume=6.5 master=7 glass=10" "volume=6 master=6 glass=10" "volume=6.5 master=6 glass=8"; do r "$h treble=$T bass=0"; done
for b in 5 10; do r "volume=6.5 master=6 glass=10 treble=$T bass=$b"; done
r "volume=6.5 master=6 glass=10 treble=6.2 bass=0"
# the pot 10 % high (old 7.1), and 20 % high (old 7.4, printed): the worst synthetic picks
export ALLOUT=1 OUTSF=scr/outs24.json PICKS="E4 hard;E5 chord hard"
for t in 7.1 7.4; do for h in "volume=10 master=6 glass=10" "volume=6.5 master=5 glass=10"; do HOTK="$h treble=$t bass=0" ./run.sh fzscr4.py R a7t "drive=0 fuzz=0 clip=0" | sed "s/^/[$h T$t] /"; done; done
