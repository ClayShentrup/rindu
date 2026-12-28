from cmpN import *
import scipy.signal as ss
n=2**17; rng=np.random.default_rng(1); z=(rng.standard_normal(n)*1e-3).astype(np.float32); sf.write(D+"ci.wav",z,48000,subtype="FLOAT"); fc=1000*2.0**(np.arange(-12,11)/3)
def th(c,**k): y=run(c,{**dict(volume=3,treble=7,bass=2,body=3,cut=2,master=7,glass=2,cabmode=0),**k}); y=y if y.ndim==1 else y[:,0]; f,P=ss.welch(y,48000,nperseg=16384); return np.array([10*np.log10(P[(f>=c_/2**(1/6))&(f<c_*2**(1/6))].sum()) for c_ in fc])
for g in (2,5,7.5,10):
    for c in (0,2,10): a=th("cliN",glass=g,cut=c); print(f"Glass {g} Cut {c}: "+" ".join(f"{q:+.2f}" for q in th("cliN2",glass=g,cut=c)-a))
for g in (5,10): print("reference engine against fast, Glass",g," ".join(f"{q:+.2f}" for q in th("cliN2r",glass=g,cut=0)-th("cliN2",glass=g,cut=0)))
