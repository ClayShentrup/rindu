"""pednet.py: the pedal's netlist with a tone filter (scale k: 10k/4.7n x k) and follower resistors (r1 ahead of the filter, r2 behind it), and any J201 in the four followers"""
from capaudit import *
import fuzz_spread as F
def pn(dr,fz,tend,flt="fit",r1_="10k",r2_="10k",who={}):
    n=VD.build_net(dr,fz,5,tend)
    if flt!="released":
        k,c={"light":(10,"470p"),"mid":(4.7,"1n"),"fit":(4.7,"1n"),"fit10":(10,"470p")}[flt]; fx=800*(k-1) if flt[:3]=="fit" else 0; n=r1(n,"RLF ff lf 10k\nCLF lf 0 4.7n",f"RLF ff lf {1e4*k+fx}\nCLF lf 0 {c}"); m=re.search(r"RLO fb lo \{820\+(\S+)\}",n); n=n.replace(m[0],f"RLO fb lo {k*(820+float(m[1]))+fx}"); n=r1(n,"CLO lo 0 4.7n","CLO lo 0 "+c)
    for a,v in (("RFB fb 0",r1_),("RFF ff 0",r1_),("ROO oo 0",r2_),("ROF of 0",r2_)): n=r1(n,a+" 10k",a+" "+v)
    if who:
        n=n.replace("VDD vdd 0 DC 9","\n".join(F.card(*p).replace("J201FZ","J201"+t).replace("FZGS","GS"+t).replace("FZGD","GD"+t) for t,p in {("B" if q in("XJFB","XJFF") else "A"):p for q,p in who.items()}.items())+"\nVDD vdd 0 DC 9") if False else n.replace("VDD vdd 0 DC 9",F.card(*next(iter(who.values())))+"\nVDD vdd 0 DC 9")
        for q in who: m=re.search(rf"^{q} .*J201MX$",n,flags=re.M); n=n.replace(m[0],m[0].replace("J201MX","J201FZ"))
    return n
