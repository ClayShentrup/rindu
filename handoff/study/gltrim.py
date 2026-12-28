"""gltrim.py: Glass's loop with (a) the 16 ohm jack putting a second 100R + 470n in parallel (half the feedback, same corner) and (b) the 100R's trimmer set once, at 8 ohm, so that the loop gain at 1 kHz is the typical part's"""
from glfind import *
k1=np.argmin(abs(f-1000)); print("loop gain at 1 kHz, 8 ohm, Glass 10, Cut 0: typical %.2f, hot corner +10%% %.2f"%(abs(Z["10|0|1|typ"][k1]),abs(Z["10|0|1|hot+10"][k1])))
for pt in ("typ","hot+10"):
    for ld in ("0.5","1","2"):
        for g in ("7.5","10"):
            o=[]
            for c in ("0","0.5","1","2"):
                t=abs(Z["10|0|1|typ"][k1]/Z[f"10|0|1|{pt}"][k1]); T=Z[f"{g}|{c}|{ld}|{pt}"]*(.5 if ld=="2" else 1); r=[mar(T*q) for q in (1,t,1.1*t)]; o.append(f"Cut {c}: {r[0][0]:.0f}{' UNSTABLE' if r[0][2] else ''} / {r[1][0]:.0f} / {r[2][0]:.0f}")
            print(f"{pt:7s} {8*float(ld):4g} ohm Glass {g:4s} jack only / + trimmer / trimmer 10 % high: "+", ".join(o))
