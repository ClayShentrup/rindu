"""r29 study library: the pick banks, the harness (pk), the four speaker outputs from the terminals by exact linear filters, the levels.
One process, one thread."""
import os
for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","VECLIB_MAXIMUM_THREADS"): os.environ[k]="1"
os.nice(max(0,10-os.nice(0)))
import sys,json,struct,subprocess,numpy as np,soundfile as sf
sys.dont_write_bytecode=True
H=os.path.expanduser("~/rindu-work/r29/"); SR=48000; LAG=34   # 24 (the swell's lookahead) + about 10 (the converters)
REF=os.path.expanduser("~/amp-coord/refs/web-recordings/")
RECS=["the-puzzle-remains-lead","red-rocks-riff","shape-of-the-almost-rhythm","shape-of-the-almost-chorus-lead"]
OUTS=["terminals","Cab","Mic classic","Mic SM57"]
FW=[(0,.02),(.02,.1),(.1,9)]                                   # the family's windows
LW=[(.005,.025),(.03,.06),(.06,.1),(.15,.3),(.3,.5)]           # the ladder's
HOT="volume=10 master=10 glass=10 treble=10 bass=10"
def hanwell_picks():
    """the family rule's bank: Hanwell's picks.py's real picks (3 per recording), peak 1, 5 ms before the onset"""
    out=[]
    for rec in RECS:
        y=sf.read(REF+rec+".wav")[0]; h=240; e=np.sqrt(np.array([np.mean(y[i:i+h]**2) for i in range(0,len(y)-h,h)]))+1e-7; pk=e.max(); on=[]
        for i in range(8,len(e)-100):
            a,b=e[i-8:i-1].mean(),e[i:i+3].max()
            if b>.25*pk and b>3.0*a and (not on or i-on[-1][0]>12): on.append((i,b/a))
        o=[]
        for j,(i,r) in enumerate(on):
            nx=on[j+1][0] if j+1<len(on) else len(e); L=min(nx-i,160)*h/SR; seg=y[i*h-240:i*h-240+int(L*SR)]
            if L>.22: o.append((min(L,.6)*min(r,20),i*h/SR,seg[:int(.8*SR)]))
        o.sort(key=lambda q:-q[0])
        for _,t,s in o[:3]:
            w=np.array(s,float)/np.max(np.abs(s)); n=int(.003*SR); w[-n:]*=np.linspace(1,0,n); w[:24]*=np.linspace(0,1,24); out.append((f"{rec} {t:.2f} s",w,240))
    return out
def ladder_picks(pre=1.0):
    """the onset ladder's 24 picks as the suite cuts them (each in its own context: 1 s before, 0.5 s after)"""
    sys.path.insert(0,os.path.expanduser("~/rindu-222/tools")); import amp_sanity as A
    x,ons=A.onset_stimulus(False); assert not A.ONSET_MISSING,A.ONSET_MISSING
    return [(n,np.array(x[max(0,o-int(pre*SR)):o+int(.52*SR)]),min(o,int(pre*SR))) for n,o in ons]
def write_bank(picks,name):
    with open(H+name,"wb") as f:
        f.write(struct.pack("i",len(picks)))
        for n,w,o in picks: w=np.r_[w,np.zeros(LAG+200)].astype(np.float32); f.write(struct.pack("ii",len(w),o)); f.write(w.tobytes())
class PK:
    def __init__(s,picks,name="bank.bin",exe="pk"):
        s.exe=exe; s.top={'pkI':46,'pkPlant':46,'pkH':46,'pkG':44,'pkF':39,'pkJ':50,'pkK':53,'pkL':56,'pkM':59,'pkM_new':59,'pkN':63,'pkQ':76,'pkS':79,'pkT':79,'pkU':79,'pkV':79,'pkW':89,'pkX':89}.get(exe,53); s.picks=picks; write_bank(picks,name); s.p=subprocess.Popen([H+exe,H+name],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=open(H+"pk.log","a"))
    def __call__(s,knobs,gains,nodes=()):
        """RESET CHECK: once per kind of variant (its X switches), a quiet pick right after a loud one must equal the same pick on its own, to the bit"""
        v=knobs
        top=s.top; bad=[q for q in knobs.split() if q[0]=="X" and int(q[1:].split("=")[0])>top]; assert not bad,f"SWITCH CHECK FAILED: {s.exe} has no switch {bad}"
        if v not in s.__dict__.setdefault("ok",set()):
            a=s.run(knobs,[6,-36]); b=s.run(knobs,[-36])
            for x,y in zip(a,b): assert np.array_equal(x[1],y[0]),"RESET CHECK FAILED: the engine keeps something between picks: "+knobs
            s.ok.add(v)
        return s.run(knobs,gains,nodes)
    def run(s,knobs,gains,nodes=()):
        s.p.stdin.write((",".join(map(str,nodes))+";"+",".join(f"{g:g}" for g in gains)+";"+knobs+"\n").encode()); s.p.stdin.flush(); R=[]
        for n,w,o in s.picks:
            m=len(w)+LAG+200; r=[]
            for g in gains:
                b=s.p.stdout.read(4*m*(1+len(nodes))); assert len(b)==4*m*(1+len(nodes)),"pk died"
                r.append(np.frombuffer(b,np.float32).reshape(m,1+len(nodes)).astype(float))
            R.append(np.array(r))
        return R    # per pick: [gain, sample, (terminals, node...)]
_F=None
def outs(y):
    """the four speaker outputs from the terminals (y: [..., samples])"""
    global _F
    if _F is None: _F=np.load(H+"cabir.npy")
    n=y.shape[-1]; N=1<<int(np.ceil(np.log2(n+_F.shape[1]))); Y=np.fft.rfft(y,N); return np.stack([y]+[np.fft.irfft(Y*np.fft.rfft(f,N),N)[...,:n] for f in _F])
def lev(y,o,win,n=None):
    """dB in each window from the onset"""
    n=n or y.shape[-1]-LAG-200; r=[]
    for a,b in win:
        i,j=o+LAG+int(a*SR),min(o+LAG+int(b*SR),n+LAG); r.append(10*np.log10(np.mean(y[...,i:j]**2,-1)+1e-20))
    return np.stack(r,-1)
def drop(L):
    """per level: how far under the highest level at any softer input (0 or less), along axis -1"""
    m=np.maximum.accumulate(L,-1); return L-np.concatenate([L[...,:1],m[...,:-1]],-1)
