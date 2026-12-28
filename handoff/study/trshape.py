"""trshape.py OUT "extra X" K1,K2,..: the suite's level-matched, masked shape (amp_sanity.shape_of, the t_quarters DI and cab) of the reduced candidate with the new Treble pot at old-Treble positions K, over the suite's contexts and the whole Volume x Master range"""
import sys,os,json,numpy as np; sys.dont_write_bytecode=True; sys.path.append(os.path.expanduser("~/rindu-222/tools")); import amp_sanity as A
H=os.path.expanduser("~/rindu-work/r29/"); out,xx,K=sys.argv[1],sys.argv[2],[float(q) for q in sys.argv[3].split(",")]
s=json.load(open(os.path.expanduser("~/rindu-222/tests/sanity/rindu.json"))); os.chdir(os.path.expanduser("~/rindu-222"))
os.environ["RND_X"]="8=33,36=33,29=3,32=220e-9,16=8.7,"+xx
amp=A.Amp(s,H+"cliX"); C=[(c["name"],c["knobs"]) for c in s["contexts"]]+[(f"V{v} M{m}",dict(volume=v,master=m)) for v in (1.24,3,5,6.69,8.5,10) for m in (4,7,10)]
clip=A.guitar_di()[:int(9*A.SR)]
r=np.array([[A.shape_of(amp.render(clip,{**k,"treble":t})) for t in K] for _,k in C]); np.savez(H+out,s=r,K=K,C=[c[0] for c in C]); print(out,r.shape,flush=True)
