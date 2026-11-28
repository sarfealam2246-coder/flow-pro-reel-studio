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
    peak = np.max(np.abs(samples)) or 1.0
    norm = (samples / peak) * 0.92
    pcm = (np.clip(norm, -0.95, 0.95) * 32767.0).astype(np.int16)
    with wave.open(str(path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def gen_whoosh(path: Path, dur: float = 0.55):
    t = np.linspace(0, dur, int(SR * dur), False)
    noise = np.random.normal(0, 1, len(t))
    env = (np.sin(np.pi * t / dur) ** 1.5)
    sweep = np.sin(2 * np.pi * (220 + 1200 * (t / dur)) * t) * 0.35
    write_wav(path, (noise * 0.6 + sweep) * env)


def gen_boom(path: Path, dur: float = 1.0):
    t = np.linspace(0, dur, int(SR * dur), False)
    freq = 140 * np.exp(-5.0 * t) + 42
    phase = 2 * np.pi * np.cumsum(freq) / SR
    sub = np.sin(phase) * np.exp(-2.8 * t)
    punch = np.random.normal(0, 0.65, len(t)) * np.exp(-28 * t)
    write_wav(path, sub + punch)


def gen_riser(path: Path, dur: float = 1.4):
    t = np.linspace(0, dur, int(SR * dur), False)
    freq = 160 + 900 * (t / dur) ** 2
    phase = 2 * np.pi * np.cumsum(freq) / SR
    env = (t / dur) ** 1.4
    write_wav(path, (0.7 * np.sin(phase) + 0.3 * np.random.normal(0, 1, len(t))) * env)


def gen_pop(path: Path, dur: float = 0.20):
    t = np.linspace(0, dur, int(SR * dur), False)
    freq = 520 + 680 * np.exp(-28 * t)
    phase = 2 * np.pi * np.cumsum(freq) / SR
    write_wav(path, np.sin(phase) * np.exp(-16 * t))


def gen_suspense_hit(path: Path, dur: float = 1.3):
    t = np.linspace(0, dur, int(SR * dur), False)
    sig = (np.sin(2 * np.pi * 98 * t) + np.sin(2 * np.pi * 104 * t) + 0.5 * np.sin(2 * np.pi * 207 * t)) * np.exp(-2.0 * t)
    write_wav(path, sig)


def gen_comedy_boing(path: Path, dur: float = 0.60):
    t = np.linspace(0, dur, int(SR * dur), False)
    wobble = 300 + 240 * np.sin(2 * np.pi * 16 * t) * np.exp(-2.5 * t) + 260 * (t / dur)
    phase = 2 * np.pi * np.cumsum(wobble) / SR
    write_wav(path, np.sin(phase) * np.exp(-3.2 * t))


def gen_sparkle(path: Path, dur: float = 0.75):
    t = np.linspace(0, dur, int(SR * dur), False)
    sig = np.zeros_like(t)
    for i, f in enumerate([880, 1108, 1318, 1760]):
        start = int(i * 0.07 * SR)
        if start < len(t):
            st = t[start:] - t[start]
            sig[start:] += np.sin(2 * np.pi * f * st) * np.exp(-5.5 * st)
    write_wav(path, sig)


def gen_music_loop(path: Path, mood: str, dur: float = 16.0):
    t = np.linspace(0, dur, int(SR * dur), False)
    if mood == "suspense":
        bass = np.sin(2 * np.pi * 55 * t) * 0.45
        pulse = (0.5 + 0.5 * np.sin(2 * np.pi * 2.0 * t)) * np.sin(2 * np.pi * 110 * t) * 0.35
        pad = np.sin(2 * np.pi * 164.8 * t) * 0.18 + np.sin(2 * np.pi * 174.6 * t) * 0.15
        sig = bass + pulse + pad
    elif mood == "comedy":
        notes = [293.7, 349.2, 440.0, 392.0, 349.2, 329.6, 293.7, 440.0]
        sig = np.zeros_like(t)
        step = 0.22
        for i in range(int(dur / step)):
            f = notes[i % len(notes)]
            s = int(i * step * SR)
            e = min(len(t), int((i + 1) * step * SR))
            lt = np.linspace(0, (e - s) / SR, e - s, False)
            dhol = np.sin(2 * np.pi * (135 * np.exp(-18 * lt) + 65) * lt) * np.exp(-11 * lt) if i % 2 == 0 else np.sin(2 * np.pi * 240 * lt) * np.exp(-18 * lt) * 0.3
            mel = (np.sin(2 * np.pi * f * lt) + 0.3 * np.sin(4 * np.pi * f * lt)) * np.exp(-6 * lt) * 0.45
            sig[s:e] = dhol * 0.65 + mel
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
            sig[s:e] = sum(np.sin(2 * np.pi * f * lt) for f in c) * 0.25 * env
    else:
        notes = [220, 261.6, 329.6, 440, 392, 329.6, 293.7, 329.6]
        sig = np.zeros_like(t)
        step = 0.20
        for i in range(int(dur / step)):
            f = notes[i % len(notes)]
            s = int(i * step * SR)
            e = min(len(t), int((i + 1) * step * SR))
            lt = np.linspace(0, (e - s) / SR, e - s, False)
            kick = np.sin(2 * np.pi * (110 * np.exp(-16 * lt) + 50) * lt) * np.exp(-9 * lt) if i % 2 == 0 else 0
            sig[s:e] = (np.sin(2 * np.pi * f * lt) * np.exp(-6 * lt) * 0.45) + (kick * 0.65)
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
    print("AUDIO_ASSETS_V2_OK")
