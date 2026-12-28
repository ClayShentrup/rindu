# slot 2, after the reduced version's map: its ten worst cells with all 28 picks TURNED, R and 2.2.1, Treble 6.781
while kill -0 $(cat map68.pid) 2>/dev/null; do sleep 20; done
python3 - > turn2.lst <<'P'
import re
d={}
for l in open("map68.txt"):
    m=re.match(r"V(\d+) \w+: \S+ fuzz=(\d+) clip=(\d+) \| \w+ ([-+.\d]+) phon",l)
    if m: k=m.group(1,2,3); d[k]=min(d.get(k,9),float(m[4]))
for k in sorted(d,key=d.get)[:10]: print(*k)
P
for a in R 221; do while read v f c; do export HOTK="volume=$v master=10 glass=10 treble=6.781 bass=10"
OUTSF=scr/outs.json ./run.sh fzscrT.py $a td$v "fuzz=$f clip=$c" </dev/null | sed "s/^/V$v T16: /"
OUTSF=scr/outs24.json PICKS="A2 ;D3 ;E4 ;E5 chord" ALLOUT=1 ./run.sh fzscrT.py $a tds$v "fuzz=$f clip=$c" </dev/null | sed "s/^/V$v Tsynthetic: /"; done < turn2.lst; done > turn2.txt 2>&1
