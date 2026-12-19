"""Make AI voices, songs and music for an episode, on this PC, for free.

tools/voice/env/Scripts/python tools/ai_voices.py 1           everything
tools/voice/env/Scripts/python tools/ai_voices.py 1 --shot 5  one shot

Writes to media/aivoices. Your own recordings in media/voices or media/songs always win.
Voice model: Kokoro-82M (Apache 2.0). The tunes are original and live in songs.json.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pyworld
import soundfile as sf
from kokoro_onnx import Kokoro

from build_episode import load

ROOT = Path(__file__).resolve().parent.parent
SR = 24000
# voice mix, speed, pitch
CAST = {
    "DADI": ({"hf_beta": 0.6, "bf_emma": 0.4}, 0.84, 0.95),
    "TARA": ({"af_heart": 0.6, "hf_alpha": 0.4}, 0.94, 1.18),
    "VEER": ({"af_bella": 0.5, "hf_alpha": 0.5}, 0.92, 1.33),
    "DASHARATH": ({"hm_omega": 0.6, "bm_george": 0.4}, 0.86, 0.97),
    "VASISHTHA": ({"hm_psi": 0.5, "bm_lewis": 0.5}, 0.82, 0.91),
    "DIVINE BEING": ({"bm_george": 0.7, "hm_omega": 0.3}, 0.82, 0.93),
    "VISHNU": ({"hm_psi": 0.6, "bm_fable": 0.4}, 0.80, 0.95),
    "KAUSALYA": ({"hf_alpha": 0.5, "bf_isabella": 0.5}, 0.84, 1.0),
}
# How names are said. Anything not listed is read as ordinary English.
SAY = {
    "Sitaram": "sˌiːtɑːɾˈɑːm", "Ayodhya": "əjˈoːdjɑː", "A-yodh-ya": "ə jˈoːd jɑː", "Dasharath": "dˈʌʃəɾət",
    "Kausalya": "kˈɔːʃəljɑː", "Sumitra": "sʊmˈɪtɾɑː", "Kaikeyi": "kˈɛːkeːiː", "Vasishtha": "vəsˈɪʃtə",
    "Rishyashringa": "ɹˌɪʃjəʃɾˈɪŋɡə", "Sarayu": "sˈʌɾəjuː", "Kosala": "kˈoːsələ", "Ravan": "ɾˈɑːvən",
    "Vishnu": "vˈɪʃnuː", "Bhagwan": "bˈʌɡvɑːn", "Lakshman": "lˈʌkʃmən", "Shri": "ʃɾˈiː", "Ram": "ɾˈɑːm",
    "Navami": "nˈʌvəmiː", "Chaitra": "tʃˈɛːtɾə", "Itihas": "ˌɪtiːhˈɑːs", "Iti... haas": "ˈɪtiː, hˈɑːs",
    "Guruji": "ɡˈʊɾuːdʒiː", "Guru": "ɡˈʊɾuː", "yajna": "jˈʌɡjə", "payasam": "pˈɑːjəsəm", "kheer": "kˈiːɾ",
    "veena": "vˈiːnɑː", "mridanga": "mɾɪdˈʌŋɡə", "Dadi": "dˈɑːdiː", "diya": "dˈiːjɑː", "Amma": "ˈʌmmɑː",
    "devas": "dˈeːvəz", "Veer": "vˈiːɾ", "Tara": "tˈɑːɾɑː", "ji": "dʒˈiː", "Om": "ˈoːm",
}
NAMES = re.compile(r"(?<![\w])(" + "|".join(sorted(map(re.escape, SAY), key=len, reverse=True)) + r")(?![\w])", re.I)
LOWER = {k.lower(): v for k, v in SAY.items()}


def phonemes(text):
    out = ""
    for i, piece in enumerate(NAMES.split(text)):
        if not piece.strip():
            continue
        said = LOWER[piece.lower()] if i % 2 else piece if not re.search(r"\w", piece) else \
            KOKORO.tokenizer.phonemize(piece, "en-us")
        out += ("" if not out or re.match(r"\s*[.,!?:;]", said) else " ") + said.strip()
    return out


def trim(x, level=0.01):
    loud = np.flatnonzero(np.abs(x) > level * max(np.abs(x).max(), 1e-6))
    return x[max(loud[0] - 240, 0):loud[-1] + 480] if len(loud) else x


def raw(ipa, mix, speed):
    style = sum(KOKORO.get_voice_style(v) * w for v, w in mix.items())
    x, rate = KOKORO.create(ipa, voice=style, speed=speed, is_phonemes=True)
    assert rate == SR
    return trim(np.asarray(x, dtype=np.float64).ravel())


def repitch(x, factor):
    if factor == 1:
        return x
    done = subprocess.run([FFMPEG, "-loglevel", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                           "-af", f"rubberband=pitch={factor}", "-f", "f32le", "-"],
                          input=x.astype(np.float32).tobytes(), capture_output=True, check=True)
    return np.frombuffer(done.stdout, np.float32).astype(np.float64)


def speak(who, text):
    mix, speed, pitch = CAST[who]
    return repitch(raw(phonemes(text), mix, speed), pitch)


def layer(parts):
    out = np.zeros(max(len(p) for p in parts))
    for p in parts:
        out[:len(p)] += p
    return out


def hz(note):
    return 440 * 2 ** ((note - 69) / 12)


def sing_word(ipa, notes, beat, mix, size):
    """Sing one word on its notes. size > 1 makes a smaller, younger voice."""
    x = raw(ipa, mix, 0.8)
    f0, t = pyworld.harvest(x, SR, f0_floor=70, f0_ceil=600)
    sp, ap = pyworld.cheaptrick(x, f0, t, SR), pyworld.d4c(x, f0, t, SR)
    frames = [max(int(b * beat / 0.005), 8) for _, b in notes]
    frames[-1] -= 8  # a small breath before the next word
    total, n, edge = sum(frames), len(f0), 10
    if total > 2 * edge and n > 2 * edge:  # keep first and last sounds crisp, stretch the middle
        pos = np.concatenate([np.arange(edge), np.linspace(edge, n - edge, total - 2 * edge), np.arange(n - edge, n)])
    else:
        pos = np.linspace(0, n - 1, total)
    pos = np.clip(pos.round().astype(int), 0, n - 1)
    pitch = np.concatenate([np.full(k, float(note)) for (note, _), k in zip(notes, frames)])
    glide = np.ones(10) / 10
    pitch = np.convolve(np.pad(pitch, (5, 4), mode="edge"), glide, mode="valid")
    secs = np.arange(total) * 0.005
    pitch = pitch + 0.18 * np.sin(2 * np.pi * 5.2 * secs) * np.clip((secs - 0.35) / 0.4, 0, 1)
    tune = np.where(f0[pos] > 0, hz(pitch), 0.0)
    bins = np.arange(sp.shape[1])
    sp2, ap2 = (np.ascontiguousarray(np.array([np.interp(bins / size, bins, row) for row in m[pos]])) for m in (sp, ap))
    y = pyworld.synthesize(tune, sp2, ap2, SR)
    fade = np.linspace(0, 1, 120)
    y[:120] *= fade
    y[-480:] *= np.linspace(1, 0, 480)
    return y


def add(track, x, at, gain=1.0):
    i = int(at * SR)
    x = x[:max(len(track) - i, 0)]
    track[i:i + len(x)] += x * gain


def flute(note, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    bend = 0.004 * np.sin(2 * np.pi * 5 * t) * np.clip((t - 0.25) / 0.4, 0, 1)
    phase = 2 * np.pi * np.cumsum(hz(note) * (1 + bend)) / SR
    x = np.sin(phase) + 0.28 * np.sin(2 * phase) + 0.1 * np.sin(3 * phase)
    x += 0.03 * RNG.standard_normal(n)
    return x * np.clip(t / 0.07, 0, 1) * np.clip((dur - t) / 0.12, 0, 1) * 0.3


def pluck(note, dur=3.5):
    t = np.arange(int(dur * SR)) / SR
    return sum(np.sin(2 * np.pi * hz(note) * k * t) * np.exp(-t * (0.7 + 0.35 * k)) / k ** 0.9
               for k in range(1, 12)) * 0.16 * np.clip(t / 0.004, 0, 1)


def drum(low=True):
    t = np.arange(int(0.35 * SR)) / SR
    if low:
        return np.sin(2 * np.pi * (85 * t + 9 * (1 - np.exp(-t * 25)) / 25 * 10)) * np.exp(-t * 13) * 0.7
    return np.sin(2 * np.pi * 330 * t) * np.exp(-t * 32) * 0.35 + RNG.standard_normal(len(t)) * np.exp(-t * 90) * 0.08


def chime(base=2100, dur=1.2, gain=0.07):
    t = np.arange(int(dur * SR)) / SR
    return sum(np.sin(2 * np.pi * base * r * t) * np.exp(-t * d) for r, d in ((1, 4), (1.52, 5), (2.76, 7))) * gain


def room(x, amount=0.16):
    t = np.arange(int(0.9 * SR)) / SR
    tail = RNG.standard_normal(len(t)) * np.exp(-t * 6)
    tail /= np.sqrt((tail ** 2).sum())
    size = len(x) + len(tail) - 1
    wet = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(tail, size), size)[:len(x)]
    return x + amount * wet


def save(path, x, peak=0.85):
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, (x / max(np.abs(x).max(), 1e-6) * peak).astype(np.float32), SR)


def song(tune):
    """Children's voices, flute, tanpura, dholak and manjira."""
    beat, intro = 60 / tune["bpm"], tune["intro"]
    beats = intro + sum(b for line in tune["lines"] for _, notes in line for _, b in notes)
    dur = beats * beat + 0.8
    voices, band = np.zeros(int(dur * SR)), np.zeros(int(dur * SR))
    for note, at, length in ((69, 0, 1), (71, 1, 1), (69, 2, 0.5), (66, 2.5, 0.5), (64, 3, 1)):
        if at < intro:
            add(band, flute(note + 12, length * beat), at * beat, 0.5)
    singers = [({"af_heart": 0.6, "hf_alpha": 0.4}, 1.14, 0.000), ({"af_bella": 0.5, "hf_alpha": 0.5}, 1.22, 0.018)]
    cache, at = {}, intro * beat
    for line in tune["lines"]:
        for word, notes in line:
            for s, (mix, size, late) in enumerate(singers):
                key = (word, json.dumps(notes), s)
                if key not in cache:
                    cache[key] = sing_word(phonemes(word), notes, beat, mix, size)
                add(voices, cache[key], at + late, 0.75 if s else 1)
            for note, b in notes:
                add(band, flute(note + 12, b * beat), at, 0.16)
                at += b * beat
    for b in range(int(beats)):
        if b % 4 == 0:
            for k, note in enumerate((45, 50, 50, 38)):
                add(band, pluck(note), (b + k) * beat, 0.5)
        if b >= intro:
            add(band, drum(b % 4 in (0, 3)), b * beat, 0.5)
            add(band, drum(False), (b + 0.5) * beat, 0.45)
            if b % 2 == 0:
                add(band, chime(), b * beat, 0.7)
    voices /= np.abs(voices).max()
    band /= np.abs(band).max()
    return room(voices + 0.42 * band)


