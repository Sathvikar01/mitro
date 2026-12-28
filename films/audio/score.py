"""python score.py <one|two> <folder with the narration> <Mitro's answer.wav> <out.wav>

The music and every sound are made here, from sine waves and noise. No samples, no licences.
Each scene has its own beat length, so that the music changes exactly where the picture changes.
"""
import json
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.ndimage import maximum_filter1d, uniform_filter1d
from scipy.signal import butter, fftconvolve, resample_poly, sosfilt

HERE = Path(__file__).parent
FILM, VO, ANSWER, OUT = sys.argv[1], Path(sys.argv[2]), sys.argv[3], sys.argv[4]
SR = 48000
V = json.loads((HERE.parent / "cues.json").read_text())[FILM]
LEN = V.pop("length")
N = int(LEN * SR)
rng = np.random.default_rng(7)
bus = {k: np.zeros((N + SR * 8, 2)) for k in ("music", "fx", "voice", "wet")}


def hz(name):
    steps = {"C": -9, "D": -7, "E": -5, "F": -4, "G": -2, "A": 0, "B": 2}
    n = steps[name[0]] + (1 if "#" in name else 0) - (1 if "b" in name else 0)
    return 440 * 2 ** ((n + 12 * (int(name[-1]) - 4)) / 12)


def tt(d):
    return np.arange(int(d * SR)) / SR


def put(x, at, gain=1.0, pan=0.0, to="music", wet=0.25):
    """Pan goes from -1 to 1."""
    if x.ndim == 1:
        a = (pan + 1) * np.pi / 4
        x = np.stack([x * np.cos(a), x * np.sin(a)], 1) * 1.2
    i = int(max(at, 0) * SR)
    x = x[: len(bus[to]) - i] * gain
    bus[to][i : i + len(x)] += x
    if wet:
        bus["wet"][i : i + len(x)] += x * wet


def filt(x, f, kind="low", order=2):
    return sosfilt(butter(order, np.array(f) / (SR / 2), kind, output="sos"), x, axis=0)


def fades(x, a=0.005, b=0.02):
    n, m = min(int(a * SR), len(x)), min(int(b * SR), len(x))
    env = np.ones(len(x))
    env[:n] *= np.linspace(0, 1, n)
    env[len(x) - m :] *= np.linspace(1, 0, m)
    return x * (env if x.ndim == 1 else env[:, None])


# ---- Instruments ----
@lru_cache(None)
def piano(f, d=3.4, soft=0.5):
    t = tt(d)
    y = np.zeros(len(t))
    for k in range(1, 11):
        fk = f * k * np.sqrt(1 + 0.0004 * k * k)
        if fk > 9000:
            break
        a = np.exp(-(k - 1) * (0.55 + 0.6 * soft)) * (0.75 if k == 2 else 1)
        y += a * np.sin(2 * np.pi * fk * t + k) * np.exp(-t * (0.9 + 0.55 * k) * (f / 330) ** 0.35)
    knock = filt(rng.normal(size=len(t)), [180, 900], "band") * np.exp(-t * 55) * 0.18
    return fades(y * (1 - np.exp(-t * 260)) + knock, 0.002, 0.3) * 0.3


@lru_cache(None)
def glass(f, d=2.4):
    t = tt(d)
    y = np.sin(2 * np.pi * f * t) * np.exp(-t * 2.6) + 0.28 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 7) + 0.1 * np.sin(2 * np.pi * f * 5.4 * t) * np.exp(-t * 16)
    return fades(y, 0.002, 0.3) * 0.25


def pad(notes, d, bright=900, a=1.4, r=1.8):
    # Half the sample rate is enough: there is nothing above 5 kHz here.
    t = tt(d + r)[::2]
    y = np.zeros((len(t), 2))
    for f in notes:
        for ch in (0, 1):
            for det in (-0.0032, 0.0011, 0.0036):
                w, p = f * (1 + det * (1 if ch else -1)), rng.uniform(0, 6)
                slow = 0.3 * np.sin(2 * np.pi * 0.17 * t + p)
                for k in range(1, 8):
                    if w * k < 5000:
                        y[:, ch] += np.sin(2 * np.pi * w * k * t + p * k + slow) / k**1.5
    y, t = resample_poly(y, 2, 1, axis=0), tt(d + r)
    y = y[: len(t)]
    t = t[: len(y)]
    y = filt(y, bright) * (0.86 + 0.14 * np.sin(2 * np.pi * 0.11 * t + 1))[:, None]
    return fades(y, a, r) * 0.05 / np.sqrt(len(notes))


