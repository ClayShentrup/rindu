from lib import *
t=np.arange(24000)/SR; pk=PK([("s",1e-4*np.sin(2*np.pi*1000*t),0)],"law.bin","pkE")
def g(k): r=pk(k,[0],[4])[0][0]; return 20*np.log10(abs(np.sum(r[12000:21600,1]*np.exp(-2j*np.pi*1000*t[12000:21600]))))
z=g("volume=10"); print("Volume at 1 kHz, dB under Volume 10:"," ".join(f"{v:g}:{g(f'volume={v}')-z:+.1f}" for v in (1,2,3,3.9,4,4.5,5,5.5,6,6.5,7,7.5,8,9,10)))
