import sys; CAP,SET=sys.argv[1:3]; sys.argv=["x",CAP,SET]
import io,contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from simr import *
import os; f=F[os.environ.get("FEAT","en-text")]
for th in(map(float,os.environ.get("THS",".60 .62 .63 .64 .65").split())):
    T=defaultdict(Counter)
    for a,i in enumerate(J):
        if i["own"]: continue
        for g in("all",i["style"]):
            t=T[g]; t["q"]+=1; t["notes"]+=len(f[a]); t["kept"]+=sum(x>=th for x in f[a]); t["empty"]+=not any(x>=th for x in f[a])
            if i["use"]=="must" and any(c["lab"]==2 for c in i["c"]): t["must"]+=1; t["has"]+=any(c["lab"]==2 and x>=th for x,c in zip(f[a],i["c"]))
    print(th," ".join(f"{g}: has {t['has']}/{t['must']} notes {t['kept']}/{t['notes']} empty {t['empty']}/{t['q']}" for g,t in T.items()))
r=Counter(min(b for b,c in enumerate(i["c"]) if c["lab"]==2)+1 for i in J if i["use"]=="must" and any(c["lab"]==2 for c in i["c"])); print("rank",sorted(r.items()))
