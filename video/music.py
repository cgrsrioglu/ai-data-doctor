"""Composes the background music from sine waves, so no licensed recording is used."""

import wave
from pathlib import Path

import numpy as np

RATE, BEAT = 44100, 60 / 92
CHORDS = [(57, 60, 64, 67), (53, 57, 60, 64), (48, 55, 60, 64), (55, 59, 62, 67)]  # Am7, Fmaj7, C, G


def tone(note: float, seconds: float, attack: float, decay: float, brightness: float) -> np.ndarray:
    t = np.arange(int(seconds * RATE)) / RATE
    frequency = 440 * 2 ** ((note - 69) / 12)
    sound = sum(brightness**n / (n + 1) * np.sin(2 * np.pi * frequency * (n + 1) * t) for n in range(5))
    return sound * np.minimum(1, t / attack) * np.exp(-t / decay) * np.minimum(1, (seconds - t) / 0.05)


def compose(path: Path, seconds: float) -> None:
    out = np.zeros((int(seconds * RATE) + RATE * 8, 2))

    def add(sound: np.ndarray, at: float, volume: float, pan: float = 0.5) -> None:
        start = int(at * RATE)
        end = min(start + len(sound), len(out))
        if end > start:
            out[start:end] += volume * sound[: end - start, None] * np.array([1 - pan, pan]) * 2

    noise = np.random.default_rng(7)
    bar = 4 * BEAT
    for number in range(int(seconds / bar) + 1):
        at, chord = number * bar, CHORDS[number % 4]
        for i, note in enumerate(chord):
            add(tone(note, bar + 0.6, 0.5, 6, 0.25), at, 0.07, 0.3 + 0.13 * i)
        for step in range(2):
            add(tone(chord[0] - 12, 2 * BEAT, 0.02, 0.9, 0.35), at + step * 2 * BEAT, 0.2)
        if number >= 2:
            for step in range(8):
                note = chord[(0, 2, 1, 3, 2, 3, 1, 2)[step]] + 12
                pluck = tone(note, 1.2, 0.005, 0.28, 0.45)
                for echo in range(3):
                    add(
                        pluck,
                        at + step * BEAT / 2 + echo * 0.75 * BEAT,
                        0.1 * 0.4**echo,
                        0.35 + 0.3 * ((step + echo) % 2),
                    )
        if number >= 4:
            t = np.arange(int(0.25 * RATE)) / RATE
            kick = np.sin(2 * np.pi * (48 * t + 5 * (1 - np.exp(-t * 30)))) * np.exp(-t * 16)
            hat = np.diff(noise.normal(size=int(0.05 * RATE) + 1)) * np.exp(-np.arange(int(0.05 * RATE)) / RATE * 90)
            for beat in range(4):
                add(kick, at + beat * BEAT, 0.28 if beat % 2 == 0 else 0.14)
                add(hat, at + (beat + 0.5) * BEAT, 0.025, 0.6)
    out = out[: int(seconds * RATE)]
    out *= np.minimum(1, np.arange(len(out))[::-1] / (3 * RATE))[:, None]
    out *= 0.7 / np.abs(out).max()
    with wave.open(str(path), "wb") as f:
        f.setnchannels(2), f.setsampwidth(2), f.setframerate(RATE)
        f.writeframes((out * 32767).astype("<i2").tobytes())
