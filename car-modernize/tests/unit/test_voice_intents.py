from __future__ import annotations

from services.voiced.intent_parser import parse_utterance
from services.voiced.main import dispatch_request


def test_parse_utterance_navigation_and_lighting_commands() -> None:
    navigate = parse_utterance("open lighting")
    assert navigate is not None
    assert navigate.intent_name == "ui.navigate"
    assert navigate.slots["page"] == "lighting"

    lighting = parse_utterance("set lights to blue at 20 percent")
    assert lighting is not None
    assert lighting.intent_name == "lighting.set"
    assert lighting.slots["color"] == "blue"
    assert lighting.slots["brightness_pct"] == "20"


def test_parse_utterance_unknown_returns_none() -> None:
    assert parse_utterance("play jazz music") is None


def test_dispatch_request_whitelists_and_normalizes_slots() -> None:
    ok_result = dispatch_request(
        {
            "intent_name": "telemetry.query",
            "slots": {"metric": "battery_voltage_v", "count": 1},
        }
    )
    assert ok_result["ok"] is True
    assert ok_result["intent_name"] == "telemetry.query"
    slots = ok_result["slots"]
    assert isinstance(slots, dict)
    assert slots["count"] == "1"

    bad_result = dispatch_request({"intent_name": "shell.exec", "slots": {}})
    assert bad_result["ok"] is False
    assert "not allowed" in str(bad_result["error"])
