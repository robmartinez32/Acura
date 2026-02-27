from __future__ import annotations

import shlex
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Any


def _run_command(command: list[str], timeout_s: float) -> tuple[bool, str, str]:
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout_s,
    )
    stdout = completed.stdout.strip()
    stderr = completed.stderr.strip()
    return completed.returncode == 0, stdout, stderr


def resolve_ptt_utterance(
    payload: Mapping[str, Any],
    config: Mapping[str, Any],
) -> tuple[str | None, dict[str, Any]]:
    explicit_utterance = str(payload.get("utterance", "")).strip()
    if explicit_utterance:
        return explicit_utterance, {"stt_backend": "request", "stt_source": "utterance"}

    backend = str(config.get("stt_backend", "mock")).strip().lower()
    wav_path_raw = str(payload.get("wav_path", "")).strip()
    wav_path = Path(wav_path_raw) if wav_path_raw else None

    if backend == "mock":
        transcript_path_raw = str(payload.get("transcript_path", "")).strip()
        transcript_path = Path(transcript_path_raw) if transcript_path_raw else None
        if transcript_path is None and wav_path is not None:
            transcript_path = wav_path.with_suffix(".txt")

        if transcript_path is not None and transcript_path.exists():
            transcript = transcript_path.read_text(encoding="utf-8").strip()
            if transcript:
                return transcript, {
                    "stt_backend": "mock",
                    "stt_source": "sidecar",
                    "transcript_path": str(transcript_path),
                }

        fallback = str(config.get("stt_mock_transcript", "")).strip()
        if fallback:
            return fallback, {"stt_backend": "mock", "stt_source": "config_fallback"}

        return None, {"stt_backend": "mock", "error": "no_mock_transcript_available"}

    if backend in {"command", "whisper_cpp"}:
        if wav_path is None:
            return None, {"stt_backend": backend, "error": "wav_path_required"}
        if not wav_path.exists():
            return None, {"stt_backend": backend, "error": f"wav_not_found:{wav_path}"}

        template = str(config.get("stt_command_template", "")).strip()
        if not template:
            return None, {"stt_backend": backend, "error": "stt_command_template_missing"}

        timeout_s = float(config.get("stt_command_timeout_s", 20.0))
        try:
            formatted = template.format(wav_path=str(wav_path))
        except KeyError as exc:
            return None, {
                "stt_backend": backend,
                "error": f"stt_template_key_error:{exc}",
            }

        command = shlex.split(formatted)
        if not command:
            return None, {"stt_backend": backend, "error": "stt_command_empty"}

        ok, stdout, stderr = _run_command(command, timeout_s=timeout_s)
        if not ok:
            detail = stderr if stderr else "command_failed"
            return None, {"stt_backend": backend, "error": f"stt_command_failed:{detail}"}
        if not stdout:
            return None, {"stt_backend": backend, "error": "stt_empty_output"}
        return stdout, {"stt_backend": backend, "stt_source": "command"}

    return None, {"stt_backend": backend, "error": "stt_backend_unknown"}


def build_spoken_response(result: Mapping[str, Any]) -> str:
    if not bool(result.get("ok", False)):
        error = str(result.get("error", "unknown_error"))
        return f"I couldn't complete that command. {error}"

    intent_name = str(result.get("intent_name", ""))
    if intent_name == "ui.navigate":
        page = str(result.get("page", "home"))
        return f"Opening {page}"
    if intent_name == "lighting.set":
        mode_name = str(result.get("mode_name", "LIGHTING_MODE_STATIC")).replace(
            "LIGHTING_MODE_",
            "",
        )
        return f"Lighting updated to {mode_name.lower()}"
    if intent_name == "headlight.command":
        state = str(result.get("headlight_state", "unknown"))
        return f"Headlights set to {state.lower()}"
    if intent_name == "trip.start":
        return "Trip started"
    if intent_name == "trip.stop":
        return "Trip stopped"
    if intent_name == "telemetry.query":
        metric = str(result.get("metric", "metric"))
        if "value_mph" in result:
            mph = float(result.get("value_mph", 0.0))
            return f"{metric} is {mph:.1f} miles per hour"
        value = result.get("value", "n/a")
        return f"{metric} is {value}"
    return "Command completed"


def synthesize_response(
    text: str,
    config: Mapping[str, Any],
    output_wav: Path | None = None,
) -> dict[str, Any]:
    content = text.strip()
    backend = str(config.get("tts_backend", "mock")).strip().lower()
    if not content:
        return {"tts_ok": True, "tts_backend": backend, "tts_skipped": True}

    if backend == "mock":
        return {
            "tts_ok": True,
            "tts_backend": "mock",
            "tts_skipped": False,
            "tts_spoken_text": content,
        }

    if backend == "piper":
        model_path = str(config.get("tts_piper_model_path", "")).strip()
        if not model_path:
            return {"tts_ok": False, "tts_backend": "piper", "error": "tts_model_path_missing"}
        piper_path = str(config.get("tts_piper_path", "piper")).strip()
        target = output_wav or Path(
            str(config.get("tts_output_wav", "/run/retrocar/voice_response.wav"))
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        command = [
            piper_path,
            "--model",
            model_path,
            "--output_file",
            str(target),
        ]
        completed = subprocess.run(
            command,
            input=content,
            text=True,
            capture_output=True,
            check=False,
            timeout=float(config.get("tts_command_timeout_s", 20.0)),
        )
        if completed.returncode != 0:
            detail = completed.stderr.strip() or "command_failed"
            return {
                "tts_ok": False,
                "tts_backend": "piper",
                "error": f"tts_command_failed:{detail}",
            }
        return {
            "tts_ok": True,
            "tts_backend": "piper",
            "tts_output_wav": str(target),
        }

    if backend == "command":
        template = str(config.get("tts_command_template", "")).strip()
        if not template:
            return {
                "tts_ok": False,
                "tts_backend": "command",
                "error": "tts_command_template_missing",
            }
        target = output_wav or Path(
            str(config.get("tts_output_wav", "/run/retrocar/voice_response.wav"))
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            formatted = template.format(text=content, output_wav=str(target))
        except KeyError as exc:
            return {
                "tts_ok": False,
                "tts_backend": "command",
                "error": f"tts_template_key_error:{exc}",
            }
        command = shlex.split(formatted)
        if not command:
            return {"tts_ok": False, "tts_backend": "command", "error": "tts_command_empty"}
        ok, _, stderr = _run_command(
            command,
            timeout_s=float(config.get("tts_command_timeout_s", 20.0)),
        )
        if not ok:
            detail = stderr if stderr else "command_failed"
            return {
                "tts_ok": False,
                "tts_backend": "command",
                "error": f"tts_command_failed:{detail}",
            }
        return {
            "tts_ok": True,
            "tts_backend": "command",
            "tts_output_wav": str(target),
        }

    return {"tts_ok": False, "tts_backend": backend, "error": "tts_backend_unknown"}
