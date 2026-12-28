"""trebnet2.py: Treble's top lower than 8, with stock LINEAR pots: which old setting each new number equals and how far the thirds are off; and Treble's own travel, quarters and halves, straight through the stack at the default (Bass 2, Body 3)"""
from trebnet import *
A=[(2,3),(3.67,6.57),(0,3),(10,3)]; ks=np.arange(0,10.01,.1); ref={a:np.array([H(100e3*(1-tt(k)),100e3*tt(k),BASS[a[0]],BODY[a[1]]) for k in ks]) for a in A}
M=lambda h,a: 10*np.log10((10**(h/10)).mean())
T=lambda P,Rt,x,a: H([Rt,P*(1-np.clip(x,1e-4,.9999))],P*np.clip(x,1e-4,.9999),BASS[a[0]],BODY[a[1]])
for nm,P,Rt in (("50k lin, 47k on top",50e3,47e3),("50k lin, 43k on top",50e3,43e3),("50k lin, 39k on top",50e3,39e3),("50k lin, 33k on top",50e3,33e3),("50k lin -20 %, 47k",40e3,47e3),("50k lin +20 %, 47k",60e3,47e3)):
    r=[]
    for n in range(11):
        e=[np.abs(ref[a]-T(P,Rt,n/10,a)).max(1) for a in A]; j=int(np.argmin(e[0])); r.append(f"{n}={ks[j]:.1f}({max(q[j] for q in e):.2f})")
    print(f"{nm:22s} new=old(worst third, dB): "+" ".join(r))
    a=(2,3); h=[T(P,Rt,n/10,a) for n in (0,2.5,5,7.5,10)]; tot=np.abs(h[-1]-h[0]); 
    q=[np.abs(h[i+1]-h[i])[(fc>=2000)&(fc<=6300)].mean() for i in range(4)]; s=sum(q); print(f"{'':22s} 2-6.3 kHz: total {s:.1f} dB, quarters "+" ".join(f"{x:.1f} ({100*x/s:.0f} %)" for x in q)+f", halves {100*(q[0]+q[1])/s:.0f}/{100*(q[2]+q[3])/s:.0f} %; biggest third {tot.max():.1f} dB")
h=[H(100e3*(1-tt(k)),100e3*tt(k),500.,330.) for k in (0,2.5,5,7.5,10)]; q=[np.abs(h[i+1]-h[i])[(fc>=2000)&(fc<=6300)].mean() for i in range(4)]; print("today's knob            2-6.3 kHz quarters "+" ".join(f"{x:.1f} ({100*x/sum(q):.0f} %)" for x in q))
