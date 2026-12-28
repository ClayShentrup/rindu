"""glw.py: the Glass trimmer with every single open joint counted. Topologies: POT = 10k trimmer as a potentiometer with Rw (one or two resistors) from wiper to ground; RHEO = trimmer as a series resistor (its free end tied to the wiper) into one or two resistors to ground.
Rz 5.6R, 390n; shunt leg so that the speaker's 1 kHz share stays. Adds the highest REAL speaker (Eminence Legend 1258's curve: 12 / 23.5 / 36 / 57 ohm at 1 / 5 / 10 / 20 kHz). usage: glw.py pick | proof TOPO | base TOPO | trim TOPO"""
import glproof as G, numpy as np, re, sys, os
from scipy.optimize import least_squares
def zs(p,f): s=2j*np.pi*f; L,L2,R2,L3,R3=np.abs(p); return 7.44+s*L*1e-3+s*L2*1e-3*R2/(s*L2*1e-3+R2)+s*L3*1e-3*R3/(s*L3*1e-3+R3)
fq=np.array([1e3,2e3,5e3,1e4,1.4e4,2e4]); tg=np.array([11.8,17.,23.5,36,45.5,57]); fit=min((least_squares(lambda p:np.log(np.abs(zs(p,fq))/tg),x0) for x0 in ([.3,.3,20,.3,80],[.2,.5,15,.5,60],[.1,.3,10,.6,100])),key=lambda q:q.cost).x; fit=np.abs(fit)
OLD=G.spk
def spk(z,sp):
    if sp!="highest real": return OLD(z,sp)
    L,L2,R2,L3,R3=fit; l=OLD(z,"today's model").split("\n")[4:]; l=[re.sub(r" spb "," spb ",q) for q in l]
    return "\n".join([f"RSE spk spa {7.44*z}",f"LSE spa sp1 {L*z}m",f"LS2 sp1 sp2 {L2*z}m",f"RS2X sp1 sp2 {R2*z}",f"LS3 sp2 spb {L3*z}m",f"RS3X sp2 spb {R3*z}"]+l)
G.spk=spk; G.SP["highest real"]={}
TOPO={"POT 1x3.3k":("P",[3300.]),"POT 2x6.8k":("P",[6800.,6800.]),"POT 2x4.7k":("P",[4700.,4700.]),"RHEO 1x3.3k":("R",[3300.]),"RHEO 2x6.8k":("R",[6800.,6800.]),"RHEO 2x7.5k":("R",[7500.,7500.])}
CUR=dict(t="POT 2x4.7k",Rm=127.,Rz=float(os.environ.get("RZ","10")),C=390e-9)
def deck(gl,cut,z=1,sp="today's model",part=None,gain=1,a=.8,jack=False,lag=250e3,old=False,inj=True,Rt=10e3,fault=None,Rz=None,C=None,**kk):
    if old: return D0(gl=gl,cut=cut,z=z,sp=sp,part=part,gain=gain,lag=lag,old=True,inj=inj,**kk)
    n=D0(gl=gl,cut=cut,z=z,sp=sp,part=part,gain=gain,a=.5,jack=jack,Rz=CUR["Rz"],C=CUR["C"],lag=lag,inj=inj,**kk); ty,RW=TOPO[CUR["t"]]; a=min(max(a,0),1); o=lambda k,v:1e9 if fault==k else v
    n=n.replace("RFB gfb 0 143",f"RFB gfb 0 {CUR['Rm']}",1); n=re.sub(r"^RTA .*\nRTB .*\nRW .*\n","",n,flags=re.M)
    w="".join(f"RWW{i} gwi 0 {o(f'resistor {i+1} open',r)}\n" for i,r in enumerate(RW))
    if ty=="P": p=f"RTA gfb gw {o('top open',Rt*(1-a)+.5)}\nRTB gw 0 {o('bottom open',Rt*a+.5)}\nRW gw gwi {o('wiper open',1)}\n"
    else: p=f"RTA gfb gwi {1e9 if fault=='top open' else Rt if fault=='wiper open' else Rt*(1-a)+.5}\n"
    assert n.count("RPD gwi 0 1Meg")==1; return n.replace("RPD gwi 0 1Meg",p+w+"RPD gwi 0 1Meg",1)
