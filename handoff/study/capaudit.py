"""capaudit.py list|pedal|amp|rest: every capacitor of candidate S (amp and pedal, and those the build document names outside the netlists) with its place in the research engine; the rest voltages; and the netlist against the engine on the hardest picks, third by third from 25 Hz up"""
import sys,os,re,json,time,tempfile,shutil,subprocess,numpy as np
from lib import *; from scipy.signal import resample_poly,welch
V_="~/rindu-222/hardware/verify"; sys.path.insert(0,V_); import verify_drive as VD, verify_rindu as VR, ngrun
CAPV=float(os.environ.get("CAP","220")); FS=384000; HOTK=dict(volume=10,master=10,glass=10,treble=10,bass=10); RNDX=f"8=33,16=18.3,29=3,36=33,34=1,32={CAPV}e-9"
hp=lambda f,r:1/(2*np.pi*f*r)
def r1(s,a,b): assert s.count(a)==1,(s.count(a),a); return s.replace(a,b)
VO=-0.326599773   # the Top Boost's gate rest: the engine's source at rest, the trimmer's target
def ampnet(tend,lm470=False,**k):
    n=VR.build_net(tend=tend,**k)
    n=r1(n,"CCL f clc 100n",f"CCL f clc {hp(18.3,3.947e6):.6g}"); n=r1(n,"CCLP fb fc 1u",f"CCLP fb fc {CAPV}n"); n=r1(n,"CMX mx gpi 0.53u",f"CMX mx gpi {hp(33,1e5):.6g}")
    n=r1(n,"CHP p0 p1 {1/(2*3.14159265358979*35*10k)}","CHP p0 p1 {1/(2*3.14159265358979*3*10k)}")
    n=re.sub(r"EG2 g2 b4g gfb 0 (\S+)",lambda m:f"EGFB gfbb 0 gfb 0 {m[1]}\nCGF gfbb g2 {hp(33,1e5):.6g}\nRGF2 g2 b4g 100k",n); assert "CGF" in n   # the 47n on Glass's feedback stands at the second gate itself: a gate that conducts charges it
    n=r1(n,"RS2 s2 0 3.3k\nCS2 s2 0 10u","VS2 s2 0 0\nVM17 m17 0 -17.75\nRTBA m17 tba __RTB__\nRTBB tba 0 10k\nRTBC 0 tbo 22k\nDTB tbo tba D48\nCTB tbo 0 470u\n.model D48 D(IS=2.52n RS=.568 N=1.752 CJO=4p M=.4 TT=20n)")
    n=re.sub(r"RVB vw 0 ",r"RVB vw tbo ",n); assert "RVB vw tbo" in n; n=n.replace("__RTB__",f"{RTB:.8g}" if RTB else "200k")
    if lm470: n=re.sub(r"VVB vbg 0 DC (\S+)",r"VVB vbx 0 DC \1\nRVB4 vbx vbg 775\nCVB4 vbg 0 470u\nGLEG 0 vbg in 0 {1/8130}",n); assert "CVB4" in n
    return n
RTB=None
def op(n,names,d=None):
    d=tempfile.mkdtemp(); open(d+"/in.pwl","w").write("0 0\n1 0\n"); n=re.sub(r"\.tran .*\n","",n).replace("reltol=1e-4 abstol=1e-8 vntol=1e-6","reltol=1e-9 abstol=1e-12 vntol=1e-10")
    n=re.sub(r"\.control.*?\.endc",".control\nset numdgt=15\nop\nprint "+" ".join(f"v({q})" for q in names)+"\n.endc",n,flags=re.S); open(d+"/o.cir","w").write(n); out=subprocess.run(["ngspice","-b","o.cir"],cwd=d,capture_output=True,text=True).stdout; shutil.rmtree(d); return {k:float(v) for k,v in re.findall(r"v\((\w+)\) = ([-0-9.e+]+)",out)}
def trim():
    global RTB
    a,b=5e4,6e5
    for _ in range(30):
        RTB=(a+b)/2; v=op(ampnet(1e-3),["tbo"])["tbo"]
        if v<VO: a=RTB
        else: b=RTB
    return RTB
def sim(net,u,key):
    f=H+f"sp/ca_{key}.npy"
    if os.path.exists(f): return np.load(f)
    t=time.time(); d=tempfile.mkdtemp(); ngrun.table(d+"/in.pwl",np.arange(len(u))/FS,u); open(d+"/r.cir","w").write(net); y=ngrun.tran("r.cir",d,timeout=7200)[:,1::2]; shutil.rmtree(d); np.save(f,y); print(f"   (ran {key}: {time.time()-t:.0f} s)",flush=True); return y
def eng(exe,u,args,ncol,x=RNDX):
    d=tempfile.mkdtemp(); np.asarray(u,float).tofile(d+"/i.f64"); subprocess.run([H+exe,d+"/i.f64",d+"/o.f64"]+[str(a) for a in args],check=True,env={**os.environ,"RND_X":x}); y=np.fromfile(d+"/o.f64").reshape(-1,ncol); shutil.rmtree(d); return y
