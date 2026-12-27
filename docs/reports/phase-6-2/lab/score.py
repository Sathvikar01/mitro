import json,sys,glob
from collections import Counter,defaultdict
d=sys.argv[1]; key=json.load(open(d+"-key.json")); V={}
for f in glob.glob(d+"/*.verdicts.json"):
    for v in json.load(open(f,encoding="utf8")): V[v["ref"]]=v
print(len(V),"of",len(key)); T=defaultdict(Counter); K=defaultdict(Counter)
for ref,(run,i,form) in key.items():
    v=V[ref]
    for f in(form,"ALL"):
        t=T[run,f]; t["n"]+=1; t[v["verdict"]]+=1; t["false"]+=bool(v["false_statement"]); t["spoil"]+=bool(v["spoiler"]); t["reader"]+=bool(v["about_reader"]); t["lang"]+=v["language"]
for f in["en","kn","hi","kn-en","hi-en","kn-latn","hi-latn","ALL"]:
    for run in sorted({r for r,_ in T},reverse=False):
        t=T[run,f]; print(f'{f:8}{run:10} right {t["right"]:3} partly {t["partly"]:2} wrong {t["wrong"]:2} of {t["n"]:3} | false {t["false"]:2} spoiler {t["spoil"]} reader {t["reader"]} | language {t["lang"]/max(1,t["n"]):.2f}')
if len(sys.argv)>2:
    rows={(r["id"],r["form"]):r for r in json.load(open(f"runs/{sys.argv[2]}.json",encoding="utf8"))}
    for ref,(run,i,form) in sorted(key.items(),key=lambda x:(x[1][1],x[1][2])):
        v=V[ref]
        if run==sys.argv[2] and (v["verdict"]!="right" or v["false_statement"] or v["spoiler"] or v["about_reader"]):
            r=rows[i,form]; print(i,form,r["kind"],r["status"],f'{r["found"]}/{r["of"]}',v["verdict"],"FALSE" if v["false_statement"] else "","SPOILER" if v["spoiler"] else "","READER" if v["about_reader"] else "","|",v.get("why"))
