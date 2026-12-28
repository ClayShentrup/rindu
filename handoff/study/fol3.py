"""fol3.py: all seven of the pedal's followers changed at once: the typical part's level against today's over picking strength (does one trim take it out?), its thirds after that trim, and the weak J201 in all seven against the typical"""
from pednet import *
from fol import dB,f_
W=(.2e-3,-1.5); n_,u,o=picks()[0]; A={"XJ0":"RS0 s0 0","XJFA":"RFA fa 0","XJFB":"RFB fb 0","XJFA2":"RFA2 fa2 0","XJFF":"RFF ff 0","XJOO":"ROO oo 0","XJOF":"ROF of 0"}
C={"10k":{},"22k":{q:"22k" for q in A},"33k":{q:"33k" for q in A},"33k, last 22k":{q:"22k" if q in("XJOO","XJOF") else "33k" for q in A}}
def net(dr,fz,T,c,weak=False,W=W):
    n=pn(dr,fz,T)
    for q,v in C[c].items(): n=r1(n,A[q]+" 10k",A[q]+" "+v)
    if weak:
        n=n.replace("VDD vdd 0 DC 9",F.card(*W)+"\nVDD vdd 0 DC 9")
        for q in A: m=re.search(rf"^{q} .*J201MX$",n,flags=re.M); n=n.replace(m[0],m[0].replace("J201MX","J201FZ"))
    return n
for dr,fz in (((10,10),(5,0)) if __name__=='__main__' else ()):
    R={}
    for g in (-24,-12,0,12):
        x=1.6*10**(g/20)*u; T=(len(x)-40)/FS
        for i,c in enumerate(C):
            for w in (0,1): R[c,g,w]=sim(net(dr,fz,T,c,w),x,f"f3_{dr}_{fz}_{g}_{i}{w}")[:,3]
    print(f"Drive {dr} Fuzz {fz}; rows -24 -12 0 +12 dB, windows 0-20 20-100 100-200 200-320 ms",flush=True)
    for c in C:
        t=[dB(R[c,g,0],R["10k",g,0]) for g in (-24,-12,0,12)]; w=[dB(R[c,g,1],R[c,g,0]) for g in (-24,-12,0,12)]; print(f"  {c}: typical against 10k {' / '.join(f_(v) for v in t)}; spread {np.max(t)-np.min(t):.2f} | weak in all seven {' / '.join(f_(v) for v in w)}",flush=True)
