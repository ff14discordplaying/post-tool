"""BGM を自分で合成する(著作権の問題が出ないように、既存の曲は使わない)。
使い方: python tools\\make_bgm.py   -> assets\\bgm\\calm.mp3, wonder.mp3
ループしても切れ目が出ないよう、音の余韻を頭にまわしこんでいる。"""
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

SR = 44100
OUT = Path(__file__).resolve().parent.parent / "assets" / "bgm"
NOTE = {n: i for i, n in enumerate(["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"])}


def hz(name: str, octave: int) -> float:
    return 440.0 * 2 ** ((NOTE[name] - 9 + 12 * (octave - 4)) / 12)


def add(buf: np.ndarray, start: float, sig: np.ndarray) -> None:
    """buf の start 秒から sig を足す。はみ出した分は頭にまわす(ループ用)。"""
    i = int(start * SR)
    idx = (np.arange(len(sig)) + i) % len(buf)
    np.add.at(buf, idx, sig)


def pad(freq: float, dur: float, att: float = 1.8, rel: float = 2.5) -> np.ndarray:
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    env = np.minimum(1, t / att) * np.where(t < dur, 1.0, np.exp(-(t - dur) * 3.0 / rel))
    s = sum(np.sin(2 * np.pi * freq * d * t + ph) * a
            for d, a, ph in [(1.0, 1.0, 0), (1.003, 0.6, 1.3), (0.997, 0.6, 2.1), (2.0, 0.25, 0.5)])
    return s * env * 0.09


def pluck(freq: float, vel: float, dur: float = 2.2) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    env = np.minimum(1, t / 0.008) * np.exp(-t * 2.6)
    s = np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(2 * np.pi * freq * 2 * t) * np.exp(-t * 4)
    return s * env * vel * 0.16


def echo(x: np.ndarray, delay: float, fb: float, mix: float) -> np.ndarray:
    d = int(delay * SR)
    y = x.copy()
    for k in range(1, 5):
        y += np.roll(x, d * k) * (fb ** k) * mix
    return y


def build(chords: list, arp: list, bpm: float, bars_per_chord: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    beat = 60.0 / bpm
    chord_len = beat * 4 * bars_per_chord
    total = chord_len * len(chords)
    buf = np.zeros(int(total * SR))
    for ci, ch in enumerate(chords):
        t0 = ci * chord_len
        for note, octv in ch:
            add(buf, t0, pad(hz(note, octv), chord_len))
        steps = int(chord_len / (beat / 2))
        for k in range(steps):
            if rng.random() < 0.22:      # 少し間をあける
                continue
            note, octv = arp[ci][k % len(arp[ci])]
            add(buf, t0 + k * beat / 2, pluck(hz(note, octv), 0.55 + 0.45 * rng.random()))
    buf = echo(buf, beat * 0.75, 0.45, 0.5)
    buf -= np.mean(buf)
    buf /= np.max(np.abs(buf)) + 1e-9
    rms = np.sqrt(np.mean(buf ** 2))
    return buf * (0.10 / rms) * 0.5 if rms > 0 else buf   # 実効値 約 -26dBFS


def save(x: np.ndarray, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    wav = OUT / f"{name}.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    ff = shutil.which("ffmpeg")
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "128k", str(OUT / f"{name}.mp3")], check=True)
    wav.unlink()


def main() -> None:
    # 落ち着いた曲(名言): Am - F - C - G
    calm = build(
        chords=[[("A", 3), ("C", 4), ("E", 4)], [("F", 3), ("A", 3), ("C", 4)],
                [("C", 3), ("E", 4), ("G", 4)], [("G", 3), ("B", 3), ("D", 4)]],
        arp=[[("A", 4), ("C", 5), ("E", 5), ("C", 5)], [("F", 4), ("A", 4), ("C", 5), ("A", 4)],
             [("E", 4), ("G", 4), ("C", 5), ("G", 4)], [("D", 4), ("G", 4), ("B", 4), ("G", 4)]],
        bpm=66, bars_per_chord=2, seed=1)
    save(calm, "calm")
    # 少し明るい曲(発見): C - G - Am - F
    wonder = build(
        chords=[[("C", 3), ("E", 4), ("G", 4)], [("G", 3), ("B", 3), ("D", 4)],
                [("A", 3), ("C", 4), ("E", 4)], [("F", 3), ("A", 3), ("C", 4)]],
        arp=[[("C", 5), ("E", 5), ("G", 5), ("E", 5)], [("B", 4), ("D", 5), ("G", 5), ("D", 5)],
             [("A", 4), ("C", 5), ("E", 5), ("C", 5)], [("A", 4), ("C", 5), ("F", 5), ("C", 5)]],
        bpm=84, bars_per_chord=2, seed=2)
    save(wonder, "wonder")


if __name__ == "__main__":
    main()
