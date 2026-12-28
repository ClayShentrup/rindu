"""glproof.py: Glass's loop with the PARTS IN PLACE in the netlist (ngspice .ac): the shunt leg is 143R in parallel with a 1k trimmer wired as a potentiometer (its wiper feeds the Glass buffer, 1M to ground there), with 390n + Rz across it;
the 16 ohm jack's switch adds a second 124R || (390n + Rz). Extra lag of the real op-amps and the LM3886 (one pole at 250 kHz). Speakers: today's model, a real one's rising inductance (low, typical, high), a closed box, an open back with two humps, a bare resistor.
EVERY crossing of 0 dB counts, bass too, plus the Nyquist count. usage: glproof.py TASK"""
from glloop import *
HOT=(1e-3,-.3); BASE=dict(volume=3,treble=5,bass=2,body=3,master=7,clip=0)
SP={"today's model":dict(),"low inductance":dict(L=.15,L2=.3,R2=15),"typical, rising":dict(L=.25,L2=.7,R2=22),"high inductance":dict(L=.6,L2=1.3,R2=30),"closed box 115 Hz":dict(L=.25,L2=.7,R2=22,f0=115,Q=6,Rm=45),"open back, two humps":dict(L=.25,L2=.7,R2=22,f0=62,Q=4,Rm=30,f1=110,Q1=5,Rm1=28),"bare resistor":dict(res=1)}
def spk(z,sp):   # the speaker's lines, z = 1 for 8 ohm
    q=SP[sp]
    if q.get("res"): return f"RSE spk 0 {8*z}"
    l=[f"RSE spk spa {6.4*z}",f"LSE spa sp1 {q.get('L',.45)*z}m",f"LS2 sp1 spb {q.get('L2',1e-6)*z}m",f"RS2X sp1 spb {q.get('R2',1)*z}"]; n="spb"
    for i,(f0,Q,Rm) in enumerate([(q.get("f0",75),q.get("Q",5),q.get("Rm",35.5556))]+([(q["f1"],q["Q1"],q["Rm1"])] if "f1" in q else [])):
        m="0" if i or "f1" not in q else "spc"; w=2*np.pi*f0; l+=[f"RES{i} {n} {m} {Rm*z}",f"LES{i} {n} {m} {Rm*z/w/Q}",f"CES{i} {n} {m} {Q/(w*Rm*z)}"]; n=m
    return "\n".join(l)
def deck(gl,cut,z=1,sp="today's model",part=None,gain=1,a=.8,jack=False,Rz=2.7,C=390e-9,lag=250e3,old=False,inj=True,Rt=1000,fault=None,**kk):
    n=net("C",1,part,1,gain,glass=gl,cut=cut,**{**BASE,**kk}); n=re.sub(r"^(RSE|LSE|RES|LES|CES) .*\n","",n,flags=re.M); n=n.replace("BX spx 0",spk(z,sp)+"\nBX spx 0",1); g="gfb"
    if not old:
        n=re.sub(r"^RFB gfb 0 100$",f"RFB gfb 0 143\nRTA gfb gw {Rt*(1-a)+.5 if fault!='top open' else 1e9}\nRTB gw 0 {Rt*a+.5 if fault!='bottom open' else 1e9}\nRW gw gwi {1 if fault!='wiper open' else 1e9}\nRPD gwi 0 1Meg\nRZ1 gfb gz {Rz+1e-3}",n,flags=re.M); n=re.sub(r"^CFB gfb 0 470n$",f"CFB gz 0 {C}"+(f"\nRFJ gfb 0 124\nRZ2 gfb gy {Rz+1e-3}\nCFJ gy 0 {C}" if jack else ""),n,flags=re.M); g="gwi"
    assert n.count("CGFB gfb gfc")==1; n=n.replace("CGFB gfb gfc",f"EGB gb0 0 {g} 0 1\nRGB gb0 gb1 1k\nCGB1 gb1 0 {1/(2*np.pi*1e3*lag)}\nEGB2 gb2 0 gb1 0 1\nCGFB gb2 gfc",1).replace("RGB gb0","RGBX gb0")
    if not inj: n=n.replace("VINJ gx gfc DC 0 AC 1","VINJ gx gfc DC 0 AC 0"); n=re.sub(r"^VIN in 0 DC 0$","VIN in 0 DC 0 AC 1",n,flags=re.M)
    return re.sub(r"wrdata lg.txt .*",f"wrdata lg.txt v(gfc) v(gx) v(spk)",n)
