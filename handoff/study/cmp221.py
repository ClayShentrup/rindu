"""cmp221.py EXE 'name=RND_X;..' [settings]: against RELEASED 2.2.1, at the terminals and the three speaker outputs (exact linear filters from the terminals). Judged: thirds from 63 Hz up within 20 dB of the loudest band (.3 dB), loudness (.05 LU),
played distortion (.2 points); thirds 20-40 dB under are printed, not judged. Four recordings, loudest 6 s as played."""
from split import *
S8={"Station/Blue":D0,"Dimension":D0+"glass=3",**{k:v for k,v in S.items() if k in("Underwater","Tape","Honey","Swell","Bare")}}
FCw=[1000*2**(k/3) for k in range(-14,14)]
def dd(k): return " ".join(f"{a}={b}" for a,b in dict(q.split("=") for q in k.split()).items())
MEM={}
def ren4(exe,x,k,g=0):
    key=(exe,x,k,g)
    if key in MEM: return MEM[key]
    e=dict(os.environ); e.pop("RND_X",None); e["RINDU_CLI_TAIL"]="0.5"
    if x: e["RND_X"]=x
    o=[]
    for n,w,_ in SEG:
        w=w*10**(g/20); sf.write(D+"/i.wav",w.astype(np.float32),SR,subtype="FLOAT"); subprocess.run([exe,D+"/i.wav",D+"/o.wav"]+dd(k+" cabmode=0").split(),check=True,capture_output=True,env=e); y=sf.read(D+"/o.wav")[0]; y=y[:,0] if y.ndim>1 else y; r=[]
        for z in outs(y):
            f,p=welch(z,SR,nperseg=16384); a=z[LAG:LAG+len(w)]; r.append((Q.lufs(z[:len(w)]),np.array([10*np.log10(p[(f>=c/2**(1/6))&(f<c*2**(1/6))].sum()+1e-30) for c in FCw]),Q.pdl_db(Q.rnonlin(w,a)),Q.kweighted_level(z[:len(w)])))
        o.append(r)
    MEM[key]=o; return o
def meas4(Y):   # the same four figures from ready-made terminal renders, one per recording
    o=[]
    for y,(_,w,_) in zip(Y,SEG):
        r=[]
        for z in outs(y):
            f,p=welch(z,SR,nperseg=16384); a=z[LAG:LAG+len(w)]; r.append((Q.lufs(z[:len(w)]),np.array([10*np.log10(p[(f>=c/2**(1/6))&(f<c*2**(1/6))].sum()+1e-30) for c in FCw]),Q.pdl_db(Q.rnonlin(w,a)),Q.kweighted_level(z[:len(w)])))
        o.append(r)
    return o
def compare(nm,k,exe,x,ref=None,g=0,k2=None,a=None,b=None):   # k2: the new amp's own knobs; a, b: ready-made renders
    a=a or (ren4(R221,None,k,g) if ref is None else ren4(*ref,k,g)); b=b or ren4(exe,x,k2 or k,g); W=[(0,)]*2; L=P_=0; ug=np.array([[b[r][oi][3]-a[r][oi][3] for oi in range(4)] for r in range(4)]); um=(ug.max()+ug.min())/2; per=[]
    for oi,on in enumerate(OUTS):
        wo=0
        for r in range(4):
            p,q=a[r][oi],b[r][oi]; und=p[1]-p[1].max(); d=q[1]-p[1]; j=und>-20; lo=np.array(FCw)<62; d=d-np.median(d[j]); L=max(L,abs(q[0]-p[0])); P_=max(P_,abs(q[2]-p[2]))
            for t,m in enumerate((j&~lo,((und<=-20)|lo)&(und>-40))):
                if m.any(): i=np.where(m,np.abs(d),0).argmax(); c=(abs(d[i]),d[i],FCw[i],und[i],on,RECS[r]); W[t]=max(W[t],c,key=lambda z:z[0]); wo=max(wo,c[0]) if t==0 else wo
        per.append(wo)
    ok=W[0][0]<=.3 and L<=.05 and P_<=.2; f=lambda w:f"{w[1]:+.2f} at {w[2]:.0f} Hz ({w[3]:.0f} dB under, {w[4]}, {w[5]})" if len(w)>1 else "-"
    print(f"{'PASS' if ok else 'FAIL'} {nm:22s} loudness {L:.2f} PDL {P_:.2f} (without the meter's gate {np.abs(ug).max():.2f}, after a {-um:+.2f} dB trim {np.abs(ug-um).max():.2f}; LU per recording, terminals {' '.join(f'{b[r][0][0]-a[r][0][0]:+.2f}' for r in range(4))}; Cab {' '.join(f'{b[r][1][0]-a[r][1][0]:+.2f}' for r in range(4))}) | judged third {f(W[0])}; per output {' '.join(f'{z:.2f}' for z in per)} | printed only (under 63 Hz or 20-40 dB under) {f(W[1])}",flush=True); return ok
if __name__=="__main__":
    for v in sys.argv[2].split(";"):
        n,_,x=v.partition("="); print("==",n,x)
        for nm,k in S8.items(): compare(nm,k,H+sys.argv[1],x or None)
