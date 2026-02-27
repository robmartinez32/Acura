from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ParsedIntent:
    intent_name: str
    slots: dict[str, str]


_COLOR_SET = {
    "red",
    "green",
    "blue",
    "amber",
    "orange",
    "purple",
    "white",
    "cyan",
    "pink",
    "yellow",
}


def _normalize(text: str) -> str:
    normalized = text.strip().lower()
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized


def parse_utterance(utterance: str) -> ParsedIntent | None:
    text = _normalize(utterance)
    if not text:
        return None

    if re.search(r"\b(open|show|go to)\s+lighting\b", text):
        return ParsedIntent(intent_name="ui.navigate", slots={"page": "lighting"})
    if re.search(r"\b(go home|open home)\b", text):
        return ParsedIntent(intent_name="ui.navigate", slots={"page": "home"})

    if re.search(r"\b(show|what('?s| is))\s+(my\s+)?battery(\s+voltage)?\b", text):
        return ParsedIntent(intent_name="telemetry.query", slots={"metric": "battery_voltage_v"})
    if re.search(r"\b(show|what('?s| is))\s+(my\s+)?coolant(\s+temp(erature)?)?\b", text):
        return ParsedIntent(intent_name="telemetry.query", slots={"metric": "coolant_temp_c"})

    if re.search(r"\b(start)\s+(trip|logging)\b", text):
        return ParsedIntent(intent_name="trip.start", slots={})
    if re.search(r"\b(stop)\s+(trip|logging)\b", text):
        return ParsedIntent(intent_name="trip.stop", slots={})

    if re.search(r"\b(raise|up)\s+headlights?\b", text):
        return ParsedIntent(intent_name="headlight.command", slots={"action": "UP"})
    if re.search(r"\b(lower|down)\s+headlights?\b", text):
        return ParsedIntent(intent_name="headlight.command", slots={"action": "DOWN"})
    if re.search(r"\bheadlights?\s+auto(\s+mode)?\s+(on|enable)\b", text):
        return ParsedIntent(intent_name="headlight.command", slots={"action": "AUTO"})

    if re.search(r"\b(turn off|lights off|ambient off)\b", text):
        return ParsedIntent(intent_name="lighting.set", slots={"mode": "OFF"})

    color_match = re.search(
        r"\bset\s+(ambient\s+)?lights?\s+to\s+([a-z]+)(?:\s+at\s+(\d{1,3})\s*percent)?\b",
        text,
    )
    if color_match is not None:
        color = color_match.group(2)
        if color in _COLOR_SET:
            slots: dict[str, str] = {"color": color}
            brightness_group = color_match.group(3)
            if brightness_group:
                brightness_pct = max(0, min(100, int(brightness_group)))
                slots["brightness_pct"] = str(brightness_pct)
            return ParsedIntent(intent_name="lighting.set", slots=slots)

    return None