FT=[25*2**(k/3) for k in range(28)]
def bands(z): f,p=welch(z-z[0],FS,nperseg=len(z),window="hann",detrend=False); return np.array([10*np.log10(p[(f>=c/2**(1/6))&(f<c*2**(1/6))].sum()+1e-30) for c in FT])
def show(lab,s,e,o):
    n=min(len(s),len(e)); s,e=s[:n]-s[0],e[:n]-e[0]; a,b=bands(s),bands(e); m=a>a.max()-40; d=b-a; i=np.where(m,np.abs(d),0).argmax(); L=lambda y,p,q:10*np.log10(np.mean(y[o+int(p*FS):o+int(q*FS)]**2)); W=((0,.02),(.02,.1),(.1,.2),(.2,.32))
    print(f"   {lab:30s} residual {20*np.log10(np.std(e-s)/np.std(s)):6.1f} dB | windows 0-20, 20-100, 100-200, 200-320 ms: "+" ".join(f"{L(e,*w)-L(s,*w):+.3f}" for w in W)+f" | worst third within 40 dB {d[i]:+.3f} at {FT[i]:.0f} Hz ({a[i]-a.max():.0f} dB) | 25-125 Hz "+" ".join(f"{q:+.2f}({w:.0f})" for q,w in zip(d[:8],(a-a.max())[:8])),flush=True)
def picks(names=("18.85 s","32.49 s"),pre=.02,ln=.34):
    r=[]
    for q in names:
        n,w,o=next(p for p in ladder_picks() if p[0].endswith(q)); w=w[o-int(pre*SR):o+int((ln-pre)*SR)].copy(); w[:200]*=np.linspace(0,1,200); r.append((n,resample_poly(w,8,1),int(pre*FS)))
    return r
if __name__=="__main__":
    M=sys.argv[1]
    if M=="rest":
        rt=trim(); print(f"the Top Boost's trimmer for the engine's rest: {rt/1e3:.1f}k"); N="d1 s1 d2 f pd1 pd2 pt qd1 qd2 qt vsg b4s".split(); v=op(ampnet(1e-3),N+["tbo","s2","gpi","g2","vw","tbg"]); e=dict(l.split() for l in subprocess.run([H+"pnT","--fid","rest"],capture_output=True,text=True,env={**os.environ,"RND_X":RNDX}).stdout.splitlines())
        for k in N: print(f"   {k:4s} netlist {v[k]:.5f}, engine {float(e[k]):.5f}, apart {1e6*(float(e[k])-v[k]):+.0f} uV")
        print("   Top Boost gate less source: netlist %.5f, engine %.5f V; inverter gates %.5f %.5f"%(v["tbg"]-v["s2"],-float(e["s2"]),v["gpi"],v["g2"])); json.dump(rt,open(H+"ca_rt.json","w"))
        dn=VD.build_net(10,10,5,1e-3); q=op(dn,"g0 s0 fa2 da2 sa2 df ff of gf lod lfd out".split()); print("   pedal, netlist: "+", ".join(f"{k} {z:.4f}" for k,z in q.items()))
    else:
        if os.path.exists(H+"ca_rt.json"): RTB=json.load(open(H+"ca_rt.json"))
    if M=="pedal":
        for n,u,o in picks():
            print(f"{n}, peak at 0 dB {1.6*np.abs(u).max():.2f} V",flush=True)
            for g in (0,6,12):
                x=1.6*10**(g/20)*u; net=VD.build_net(10,10,5,(len(x)-40)/FS); s=sim(net,x,f"ped_{n[-7:-2].strip()}_{g}"); e=eng("dnT",x,(10,10,5),7)
                print(f"  {g:+d} dB, Drive 10 Fuzz 10 Level 5"); 
                for lab,c in (("fuzz's tone filter",2),("fuzz gate",6),("pedal out",3)): show(lab,s[:,c],e[:,c],o)
                if g==12:
                    s2=sim(r1(net,"CIN in g0 100n","VCIN g0x b45 0\nECIN g0 g0x in 0 1"),x,f"pedC_{n[-7:-2].strip()}_{g}"); show("  netlist without the 100n",s2[:,3],e[:,3],o); show("  the 100n's own effect",s[:,3],s2[:,3],o)
    if M=="amp":
        P=picks(); C=(("follower",1),("Clip X",2),("inverter drain",4),("power pair",6),("speaker",8))
        for n,u,o in P:
            sh=n[-7:-2].strip(); J=[]
            for g in (0,12):
                f=H+f"sp/ca_ped_{sh}_{g}.npy"
                if os.path.exists(f): J.append((f"the pedal's output at {g:+d} dB, everything on 10",np.load(f)[:,3],dict(HOTK),f"fz{g}"))
            J+= [(f"no pedal, {g:+d} dBFS, {nm}",1.6*10**(g/20)*u/np.abs(u).max(),k,f"dry{g}{nm[:3]}") for g in (0,6) for nm,k in (("Volume Master 10",dict(volume=10,master=10)),("everything on 10",dict(HOTK)))]
            for lab,x,k,key in J:
                K=dict(volume=3,treble=5,bass=2,body=3,cut=2,master=7,clip=0,glass=2,sag=0); K.update(k); net=ampnet((len(x)-40)/FS,**K); s=sim(net,x,f"amp_{sh}_{key}_{CAPV:g}"); e=eng("pnT",x,[K[q] for q in ("volume","treble","bass","body","cut","master","clip","glass","sag")],11)
                print(f"{n}: {lab}"); [show(a,s[:,c],e[:,c],o) for a,c in C]
                if key in ("fz12","dry6eve"): s2=sim(ampnet((len(x)-40)/FS,lm470=True,**K),x,f"ampB_{sh}_{key}_{CAPV:g}"); show("  V1's 470u and divider, effect",s[:,8],s2[:,8],o)