@lru_cache(None)
def tanpura(f, d=5.5):
    """Each overtone blooms at its own moment, as on the real instrument."""
    t = tt(d)
    y = np.zeros(len(t))
    for k in range(1, 26):
        if f * k > 7000:
            break
        bloom = np.exp(-(((np.log(t + 0.04) - np.log(0.12 + 0.075 * k)) / 0.85) ** 2))
        y += np.sin(2 * np.pi * f * k * t + k * k * 0.7) * bloom * np.exp(-t * 0.5) / k**0.72
    return fades(y, 0.004, 1.2) * 0.075


@lru_cache(None)
def bass(f, d, a=0.05):
    t = tt(d)
    return fades(np.sin(2 * np.pi * f * t) + 0.22 * np.sin(4 * np.pi * f * t), a, min(0.6, d / 2)) * 0.3


# ---- Sounds ----
def sweep(d, lo, hi, peak=0.6, q=0.5, power=1.6):
    n = int(d * SR)
    noise, out, step = rng.normal(size=(n, 2)), np.zeros((n, 2)), 2048
    win = np.hanning(step)[:, None]
    for i in range(0, n - step, step // 2):
        p = i / n
        f = lo * (hi / lo) ** (p / peak if p < peak else (1 - p) / (1 - peak) * 0.5 + 0.5)
        out[i : i + step] += filt(noise[i : i + step], [f * (1 - q * 0.6), min(f * (1 + q), 20000)], "band") * win
    p = np.linspace(0, 1, n)[:, None]
    env = np.where(p < peak, p / peak, (1 - p) / (1 - peak)) ** power
    pan = np.concatenate([1.15 - 0.6 * p, 0.55 + 0.6 * p], 1)
    return out * env * pan * 0.5


@lru_cache(None)
def drop(f=520, d=0.5):
    t = tt(d)
    sw = f * (1 + 1.1 * (1 - np.exp(-t * 26)))
    return fades(np.sin(2 * np.pi * np.cumsum(sw) / SR) * np.exp(-t * 15) * (1 - np.exp(-t * 500)), 0.001, 0.1) * 0.5


def page(d=0.34):
    t = tt(d)
    y = filt(rng.normal(size=len(t)), [900, 7500], "band")
    flutter = 0.55 + 0.45 * np.abs(np.sin(2 * np.pi * (13 + 20 * t) * t))
    return y * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 1.7 * flutter * 0.42


@lru_cache(None)
def tick(f=2600, d=0.05):
    t = tt(d)
    return fades((np.sin(2 * np.pi * f * t) + 0.6 * rng.normal(size=len(t))) * np.exp(-t * 170), 0.0005, 0.01) * 0.3


@lru_cache(None)
def thud(f=62, d=0.9, hard=0.5):
    t = tt(d)
    body = np.sin(2 * np.pi * np.cumsum(f * (1 + 1.6 * np.exp(-t * 34))) / SR) * np.exp(-t * 5.5)
    return fades(body + filt(rng.normal(size=len(t)), 1800) * np.exp(-t * 60) * hard, 0.001, 0.2) * 0.8


@lru_cache(None)
def heart():
    y = np.zeros(int(0.9 * SR))
    for at, g in ((0, 1), (0.24, 0.62)):
        x = thud(50, 0.5, 0.05) * g
        y[int(at * SR) : int(at * SR) + len(x)] += x
    return y


@lru_cache(None)
def wrong(d=0.7):
    t = tt(d)
    y = np.sign(np.sin(2 * np.pi * 116 * t)) + np.sign(np.sin(2 * np.pi * 123.5 * t))
    return fades(filt(y, 520) * np.exp(-t * 6), 0.002, 0.2) * 0.3


def riser(d, f0=110):
    t = tt(d)
    p = t / d
    y = sum(np.sin(2 * np.pi * np.cumsum(f0 * k * 2 ** (p * 1.0)) / SR) / k for k in (1, 1.5, 2, 3))
    return fades(filt(y, 2200) * p**2.2, 0.01, 0.04) * 0.2


def say(what, at, *a, **k):
    k.setdefault("to", "fx")
    put(what, at, *a, **k)


def scene(a, b, chords, beat=0.8, arp=None, tone=piano, gain=1.0, low=True, bright=900, per=4, padgain=1.0, every=1):
    """Chords from a to b. The beat length changes a little, so that a whole number of beats fits."""
    n = max(1, round((b - a) / beat))
    beat = (b - a) / n
    for i in range(0, n, per):
        c = [hz(x) for x in chords[(i // per) % len(chords)].split()]
        at, d = a + i * beat, min(per, n - i) * beat
        put(pad(c[1:], d, bright), at, 1.0 * gain * padgain, wet=0.35)
        if low:
            put(bass(c[0], d + 0.25, 0.12), at, 0.42 * gain, wet=0.04)
        if arp:
            for j, k in enumerate(arp * 4):
                w = i * 1.0 + j * 0.5 * every
                if w >= min(i + per, n):
                    break
                if k is None:
                    continue
                f = c[1 + k % (len(c) - 1)] * 2 ** (k // (len(c) - 1))
                put(tone(f), a + w * beat + rng.normal() * 0.004, gain * (0.5 + 0.12 * (j % 4 == 0) + rng.uniform(-0.05, 0.05)), pan=0.5 * np.sin(j * 1.3), wet=0.4)


def melody(notes, tone=piano, gain=0.8, pan=0.0):
    for at, f in notes:
        put(tone(hz(f)), at, gain, pan=pan, wet=0.5)


D, G, A, BM, EM, FSM = "D2 D4 F#4 A4 E5", "G1 D4 G4 B4 F#5", "A1 C#4 E4 A4 B4", "B1 D4 F#4 B4 C#5", "E2 E4 G4 B4 F#5", "F#1 C#4 F#4 A4 E5"


def film_one():
    # The shelf goes past, slows, and stops at your book.
    put(pad([hz("B2"), hz("F#3"), hz("D4")], 4.4, 520, 0.05, 1.2), 0, 1.2)
    for i in range(12):
        # The same curve as the picture: 11 * (1 - (1 - p) ^ 3.1).
        at = -0.35 + 2.9 * (1 - (1 - i / 11) ** (1 / 3.1))
        if at > 0:
            say(tick(1500 + 40 * i), at, 0.5 + 0.03 * i, pan=0.3 - 0.05 * i, wet=0.3), say(page(0.16), at - 0.05, 0.25, wet=0.15)
    for at in (2.55, 3.5, 4.45):
        say(heart(), at, 0.62, wet=0.12)
    melody([(2.6, "F#5"), (3.05, "B5"), (3.95, "A5")], glass, 0.65)
    # It opens.
    say(sweep(1.7, 250, 2600, 0.55), 4.5, 0.5)
    for i in range(9):
        say(page(0.3), 5.1 + i * 0.09, 0.42, pan=0.6 - i * 0.14, wet=0.2)
    scene(4.7, 7.9, [BM, G], 0.8, [0, 1, 2, 3], per=2, gain=0.85)
    say(sweep(1.5, 300, 1500, 0.8), 6.45, 0.4)
    # One line, and the thread gets caught.
    scene(7.9, 10.5, [EM], 0.86, [0, None, 2, None], gain=0.6, bright=600)
    say(riser(1.5, 98), 9.05, 0.8)
    for i in range(9):
        say(tick(700 + 90 * i, 0.07), 9.15 + i * 0.14, 0.35, pan=0.5 * np.sin(i * 2), wet=0.3)
    # The pluck, and then the water.
    say(piano(hz("D3"), 4, 0.2), 10.95, 1.6, wet=0.6), say(glass(hz("A5")), 10.95, 0.7, wet=0.7), say(thud(55, 1.2, 0.1), 10.95, 0.55)
    say(sweep(1.6, 200, 900, 0.4), 10.7, 0.45)
    scene(10.95, 16.1, [D, G], 0.85, [0, 1, 2, 3, 2, 1], per=3, gain=0.85)
    for i in range(3):
        say(drop(460 + 90 * i), 12.9 + i * 0.2, 0.55, pan=-0.5 + i * 0.5, wet=0.6)
    for i, f in enumerate(("A2", "D3", "D3", "D2")):
        put(tanpura(hz(f)), 13.05 + i * 0.72, 1.15, pan=-0.3 + 0.2 * i, wet=0.35)
    say(sweep(1.3, 160, 1200, 0.65), 15.35, 0.55)
    # Ask. The music goes down, and then there is only the answer.
    scene(16.4, 20.4, [A, BM], 0.8, [0, None, 1, None, 2, None], per=2, gain=0.55, bright=700)
    say(tick(900, 0.08), 17.3, 0.9, wet=0.3), say(drop(620), 17.35, 0.7, wet=0.5)
    say(drop(500), 20.35, 0.5, wet=0.5)
    put(tanpura(hz("D2"), 7), 20.9, 0.9), put(tanpura(hz("A2"), 7), 21.3, 0.5)
    put(pad([hz("D3"), hz("A3")], 7.8, 480, 1.0, 1.5), 21.4, 0.55)
    for i in range(8):
        say(tick(3400 if i % 2 else 2900, 0.03), 22.1 + i * 0.5, 0.16, pan=-0.2, wet=0.15)
    # After the answer the harmony opens.
    scene(29.45, 35.0, [G, D, A], 0.8, [0, 1, 2, 3, 2, 1], per=2, gain=0.8)
    say(sweep(1.1, 300, 1800, 0.6), 29.5, 0.35), say(page(), 29.9, 0.5), say(glass(hz("F#5")), 33.4, 0.8, wet=0.6), say(sweep(1.5, 600, 2600, 0.7), 31.9, 0.16)
    say(sweep(1.3, 1500, 220, 0.5), 34.8, 0.42), say(page(0.45), 34.3, 0.5)
    # The pages, and the ribbon that holds.
    for i in range(20):
        say(tick(500 + 45 * i, 0.06), 35.25 + i * 0.03, 0.2, pan=-0.6 + i * 0.05, wet=0.2)
    say(thud(70, 0.8, 0.3), 36.75, 0.75, wet=0.2)
    scene(35.9, 43.7, [BM, G, D, A], 0.8, [0, 2, 1, 3], per=2, gain=0.65)
    say(riser(2.2, 98), V["f2"] + 0.15, 0.7)
    say(thud(56, 1.1, 0.35), V["f2"] + 2.35, 0.95, wet=0.3), say(piano(hz("D3"), 3, 0.2), V["f2"] + 2.35, 0.9, wet=0.5)
    say(glass(hz("A4")), V["f2"] + 3.1, 0.5, wet=0.6)
    say(sweep(1.1, 400, 1700, 0.6), 43.5, 0.32), say(thud(80, 0.5, 0.6), 44.7, 0.5)
    # Life is loud, and it falls on the book.
    scene(44.45, 47.6, [EM], 0.45, [0, 1, 2, 3], per=7, gain=0.6, tone=lambda f: piano(f / 2, 1.0, 0.2))
    for i in range(12):
        say(thud(95 + 14 * (i % 4), 0.35, 0.7), 45.3 + i * 0.2, 0.32, pan=0.5 * np.sin(i * 2.1), wet=0.12)
    say(sweep(1.9, 200, 1500, 0.55), 47.4, 0.6)
    # The way back.
    scene(48.3, 57.6, [D, A, BM, G], 0.78, [0, 1, 2, 3, 2, 1], per=3, gain=0.8)
    for at, f in ((V["g3"], "D5"), (V["g4"], "E5"), (V["g5"], "F#5")):
        say(glass(hz(f)), at - 0.05, 0.8, wet=0.6), say(page(0.25), at - 0.12, 0.25)
    melody([(55.6, "A5"), (56.1, "F#5")], glass, 0.4)
    # Ten minutes.
    say(sweep(1.4, 1500, 200, 0.5), 57.4, 0.42)
    scene(58.2, 63.9, [G, D], 0.8, [0, None, 2, 1], per=4, gain=0.65)
    for i in range(10):
        say(tick(2100, 0.035), V["g7"] - 0.5 + i * 0.125, 0.26, wet=0.2)
    say(drop(560), V["g7"] + 1.35, 0.7, wet=0.5), say(glass(hz("D5")), V["g7"] + 1.35, 0.6, wet=0.6)
    say(sweep(1.6, 900, 160, 0.5), 63.4, 0.45)
    # Night again. The same two heartbeats, the same three notes, and this time an answer.
    put(pad([hz("B2"), hz("F#3"), hz("D4")], 4.6, 560, 0.8, 0.8), 64.3, 1.1)
    for at in (64.7, 65.7, 66.7):
        say(heart(), at, 0.55, wet=0.12)
    melody([(64.5, "F#5"), (65.0, "B5"), (65.9, "A5")], glass, 0.6)
    say(riser(1.7, 98), 68.2, 0.9), say(sweep(2.0, 200, 3000, 0.75), 68.1, 0.6)
    end(69.95)


def end(at):
    """The logo: the longest chord of the film."""
    say(thud(49, 1.6, 0.1), at, 0.9, wet=0.4)
    put(pad([hz(x) for x in "D3 A3 D4 F#4 A4 E5".split()], LEN - at - 1.3, 1500, 0.12, 1.3), at, 1.9, wet=0.5)
    put(bass(hz("D2"), LEN - at - 0.2, 0.03), at, 0.55, wet=0.05)
    for i, f in enumerate("D4 A4 D5 F#5 A5 E6".split()):
        put(piano(hz(f), 4.2), at + i * 0.11, 0.95, pan=-0.5 + i * 0.2, wet=0.6)
    melody([(at + 1.5, "F#5"), (at + 1.95, "B5"), (at + 2.4, "A5"), (at + 3.3, "D6")], glass, 0.7)
    say(drop(560), at + 2.05, 0.35, wet=0.6)


def film_two():
    say(filt(rng.normal(size=(int(129 * SR), 2)), 170, "low", 3) * (0.8 + 0.2 * np.sin(2 * np.pi * 0.07 * tt(129)))[:, None], 0, 0.3, wet=0)
    dm, bb, gm, am, f, c = "D2 D4 F4 A4 E5", "Bb1 D4 F4 Bb4 C5", "G1 D4 G4 Bb4 A4", "A1 C4 E4 A4 B4", "F1 C4 F4 A4 G5", "C2 E4 G4 C5 D5"
    # One wrong word.
    melody([(0.12, "F5"), (0.55, "Bb5"), (1.35, "A5")], glass, 0.6)
    put(pad([hz("D3"), hz("A3"), hz("F4")], 4.6, 600, 0.05, 0.3), 0, 1.0)
    say(drop(300), 1.15, 0.6, wet=0.5)
    for i in range(6):
        say(tick(1100 + 110 * i, 0.06), 2.0 + i * 0.16, 0.3, pan=-0.3 + 0.1 * i, wet=0.4)
    say(riser(1.6, 104), 3.55, 0.9)
    hit = V["a2"] + 0.62
    say(wrong(1.0), hit, 1.25, wet=0.4), say(thud(48, 1.4, 0.4), hit, 1.15, wet=0.3), say(tick(5200, 0.12), hit - 0.05, 0.5)
    for at in (6.7, 7.6, 8.5):
        say(heart(), at, 0.6, wet=0.1)
    say(sweep(1.2, 1600, 200, 0.4), 8.3, 0.4)
    say(sweep(0.8, 500, 2600, 0.6), V["a4"] + 0.3, 0.4)
    for i in range(7):
        say(filt(rng.normal(size=int(0.09 * SR)), [1500, 6000], "band") * np.hanning(int(0.09 * SR)), V["a4"] + 0.95 + i * 0.1, 0.18, pan=-0.4, wet=0.1)
    say(riser(1.4, 73), 11.2, 0.8), say(sweep(1.9, 150, 1800, 0.55), 11.7, 0.65)
    # The title, and the dive.
    say(thud(41, 2.2, 0.15), 12.62, 1.25, wet=0.5)
    put(pad([hz(x) for x in "D3 A3 D4 F4 E5".split()], 2.4, 1200, 0.1, 1.2), 12.62, 1.7, wet=0.5)
    melody([(12.7, "D4"), (12.95, "A4"), (13.2, "F5"), (13.6, "E5")], piano, 1.0)
    for at in (15.0, 30.2, 48.2, 66.9, 83.7, 99.2):
        say(sweep(1.7, 1300, 130, 0.42), at - 0.15, 1.25), say(thud(40, 1.4, 0.05), at + 0.95, 0.8, wet=0.4)
    # The rule.
    scene(16.0, 25.0, [dm, bb, gm], 0.75, [0, None, 2, None], per=4, gain=0.6, bright=650)
    for at, f0 in ((16.9, 520), (17.5, 400), (18.2, 620)):
        say(drop(f0), at, 0.5, wet=0.4)
    say(riser(1.8, 73), 26.6, 0.7), scene(25.1, 28.4, [f], 0.8, [0, 1, 2, 3], gain=0.55)
    for d in (-0.1 + 0.28, 0.08 + 0.28):
        say(thud(58, 1.1, 0.8), V["b4"] + d, 1.0, wet=0.3), say(tick(1700, 0.09), V["b4"] + d, 0.6, wet=0.3)
    say(glass(hz("A5")), V["b4"] + 1.3, 0.6, wet=0.6)
    # The search: one note more for each better result.
    scene(31.3, 48.2, [dm, f, bb, c], 0.72, [0, 1, 2, 3, 2, 1], per=4, gain=0.6, every=1)
    say(wrong(0.4), 34.4, 0.4, wet=0.3)
    ladder = "D4 E4 F4 A4 B4 D5 E5 F5 A5 D6".split()
    for key, n in (("c2", 3), ("c3", 7), ("c4", 9), ("c5", 10)):
        for i in range(n):
            say(glass(hz(ladder[i]), 1.2), V[key] + 0.42 + i * 0.06, 0.42 if n < 10 else 0.62, pan=-0.6 + i * 0.12, wet=0.4)
    say(thud(55, 1.0, 0.15), V["c5"] + 1.0, 0.6, wet=0.4)
    # The wall.
    scene(49.4, 55.0, [gm, dm], 0.78, [0, None, 1, None], per=4, gain=0.5, bright=560)
    say(page(0.3), V["d1"] + 1.0, 0.6), say(riser(1.7, 87), V["d1"] + 2.85, 0.9), say(wrong(0.7), V["d1"] + 4.3, 0.7, wet=0.3)
    say(sweep(0.5, 2500, 300, 0.8), V["d2"] + 0.68, 0.5), say(thud(46, 1.8, 0.7), V["d2"] + 1.1, 1.35, wet=0.4)
    for i in range(24):
        say(tick(2300 + 500 * (i % 3), 0.025), V["d2"] + 0.1 + i * 0.07, 0.13, wet=0.08)
    scene(56.2, 66.9, [bb, f, c, dm], 0.76, [0, 1, 2, 3], per=3, gain=0.55)
    say(piano(hz("D3"), 3, 0.2), V["d2"] + 3.2, 1.0, wet=0.5)
    for i in range(3):
        say(thud(88 - 8 * i, 0.5, 0.5), V["d3"] + 2.5 + i * 0.55, 0.6, wet=0.3), say(wrong(0.25), V["d3"] + 2.5 + i * 0.55, 0.3)
    # The check.
    scene(68.0, 74.7, [gm, bb], 0.75, [0, None, 2, None], per=5, gain=0.5, bright=560)
    say(wrong(0.5), V["e1"] + 3.72, 0.45, wet=0.2)
    for i in range(9):
        say(tick(rng.uniform(900, 3500), 0.08), V["e1"] + 2.9 + i * 0.04, 0.14, pan=rng.uniform(-0.7, 0.7), wet=0.3)
    for i in range(18):
        ok = i < 13
        say(glass(hz("D4"), 0.6) if ok else tick(480, 0.09), V["e1"] + 4.05 + i * 0.045, 0.22 if ok else 0.5, pan=-0.6 + i * 0.06)
        say(glass(hz(ladder[i // 2]), 1.0), V["e2"] + 1.05 + i * 0.045, 0.34, pan=-0.6 + i * 0.06, wet=0.4)
    scene(74.8, 83.7, [f, c, dm], 0.74, [0, 1, 2, 3], per=4, gain=0.5)
    for i, ok in enumerate((1, 1, 0)):
        at = V["e3"] + 1.24 + i * 0.21
        say(glass(hz("A4") * (1 + 0.12 * i), 0.8) if ok else wrong(0.6), at, 0.5 if ok else 0.9, wet=0.3)
    say(thud(60, 0.8, 0.6), V["e3"] + 2.4, 0.85, wet=0.3)
    for i, n in enumerate("A4 B4 C5 D5 E5 F5 A5".split()):
        say(glass(hz(n), 1.0), V["e3"] + 3.99 + i * 0.21, 0.5, pan=-0.5 + i * 0.16, wet=0.4)
    # The memory. The tanpura of film 1 comes back with the words of the reader.
    scene(84.8, 90.9, [dm, bb], 0.76, [0, None, 1, None, 2, None], per=4, gain=0.5)
    for at in (3.0, 4.0, 4.75):
        say(tick(1500, 0.08), V["f1"] + at, 0.6, wet=0.3), say(glass(hz("A4") * (1 + (at - 3) * 0.1), 1.0), V["f1"] + at, 0.5, wet=0.4)
    say(drop(500), V["f1"] + 5.4, 0.6, wet=0.5)
    for i, n in enumerate(("A2", "D3", "D3", "D2")):
        put(tanpura(hz(n)), V["f2"] + 0.6 + i * 0.7, 1.0, pan=-0.3 + 0.2 * i, wet=0.35)
    scene(91.2, 99.2, [f, bb, c], 0.8, [0, 1, 2, 3, 2, 1], per=4, gain=0.55)
    for at in (0.35, 0.95, 1.55):
        say(tick(1000, 0.07), V["f3"] + at, 0.8, wet=0.25)
    say(sweep(0.9, 900, 260, 0.4), V["f3"] + 1.8, 0.35)
    # The proof.
    scene(100.4, 104.9, [gm], 0.5, [0, 1, 2, 1], per=9, gain=0.45, bright=600)
    for i in range(15):
        say(thud(120, 0.3, 0.9), V["g1"] + 1.2 + i * 0.105, 0.42, pan=-0.6 + i * 0.08, wet=0.2)
    say(glass(hz("A5")), V["g1"] + 2.75, 0.8, wet=0.6), say(glass(hz("D6")), V["g1"] + 2.85, 0.6, wet=0.6)
    scene(104.9, 116.6, [bb, gm, dm, f], 0.78, [0, None, 2, None], per=4, gain=0.5)
    say(riser(1.7, 87) * 0.9, V["g2"] + 0.9, 0.6), say(thud(52, 1.0, 0.3), V["g2"] + 2.6, 0.7, wet=0.3), say(tick(1500, 0.1), V["g2"] + 3.6, 0.8, wet=0.3)
    say(piano(hz("D3"), 3, 0.2), V["g2"] + 4.7, 0.8, wet=0.5)
    # Up. The third becomes major.
    say(riser(1.9, 98), 116.6, 0.9), say(sweep(2.3, 160, 2600, 0.75), 116.5, 0.75)
    scene(118.6, 123.3, [G, D, A], 0.78, [0, 1, 2, 3, 2, 1], per=2, gain=0.75)
    for i in range(4):
        say(glass(hz("D5 E5 F#5 A5".split()[i])), V["h1"] + 1.1 + i * 0.55, 0.55, wet=0.5)
    say(thud(46, 1.4, 0.2), 123.35, 0.9, wet=0.4), scene(123.35, 126.0, [BM], 0.88, [0, 2, 1, 3], gain=0.7)
    say(thud(52, 1.1, 0.7), V["h2"] + 1.2, 0.9, wet=0.3)
    scene(126.0, 128.2, [G], 0.73, [0, 1, 2, 3], gain=0.8)
    say(riser(1.8, 98), 127.7, 0.9), say(sweep(2.0, 200, 3000, 0.75), 127.6, 0.6)
    end(129.55)


film_one() if FILM == "one" else film_two()

# ---- The voice ----
def level(x, target):
    loud = x[np.abs(x) > 0.02 * np.abs(x).max()]
    return x * target / np.sqrt(np.mean(loud**2))


speech = np.zeros(len(bus["music"]))
for name, at in V.items():
    path = ANSWER if name == "answer" else VO / f"{FILM}-{name}.wav"
    x, sr = sf.read(path)
    x = x.mean(1) if x.ndim > 1 else x
    x = resample_poly(x, SR // 24000, sr // 24000) if sr >= 24000 else resample_poly(x, SR, sr)
    x = filt(x, 75, "high")
    x = level(x, 0.13)
    x = np.tanh(x * 1.7) / 1.7 * 1.12  # Soft limit of the peaks.
    x = x + 0.22 * filt(x, [2500, 7000], "band")
    x = fades(x, 0.004, 0.03)
    put(x, at, 1.0, to="voice", wet=0.07 if name != "answer" else 0.12)
    i = int(at * SR)
    speech[i : i + len(x)] = 1

# The music goes down before each sentence and comes up slowly after it.
k = int(0.14 * SR)
near = np.convolve(speech, np.ones(2 * k) / (2 * k), "same")
near = np.minimum(1, near * 2)
duck = np.empty(len(near))
state, up = 0.0, np.exp(-1 / (0.45 * SR))
for i, s in enumerate(near.tolist()):
    state = s if s > state else s + (state - s) * up
    duck[i] = state

t = tt(3.4)
room = filt(rng.normal(size=(len(t), 2)) * np.exp(-t * (2.3 if FILM == "one" else 1.8))[:, None], 4200) * np.minimum(1, t / 0.012)[:, None]
room = filt(room / np.sqrt((room**2).sum(0)), 160, "high")
wet = np.stack([fftconvolve(bus["wet"][:, c], room[:, c])[: len(duck)] for c in (0, 1)], 1)

music = bus["music"] * (1 - 0.62 * duck)[:, None]
fx = bus["fx"] * (1 - 0.42 * duck)[:, None]
MUSIC, FX = (0.92, 0.56) if FILM == "one" else (0.78, 0.44)
rest = MUSIC * music + FX * fx + 0.42 * wet * (1 - 0.5 * duck)[:, None]
raw = fades((rest + 1.55 * bus["voice"])[:N], 0.004, 0.7)


def limit(x):
    """A limiter that looks 5 ms ahead."""
    need = np.minimum(1, 0.8 / np.maximum(maximum_filter1d(np.abs(x).max(1), 960), 1e-9))
    return x * uniform_filter1d(need, 480)[:, None], 20 * np.log10(need.min())


def loudness(path):
    log = subprocess.run(["ffmpeg", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
    end = log[log.rindex("Summary") :]
    return [float(re.search(k + r":\s+(-?[\d.]+)", end)[1]) for k in ("I", "LRA", "Peak")]


gain = 1.0
for _ in range(3):  # The usual level for video on the web is -14 LUFS.
    mix, most = limit(raw * gain)
    sf.write(OUT, mix, SR, subtype="PCM_24")
    now = loudness(OUT)
    if abs(now[0] + 14) < 0.2:
        break
    gain *= 10 ** ((-14 - now[0]) / 20)


def db(x):
    return 20 * np.log10(np.sqrt(np.mean(x**2)) + 1e-9)


talk, none = speech[:N] > 0, duck[:N] < 0.05
print(f"{FILM}: {now[0]} LUFS, range {now[1]} LU, peak {now[2]} dBFS, limiter at most {most:.1f} dB. "
      f"Voice {db(1.55 * bus['voice'][:N][talk]):.1f} dB, the rest under it {db(rest[:N][talk]):.1f} dB, alone {db(rest[:N][none]):.1f} dB")
