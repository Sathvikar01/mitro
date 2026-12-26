"""Speech of baseline answers: complete reply against stream, and a round trip through recognition. Synthetic audio."""
import os,json,time,base64,httpx,re,statistics as st
L="C:/Users/arsat/.serene-lab/"
K=next(l.split("=",1)[1].strip().strip('"') for l in open("C:/Users/arsat/.t3/projects/serene-reads/.env",encoding="utf8") if l.startswith("SARVAM_API_KEY="))
H={"api-subscription-key":K}
import sys; sys.path.insert(0,"C:/Users/arsat/.t3/projects/serene-reads/backend")
from serene_reads.ai.sarvam import VOICE,BCP47
rows=[r for r in json.load(open(L+"runs/ml-base.json",encoding="utf8")) if r["status"]=="answered" and r["kind"] in("plain","name","term")]
def cer(a,b):
    f=lambda s:re.sub(r"[^\w]|_","",s.lower()); a,b=f(a),f(b); p=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        c=[i]
        for j,y in enumerate(b,1): c.append(min(p[j]+1,c[-1]+1,p[j-1]+(x!=y)))
        p=c
    return p[-1]/max(1,len(a))
out=[]
with httpx.Client(base_url="https://api.sarvam.ai",headers=H,timeout=60) as c:
    c.get("/")
    for lang in("en","kn","hi"):
        for r in [r for r in rows if r["form"]==lang][:5]:
            t=r["answer"]; b={"model":"bulbul:v4-flash","text":t,"language_code":BCP47[lang],"speaker":VOICE[lang],"output_audio_codec":"mp3"}
            row={"lang":lang,"id":r["id"],"chars":len(t)}
            s=time.perf_counter(); a=c.post("/text-to-speech",json=b); row["full"]=time.perf_counter()-s
            if a.status_code!=200: print(a.status_code,a.text[:300]); break
            audio=base64.b64decode("".join(a.json()["audios"]))
            s=time.perf_counter(); n=0; first=None
            with c.stream("POST","/text-to-speech/stream",json=b) as q:
                if q.status_code!=200: q.read(); print("stream",q.status_code,q.text[:300]); row["first"]=None
                else:
                    for ch in q.iter_bytes():
                        if first is None and ch: first=time.perf_counter()-s
                        n+=len(ch)
                    row["first"]=first; row["stream_all"]=time.perf_counter()-s; row["type"]=q.headers.get("content-type")
            v=c.post("/speech-to-text",files={"file":("a.mp3",audio,"audio/mpeg")},data={"model":"saaras:v4","mode":"transcribe"})
            h=v.json().get("transcript",""); row|={"cer":cer(t,h),"text":t,"heard":h,"bytes":len(audio),"stream_bytes":n}
            out.append(row); time.sleep(1)
json.dump(out,open(L+"runs/tts.json","w",encoding="utf8"),ensure_ascii=False,indent=1)
for lang in("en","kn","hi"):
    m=[r for r in out if r["lang"]==lang]
    print(lang,len(m),"chars",st.mean(r["chars"] for r in m),"full",[round(r["full"],2) for r in m],"first",[round(r["first"] or 0,2) for r in m],"all",[round(r.get("stream_all",0),2) for r in m],"cer",[round(r["cer"],3) for r in m])
