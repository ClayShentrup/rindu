"""glfind.py: see glfix.py"""
import numpy as np, itertools, sys
Z=np.load("~/rindu-work/r29/glT.npz"); f=Z["f"]; s=2j*np.pi*f; K=[k for k in Z.files if "|" in k]
def zsp(l): R=35.5556; w=2*np.pi*75; return l*(6.4+s*.45e-3+1/(1/R+w*5/R/s+s*5/(w*R)))
def fb(rg,Rz=0,Cx=0): a=1/(1/rg+s*Cx); b=1/(1/100+1/(Rz+1/(s*470e-9))); return b/(a+b)
def shunt(l,Rs,Cs):
    if not Cs: return 1
    zp=1/(1/70+1/zsp(l)); z=Rs+1/(s*Cs); return z/(z+zp)
def mar(T):   # signed margin at every crossing of 0 dB above 200 Hz, and whether the closed loop is stable (net turns round -1)
    hi=f>200; m=20*np.log10(abs(T)); ph=np.degrees(np.unwrap(np.angle(T))); ph-=360*round(ph[np.argmin(abs(f-1000))]/360); x=[i for i in np.flatnonzero(np.diff(np.sign(m))!=0) if hi[i]]; pm=min((180-abs(ph[i]) for i in x),default=999)
    c=np.unwrap(np.angle(1+T)); return pm,(f[x[-1]] if x else 0),round((c[-1]-c[0])/2/np.pi)
def T_(k,Rz=0,Cx=0,Rs=0,Cs=0):
    gl,cut,ld,pt=k.split("|"); rg=float(Z["rg"+gl]); return Z[k]*fb(rg,Rz,Cx)/fb(rg)*shunt(float(ld),Rs,Cs)
def resp(k,k0,Rz=0,Cx=0,Rs=0,Cs=0):   # speaker voltage new/today, dB
    gl,cut,ld,pt=k.split("|"); rg=float(Z["rg"+gl]); T=T_(k,Rz,Cx,Rs,Cs); T0=Z[k0]; return 20*np.log10(abs(T/fb(rg,Rz,Cx)/(1+T)/(T0/fb(rg)/(1+T0))))
if __name__=="__main__":
    print("today"); 
    for ld in ("0.5","1","2"):
        for pt in ("typ","hot+10"): print(f"  load {8*float(ld):g} {pt}: "+", ".join(f"Glass {g} Cut {c} {mar(Z[f'{g}|{c}|{ld}|{pt}'])[0]:.0f} deg at {mar(Z[f'{g}|{c}|{ld}|{pt}'])[1]/1e3:.1f}k{' UNSTABLE' if mar(Z[f'{g}|{c}|{ld}|{pt}'])[2] else ''}" for g in ("7.5","10") for c in ("0","0.5","1","2","10")))
    band=(f>=40)&(f<=12500); CU=["0","0.25","0.5","1","2","10"]; out=[]
    for Rz,Cx,(Rs,Cs),fl in itertools.product((0,2.2,3.3,4.7,6.8,10,15,22),(0,1e-9,2.2e-9,3.3e-9,4.7e-9,6.8e-9,10e-9),((0,0),*itertools.product((2.7,4.7,10,22),(47e-9,100e-9,220e-9,470e-9))),(0,1,2,3)):
        mp=lambda c:CU[max(CU.index(c),fl)]; P=dict(Rz=Rz,Cx=Cx,Rs=Rs,Cs=Cs); wm=999; wt=999; un=0
        for g in ("5","7.5","10"):
            for c in CU:
                for ld in ("0.5","1","2"):
                    for pt in ("typ","hot+10"):
                        a=mar(T_(f"{g}|{mp(c)}|{ld}|{pt}",**P)); un+=a[2]!=0; wm=min(wm,a[0] if not a[2] else -abs(a[0])); wt=min(wt,a[0]) if pt=="typ" else wt
        dr=max(np.abs(resp(f"{g}|{mp(c)}|1|typ",f"{g}|{c}|1|typ",**P)[band]).max() for g in ("5","7.5","10") for c in CU); out.append((dr,wm,wt,un,Rz,Cx*1e9,Rs,Cs*1e9,CU[fl]))
    fm=lambda o:f"response within {o[0]:.2f} dB to 12.5k at 8 ohm | worst corner {o[1]:.0f} deg, typical {o[2]:.0f} deg, unstable {o[3]} | Rz {o[4]} Cx {o[5]:g}n Zobel {o[6]}+{o[7]:g}n Cut floor {o[8]}"
    print("best margin with the response inside .3 dB"); [print(" ",fm(o)) for o in sorted((o for o in out if o[0]<=.3),key=lambda o:-o[1])[:6]]
    print("same, by the typical part"); [print(" ",fm(o)) for o in sorted((o for o in out if o[0]<=.3),key=lambda o:-o[2])[:4]]
    print("smallest change of response with 45 deg everywhere"); [print(" ",fm(o)) for o in sorted((o for o in out if o[1]>=45))[:6]]
    print("smallest with 45 deg for typical parts"); [print(" ",fm(o)) for o in sorted((o for o in out if o[2]>=45))[:6]]
