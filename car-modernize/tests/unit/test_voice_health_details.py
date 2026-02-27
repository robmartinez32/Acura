from __future__ import annotations

from services.voiced.main import build_health_details


def test_build_health_details_includes_privacy_and_mic_fields() -> None:
    details = build_health_details(
        {
            "last_intent_name": "lighting.set",
            "ptt_ok_count": 2,
            "ptt_error_count": 1,
            "last_stt_backend": "mock",
            "last_tts_backend": "mock",
            "mic_muted": True,
            "privacy_mode": True,
            "cloud_enabled": False,
            "retain_transcripts": False,
            "store_raw_audio": False,
            "voice_state_source": "config",
            "last_command_result": "lighting.set",
        }
    )

    assert any(item == "mic_muted=True" for item in details)
    assert any(item == "privacy_mode=True" for item in details)
    assert any(item == "cloud_enabled=False" for item in details)
    assert any(item == "retain_transcripts=False" for item in details)
    assert any(item == "store_raw_audio=False" for item in details)
    assert any(item == "voice_state_source=config" for item in details)