D0=G.deck; G.deck=deck
_L=G.loop; T_=_L(gl=10,cut=0,old=True); at=lambda f,T:abs(T[np.argmin(abs(f-1000))]); T0=at(*T_)
def setpot(part,gain,**k):   # bisection: loop gain at 1 kHz = target
    lo,hi=0.,1.
    if at(*_L(gl=10,cut=0,part=part,gain=gain,a=1.,**k))<T0: return 1.
    for _ in range(13): m=(lo+hi)/2; lo,hi=(m,hi) if at(*_L(gl=10,cut=0,part=part,gain=gain,a=m,**k))<T0 else (lo,m)
    return (lo+hi)/2
PT=(("typical",None,1),("hot",G.HOT,1.1),("weak",(.2e-3,-.3),.9),("weakest",(.2e-3,-.6),.9))
if __name__=="__main__":
    print("highest real speaker, |Z| at 1/5/10/20 kHz: "+" ".join(f"{abs(zs(fit,np.array([f]))[0]):.1f}" for f in (1e3,5e3,1e4,2e4)),"parts",np.round(fit,3),flush=True)
    if sys.argv[1]=="pick":
        for t in (sys.argv[2:] or TOPO):
            CUR["t"]=t; ty,RW=TOPO[t]
            for n,p,g in PT:
                a=setpot(p,g); g0=at(*_L(gl=10,cut=0,part=p,gain=g,a=a)); l=[]
                for ft in (("wiper open","top open","bottom open") if ty=="P" else ("wiper open","top open"))+tuple(f"resistor {i+1} open" for i in range(len(RW))):
                    r=at(*_L(gl=10,cut=0,part=p,gain=g,a=a,fault=ft))/T0; M=[]
                    if r>1.02:
                        for sp in ("today's model","typical, rising","highest real"):
                            for c in (0,.25): h,_,u=G.marg(*_L(gl=10,cut=c,part=p,gain=g,a=a,fault=ft,sp=sp)); M.append(-1 if u else h[0])
                    l.append(f"{ft} {r:.2f}x"+(f" {min(M):.0f} deg" if M else ""))
                print(f"{t:12s} {n:8s} wiper {a:.3f} loop {g0/T0:.2f} | "+", ".join(l),flush=True)
    t=CUR["t"]=sys.argv[2] if len(sys.argv)>2 and sys.argv[1]!="pick" else CUR["t"]
    if sys.argv[1] in ("proof","base","trim"): A={n:setpot(p,g) for n,p,g in PT}; print(t,"Rm",CUR["Rm"],"Rz",CUR["Rz"],"wipers",{k:round(v,3) for k,v in A.items()},flush=True)
    if sys.argv[1]=="proof":
        for nm,z,j in (("4 ohm",.5,False),("8 ohm",1,False),("16 ohm, its jack",2,True),("16 ohm, WRONG jack",2,False)):
            for sp in ("today's model","low inductance","typical, rising","highest real","closed box 115 Hz","open back, two humps","bare resistor","high inductance"):
                W=(999,0,"-","-","-"); B=(999,0); un=0
                for pn,p,g in PT[:2]:
                    for gl in (5,7.5,10):
                        for cut in (0,.25,.5,1,2,10): f,T=_L(gl=gl,cut=cut,z=z,sp=sp,part=p,gain=g*1.1,a=A[pn],jack=j); h,l,n=G.marg(f,T); un+=n!=0; W=min(W,(h[0],h[1],gl,cut,pn),key=lambda q:q[0]); B=min(B,(l[0],l[1]),key=lambda q:q[0])
                print(f"{nm:20s}{sp+(' (extreme, printed only)' if sp=='high inductance' else ''):46s} loop 10 % high: treble {W[0]:4.0f} deg at {W[1]/1e3:.1f} kHz (Glass {W[2]} Cut {W[3]} {W[4]}), bass {B[0]:.0f} deg at {B[1]:.0f} Hz"+(f" | UNSTABLE {un}" if un else ""),flush=True)
        for nm,z,j in (("8 ohm",1,False),("16 ohm, its jack",2,True)):   # each open joint, on top of a loop 10 % high
            for pn,p,g in PT[:3]:
                l=[]
                for ft in ("wiper open","top open","bottom open","resistor 1 open","resistor 2 open"):
                    m=999
                    for sp in ("today's model","typical, rising","highest real"):
                        for c in (0,.25): h,_,u=G.marg(*_L(gl=10,cut=c,z=z,jack=j,part=p,gain=g*1.1,a=A[pn],fault=ft,sp=sp)); m=min(m,-1 if u else h[0])
                    l.append(f"{ft} {'no crossing' if m==999 else f'{m:.0f} deg'}")
                print(f"open joints, loop 10 % high, {nm}, {pn}: "+", ".join(l),flush=True)
    if sys.argv[1]=="base":
        fc=1000*2.0**(np.arange(-14,12)/3); k=(fc>=40)&(fc<12000); fc=fc[k]; print("8 ohm response against today, thirds:      "+"".join(f"{c:6.0f}" for c in fc)); 
        for cut in (0,2,10):
            for gl in (2,5,7.5,10): f,a=G.resp(gl=gl,cut=cut,old=True); f,b=G.resp(gl=gl,cut=cut,a=A["typical"]); th=[10*np.log10(np.mean(abs(b[q])**2)/np.mean(abs(a[q])**2)) for q in ((f>=c/2**(1/6))&(f<c*2**(1/6)) for c in fc)]; print(f"   Glass {gl:4} Cut {cut:2}: worst {max(th,key=abs):+.2f}     "+"".join(f"{q:+6.2f}" for q in th),flush=True)
        K=[]                                  # Glass's own effect by quarters of its travel, thirds 63 Hz to 10 kHz, new and today
        for old in (False,True):
            R=[]
            for gl in (0,2.5,5,7.5,10): f,b=G.resp(gl=gl,cut=2,**(dict(old=True) if old else dict(a=A["typical"]))); R.append([10*np.log10(np.mean(abs(b[(f>=c/2**(1/6))&(f<c*2**(1/6))])**2)) for c in fc])
            R=np.array(R); S=np.abs(np.diff(R,axis=0)).max(1); tot=np.abs(R[-1]-R[0]).max(); print(f"Glass knob, {'today' if old else 'new'}: whole travel {tot:.1f} dB in its most moved third; quarters {' '.join(f'{q:.1f}' for q in S)} dB; largest share {100*S.max()/S.sum():.0f} %",flush=True)
    if sys.argv[1]=="trim":
        at_=lambda q,h=1000:np.interp(h,q[0],abs(q[1])); rt=lambda p,g,a,h=1000,z=1.025,cut=0,sp="bare resistor",**k:at_(G.resp(gl=10,cut=cut,part=p,gain=g,a=a,z=z,sp=sp,fault="wiper open",**k),h)/at_(G.resp(gl=10,cut=cut,part=p,gain=g,a=a,z=z,sp=sp,**k),h)
        for n,p,g in PT: print(f"{n}: wiper {A[n]:.3f}, open / closed = {rt(p,g,A[n]):.3f}",flush=True)
        r0=rt(None,1,A["typical"])
        for e in (.02,.05):
            q=[]
            for s in (1,-1):
                lo,hi=.3,1.
                for _ in range(12): m=(lo+hi)/2; lo,hi=(m,hi) if rt(None,1,m)<r0*(1+s*e) else (lo,m)
                q.append(at(*_L(gl=10,cut=0,part=None,gain=1,a=m))/T0-1)
            print(f"a reading {100*e:.0f} % off sets the loop gain {100*q[0]:+.0f} / {100*q[1]:+.0f} % off",flush=True)
