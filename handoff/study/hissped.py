"""hissped.py: the pedal's hiss at its own output, third octave by third octave, against 2.2.1's netlist: released filters, 100k/470p, 47k/1n; follower resistors; input shorted and with a pickup. The amp's transfer is common to all, its own noise only makes the difference smaller"""
from pednet import *
import importlib.util
def load(p,nm):
    keep={k:sys.modules.pop(k) for k in ("verify_drive","verify_rindu","topology","fresh","ngrun","opnoise","pedal_hiss") if k in sys.modules}; sys.path.insert(0,p); s=importlib.import_module(nm); sys.path.pop(0)
    for k in list(sys.modules):
        if k in ("verify_drive","verify_rindu","topology","fresh","ngrun","opnoise","pedal_hiss"): del sys.modules[k]
    sys.modules.update(keep); return s
V2=load(V_,"pedal_hiss"); V1=load("~/rindu-221/hardware/verify","pedal_hiss"); assert "rindu-221" in V1.__file__ and "rindu-221" in V1.VD.__file__ and "rindu-222" in V2.VD.__file__
def psd(M,net,dr,fz,pk):
    D=M.VD; x=D.clamp(D.knob_map("drive",dr)/10,0,1); kfz=4*10**(D.law11(D.FZMAKE,x)/20); ar=D.aRef(x); ksh=(1-ar)*(1e6/(115e3+1e6))/ar; kod=D.odMake(x)*D.stopGain(x)*getattr(D,"BUFTRIM",1); f,p,g=M.pedal(net,(fz/10)**D.FUZZP,kod,ksh,kfz,pk); return f,p,g
F3=[1000*2**(k/3) for k in range(-16,14)]
def th(f,p): return np.array([10*np.log10(np.trapezoid(np.interp(np.geomspace(c/2**(1/6),c*2**(1/6),20),f,p),np.geomspace(c/2**(1/6),c*2**(1/6),20))) for c in F3])
if __name__=="__main__":
    worst={}
    for dr in (2,5,10):
        for fz in (0,5,10):
            for pk in (False,True):
                f,p0,g0=psd(V1,V1.VD.build_net(dr,fz,5,1.),dr,fz,pk); a=th(f,p0); L=[]
                for lab,kw in (("released filter",dict(flt="released")),("49.9k/1n fitted",dict(flt="fit")),("107k/470p fitted",dict(flt="fit10")),("fitted, all followers 33k",dict(flt="fit",r1_="33k",r2_="33k"))):
                    _,p,g=psd(V2,pn(dr,fz,1.,**kw),dr,fz,pk); d=th(f,p)-a; i=d.argmax(); L.append(f"{lab} worst {d[i]:+.2f} at {F3[i]:.0f} Hz, A {V2.N.a_db(f,p)-V2.N.a_db(f,p0):+.2f}"); worst[lab]=max(worst.get(lab,-9),d[i])
                print(f"Drive {dr} Fuzz {fz} {'pickup ' if pk else 'shorted'}: "+" | ".join(L),flush=True)
    print({k:(round(float(v),2),"PASS" if v<=.5 else "FAIL") for k,v in worst.items()})
