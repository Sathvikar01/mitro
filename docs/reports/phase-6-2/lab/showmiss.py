import json,sys
sys.stdout.reconfigure(encoding='utf8'); L='C:/Users/arsat/.serene-lab/ml/'
m=json.load(open(L+'miss.json'))[sys.argv[1]]; Q=json.load(open(L+(sys.argv[2] if len(sys.argv)>2 else 'queries.json'),encoding='utf8')); D={c['id']:c for c in json.load(open(L+'dev/dev.json',encoding='utf8'))}
for i in dict.fromkeys(x.split('|')[0] for x in m):
    print('##',i,D[i]['forms']['en'][:120])
    for x in m:
        a,f=x.split('|')
        if a==i and f!='en': print('   ',f,'|',Q.get(f'{a}|{f}|{sys.argv[3] if len(sys.argv)>3 else "names"}','')[:130])
