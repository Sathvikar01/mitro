"""Synthetic audio of the development questions, in voices that the product does not use."""
import json,base64,httpx,time,os,sys
L="C:/Users/arsat/.serene-lab/ml/"
src,dst=sys.argv[1:3]; os.makedirs(dst,exist_ok=True)
K=next(l.split("=",1)[1].strip().strip('"') for l in open("C:/Users/arsat/.t3/projects/serene-reads/.env",encoding="utf8") if l.startswith("SARVAM_API_KEY="))
V={"en":["dev_en_conversational","roopa_en_conversational"],"kn":sys.argv[3].split(","),"hi":["rahul_hi_conversational","kavya_hi_conversational"]}
n=chars=0
with httpx.Client(headers={"api-subscription-key":K},timeout=60) as c:
    for i,case in enumerate(json.load(open(src,encoding="utf8"))):
        for f in("en","kn","hi","kn-en","hi-en"):
            p=f"{dst}/{case['id']}-{f}.wav"
            if os.path.exists(p): continue
            l=f[:2]
            for go in range(4):
                r=c.post("https://api.sarvam.ai/text-to-speech",json={"model":"bulbul:v4-flash","text":case["forms"][f],"language_code":l+"-IN","speaker":V[l][i%2],"output_audio_codec":"wav","speech_sample_rate":16000})
                if r.status_code==200: break
                time.sleep(3)
            else: print(p,r.status_code,r.text[:200]); continue
            open(p,"wb").write(base64.b64decode(r.json()["audios"][0])); n+=1; chars+=len(case["forms"][f]); time.sleep(.4)
print(n,"clips",chars,"characters INR",round(chars*.002,1))
