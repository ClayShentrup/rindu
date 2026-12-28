"""glloop.py: phase margins of Glass's feedback loop in ngspice (loop_gain.py's injection), 2.2.1 and final C (no pole: 47n ahead of the inverter, the same corner on the feedback, 5.3u ahead of the LM3886), over Glass, Cut, speaker load and part ends"""
import os,sys,re,tempfile,numpy as np
os.nice(max(0,10-os.nice(0))); T_=os.path.expanduser("~/rindu-222/hardware/verify"); sys.path.insert(0,T_); sys.dont_write_bytecode=True
import ngrun, verify_rindu as vr, fuzz_spread as FS_
def net(c,load,part,cap,gain,**k):
    n=vr.build_net(**k); n=re.sub(r"^AIN .*$","VIN in 0 DC 0",n,flags=re.M); n=re.sub(r"^\.model insrc .*$","",n,flags=re.M)
    def r(a,b):
        nonlocal n; assert n.count(a)==1,(a,n.count(a)); n=n.replace(a,b)
    if c=="C":
        r("CMX mx gpi 0.53u",f"CMX mx gpi {47*cap}n"); r("CHP p0 p1 {1/(2*3.14159265358979*35*10k)}","CHP p0 p1 5.3u"); r("EG2 g2 b4g gfb 0",f"CGFB gfb gfc {47/cap}n\nRGFB gfc 0 100k\nEG2 g2 b4g gfc 0")
    if c=="pole":   # the control: C as it was, with the 8 kHz pole and its LM filter (must show the peak)
        r("CMX mx gpi 0.53u","CMX mx gpi 47n"); r("CHP p0 p1 {1/(2*3.14159265358979*35*10k)}","CHP p0 p1 5.3u"); r("EG2 g2 b4g gfb 0","CGFB gfb gfc 47n\nRGFB gfc 0 100k\nEGP gfp0 0 gfc 0 1\nRGP gfp0 gfp 1k\nCGP gfp 0 19.89n\nEG2 g2 b4g gfp 0")
        r("RK1 p1b k1 828.9320","RK1 p1b k1 1080"); r("RK2 k1 k2 828.9320","RK2 k1 k2 1080"); r("CK1 k1 p2 14.4n","CK1 k1 p2 30.5n"); r("CK2 k2 0 10n","CK2 k2 0 4.7n")
    g="gfb" if c=="221" else "gfc" if c=="C" else "gfp"; r(f"EG2 g2 b4g {g} 0",f"VINJ gx {g} DC 0 AC 1\nEG2 g2 b4g gx 0")
    if part:
        m=FS_.card(*part).replace("J201FZ","J201MX"); n=n.replace(".control",m+"\n.control",1) if False else n
        n=re.sub(r"^(XJ[4567] .*) J201MX$",r"\1 J201FZ",n,flags=re.M).replace(".options method",FS_.card(*part)+"\n.options method",1)
    for a,v in (("RSE spk spa",6.4),("RES spb 0",35.5556)): n=re.sub(rf"^{a} .*$",f"{a} {v*load}",n,flags=re.M)
    n=re.sub(r"^LSE spa spb .*$",f"LSE spa spb {.45*load}m",n,flags=re.M); n=re.sub(r"^LES spb 0 (.*)$",lambda q:f"LES spb 0 {{({q.group(1)[1:-1]})*{load}}}",n,flags=re.M); n=re.sub(r"^CES spb 0 (.*)$",lambda q:f"CES spb 0 {{({q.group(1)[1:-1]})/{load}}}",n,flags=re.M)
    n=re.sub(r"^BPR p0 0 V=(\S+?)\*\(",lambda q:f"BPR p0 0 V={float(q.group(1))*gain}*(",n,flags=re.M)
    n=re.sub(r"^\.tran .*$","",n,flags=re.M); a=n.index(".control"); b=n.index(".endc")+5
    return n[:a]+f".ac dec 60 0.3 1Meg\n.control\nrun\nwrdata lg.txt v({g}) v(gx)\n.endc"+n[b:]
def margins(*a,**k):
    d=tempfile.mkdtemp(prefix="glloop_"); open(d+"/a.cir","w").write(net(*a,**k)); ngrun.run("a.cir",d); z=np.loadtxt(d+"/lg.txt"); f=z[:,0]; T=-(z[:,1]+1j*z[:,2])/(z[:,4]+1j*z[:,5]); m=20*np.log10(abs(T)); ph=np.degrees(np.angle(T))
    x=np.flatnonzero(np.diff(np.sign(m))!=0); pk=20*np.log10(1/np.abs(1+T)); return [(f[i],180-abs(ph[i])) for i in x],m.max(),pk.max(),f[pk.argmax()]
if __name__=="__main__":
    base=dict(volume=3,treble=5,bass=2,body=3,master=7,clip=0)
    for c in ("pole","221","C"):
        W=(999,)
        for gl in (5,10) if c!="pole" else (10,):
            for cut in (0,2,10):
                for load in ((.5,1,2) if c!="pole" else (1,)):
                    for part in ((None,(.2e-3,-.3),(1e-3,-1.5),(1e-3,-.3)) if c!="pole" else (None,)):
                        for cap in ((1,) if c!="C" or part else (1,.95,1.05)):
                            for gain in ((1,1.1) if c!="pole" else (1,)):
                                try: x,mx,pk,fp=margins(c,load,part,cap,gain,glass=gl,cut=cut,**base)
                                except Exception as e: print("ERROR",c,gl,cut,load,part,str(e)[-200:],flush=True); continue
                                w=min(x,key=lambda q:q[1]) if x else None; s=f"{c} Glass {gl} Cut {cut} load {8*load:g} part {part} cap {cap} gain {gain}: "+(f"margin {w[1]:.0f} deg at {w[0]:.3g} Hz" if w else "never reaches 0 dB")+f", top |T| {mx:+.1f} dB, 1/|1+T| peaks {pk:+.1f} dB at {fp:.3g} Hz"
                                if part is None and cap==1 and gain==1: print(s,flush=True)
                                if w and w[1]<W[0]: W=(w[1],s)
        print("  WORST",W[1] if len(W)>1 else "no crossing anywhere",flush=True)
