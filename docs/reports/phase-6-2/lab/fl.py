import tarfile,sys,re,os,csv,json
base=sys.argv[1]; out=[]
for l in ('kn_in','hi_in','en_us'):
    rows={r.split('\t')[1]:r.split('\t') for r in open(f'{base}/{l}.tsv',encoding='utf8').read().splitlines()}
    os.makedirs(f'{base}/wav',exist_ok=True); n=0
    try:
        with tarfile.open(f'{base}/{l}.part.tgz','r|gz') as t:
            for m in t:
                name=os.path.basename(m.name)
                if m.isfile() and re.fullmatch(r'\d+\.wav',name) and name in rows and m.size<2_000_000 and n<30:
                    open(f'{base}/wav/{l}-{name}','wb').write(t.extractfile(m).read()); r=rows[name]; out.append({'file':f'{l}-{name}','lang':l[:2],'text':r[2],'gender':r[-1]}); n+=1
    except (EOFError,tarfile.ReadError) as e: print(l,'end',type(e).__name__)
    print(l,n)
json.dump(out,open(f'{base}/clips.json','w',encoding='utf8'),ensure_ascii=False,indent=1)
