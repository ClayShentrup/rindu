# after the turned cells: the presets' amps and pedals at the exact values (new Treble numbers), 16 + 12 picks
while kill -0 $(cat turn3.pid) 2>/dev/null; do sleep 15; done
z(){ export HOTK="$2"; OUTSF=scr/outs.json ./run.sh fzscr4.py Z zp "$3" | sed "s/^/$1 16: /"; OUTSF=scr/outs24.json PICKS="A2 ;D3 ;E4 ;E5 chord" ALLOUT=1 ./run.sh fzscr4.py Z zps "$3" | sed "s/^/$1 synthetic: /"; }
{ z Swell "volume=3.9 treble=5.27 bass=2 body=5.56 cut=2 master=6 glass=6" "drive=0 fuzz=0 clip=3.97"
z Tape "volume=3.9 treble=5.27 bass=3.67 body=6.37 cut=2.7 master=8 glass=1.8" "drive=1.93 fuzz=0 sag=1.35 clip=0"
z Honey "volume=3 treble=7 bass=2 body=4.66 cut=2.7 master=7 glass=2" "drive=3.94 fuzz=2.4 clip=0"
z Default "volume=3 treble=7 bass=2 body=3 cut=2 master=7 glass=2" "drive=0 fuzz=0 clip=0"
z Underwater "volume=3.9 treble=7 bass=2 body=5.56 cut=1.1 master=6 glass=7" "drive=0 fuzz=0 clip=0"
z Bare "volume=1.75 treble=7 bass=2 body=2 cut=1.1 master=7 glass=0" "drive=0 fuzz=0 clip=0"; } > zpre.txt 2>&1
