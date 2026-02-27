from __future__ import annotations

import array
import math
import wave
from collections.abc import Sequence
from pathlib import Path


def load_wav_pcm16_mono(path: Path) -> tuple[int, list[int]]:
    with wave.open(str(path), "rb") as wav_file:
        channels = wav_file.getnchannels()
        sample_width = wav_file.getsampwidth()
        sample_rate = wav_file.getframerate()
        frames = wav_file.readframes(wav_file.getnframes())

    if channels != 1:
        raise ValueError("wav must be mono")
    if sample_width != 2:
        raise ValueError("wav must be 16-bit PCM")

    samples = array.array("h")
    samples.frombytes(frames)
    return sample_rate, list(samples)


def rms_energy(samples: Sequence[int]) -> float:
    if not samples:
        return 0.0
    total = 0.0
    for sample in samples:
        value = float(sample)
        total += value * value
    return math.sqrt(total / len(samples))


def detect_speech_rms(
    samples: Sequence[int],
    sample_rate_hz: int,
    frame_ms: int = 30,
    threshold_rms: float = 500.0,
    min_voiced_frames: int = 3,
) -> bool:
    if sample_rate_hz <= 0 or frame_ms <= 0:
        return False

    frame_size = int(sample_rate_hz * frame_ms / 1000)
    if frame_size <= 0:
        return False

    voiced_frames = 0
    for start in range(0, len(samples), frame_size):
        frame = samples[start : start + frame_size]
        if not frame:
            continue
        if rms_energy(frame) >= threshold_rms:
            voiced_frames += 1
            if voiced_frames >= min_voiced_frames:
                return True

    return False
