"""trebnet.py: Treble's travel ended at today's 8 by a fixed resistor on the pot's TOP lug (the 500p's side): how well each build keeps today's sound at every old setting 0..8, thirds 63 Hz-12.5 kHz, level included. Builds: pot value, top resistor, optional resistor across the pot"""
import numpy as np
fc=1000*2.0**(np.arange(-12,12)/3); L=[0.0,.3889,.5353,.64,.7191,.7597,.8305,.8793,.9223,.9612,1.0]
tt=lambda k:np.clip(np.exp(np.log(.005)*(1-np.interp(k/10,np.linspace(0,1,11),L))),.001,.999)
BASS={0:24.,2:500.,3.67:1100.,5:1800.,10:5000.}; BODY={2:180.,3:330.,5.56:900.,6.57:1200.}
def H(ra,rb,bass,body,f=fc,rp=None):   # ra above the wiper (1-5), rb below (5-2); rp across the pot's ends: node T between top resistor and pot
    out=[]; ra=np.atleast_1d(ra)
    for q in f:
        s=2j*np.pi*q; Y=np.zeros((8,8),complex)
        def g(a,b,y):
            for i in (a,b):
                if i>=0: Y[i,i]+=y
            if a>=0 and b>=0: Y[a,b]-=y; Y[b,a]-=y
        rt,rA=ra if len(ra)==2 else (1e-3,ra[0])
        Y[0,0]+=1/100; g(0,1,s*500e-12); g(1,7,1/max(rt,1e-3)); g(7,5,1/max(rA,1e-3)); g(5,2,1/rb); g(2,4,1/124e3); g(4,6,1/bass); g(6,-1,1/body); g(2,3,s*220e-9); g(3,4,s*220e-9); g(3,0,1/10e3); g(5,-1,1/40e3)
        if rp: g(7,2,1/rp)
        I=np.zeros(8,complex); I[0]=1/100; out.append(abs(np.linalg.solve(Y,I)[5]))
    return 20*np.log10(np.array(out))
if __name__=="__main__":
    AMP=[(2,3),(3.67,6.57),(0,3),(10,3),(2,5.56)]; ref={(k,a):H(100e3*(1-tt(k)),100e3*tt(k),BASS[a[0]],BODY[a[1]]) for k in (0,2,3.6,5,6,7,8) for a in AMP}
    for nm,P,Rt,Rp in (("pot 68k (made to order), 33k on top",68e3,33e3,None),("pot 100k, 200k across it, 33k on top",100e3,33e3,200e3),("pot 100k, 33k on top",100e3,33e3,None),("pot 100k, 51k on top",100e3,51e3,None),("pot 50k, 27k on top",50e3,27e3,None),("pot 50k, 33k on top",50e3,33e3,None)):
        r=[]
        for k in (0,2,3.6,5,6,7,8):
            best=min(((max(np.abs(H([Rt,P*(1-t)],P*t,BASS[a[0]],BODY[a[1]],rp=Rp)-ref[k,a]).max() for a in AMP),t) for t in (np.linspace(.002,.9999,60) if k<8 else [.9999])),key=lambda q:q[0]); r.append(best)
        print(f"{nm:40s} worst third against today at old 0/2/3.6/5/6/7/8 (dB): "+" ".join(f"{q[0]:.2f}" for q in r)+"  | wiper at "+" ".join(f"{q[1]:.3f}" for q in r),flush=True)
