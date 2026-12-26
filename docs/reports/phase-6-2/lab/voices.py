import httpx
K=next(l.split("=",1)[1].strip().strip('"') for l in open("C:/Users/arsat/.t3/projects/serene-reads/.env",encoding="utf8") if l.startswith("SARVAM_API_KEY="))
r=httpx.post("https://api.sarvam.ai/text-to-speech",headers={"api-subscription-key":K},json={"model":"bulbul:v4-flash","text":"Hi","language_code":"en-IN","speaker":"nobody","output_audio_codec":"mp3"},timeout=30)
print(r.status_code,[x for x in r.text.replace(","," ").split() if "_kn" in x or "_hi_conv" in x])
