"""fol.py: the followers' source resistors with the lighter filter: typical parts against today's 10k/10k, and the weak J201 (.20 mA, -1.5 V) in each follower alone and in all four, against typical; 18.85 s, 0 and +12 dB"""
from pednet import *
W=(.2e-3,-1.5); n_,u,o=picks()[0]
def dB(s,t): return [10*np.log10(np.mean((s[o+int(a*FS):o+int(b*FS)]-s[:7000].mean())**2)/np.mean((t[o+int(a*FS):o+int(b*FS)]-t[:7000].mean())**2)) for a,b in ((0,.02),(.02,.1),(.1,.2),(.2,.32))]
f_=lambda v:" ".join(f"{q:+.2f}" for q in v)
if __name__=="__main__":
  for dr,fz in ((10,10),(5,0)):
      for g in (0,12):
          x=1.6*10**(g/20)*u; T=(len(x)-40)/FS; ref=sim(pn(dr,fz,T),x,f"fo_{dr}_{fz}_{g}_10k10k")[:,3]; e=eng("dnT",x,(dr,fz,5),7)[:,3]
          print(f"Drive {dr} Fuzz {fz} {g:+d} dB",flush=True)
          for a in ("10k","22k","33k","47k"):
              for b in ("10k","22k","33k","47k"):
                  t=sim(pn(dr,fz,T,r1_=a,r2_=b),x,f"fo_{dr}_{fz}_{g}_{a}{b}")[:,3]; w=sim(pn(dr,fz,T,r1_=a,r2_=b,who={q:W for q in ("XJFB","XJFF","XJOO","XJOF")}),x,f"fo_{dr}_{fz}_{g}_{a}{b}_w")[:,3]
                  m=min(len(t),len(e)); print(f"  ahead {a} behind {b}: typical against the plug-in {f_(dB(e[:m],t[:m]))} | weak in all four against typical {f_(dB(w,t))}",flush=True)
