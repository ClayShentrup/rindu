"""tbbias.py: the Top Boost's bias in ngspice (24 V, 82k, follower 100k): today's 3.3k || 10u against the source at ground with the gate at a trimmed negative voltage (the Volume pot's cold end returned to it), with and without a diode that follows the
temperature. Each part trimmed once at 25 C to the same drain voltage the typical part has today; then 0 and 50 C. Prints the drain at rest, gain at 1 kHz, top headroom (24 V less the drain)"""
import os,sys,re,tempfile,numpy as np
from concurrent.futures import ThreadPoolExecutor
os.nice(max(0,10-os.nice(0))); T_=os.path.expanduser("~/rindu-222/hardware/verify"); sys.path.insert(0,T_); sys.dont_write_bytecode=True
import fuzz_spread as F, verify_drive as VD, ngrun
def run(p,T,src,vg=0,rs=3300):
    d=tempfile.mkdtemp(prefix="tbb_"); s=f"RS s 0 {rs}\nCS s 0 10u" if src=="self" else "VS s 0 0"
    open(d+"/a.cir","w").write(f"* top boost\n.include {os.path.join(VD.SP,'j201_ps.lib')}\n{F.card(*p,T)}\n.options temp={T} gmin=1e-12\nVDD vdd 0 24\nVG g 0 DC {vg} AC 1\nXJ d g s J201FZ\n{s}\nRD vdd d 82k\nXF vdd d f J201MX\nRF f 0 100k\n.control\nop\nwrdata op.txt v(d) v(s)\nac lin 1 1k 1k\nwrdata ac.txt vm(d)\n.endc\n.end\n"); ngrun.run("a.cir",d)
    o=np.atleast_1d(np.loadtxt(d+"/op.txt")); return float(o[1]),float(o[3]),float(np.atleast_1d(np.loadtxt(d+"/ac.txt"))[1])
def trim(p,target):
    a,b=-2.,0.
    for _ in range(18):
        m=(a+b)/2
        if run(p,25,"fix",m)[0]>target: a=m
        else: b=m
    return (a+b)/2
if __name__=="__main__":
    dT,sT,gT=run(F.TYP,25,"self"); print(f"typical part today: drain {dT:.2f} V, source {sT:.3f} V, gain {gT:.1f}")
    for p in [F.TYP]+F.CORNERS:
        nm=f"{p[0]*1e3:.2f} mA {p[1]:+.2f} V"; v=trim(p,dT)
        print(nm+f"   trimmed gate {v:+.3f} V")
        print("   today 3.3k||10u      "+" | ".join("%d C: drain %.1f gain %.1f"%(T,*[run(p,T,"self")[i] for i in (0,2)]) for T in (0,25,50)))
        for n,k in (("fixed voltage",0),("with one diode, 2 mV/C",2e-3),("2.5 mV/C",2.5e-3)): print(f"   {n:22s} "+" | ".join("%d C: drain %.1f gain %.1f"%(T,*[run(p,T,"fix",v-k*(T-25))[i] for i in (0,2)]) for T in (0,25,50)),flush=True)
