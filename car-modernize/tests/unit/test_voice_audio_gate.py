from __future__ import annotations

import array
import wave
from pathlib import Path

from services.voiced.audio_gate import detect_speech_rms, load_wav_pcm16_mono, rms_energy


def test_rms_energy_zero_for_silence() -> None:
    assert rms_energy([]) == 0.0
    assert rms_energy([0, 0, 0]) == 0.0


def test_detect_speech_rms_with_synthetic_signal() -> None:
    sample_rate = 16000
    frame_size = int(sample_rate * 30 / 1000)

    silent = [0] * (frame_size * 10)
    assert detect_speech_rms(silent, sample_rate_hz=sample_rate, threshold_rms=100.0) is False

    voiced = [2000] * (frame_size * 5)
    assert detect_speech_rms(voiced, sample_rate_hz=sample_rate, threshold_rms=100.0) is True


def test_load_wav_pcm16_mono_reads_samples(tmp_path: Path) -> None:
    wav_path = tmp_path / "sample.wav"
    samples = array.array("h", [1000, -1000, 500, -500])
    with wave.open(str(wav_path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(16000)
        wav_file.writeframes(samples.tobytes())

    sample_rate, loaded = load_wav_pcm16_mono(wav_path)
    assert sample_rate == 16000
    assert loaded == [1000, -1000, 500, -500]
