"""glwrong.py: a 16 ohm speaker in the 8 ohm jack (feedback not halved), trimmer set right and 10 % high, with a small resistor Rz in series with the 470n; and what Rz costs at 8 ohm (calculated on ngspice's loop, glT.npz)"""
from glfind import *
k1=np.argmin(abs(f-1000)); band=(f>=40)&(f<=12500)
for Rz in (0,1,2.2,3.3,4.7):
    w={}
    for nm,ld,h in (("8 ohm right","1",1),("16 ohm in its jack","2",.5),("16 ohm in the WRONG jack","2",1),("4 ohm","0.5",1)):
        r=[]
        for pt in ("typ","hot+10"):
            for g in ("5","7.5","10"):
                for c in ("0","0.25","0.5","1","2","10"):
                    t=abs(Z["10|0|1|typ"][k1]/Z[f"10|0|1|{pt}"][k1])*1.1; a=mar(T_(f"{g}|{c}|{ld}|{pt}",Rz=Rz)*t*h); r.append((a[0] if not a[2] else -abs(a[0]),g,c,pt))
        w[nm]=min(r)
    cost=max(np.abs(resp(f"{g}|{c}|1|typ",f"{g}|{c}|1|typ",Rz=Rz)[band]).max() for g in ("5","7.5","10") for c in ("0","0.25","0.5","1","2","10"))
    print(f"Rz {Rz}: trimmer 10 % high: "+", ".join(f"{n} {v[0]:.0f} deg (Glass {v[1]} Cut {v[2]} {v[3]})" for n,v in w.items())+f" | costs {cost:.2f} dB at 8 ohm",flush=True)
