"""Speak each line of script.json with Kokoro (Apache 2.0) and trim the silence.

python narrate.py <kokoro folder> <out folder>
"""
import json, sys, os, tempfile
from concurrent.futures import ProcessPoolExecutor
import numpy as np, soundfile as sf, sherpa_onnx

D, OUT = sys.argv[1].rstrip("/") + "/", sys.argv[2]
SPEED = {"one": 0.84, "two": 0.95}
VOICE = 3  # af_heart

HERE = os.path.dirname(os.path.abspath(__file__))
tts = None

def start(lexicon):
    global tts
    k = sherpa_onnx.OfflineTtsKokoroModelConfig(model=D + "model.onnx", voices=D + "voices.bin",
        tokens=D + "tokens.txt", data_dir=D + "espeak-ng-data", dict_dir=D + "dict",
        lexicon=lexicon + "," + D + "lexicon-zh.txt")
    tts = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(kokoro=k, num_threads=1), max_num_sentences=1))

def speak(job):
    film, key, text = job
    # "Read" in the past sounds like "red". The list has one sound for each spelling.
    text = text.replace("'ve read", "'ve redd").replace("n't read", "n't redd")
    a = tts.generate(text, sid=VOICE, speed=SPEED[film])
    x = np.asarray(a.samples, dtype=np.float32)
    loud = np.where(np.abs(x) > 0.012)[0]
    x = x[max(0, loud[0] - 500): loud[-1] + 2400]
    n = 200; x[:n] *= np.linspace(0, 1, n); x[-1200:] *= np.linspace(1, 0, 1200)
    sf.write(f"{OUT}/{film}-{key}.wav", x, a.sample_rate)
    return film, key, round(len(x) / a.sample_rate, 3)

if __name__ == "__main__":
    script = json.load(open(HERE + "/script.json"))
    # The engine drops a word that its list does not know, without an error. Our words come last.
    extra = open(HERE + "/lexicon-extra.txt").read()
    ours = {line.split()[0] for line in extra.splitlines()}
    lexicon = tempfile.mkdtemp() + "/lexicon.txt"
    with open(lexicon, "w") as out:
        out.writelines(l for l in open(D + "lexicon-us-en.txt") if l.split(" ")[0] not in ours)
        out.write(extra)
    os.makedirs(OUT, exist_ok=True)
    jobs = [(f, k, t) for f, lines in script.items() for k, t in lines.items()]
    took = {f: {} for f in script}
    with ProcessPoolExecutor(4, initializer=start, initargs=(lexicon,)) as pool:
        for f, k, s in pool.map(speak, jobs): took[f][k] = s
    json.dump(took, open(HERE + "/durations.json", "w"), indent=1)
    for f in took: print(f, round(sum(took[f].values()), 1), took[f])
