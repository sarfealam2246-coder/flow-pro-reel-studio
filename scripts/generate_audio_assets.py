import math
import struct
import wave
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SFX_DIR = ROOT / "assets" / "sfx"
MUSIC_DIR = ROOT / "assets" / "music"
SFX_DIR.mkdir(parents=True, exist_ok=True)
MUSIC_DIR.mkdir(parents=True, exist_ok=True)

SR = 44100


def write_wav(path: Path, samples: np.ndarray):
    clipped = np.clip(samples, -0.95, 0.95)
    pcm = (clipped * 32767.0).astype(np.int16)
    with wave.open(str(path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def gen_whoosh(path: Path, dur: float = 0.65):
    t = np.linspace(0, dur, int(SR * dur), False)
    noise = np.random.normal(0, 1, len(t))
    env = np.sin(np.pi * t / dur) ** 2
    # Simple sweeping low-pass effect via modulation
    sweep = np.sin(2 * np.pi * (180 + 900 * (t / dur)) * t) * 0.25
    sig = (noise * 0.45 + sweep) * env
    write_wav(path, sig)


def gen_boom(path: Path, dur: float = 1.1):
    t = np.linspace(0, dur, int(SR * dur), False)
    freq = 120 * np.exp(-4.5 * t) + 38
    phase = 2 * np.pi * np.cumsum(freq) / SR
    env = np.exp(-3.2 * t)
    sub = np.sin(phase) * env
    click = np.random.normal(0, 0.3, len(t)) * np.exp(-40 * t)
    write_wav(path, (sub * 0.85 + click))


def gen_riser(path: Path, dur: float = 1.6):
    t = np.linspace(0, dur, int(SR * dur), False)
    freq = 140 + 750 * (t / dur) ** 2
    phase = 2 * np.pi * np.cumsum(freq) / SR
    env = (t / dur) ** 1.6
    sig = (0.6 * np.sin(phase) + 0.25 * np.random.normal(0, 1, len(t))) * env
    write_wav(path, sig)


def gen_pop(path: Path, dur: float = 0.22):
    t = np.linspace(0, dur, int(SR * dur), False)
    freq = 480 + 520 * np.exp(-25 * t)
    phase = 2 * np.pi * np.cumsum(freq) / SR
    env = np.exp(-18 * t)
    write_wav(path, np.sin(phase) * env * 0.8)


def gen_suspense_hit(path: Path, dur: float = 1.4):
    t = np.linspace(0, dur, int(SR * dur), False)
    f1 = np.sin(2 * np.pi * 110 * t)
    f2 = np.sin(2 * np.pi * 116.5 * t)  # dissonant beating
    f3 = np.sin(2 * np.pi * 233 * t) * 0.4
    env = np.exp(-2.2 * t)
    write_wav(path, (f1 + f2 + f3) * 0.35 * env)


def gen_comedy_boing(path: Path, dur: float = 0.55):
    t = np.linspace(0, dur, int(SR * dur), False)
    wobble = 320 + 180 * np.sin(2 * np.pi * 14 * t) * np.exp(-3 * t) + 200 * (t / dur)
    phase = 2 * np.pi * np.cumsum(wobble) / SR
    env = np.exp(-4.0 * t)
    write_wav(path, np.sin(phase) * env * 0.75)


def gen_sparkle(path: Path, dur: float = 0.8):
    t = np.linspace(0, dur, int(SR * dur), False)
    sig = np.zeros_like(t)
    for i, f in enumerate([880, 1108, 1318, 1760]):
        start = int(i * 0.08 * SR)
        if start < len(t):
            sub_t = t[start:] - t[start]
            sig[start:] += np.sin(2 * np.pi * f * sub_t) * np.exp(-6 * sub_t) * 0.35
    write_wav(path, sig)


def gen_music_loop(path: Path, mood: str, dur: float = 16.0):
    t = np.linspace(0, dur, int(SR * dur), False)
    if mood == "suspense":
        bass = np.sin(2 * np.pi * 55 * t) * 0.35
        pulse = (0.5 + 0.5 * np.sin(2 * np.pi * 2.0 * t)) * np.sin(2 * np.pi * 110 * t) * 0.25
        pad = np.sin(2 * np.pi * 164.8 * t) * 0.12 + np.sin(2 * np.pi * 174.6 * t) * 0.10
        sig = bass + pulse + pad
    elif mood == "comedy":
        notes = [261.6, 329.6, 392.0, 329.6, 293.7, 349.2, 440.0, 392.0]
        sig = np.zeros_like(t)
        step = 0.25
        for i in range(int(dur / step)):
            f = notes[i % len(notes)]
            s = int(i * step * SR)
            e = min(len(t), int((i + 1) * step * SR))
            lt = np.linspace(0, (e - s) / SR, e - s, False)
            sig[s:e] = np.sin(2 * np.pi * f * lt) * np.exp(-8 * lt) * 0.45
    elif mood == "emotional":
        chords = [(220, 261.6, 329.6), (174.6, 220, 261.6), (196, 246.9, 293.7), (164.8, 196, 246.9)]
        sig = np.zeros_like(t)
        seg = 4.0
        for i in range(int(dur / seg)):
            c = chords[i % len(chords)]
            s = int(i * seg * SR)
            e = min(len(t), int((i + 1) * seg * SR))
            lt = np.linspace(0, (e - s) / SR, e - s, False)
            env = np.sin(np.pi * lt / seg) ** 0.5
            sig[s:e] = sum(np.sin(2 * np.pi * f * lt) for f in c) * 0.18 * env
    else:  # energetic
        notes = [220, 261.6, 329.6, 440, 392, 329.6, 293.7, 329.6]
        sig = np.zeros_like(t)
        step = 0.2
        for i in range(int(dur / step)):
            f = notes[i % len(notes)]
            s = int(i * step * SR)
            e = min(len(t), int((i + 1) * step * SR))
            lt = np.linspace(0, (e - s) / SR, e - s, False)
            kick = np.sin(2 * np.pi * (90 * np.exp(-15 * lt) + 45) * lt) * np.exp(-10 * lt) if i % 2 == 0 else 0
            sig[s:e] = (np.sin(2 * np.pi * f * lt) * np.exp(-6 * lt) * 0.35) + (kick * 0.4)
    write_wav(path, sig)


if __name__ == "__main__":
    np.random.seed(42)
    gen_whoosh(SFX_DIR / "whoosh.wav")
    gen_boom(SFX_DIR / "boom.wav")
    gen_riser(SFX_DIR / "riser.wav")
    gen_pop(SFX_DIR / "pop.wav")
    gen_suspense_hit(SFX_DIR / "suspense_hit.wav")
    gen_comedy_boing(SFX_DIR / "comedy_boing.wav")
    gen_sparkle(SFX_DIR / "sparkle.wav")
    for m in ["suspense", "comedy", "emotional", "energetic"]:
        gen_music_loop(MUSIC_DIR / f"{m}.wav", m)
    print("AUDIO_ASSETS_GENERATED_OK")