def background():
    """Ninety-six quiet seconds that loop: tanpura and a slow flute."""
    dur = 96
    x = np.zeros(dur * SR)
    for i in range(0, dur, 4):
        for k, note in enumerate((45, 50, 50, 38)):
            hit = pluck(note, 4)
            idx = (int((i + k) * SR) + np.arange(len(hit))) % len(x)
            x[idx] += hit * 0.6
    phrases = [(66, 69, 71, 69), (74, 71, 69, 66), (64, 66, 69, 66), (64, 62, 64, 66), (69, 71, 74, 71), (69, 66, 64, 62)]
    for i, phrase in enumerate(phrases * 2):
        at = i * 8 + 1
        for note, length in zip(phrase, (1.5, 1, 1, 2.2)):
            add(x, flute(note + 12, length), at, 0.45)
            at += length
    return room(x, 0.3)


def main():
    global KOKORO, FFMPEG, RNG
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser()
    ap.add_argument("number", type=int)
    ap.add_argument("--shot", type=int)
    opt = ap.parse_args()
    RNG = np.random.default_rng(7)
    FFMPEG = str(next((ROOT / "tools" / "ffmpeg").rglob("ffmpeg.exe")))
    KOKORO = Kokoro(str(ROOT / "tools/voice/kokoro-v1.0.onnx"), str(ROOT / "tools/voice/voices-v1.0.bin"))
    _, ep, folder = load(opt.number)
    out, music = folder / "media" / "aivoices", folder / "media" / "music"
    tunes = json.loads((folder / "songs.json").read_text(encoding="utf-8"))
    for n, shot in enumerate(ep["shots"], 1):
        if opt.shot and n != opt.shot:
            continue
        for old in out.glob(f"{n:02d}*.wav"):
            old.unlink()
        if str(n) in tunes["songs"]:
            save(out / f"{n:02d}.wav", song(tunes["songs"][str(n)]))
        else:
            for i, (who, text) in enumerate(shot["lines"]):
                name = re.sub(r"\s*\(.*\)", "", who)
                chant = tunes["chants"].get(f"{n}{chr(97 + i)}")
                if chant:
                    mix, _, _ = CAST[chant["voice"]]
                    x = np.concatenate([sing_word(phonemes(w), notes, chant["beat"], mix, 1.0) for w, notes in chant["words"]])
                    x = room(x, 0.2)
                elif name in CAST:
                    x = speak(name, text)
                elif " AND " in name:
                    x = layer([speak(p, text) for p in name.split(" AND ")])
                else:
                    sys.exit(f"Shot {n}: no voice chosen for {name}. Add one to CAST.")
                save(out / f"{n:02d}{chr(97 + i)}.wav", x)
        print(f"Shot {n} voiced")
    if not opt.shot and not any(p for p in music.glob("*") if p.is_file()):
        save(music / "gentle-courtyard.wav", background())
        print("Background music made")


if __name__ == "__main__":
    main()
