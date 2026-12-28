"""treb.py: what Treble's top gives a player: speaker in thirds, quiet pick (-30 dB), Treble 10 against 9 / 8.5 / 8, at two amps"""
from lib import *
P=[p for p in ladder_picks() if "E5 chord" in p[0]][:1]; o=P[0][2]; pk=PK(P,f"tb{os.getpid()}.bin","pkX"); fc=1000*2.0**(np.arange(-9,12)/3); print(" "*26+"".join(f"{c:6.0f}" for c in fc))
def th(t,b,v,m,xx=""): y=pk(f"drive=0 fuzz=0 level=5 clip=0 sag=0 volume={v} master={m} glass={2 if v==3 else 10} treble={t} bass={b} X8=33 X16=8.7 X32=2.2e-7 X29=3 X36=33"+xx,[-30])[0][0,:,0]; y=np.convolve(y,np.load(H+"cabir.npy")[0])[o+LAG:len(y)]; S=np.abs(np.fft.rfft(y*np.hanning(len(y)),1<<17))**2; f=np.fft.rfftfreq(1<<17,1/SR); return np.array([10*np.log10(S[(f>=c/2**(1/6))&(f<c*2**(1/6))].sum()) for c in fc])
for b,v,m in ((2,3,7),(0,3,7),(0,6.5,6)):
    r=th(10,b,v,m)
    print(f"Bass {b} V{v}: 10 -> new top  "+"".join(f"{q:+6.1f}" for q in th(6.781,b,v,m," X83=1")-r),flush=True)
