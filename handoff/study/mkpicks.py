import sys; sys.argv=["x"]
from lib import *
sys.path.insert(0,os.path.expanduser("~/rindu-222/tools")); L=ladder_picks(); O=json.load(open("scr/outs.json")); P=os.path.expanduser("~/amp-handoff/rindu/picks/")
J=dict(note="onsets: the sample in the recording (48 kHz) the pick is cut around, 5 ms before the onset plus 240; outputs: the speaker output each of the 16 picks is judged at (0 terminals, 1 Cab, 2 Mic classic, 3 Mic SM57), its worst with everything at 10",onsets={},outputs=O,synthetic=[n for n in json.load(open("scr/outs24.json")) if any(n.startswith(q) for q in ("A2 ","D3 ","E4 ","E5 chord"))])
for n,w,o in L:
    if n.endswith(" s"):
        y=sf.read(REF+n.rsplit(" ",2)[0]+".wav")[0]; i0=int(round(float(n.split()[-2])*1000)); a=w[o-9600:o]
        J["onsets"][n]=min(range(i0-6,i0+7),key=lambda i:np.abs(y[i*48-240-9600:i*48-240]-a).max())*48
json.dump(J,open(P+"picks.json","w"),indent=1); print(len(J["onsets"]),len(J["synthetic"]))
sys.path.insert(0,P); import picks
for (n,w,o),(m,v,q) in zip(sorted(L,key=lambda t:t[0]),sorted(picks.bank(os.path.expanduser("~/rindu-222")),key=lambda t:t[0])):
    k=min(len(w),len(v)); print(n,n==m,o,q,len(w),len(v),f"{20*np.log10(np.std(w[:k]-v[:k])/np.std(w)+1e-12):.0f} dB")
