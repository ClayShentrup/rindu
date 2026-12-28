"""trimlev.py: small-signal level of the overdrive with the buffered gates against 2.2.1's (both amps otherwise the same), thirds 100 Hz-6.3 kHz, a quiet guitar and two levels up"""
import os,subprocess,numpy as np,soundfile as sf,sys
sys.dont_write_bytecode=True; sys.path.append(os.path.expanduser("~/rindu-222/tools")); import amp_sanity as A, scipy.signal as ss
D="/tmp/rindu/"; H=os.path.expanduser("~/"); fc=1000*2.0**(np.arange(-10,9)/3); x=A.guitar_di()[:6*48000]
def th(e,g,d):
    sf.write(D+"ti.wav",(x*10**(g/20)).astype(np.float32),48000,subtype="FLOAT"); subprocess.run([H+e,D+"ti.wav",D+"to.wav"]+f"volume=3 treble=5 bass=2 body=3 cut=2 master=7 glass=2 clip=0 sag=0 drive={d} fuzz=0 level=5 cabmode=0".split(),check=True,capture_output=True)
    y=sf.read(D+"to.wav")[0]; y=y if y.ndim==1 else y[:,0]; f,P=ss.welch(y,48000,nperseg=8192); return np.array([10*np.log10(P[(f>=c/2**(1/6))&(f<c*2**(1/6))].sum()) for c in fc]),10*np.log10(np.mean(y**2))
for d in (.5,1,2,3.94,5,7.5,10):
    r=[]
    for g in (-40,-20,0):
        a,la=th("rindu-221/build/rindu_cli",g,d); b,lb=th("rindu-222/build/rindu_cli",g,d); r.append(f"{g:+d} dB: level {lb-la:+.2f}, thirds {(b-a).min():+.2f}..{(b-a).max():+.2f} mean {(b-a).mean():+.2f}")
    print(f"Drive {d}: "+" | ".join(r),flush=True)
