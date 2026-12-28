"""trlaw.py: Treble's new law (pot 50k + 49.9k): table, balance table, pot and law tolerance by the interpolated shapes"""
from trfit import *
from scipy.interpolate import PchipInterpolator as PC
L=[0.0,.3889,.5353,.64,.7191,.7597,.8305,.8793,.9223,.9612,1.0]
def law11(t,x):
    k=min(max(x,0),10); i=min(int(k),9); u=k-i
    def sl(j):
        dl=t[j]-t[j-1] if j>0 else t[1]-t[0]; dr=t[j+1]-t[j] if j<10 else t[10]-t[9]
        return dr if j==0 else dl if j==10 else (0 if dl*dr<=0 else 2*dl*dr/(dl+dr))
    return (2*u**3-3*u*u+1)*t[i]+(u**3-2*u*u+u)*sl(i)+(-2*u**3+3*u*u)*t[i+1]+(u**3-u*u)*sl(i+1)
tt=lambda k: np.exp(np.log(.005)*(1-law11(L,k)))
def old(f):
    a,b=0.,10.
    if f<=tt(0): return 0.
    for _ in range(45):
        m=(a+b)/2; a,b=(m,b) if tt(m)<f else (a,m)
    return (a+b)/2
def summ(p,ci=None):
    w=judge(p); h=max(((max(q[4],1-q[4]),q[1]) for q in w if q[1]!="base")); b=[q for q in w if q[1]=="base"][0]
    return f"base halves {100*b[4]:.0f}/{100-100*b[4]:.0f}; worst half {100*h[0]:.1f} % ({h[1]}); biggest quarter {max(100*q[2].max()/q[3] for q in w):.0f} %, smallest {min(q[2].min() for q in w):.2f} dB; total at least {min(q[3] for q in w):.1f} dB"
if __name__=="__main__":
    O=PC([0,1,2.5,5,7,7.5,10],[0,.45,1.4,3.4,5,5.35,6.781]); T=np.array([law11(L,float(O(k))) for k in range(11)]); T[7]=.7597; T[10]=1+np.log(50/99.9)/5.298317
    print("new law:",", ".join(f"{q:.4f}" for q in T)); nt=lambda k: np.exp(np.log(.005)*(1-law11(T,k)))
    print("pot fraction by number:"," ".join(f"{k}={nt(k)*99.9/50:.4f}" for k in range(11))); print("new number = old:"," ".join(f"{k}={old(nt(k)):.2f}" for k in range(11)))
    P=[old(nt(k)) for k in (2.5,5,7.5)]; print("nominal ",summ(P))
    for d in (-.8,-.4,.4,.8): print(f"middle of the law moved {d:+.1f}:",summ([P[0]+d*.5,P[1]+d,P[2]+d*.6]))
    for f in (.9,1.1,.8,1.2):
        g=lambda k:(lambda t: 50*f*t/(49.9+50*f))(nt(k)*99.9/50); q=[old(g(k)) for k in (2.5,5,7.5)]; print(f"pot x{f}: top = old {old(g(10)):.2f};",summ(q) if old(g(10))>=6.5 else "")
    for e in (-.03,.03): print(f"law {100*e:+.0f} % of its track:",summ([old(min(.5005,nt(k)+e*.5005)) for k in (2.5,5,7.5)]))
    for v in (0,1.9,3.6,5): print("old",v,"-> new",round(min(np.arange(0,10.001,.01),key=lambda k:abs(nt(k)-tt(v))),2))
