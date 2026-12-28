"""trfit.py: Treble's law for the new pot, by the suite's tone measure (in-band shape by quarter): the three old-Treble positions at knob 2.5 / 5 / 7.5 that keep the worst context best"""
import numpy as np, itertools, sys
z=np.load(sys.argv[1] if len(sys.argv)>1 else "trs.npz"); S,K,C=z["s"],z["K"],list(z["C"]); TOP=K[-1]
at=lambda ci,k: np.array([np.interp(k,K,S[ci,:,b]) for b in range(S.shape[2])])
def row(ci,p):
    r=[at(ci,k) for k in (0,*p,TOP)]; d=np.abs(r[4]-r[0]); m=d>=min(d.max()-6,d.max()/2); q=np.array([np.abs(r[i+1]-r[i])[m].max() for i in range(4)]); return q
def judge(p,v=False):
    w=[]
    for ci,c in enumerate(C):
        q=row(ci,p); t=q.sum(); h=max(q[0]+q[1],q[2]+q[3])/t; lim=.60 if c=="base" else .667; w.append((max(h/lim,q.max()/t/.5,1/q.min()),c,q,t,(q[0]+q[1])/t))
    return w
if __name__=="__main__":
    G=np.arange(.4,6.7,.1); best=[]
    Q={}
    for a in np.arange(.6,2.9,.2):
        for b in np.arange(a+.6,5.3,.2):
            for c in np.arange(b+.5,6.5,.2):
                w=max(judge((a,b,c)),key=lambda q:q[0]); best.append((w[0],a,b,c,w[1]))
    best.sort(); [print("%.3f  %.1f %.1f %.1f  %s"%q) for q in best[:8]]
    p=best[0][1:4]
    for w in judge(p): print(f"{w[1]:34s} quarters {' '.join('%.1f'%x for x in w[2])}  total {w[3]:.1f}  halves {100*w[4]:.0f}/{100-100*w[4]:.0f}  biggest quarter {100*w[2].max()/w[3]:.0f} %")
