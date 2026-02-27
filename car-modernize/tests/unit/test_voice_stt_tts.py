from __future__ import annotations

from pathlib import Path

from services.voiced.stt_tts import (
    build_spoken_response,
    resolve_ptt_utterance,
    synthesize_response,
)


def test_resolve_ptt_utterance_prefers_explicit_utterance() -> None:
    utterance, meta = resolve_ptt_utterance(
        payload={"utterance": "open lighting"},
        config={"stt_backend": "mock"},
    )
    assert utterance == "open lighting"
    assert meta["stt_backend"] == "request"


def test_resolve_ptt_utterance_reads_sidecar(tmp_path: Path) -> None:
    wav_path = tmp_path / "ptt.wav"
    wav_path.write_bytes(b"")
    sidecar = wav_path.with_suffix(".txt")
    sidecar.write_text("set lights to blue at 20 percent", encoding="utf-8")

    utterance, meta = resolve_ptt_utterance(
        payload={"wav_path": str(wav_path)},
        config={"stt_backend": "mock"},
    )
    assert utterance == "set lights to blue at 20 percent"
    assert meta["stt_source"] == "sidecar"


def test_build_spoken_response_for_known_intents() -> None:
    assert "opening home" in build_spoken_response(
        {"ok": True, "intent_name": "ui.navigate", "page": "home"}
    ).lower()
    assert "trip started" in build_spoken_response(
        {"ok": True, "intent_name": "trip.start"}
    ).lower()


def test_synthesize_response_mock_backend() -> None:
    result = synthesize_response("Lighting updated", config={"tts_backend": "mock"})
    assert result["tts_ok"] is True
    assert result["tts_backend"] == "mock"