def run(**k):
    d=tempfile.mkdtemp(prefix="glp_"); open(d+"/a.cir","w").write(deck(**k)); ngrun.run("a.cir",d); return np.loadtxt(d+"/lg.txt")
def loop(**k): z=run(**k); return z[:,0],-(z[:,1]+1j*z[:,2])/(z[:,4]+1j*z[:,5])
def marg(f,T):
    m=20*np.log10(abs(T)); ph=np.degrees(np.unwrap(np.angle(T))); ph-=360*round(ph[np.argmin(abs(f-1000))]/360); x=np.flatnonzero(np.diff(np.sign(m))!=0); hi=[(180-abs(ph[i]),f[i]) for i in x if f[i]>400]; lo=[(180-abs(ph[i]),f[i]) for i in x if f[i]<=400]; c=np.unwrap(np.angle(1+T)); return min(hi,default=(999,0)),min(lo,default=(999,0)),round((c[-1]-c[0])/2/np.pi)
def resp(**k): z=run(inj=False,**k); return z[:,0],z[:,7]+1j*z[:,8]
def setpot(part,gain,Rz,C=390e-9,target=None,**k):   # the wiper that gives the target loop gain at 1 kHz into 8 ohm
    from math import log10
    f,T=loop(gl=10,cut=0,part=part,gain=gain,a=.5,Rz=Rz,C=C,**k); t=abs(T[np.argmin(abs(f-1000))]); a=.5*target/t; 
    for _ in range(2): f,T=loop(gl=10,cut=0,part=part,gain=gain,a=min(a,1),Rz=Rz,C=C,**k); t=abs(T[np.argmin(abs(f-1000))]); a*=target/t
    return a,t
