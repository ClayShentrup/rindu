"""ampnoise.py: the 24 V LM317's noise (7.2 uV/rtHz, its adjust capacitor not counted) at the speaker through the named per-stage filters, and with none, against the amp's own hiss as opnoise.py counts it on the released netlist"""
from supply import *
import opnoise as N
sys.argv=["x"]; import hissped as HI
for k in (dict(volume=3,master=7),dict(volume=10,master=10),dict(HOTK)):
    K=dict(volume=3,treble=5,bass=2,body=3,cut=2,master=7,clip=0,glass=2,sag=0); K.update(k); net=HI.V2.V.build_net(**K); f,own=HI.V2.N.count(net,"2.2","OPA2192",0.15*0.75,HI.V2.N.subs(net)); own=sum(v for q,v in own.items() if q!="LM3886 (max)"); L=[]
    for lab,n in (("filtered",as_(.01,K,False)),("one shared rail, no filter",re.sub(r"^(RSU\d \S+ \S+) 100$",r"\1 1e-3",re.sub(r"^(CSU\d \S+ \S+) 470u$",r"\1 1p",as_(.01,K,False),flags=re.M),flags=re.M))):
        n=r1(n,"VREG ddr 0 DC 24","VREG ddr 0 DC 24 AC 1"); n=re.sub(r"^AIN .*$","VIN in 0 DC 0",n,flags=re.M); n=re.sub(r"^\.model insrc .*$|^\.tran .*$","",n,flags=re.M); a_,b_=n.index(".control"),n.index(".endc")+5; n=n[:a_]+".control\nac dec 40 20 20k\nwrdata ac.txt v(spx)\n.endc"+n[b_:]
        d=tempfile.mkdtemp(); open(d+"/a.cir","w").write(n); ngrun.run("a.cir",d); z=np.loadtxt(d+"/ac.txt"); shutil.rmtree(d); s=(z[:,1]**2+z[:,2]**2)*(7.2e-6)**2; w=HI.th(f,own+np.interp(f,z[:,0],s))-HI.th(f,own); i=w.argmax(); L.append(f"{lab} {w[i]:+.2f} dB at {HI.F3[i]:.0f} Hz")
    print({q:K[q] for q in ("volume","master","glass")}," | ".join(L),flush=True)
