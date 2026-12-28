"""split.py: what each change does against RELEASED 2.2.1 (its own renderer). gates = the overdrive's buffered gates (+ the Top Boost gate current) = today's tree; C = C alone on 2.2.1's pedal; both.
Part 1: Fuzz 0 into the clean (default) amp, Drive 1 5 10. Part 2: the eight presets' knobs (effects off). Four recordings, loudest 6 s as played, Cab."""
from snd2 import *; import tempfile
D=tempfile.mkdtemp(); C=lambda c,h=8.7:f"8=33,16={h},32={c},29=3,30=1,36=33,9=8000,24=12293,27=1.273"; R221=os.path.expanduser("~/rindu-221/build/rindu_cli")
V={"tree":("cliG",None),"gatecurrent":("cliO",None),"C":("cliO",C(1.39e-7)),"both":("cliG",C(1.39e-7)),"both.143":("cliG",C(1.43e-7)),"both.147":("cliG",C(1.47e-7))}
t=np.arange(SR)/SR; LOW=[(f,10**(g/20)*np.sin(2*np.pi*f*t)*np.minimum(1,t/.02)) for f in (82.4,164.8) for g in (-36,-12)]
def run(v,k,w):
    e=dict(os.environ); e.pop("RND_X",None); exe=R221
    if v: exe=H+V[v][0]; 
    if v and V[v][1]: e["RND_X"]=V[v][1]
    sf.write(D+"/i.wav",w.astype(np.float32),SR,subtype="FLOAT"); subprocess.run([exe,D+"/i.wav",D+"/o.wav"]+k.split(),check=True,capture_output=True,env=e); y=sf.read(D+"/o.wav")[0]; return y[:,0] if y.ndim>1 else y
def ren(v,k):
    o=[]
    for n,w,_ in SEG:
        y=run(v,k,w); f,p=welch(y,SR,nperseg=16384); a=y[LAG:LAG+len(w)]; a=np.r_[a,np.zeros(len(w)-len(a))]
        o.append((Q.lufs(y[:len(w)]),np.array([10*np.log10(p[(f>=c/2**(1/6))&(f<c*2**(1/6))].sum()+1e-30) for c in FC]),Q.pdl_db(Q.rnonlin(w,a))))
    return o
def low(v,k):
    r=[]
    for f,w in LOW: y=run(v,k,w)[LAG:]; i=np.arange(SR//2,SR//2+int(round(36/f*SR))); i=i[i<len(y)]; r.append(20*np.log10(abs(np.sum(y[i]*np.hanning(len(i))*np.exp(-2j*np.pi*f*i/SR)))))
    return np.array(r)
def row(nm,k,vs,lo=False):
    x=ren(None,k); L0=low(None,k) if lo else 0
    for v in vs:
        y=ren(v,k); T=[]; M=[]
        for r,(p,q) in enumerate(zip(x,y)):
            m=p[1]>p[1].max()-30; d=q[1]-p[1]; d=d-np.median(d[m]); M.append(np.where(m,d,np.nan)); d=np.where(m,d,0); j=np.abs(d).argmax(); T.append((d[j],int(FC[j]),r,p[1][j]-p[1].max()))
        w=max(T,key=lambda q:abs(q[0])); s=f"{nm:22s} {v:12s} loudness {' '.join(f'{q[0]-p[0]:+.2f}' for p,q in zip(x,y))} | worst third {w[0]:+.2f} at {w[1]} Hz ({RECS[w[2]]}, band {w[3]:.0f} dB under the loudest) | PDL {' '.join(f'{q[2]-p[2]:+.2f}' for p,q in zip(x,y))}"
        s+=" | <=125 Hz per rec "+" / ".join(",".join(f"{z:+.1f}" for z in m[:3]) for m in M)
        if lo: s+=" | low E -36/-12, octave "+" ".join(f"{z:+.2f}" for z in low(v,k)-L0)
        print(s,flush=True)
if __name__=="__main__":
    A="volume=3 treble=5 bass=2 body=3 cut=2 master=7 glass=2 clip=0"
    for dr in (1,5,10): row(f"clean Drive {dr} Fuzz 0",f"{A} drive={dr} fuzz=0 level=5",("gatecurrent","tree","C","both"))
    P={"Station/Blue":D0,"Dimension":D0+"glass=3",**{k:v for k,v in S.items() if k in("Underwater","Tape","Honey","Swell","Bare")}}
    def dd(k): return " ".join(f"{a}={b}" for a,b in dict(q.split("=") for q in k.split()).items())
    for n,k in P.items(): row(n,dd(k),("tree","C","both","both.143","both.147"),True)
