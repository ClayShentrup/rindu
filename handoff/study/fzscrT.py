"""fzscr.py AMP TAG 'fuzz=.. clip=.. [more]' ..: the SCREEN: the 15 hard picks, each at ONE output (its worst at Fuzz 10), -12..+12 dB in 2 dB steps, ISO 532-1 at 80 and 100 dB SPL, every window; b) only, unless HELD=1 (then a) too). Kept per pick in scr/"""
from lib import *
GN=float(os.environ.get("GAIN","0")); LV=list(range(-12,13,2)); os.makedirs("scr",exist_ok=True); O=json.load(open(os.environ.get("OUTSF","scr/outs.json"))); HOT=os.environ.get("HOTK",HOT); PK_=os.environ.get("PICKS"); O={k:v for k,v in O.items() if not PK_ or any(q in k for q in PK_.split(";"))}; AO=os.environ.get("ALLOUT"); VP={n:1.6*np.abs(w).max() for n,w,_ in ladder_picks()}; P=[p for p in ladder_picks() if p[0] in O]; assert len(P)==len(O); P=[(n_,-w_,o_) for n_,w_,o_ in P]; A={"S":("pkT",f"X8=33 X16=18.3 X32=2.2e-7 X29=3 X36=33 X34=1",1+8+16+32+64+128+256+512),"SO":("pkT",f"X8=33 X16=18.3 X32=2.2e-7 X29=3 X36=33",1+8+16+32+64+128+256+512),"221":("pkU","X75=1",1+2+16+32+64+128+256+512)}
_b=A["S"][2]; _s=dict(X8="33",X16="18.3",X32="2.2e-7",X29="3",X36="33",X34="1"); _m=lambda *k: ("pkT"," ".join(f"{a}={b}" for a,b in _s.items() if a not in k),_b)
A.update({"S-cap":_m("X32"),"S-in":_m("X16"),"S-src":_m("X34"),"S-33":_m("X8","X36"),"S-lm":_m("X29"),"S-hp":_m("X8","X36","X29"),"S-si":_m("X34","X16"),"S-sic":_m("X34","X16","X32"),"S-tbg":("pkT"," ".join(f"{a}={b}" for a,b in _s.items())+" X75=1",_b),"S-odg":("pkU"," ".join(f"{a}={b}" for a,b in _s.items()),A["221"][2]),"T+src":("pkT","X34=1",_b),"R":("pkT","X8=33 X36=33 X29=3 X32=2.2e-7 X16=8.7",_b),"S-none":("pkT","X57=0",_b)})   # each of S's changes taken back
A["R-hp"]=("pkT","X32=2.2e-7 X16=8.7",_b); A["R-cc"]=("pkT","X8=33 X36=33 X29=3",_b); A["R-odg"]=("pkU",A["R"][1],A["221"][2])
A["221g"]=("pkU","X57=0",A["221"][2])
A["Z"]=("pkZ","",0); A["W"]=("pkW",A["R"][1],_b)
exe,X,B=A[sys.argv[1]]; pk=PK(P,f"scr{os.getpid()}.bin",exe); D=f"/tmp/rindu/scr{os.getpid()}"; os.makedirs(D,exist_ok=True); WN=("0-20","20-100","held"); hop=57600
def phon(Y,key):
    S_=np.zeros(hop*(len(P)*len(LV)+1)+24000,np.float32); pos={}; n=0
    for y,(p,_,o) in zip(Y,P):
        Lp=min(y.shape[-1]-LAG-200-o,24960); pre=min(o,4800); pos[p]=[]
        for g in range(len(LV)): s=24000+n*hop; w=y[g,o-pre:o+LAG+Lp]; S_[s-pre:s-pre+len(w)]+=w; pos[p].append([s+LAG,Lp]); n+=1
    json.dump(pos,open(D+"/pos.json","w")); sf.write(D+"/o.wav",S_,SR,subtype="FLOAT")
    if os.path.exists(D+"/out.json"): os.remove(D+"/out.json")
    subprocess.run([os.path.expanduser("~/hanwell-work/harder/iso/v/bin/python"),os.path.expanduser("~/amp-coord/phonfast.py"),D+"/out.json",D+"/o.wav"],check=True,capture_output=True,env={**os.environ,"POS":D+"/pos.json"}); J=json.load(open(D+"/out.json"))["o"]; json.dump(J,open(f"scr/{sys.argv[1]}_{sys.argv[2]}_{key}.json","w")); return J
