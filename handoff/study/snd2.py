"""snd2.py 'variant;..' [settings]: what a change does to the sound. Four recordings (loudest 6 s) at their level; Cab output. Loudness (LU), worst third octave 80 Hz-8 kHz after matching the overall level (bands within 30 dB of the loudest), played distortion (PDL, dB)"""
from lib import *; sys.path.insert(0,os.path.expanduser("~/rindu-222/tools")); import perceptual as Q
from scipy.signal import welch
SEG=[]
for r in RECS:
    y=sf.read(REF+r+".wav")[0]; y=y[:,0] if y.ndim>1 else y; n=6*SR; e=[np.mean(y[i:i+n]**2) for i in range(0,max(1,len(y)-n),SR)]; i=int(np.argmax(e))*SR; SEG.append((r,y[i:i+n].copy(),0))
D0="volume=3 treble=5 bass=2 body=3 cut=2 master=7 glass=2 clip=0 "
S={"default":D0,"Underwater":D0+"volume=3.9 body=5.56 cut=1.1 master=6 glass=7","Tape":D0+"volume=3.9 treble=3.6 bass=3.67 body=6.57 cut=2.7 master=8 sag=1.35 drive=1.93 fuzz=0 level=5","Honey":D0+"body=4.66 cut=2.7 drive=3.94 fuzz=2.4 level=5","Swell":D0+"volume=3.9 treble=3.6 body=5.56 master=6 glass=6 clip=3.97","Bare":D0+"volume=1.75 body=2 cut=1.1 glass=0","lead":D0+"volume=6.5 master=8","V10M10":D0+"volume=10 master=10","HOT":D0+HOT}
FC=[1000*2**(k/3) for k in range(-11,10)]; EXE=os.environ.get("PKX","pkD"); pk=PK(SEG,f"snd2_{EXE}.bin",EXE); C={}
def meas(k):
    if k in C: return C[k]
    o=[]
    for (n,w,_),x in zip(SEG,pk(k,[0])):
        t=outs(x[0,:,0]); y=t[1][LAG:LAG+len(w)]; f,p=welch(y,SR,nperseg=16384); b=np.array([10*np.log10(p[(f>=c/2**(1/6))&(f<c*2**(1/6))].sum()+1e-30) for c in FC]); o.append((Q.lufs(y),b,Q.pdl_db(Q.rnonlin(w,y)),20*np.log10(np.abs(t[0]).max())))
    C[k]=o; return o
if __name__=="__main__":
    names=sys.argv[2].split(",") if len(sys.argv)>2 else list(S)
    for v in sys.argv[1].split(";"):
        print("==",v,flush=True)
        for nm in names:
            a=meas(S[nm]); b=meas(S[nm]+" "+v); dl=[y[0]-x[0] for x,y in zip(a,b)]; w=[]; 
            for x,y in zip(a,b): m=x[1]>x[1].max()-30; d=(y[1]-x[1])[m]; d=d-np.median(d); j=np.abs(d).argmax(); w.append((d[j],int(np.array(FC)[m][j])))
            print(f"  {nm:11s} loudness {' '.join(f'{q:+.2f}' for q in dl)} | worst third octave {' '.join(f'{q:+.2f}@{f}' for q,f in w)} | PDL now {np.mean([x[2] for x in a]):.1f}, change {' '.join(f'{y[2]-x[2]:+.2f}' for x,y in zip(a,b))} | peak {max(y[3]-x[3] for x,y in zip(a,b)):+.1f} dB",flush=True)
