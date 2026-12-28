# after 2.2.1's map: the worst rows at the EXACT part values (the scratch engine, new Treble numbers)
while kill -0 $(cat q2.pid) 2>/dev/null; do sleep 15; done
z(){ export HOTK="$2"; OUTSF=scr/outs.json ./run.sh $1 Z z "$3" | sed "s/^/$1 [$2] 16: /"; OUTSF=scr/outs24.json PICKS="A2 ;D3 ;E4 ;E5 chord" ALLOUT=1 ./run.sh $1 Z zs "$3" | sed "s/^/$1 [$2] synthetic: /"; }
{ for q in "10 10 0" "10 10 5" "10 10 10" "8 10 5" "6 10 0" "6 10 5" "5 10 10" "10 0 0" "10 0 10"; do set -- ${=q}; z fzscr4.py "volume=$1 master=10 glass=10 treble=10 bass=10" "fuzz=$2 clip=$3"; done
for h in "volume=10 master=6 glass=10" "volume=10 master=5 glass=5" "volume=6.5 master=6 glass=10" "volume=6.5 master=5 glass=10"; do z fzscr4.py "$h treble=10 bass=0" "drive=0 fuzz=0 clip=0"; done; z fzscrT.py "volume=10 master=5 glass=5 treble=10 bass=0" "drive=0 fuzz=0 clip=0"; } > zrun.txt 2>&1