for k in sys.argv[3:]:
    base=dict(drive=10,fuzz=10,level=5,clip=0,sag=0); base.update({a:b for a,b in (q.split("=") for q in k.split())}); K=" ".join(f"{a}={b}" for a,b in base.items() if not a.startswith("X"))+f" {HOT} {X} "+" ".join(f"{a}={b}" for a,b in base.items() if a.startswith("X"))
    
    def pick(R):   # each output is set to the same loudest 20-100 ms (of all 15 picks at that output), as the full table does for each output's own file
        Q_=[outs(z[...,0]) for z in R]; ref=[max(np.std(q[j][:,o+LAG+960:o+LAG+4800],axis=-1).max() for q,(_,_,o) in zip(Q_,P)) for j in range(4)]; return [q[O[p]]/ref[O[p]] for q,(p,_,_) in zip(Q_,P)]
    R0=pk(K,[g+GN for g in LV]); O0=dict(O); WW=[]
    for oi in (range(4) if AO else (None,)):
      if AO: O.update({k_:oi for k_ in O})
      Y=pick(R0);
      d=[drop(lev(y[None],o,FW)[0].T) for y,(_,_,o) in zip(Y,P)]; J=phon(Y,k.replace(" ","_").replace("=","")+(f"_o{oi}" if AO else "")); LO=[]
      for key,v in J.items():
        spl,nm=key.split("|",1); q=drop(np.array(v)); i=np.unravel_index(q.argmin(),q.shape); WW.append((float(q.min()),nm,WN[i[0]],LV[i[1]],spl,OUTS[O[nm]])); LO+=[(VP[nm]*10**((LV[j]+GN)/20),LV[j]+GN,nm) for j in np.flatnonzero(q.min(0)<-.7)]
      WW[-1:]=[WW[-1]]; ALLLO=(ALLLO if oi else [])+LO
    W=WW; O.update(O0)
    W.sort(); w=W[0]; bad={}
    for q in W:
        if q[0]<-.7 and q[1] not in bad: bad[q[1]]=q[0]
    a=""
    if os.environ.get("HELD"):
        h=[drop(lev(y[None],o,FW)[0].T) for y,(_,_,o) in zip(pick(pk(K+f" X57=1 X58=-200 X59={B} X78=24",[g+GN for g in LV])),P)]; e=[np.where(x<-.3,x-np.minimum(z,0),0) for x,z in zip(d,h)]; r=min(range(len(P)),key=lambda r:e[r].min()); j=np.unravel_index(e[r].argmin(),e[r].shape); a=f" | a) {'PASS' if e[r].min()>=-.15 else 'FAIL'} {e[r].min():+.2f} beyond ({P[r][0]}, {WN[j[0]]}, {LV[j[1]]:+d}: {d[r][j]:+.2f} against {h[r][j]:+.2f})"
    print(f"{sys.argv[1]} {k} | {'PASS' if w[0]>=-.7 else 'FAIL'} {w[0]:+.2f} phon ({w[1]}, {w[5]}, {w[2]}, {w[3]:+d}, {w[4]} dB SPL); over .7: {len(bad)} of {len(P)}: {', '.join(f'{n} {v:+.2f}' for n,v in bad.items())} | from {f'{min(ALLLO)[0]:.2f} V ({min(ALLLO)[1]:+.0f} dB, {min(ALLLO)[2]})' if ALLLO else 'none'} | level {min(x.min() for x in d):+.2f}{a}",flush=True)
