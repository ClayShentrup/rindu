"""trk.py: the knob straight from the engine at the final law's 0 2.5 5 7.5 10, parts nominal and at their ends, one at a time and root-sum-square"""
import numpy as np
D={k:np.load(f"trk_{k}.npz") for k in ("nom","potlo","pothi","caplo","caphi")}; C=list(D["nom"]["C"])
def q(s): d=np.abs(s[4]-s[0]); m=d>=min(d.max()-6,d.max()/2); return np.array([np.abs(s[i+1]-s[i])[m].max() for i in range(4)])
for k,z in D.items():
    Q=np.array([q(s) for s in z["s"]]); t=Q.sum(1); h=np.maximum(Q[:,0]+Q[:,1],Q[:,2]+Q[:,3])/t; b=C.index("base")
    print(f"{k:6s} total {t.min():.1f}..{t.max():.1f} (default {t[b]:.1f}); halves default {100*(Q[b,0]+Q[b,1])/t[b]:.0f}/{100*(Q[b,2]+Q[b,3])/t[b]:.0f}, worst {100*h.max():.1f} % ({C[h.argmax()]}); quarters smallest {Q.min():.2f} dB ({C[np.unravel_index(Q.argmin(),Q.shape)[0]]}), biggest share {100*(Q.max(1)/t).max():.1f} %")
N=np.array([q(s) for s in D["nom"]["s"]]); f=lambda Q:(np.maximum(Q[:,0]+Q[:,1],Q[:,2]+Q[:,3])/Q.sum(1),Q.max(1)/Q.sum(1),-Q.min(1)); n=f(N); e={k:f(np.array([q(s) for s in D[k]["s"]])) for k in D if k!="nom"}
r=[n[i]+np.sqrt(sum(np.maximum(0,np.maximum(e[a][i]-n[i],e[b_][i]-n[i]))**2 for a,b_ in (("potlo","pothi"),("caplo","caphi")))) for i in range(3)]
print(f"all together (root-sum-square): worst half {100*r[0].max():.1f} %, quarter share {100*r[1].max():.1f} %, smallest quarter {-r[2].max():.2f} dB")