if __name__=="__main__":
    t=sys.argv[1]; RZ=float(os.environ.get("RZ","2.7"))
    if t=="base":
        f,T=loop(gl=10,cut=0,old=True); k=np.argmin(abs(f-1000)); T0=abs(T[k]); print("today: loop gain at 1 kHz %.3f, margins (treble, bass, turns)"%T0,marg(f,T),flush=True)
        for nm,p,g in (("typical",None,1),("weak .2 mA -.3 V",(.2e-3,-.3),.9),("weak .2 mA -.6",(.2e-3,-.6),1),("1 mA -1.5 V",(1e-3,-1.5),1),("hot 1 mA -.3 +10 %",HOT,1.1)): print(nm,"wiper at %.3f gives %.3f"%setpot(p,g,RZ,target=T0),flush=True)
        for cut in (0,2,10):
            for gl in (2,5,7.5,10): 
                f,a=resp(gl=gl,cut=cut,old=True); f,b=resp(gl=gl,cut=cut,a=setA,Rz=RZ) if (setA:=globals().get("SA") or globals().setdefault("SA",setpot(None,1,RZ,target=T0)[0])) else 0; d=20*np.log10(abs(b/a)); q=(f>=40)&(f<=12500); i=np.where(q,abs(d),0).argmax(); print(f"Glass {gl} Cut {cut}: 8 ohm response against today {d[i]:+.2f} dB at {f[i]:.0f} Hz",flush=True)
    if t=="proof":
        f,T=loop(gl=10,cut=0,old=True); T0=abs(T[np.argmin(abs(f-1000))]); PT=(("typical",None,1),("hot",HOT,1.1)); A={n:setpot(p,g,RZ,target=T0)[0] for n,p,g in PT}; print("Rz",RZ,"wipers",A,flush=True)
        for nm,z,j in (("4 ohm",.5,False),("8 ohm",1,False),("16 ohm, its jack",2,True),("16 ohm, WRONG jack",2,False)):
            for sp in (SP if nm[:2]!="4 " or 1 else SP):
                W=(999,0,"-","-","-");B=(999,0);un=0;hw=(0,)
                for pn,p,g in PT:
                    for gl in (5,7.5,10):
                        for cut in (0,.25,.5,1,2,10):
                            f,T=loop(gl=gl,cut=cut,z=z,sp=sp,part=p,gain=g*1.1,a=A[pn],jack=j,Rz=RZ); h,l,n=marg(f,T); un+=n!=0; W=min(W,(h[0],h[1],gl,cut,pn),key=lambda q:q[0]); B=min(B,(l[0],l[1],gl,cut,pn),key=lambda q:q[0])
                print(f"{nm:20s} {sp:22s} loop 10 % high: treble {W[0]:4.0f} deg at {W[1]/1e3:.1f} kHz (Glass {W[2]} Cut {W[3]} {W[4]})"+(f", bass {B[0]:.0f} deg at {B[1]:.0f} Hz" if B[0]<999 else ", bass no crossing")+(f" | UNSTABLE {un}" if un else ""),flush=True)
    if t=="trim":
        f,T=loop(gl=10,cut=0,old=True); T0=abs(T[np.argmin(abs(f-1000))]); at=lambda f,y,h=1000:np.interp(h,f,abs(y)); PT=(("typical",None,1),("hot",HOT,1.1),("weak",(.2e-3,-.3),.9)); A={n:setpot(p,g,RZ,target=T0)[0] for n,p,g in PT}
        def ratio(p,g,a,h=1000,z=1.025,cut=0,sp="bare resistor",**k):
            fo,o=resp(gl=10,cut=cut,part=p,gain=g,a=a,Rz=RZ,z=z,sp=sp,fault="wiper open",**k); fc,c=resp(gl=10,cut=cut,part=p,gain=g,a=a,Rz=RZ,z=z,sp=sp,**k); return at(fo,o,h)/at(fc,c,h),at(fc,c,h)
        for n,p,g in PT:
            r,c=ratio(p,g,A[n]); print(f"{n}: wiper {A[n]:.3f}; 8.2 ohm resistor, 1 kHz: speaker volts, link open / closed = {r:.3f}; closed gain {c:.2f} V per V at the input",flush=True)
        n,p,g=PT[0]; r0=ratio(p,g,A[n])[0]; f2=lambda **k:ratio(p,g,A[n],**k)[0]
        print("the target moves with: resistor 7.8 ohm %+.1f %%, 8.6 ohm %+.1f %%; tone 950 Hz %+.1f %%, 1050 Hz %+.1f %%; Cut left at 2 %+.1f %%; Volume 5 instead of 3 %+.1f %%; Bass 5 %+.1f %%; a speaker instead %+.1f %%, rising one %+.1f %%"%tuple(100*(q/r0-1) for q in (f2(z=.975),f2(z=1.075),f2(h=950),f2(h=1050),f2(cut=2),f2(volume=5),f2(bass=5),f2(sp="today's model",z=1),f2(sp="typical, rising",z=1))))
        for e in (.02,.05): 
            a=[]
            for s_ in (1,-1):
                lo,hi=.3,1.
                for _ in range(12): m=(lo+hi)/2; lo,hi=(m,hi) if ratio(p,g,m)[0]<r0*(1+s_*e) else (lo,m)
                a.append(m/A[n]-1)
            print(f"a reading {100*e:.0f} % off sets the loop gain {100*a[0]:+.0f} / {100*a[1]:+.0f} % off",flush=True)
        for n,p,g in PT[:2]:
            for ft in ("wiper open","top open","bottom open"):
                f,T=loop(gl=10,cut=0,part=p,gain=g,a=A[n],Rz=RZ,fault=ft); h,l,u=marg(f,T); print(f"{n}, trimmer's {ft}: loop gain {abs(T[np.argmin(abs(f-1000))])/T0:.2f} of the right one, {h[0]:.0f} deg{' UNSTABLE' if u else ''}",flush=True)
