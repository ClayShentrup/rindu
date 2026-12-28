import re
def rd(f):
    d={}
    for l in open("~/rindu-work/r29/"+f):
        m=re.match(r"(V\d+) (16|synthetic): \S+ fuzz=(\d+) clip=(\d+) \| (\w+) ([-+.\d]+) phon \((.+?),.*?over \.7: (\d+) of.*?from ([\d.]+ V|none)",l)
        if m: d[int(m[1][1:]),int(m[3]),int(m[4]),m[2]]=(float(m[6]),m[7],int(m[8]),m[9])
    return d
a,b=rd("redu221.txt"),rd("reduR.txt"); n=[0,0,0,0]
for k in b:
    x=a.get(k); y=b[k]
    if not x: print(k,"2.2.1 still running | reduced",y); continue
    e=y[0]-x[0]; over=y[0]<-.7; w="worse than .03" if over and e<-.03 else "better" if e>.03 else "same"; n[0]+=1; n[1]+=w=="worse than .03"; n[2]+=w=="better"; n[3]+=over and x[0]>=-.7
    print(k,f"2.2.1 {x[0]:+.2f} ({x[2]} over, {x[3]}) | reduced {y[0]:+.2f} ({y[2]} over, {y[3]}) | {e:+.2f} {w}{' PASS->FAIL' if over and x[0]>=-.7 else ''}")
print("rows, worse, better, pass to fail:",n)
