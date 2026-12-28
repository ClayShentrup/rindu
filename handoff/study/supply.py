"""supply.py: named supply parts in both netlists against ideal supplies, hardest picks (18.85 s and 32.49 s). Limit .03 dB in every window.
pedal: the 24 V rail -> 100R/100u -> 78L09 (1 ohm) -> 22R/1000u -> 9 V; 4.5 V from 100k + 100k with 10u. amp: an LM317 at 24 V (.1 ohm) -> 100R/470u each for V1, the Top Boost with its follower, the inverter; the inverter's 4 V a 100k/20k divider with 10u, buffered by an OPA2192 half; V1's gate-bias divider with its 470u. 'passive 4 V': the same divider without the buffer, 100u, for comparison"""
from pednet import *
import capaudit; capaudit.RTB=json.load(open(H+"ca_rt.json"))
def ps(n,r="22",c="1000u"):
    n=r1(n,"VDD vdd 0 DC 9",f"VREG vr0 0 DC 9\nRREG vr0 vr 1\nCRG vr 0 10u\nRSUP vr vdd {r}\nCSUP vdd 0 {c}"); return r1(n,"VB45 b45 0 DC 4.5","RB45A vdd b45 100k\nRB45B b45 0 100k\nCB45 b45 0 10u")
def as_(T,K,buf=True):
    n=ampnet(T,lm470=True,**K); n=r1(n,"VDD dd 0 DC 24","VREG ddr 0 DC 24\nRREG ddr dd .1\n"+"\n".join(f"RSU{k} dd dd{k} 100\nCSU{k} dd{k} 0 470u" for k in (1,2,3)))
    n=r1(n,"RD1 dd d1","RD1 dd1 d1"); n=r1(n,"RD2 dd d2","RD2 dd2 d2"); n=r1(n,"XJ3 dd d2","XJ3 dd2 d2"); n=r1(n,"RPD1 dd pd1","RPD1 dd3 pd1"); n=r1(n,"RPD2 dd pd2","RPD2 dd3 pd2")
    n=r1(n,"VB4 b4 0 DC 4","RB4A dd b4d 100k\nRB4B b4d 0 20k\nCB4 b4d 0 "+("10u\nEB4 b4 0 b4d 0 1" if buf else "100u\nVB4 b4 b4d 0")); return r1(n,"VB4G b4g 0 DC 4","VB4G b4g b4 0")
if __name__=="__main__":
    for n_,u,o in picks():
        sh=n_[-7:-2].strip()
        for dr,fz in ((10,10),(5,0)):
            for g in (0,12):
                x=1.6*10**(g/20)*u; T=(len(x)-40)/FS; a=sim(pn(dr,fz,T),x,f"su0_{sh}_{dr}_{fz}_{g}"); b=sim(ps(pn(dr,fz,T)),x,f"su1_{sh}_{dr}_{fz}_{g}"); print(f"PEDAL {sh} Drive {dr} Fuzz {fz} {g:+d} dB"); show("named supplies",a[:,3],b[:,3],o)
        for lab,x,k in ((f"no pedal, +6 dBFS, Volume Master 10",1.6*10**(6/20)*u/np.abs(u).max(),dict(volume=10,master=10)),("no pedal, +6 dBFS, everything on 10",1.6*10**(6/20)*u/np.abs(u).max(),dict(HOTK)),("Fuzz 10 ahead at +12 dB, everything on 10",np.load(H+f"sp/ca_ped_{sh}_12.npy")[:,3],dict(HOTK))):
            K=dict(volume=3,treble=5,bass=2,body=3,cut=2,master=7,clip=0,glass=2,sag=0); K.update(k); T=(len(x)-40)/FS; t=re.sub(r"\W","",lab)[:40]; a=sim(ampnet(T,**K),x,f"sa0_{sh}_{t}"); print(f"AMP {sh} {lab}")
            for q,bf in (("named supplies",True),("4 V without a buffer",False)): b=sim(as_(T,K,bf),x,f"sa{int(bf)+1}_{sh}_{t}"); show(q+", speaker",a[:,8],b[:,8],o)
