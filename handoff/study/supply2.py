"""supply2.py: the pedal's supply: which part of the named filter costs level, and whether the regulator's noise needs a filter. 78L09: 70 uV rms typical 10 Hz-100 kHz taken as white, .22 uV/rtHz, 1 ohm out"""
from pednet import *
def sup(n,v=9.,r=None,c="1000u",div=True,ac=False):
    s=f"VREG vr0 0 DC {v}{' AC 1' if ac else ''}\nRREG vr0 {'vr' if r else 'vdd'} 1\nCRG {'vr' if r else 'vdd'} 0 10u"+(f"\nRSUP vr vdd {r}\nCSUP vdd 0 {c}" if r else ""); n=r1(n,"VDD vdd 0 DC 9",s)
    return r1(n,"VB45 b45 0 DC 4.5","RB45A vdd b45 100k\nRB45B b45 0 100k\nCB45 b45 0 10u") if div else n
def rest(n): return op(n,["vdd"])["vdd"]
V={"regulator and 10u":dict(div=False),"the same + 4.5 V divider":dict()}
for r,c in ((10,"1000u"),(22,"1000u")):
    a,b=9.,9.6
    for _ in range(18):
        m=(a+b)/2
        if rest(sup(VD.build_net(10,10,5,1e-3),v=m,r=r,c=c))<9: a=m
        else: b=m
    V[f"{r}R/{c}, set to {m:.3f} V ahead (9.00 behind)"]=dict(v=m,r=r,c=c)
n_,u,o=picks()[0]
for dr,fz in ((10,10),(5,0)):
    for g in (0,12):
        x=1.6*10**(g/20)*u; T=(len(x)-40)/FS; a=sim(pn(dr,fz,T),x,f"su0_18.85_{dr}_{fz}_{g}"); print(f"Drive {dr} Fuzz {fz} {g:+d} dB")
        for i,(k,q) in enumerate(V.items()): show(k[:29],a[:,3],sim(sup(pn(dr,fz,T),**q),x,f"s2_{i}_{dr}_{fz}_{g}")[:,3],o)
# noise
sys.argv=["x"]; import hissped as HI
for dr,fz in ((2,0),(5,0),(10,0),(10,5),(10,10)):
    f,p,g=HI.psd(HI.V2,pn(dr,fz,1.),dr,fz,False); A=HI.th(f,p); L=[]
    for k,q in V.items():
        n=sup(pn(dr,fz,1.),ac=True,**q); n=re.sub(r"^AIN .*$","VIN in 0 DC 0",n,flags=re.M); n=re.sub(r"^\.model insrc .*$|^\.tran .*$","",n,flags=re.M); a_,b_=n.index(".control"),n.index(".endc")+5; n=n[:a_]+".control\nac dec 40 20 20k\nwrdata ac.txt v(out)\n.endc"+n[b_:]
        d=tempfile.mkdtemp(); open(d+"/a.cir","w").write(n); ngrun.run("a.cir",d); z=np.loadtxt(d+"/ac.txt"); shutil.rmtree(d); s=(z[:,1]**2+z[:,2]**2)*(.22e-6)**2; w=HI.th(f,p+s)-A; i=w.argmax(); L.append(f"{k[:26]}: {w[i]:+.2f} at {HI.F3[i]:.0f} Hz")
    print(f"78L09's noise added to the hiss, Drive {dr} Fuzz {fz}: "+" | ".join(L),flush=True)
