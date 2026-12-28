"""tbtrim.py: the Top Boost of 2.2.1 (24 V, 82k, 3.3k || 10u, follower 100k) with its source resistor made of a fixed part and a trimmer (free end tied to the wiper), set at 25 C by a meter on the drain to the typical part's voltage: the drain and the gain at 1 kHz over the sheet's corners and 0..60 C, beside 2.2.1; reading errors; the trimmer's open joints"""
import tbbias as B; F=B.F; RF,RT=680.,20e3
dT,sT,gT=B.run(F.TYP,25,"self"); print(f"typical part, 3.3k: drain {dT:.2f} V, source {sT:.3f} V, gain {gT:.1f}; trimmer {RF:.0f} R + {RT/1e3:.0f}k",flush=True); lo_,hi_=[],[]; o0,o1=[],[]
def rs(p,t):
    a,b=RF,RF+RT
    for _ in range(18): m=(a*b)**.5; a,b=(m,b) if B.run(p,25,"self",rs=m)[0]<t else (a,m)
    return (a*b)**.5
for p in [F.TYP]+F.CORNERS:
    r=rs(p,dT); T=(0,25,40,50,60); q=[B.run(p,t,"self",rs=r) for t in T]; w=[B.run(p,t,"self") for t in T]; e=[B.run(p,25,"self",rs=r*k)[0] for k in (.9,1.1)]; f=B.run(p,25,"self",rs=RF+RT)
    lo_.append(min(v[0] for v in q)); hi_.append(max(v[0] for v in q)); o0.append(min(v[0] for v in w)); o1.append(max(v[0] for v in w))
    print(f"{p[0]*1e3:.2f} mA {p[1]:+.2f} V: {r:6.0f} R | drain at 0/25/40/50/60 C "+" ".join(f"{v[0]:.1f}" for v in q)+" | gain "+" ".join(f"{v[2]:.1f}" for v in q)+" | today "+" ".join(f"{v[0]:.1f}" for v in w)+f" (gain {w[1][2]:.1f}) | trimmer 10 % off {e[0]:.1f}/{e[1]:.1f} V | wiper open {f[0]:.1f} V, gain {f[2]:.1f}",flush=True)
print(f"drain over all parts, 0-60 C: {min(lo_):.1f} to {max(hi_):.1f} V; 2.2.1 {min(o0):.1f} to {max(o1):.1f} V")
