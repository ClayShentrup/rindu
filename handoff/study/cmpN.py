"""cmpN.py: the scratch copy's engine (cliN) against the study engine (cliX) with the exact part values; Treble carried over"""
import numpy as np, soundfile as sf, subprocess, os, glob
from trlaw import law11,old
T=np.array([0.0,.1946,.4005,.5074,.5995,.6757,.7292,.7597,.8075,.8448,.8694]); nt=lambda k: np.exp(np.log(.005)*(1-law11(T,k)))
import sys; sys.dont_write_bytecode=True; sys.path.append(os.path.expanduser("~/rindu-222/tools")); import amp_sanity as A
D="/tmp/rindu/"; x=A.guitar_di()[:4*48000].astype(np.float32); sf.write(D+"ci.wav",x,48000,subtype="FLOAT")
hp=lambda R,C:1/(2*np.pi*R*C); X=f"8={hp(1e5,47e-9):.9f},36={hp(1e5,47e-9):.9f},16={hp(3.947e6,4.7e-9):.9f},29={hp(1e4,4.7e-6):.9f},32=2.2e-7,83=1"
def run(c,k,e=None): subprocess.run([f"./{c}",D+"ci.wav",D+"co.wav"]+[f"{a}={b}" for a,b in k.items()],check=True,capture_output=True,env={**os.environ,**(e or {})}); return sf.read(D+"co.wav")[0]
for k in (dict(volume=3,treble=7),dict(volume=10,master=10,glass=10,treble=10,bass=10,clip=5,drive=10,fuzz=10),dict(volume=6.5,master=6,glass=10,treble=9,bass=0),dict(volume=8,treble=0,bass=0,glass=3,clip=2),dict(volume=5,treble=4,sag=8,drive=5)):
    k={**dict(bass=2,body=3,cut=2,master=7,glass=2,cabmode=0),**k}; a=run("cliN",k); b=run("cliX",{**k,"treble":f"{old(nt(k['treble'])) if k['treble']<10 else 6.78105:.6f}"},{"RND_X":X}); print(k,"difference %.1f dB"%(20*np.log10(np.std(a-b)/np.std(b)+1e-12)))
