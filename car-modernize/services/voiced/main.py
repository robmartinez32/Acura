from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from common_py import (
    DEFAULT_HEALTH_SOCKET,
    HAS_GRPC,
    ServiceRuntime,
    ServiceRuntimeConfig,
    query_diagd_health,
    run_health_server,
)

from services.voiced.audio_gate import detect_speech_rms, load_wav_pcm16_mono
from services.voiced.intent_parser import parse_utterance
from services.voiced.stt_tts import (
    build_spoken_response,
    resolve_ptt_utterance,
    synthesize_response,
)

SERVICE_NAME = "voiced"
DEFAULT_GRPC_SOCKET = Path("/run/retrocar/voiced.grpc.sock")
DEFAULT_INTENT_REQUEST_JSON = Path("/run/retrocar/voice_intent_request.json")
DEFAULT_INTENT_RESULT_JSON = Path("/run/retrocar/voice_intent_result.json")
DEFAULT_PTT_REQUEST_JSON = Path("/run/retrocar/voice_ptt_request.json")
DEFAULT_PTT_RESULT_JSON = Path("/run/retrocar/voice_ptt_result.json")
DEFAULT_VOICE_RESPONSE_JSON = Path("/run/retrocar/voice_response.json")
DEFAULT_VOICE_STATE_JSON = Path("/run/retrocar/voice_state.json")
DEFAULT_STORAGE_SOCKET = Path("/run/retrocar/storaged.grpc.sock")
DEFAULT_LIGHTING_SOCKET = Path("/run/retrocar/lightingd.grpc.sock")
DEFAULT_HEADLIGHT_SOCKET = Path("/run/retrocar/headlightd.grpc.sock")
DEFAULT_TELEMETRY_SNAPSHOT_JSON = Path("/run/retrocar/telemetry_snapshot.json")
ALLOWED_INTENTS = {
    "ui.navigate",
    "telemetry.query",
    "lighting.set",
    "headlight.command",
    "trip.start",
    "trip.stop",
}
GRPC_UNAVAILABLE_MSG = (
    "gRPC modules unavailable; health probe and server remain unavailable "
    "until stubs are generated"
)

if HAS_GRPC:
    try:
        import grpc  # type: ignore[import-untyped]
        import vehicle_pb2  # type: ignore[import-not-found]
        import vehicle_pb2_grpc  # type: ignore[import-not-found]

        HAS_PROTO_GRPC = True
    except ImportError:
        HAS_PROTO_GRPC = False
else:
    HAS_PROTO_GRPC = False

COLOR_RGB = {
    "red": (255, 0, 0),
    "green": (0, 255, 0),
    "blue": (0, 0, 255),
    "amber": (255, 191, 0),
    "orange": (255, 128, 0),
    "purple": (153, 0, 255),
    "white": (255, 255, 255),
    "cyan": (0, 255, 255),
    "pink": (255, 80, 160),
    "yellow": (255, 255, 0),
}


async def service_loop(
    config: Mapping[str, Any],
    health_socket: Path,
    logger: logging.Logger,
    health_state: dict[str, Any],
) -> None:
    interval = float(config.get("tick_interval_s", 5.0))
    timeout_s = float(config.get("diagd_timeout_s", 1.5))
    logger.info("service loop started")
    while True:
        ok, detail = await query_diagd_health(health_socket, timeout_s, logger)
        health_state["diagd_health_ok"] = ok
        health_state["diagd_detail"] = detail
        health_state["last_probe_ts_ms"] = int(time.time() * 1000)
        logger.info(
            "tick",
            extra={
                "service": SERVICE_NAME,
                "interval_s": interval,
                "diagd_health_ok": ok,
                "diagd_detail": detail,
            },
        )
        await asyncio.sleep(interval)


def write_json_atomic(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def parse_request(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        return {}
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError(f"intent request at {path} must be a JSON object")
    return payload


def parse_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off"}:
            return False
    return default


def dispatch_request(payload: Mapping[str, Any]) -> dict[str, Any]:
    raw_intent = str(payload.get("intent_name", "")).strip()
    slots = payload.get("slots", {})
    request_mode = "direct"

    if not raw_intent:
        utterance = str(payload.get("utterance", "")).strip()
        parsed = parse_utterance(utterance)
        if parsed is None:
            return {"ok": False, "error": "unable to parse utterance"}
        raw_intent = parsed.intent_name
        slots = parsed.slots
        request_mode = "utterance"

    if raw_intent not in ALLOWED_INTENTS:
        return {"ok": False, "error": f"intent not allowed: {raw_intent}"}
    if not isinstance(slots, dict):
        return {"ok": False, "error": "slots must be an object"}

    normalized_slots: dict[str, str] = {}
    for key, value in slots.items():
        normalized_slots[str(key)] = str(value)

    return {
        "ok": True,
        "mode": request_mode,
        "intent_name": raw_intent,
        "slots": normalized_slots,
    }


def _read_json_object(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object at {path}")
    return payload


def resolve_voice_runtime_flags(
    config: Mapping[str, Any],
    payload: Mapping[str, Any],
    voice_state_path: Path,
) -> dict[str, Any]:
    state_source = "config"
    state_payload: Mapping[str, Any] = {}

    if voice_state_path.exists():
        try:
            state_payload = _read_json_object(voice_state_path)
            state_source = "state_json"
        except Exception:
            state_payload = {}
            state_source = "state_json_invalid"

    def _pick_bool(key: str, default: bool) -> bool:
        if key in payload:
            return parse_bool(payload.get(key), default)
        if key in state_payload:
            return parse_bool(state_payload.get(key), default)
        return parse_bool(config.get(key), default)

    mic_muted = _pick_bool("mic_muted", False)
    privacy_mode = _pick_bool("privacy_mode", True)
    cloud_enabled = _pick_bool("cloud_enabled", False)
    retain_transcripts = _pick_bool("retain_transcripts", False)
    store_raw_audio = _pick_bool("store_raw_audio", False)

    if privacy_mode:
        cloud_enabled = False
        retain_transcripts = False
        store_raw_audio = False

    return {
        "mic_muted": mic_muted,
        "privacy_mode": privacy_mode,
        "cloud_enabled": cloud_enabled,
        "retain_transcripts": retain_transcripts,
        "store_raw_audio": store_raw_audio,
        "voice_state_source": state_source,
    }


def _coerce_pct(text: str, default: int) -> int:
    try:
        return max(0, min(100, int(text)))
    except ValueError:
        return default


async def _dispatch_trip_intent(
    intent_name: str,
    storage_socket: Path,
    timeout_s: float,
) -> dict[str, Any]:
    if not HAS_PROTO_GRPC:
        return {"ok": False, "error": "grpc unavailable for trip dispatch"}

    channel = grpc.aio.insecure_channel(f"unix://{storage_socket}")
    try:
        stub = vehicle_pb2_grpc.TripServiceStub(channel)
        if intent_name == "trip.start":
            trip = await stub.StartTrip(vehicle_pb2.Empty(), timeout=timeout_s)
        else:
            trip = await stub.StopTrip(vehicle_pb2.Empty(), timeout=timeout_s)
        return {
            "ok": True,
            "dispatch_target": "storaged",
            "trip_id": str(trip.id),
            "trip_distance_m": float(trip.distance_m),
            "trip_duration_s": float(trip.duration_s),
            "trip_active": intent_name == "trip.start",
        }
    except grpc.aio.AioRpcError as exc:
        return {"ok": False, "error": f"trip dispatch failed:{exc.code().name}"}
    finally:
        await channel.close()


async def _dispatch_lighting_intent(
    slots: Mapping[str, str],
    lighting_socket: Path,
    timeout_s: float,
) -> dict[str, Any]:
    if not HAS_PROTO_GRPC:
        return {"ok": False, "error": "grpc unavailable for lighting dispatch"}

    mode = int(vehicle_pb2.LIGHTING_MODE_STATIC)
    r, g, b = 0, 0, 255
    brightness = 0.2
    preset_id = "voice-manual"
    color = slots.get("color", "blue").lower()
    if color in COLOR_RGB:
        r, g, b = COLOR_RGB[color]
        preset_id = f"voice-{color}"
    brightness_pct = _coerce_pct(slots.get("brightness_pct", "20"), default=20)
    brightness = brightness_pct / 100.0
    if slots.get("mode", "").upper() == "OFF":
        mode = int(vehicle_pb2.LIGHTING_MODE_OFF)
        r, g, b = 0, 0, 0
        brightness = 0.0
        preset_id = "voice-off"

    channel = grpc.aio.insecure_channel(f"unix://{lighting_socket}")
    try:
        stub = vehicle_pb2_grpc.LightingServiceStub(channel)
        status = await stub.SetMode(
            vehicle_pb2.LightingCommand(
                preset_id=preset_id,
                r=r,
                g=g,
                b=b,
                brightness=brightness,
                mode=mode,
                allowed_while_driving=False,
            ),
            timeout=timeout_s,
        )
        return {
            "ok": True,
            "dispatch_target": "lightingd",
            "mode_name": vehicle_pb2.LightingMode.Name(int(status.active_command.mode)),
            "brightness": float(status.active_command.brightness),
        }
    except grpc.aio.AioRpcError as exc:
        return {"ok": False, "error": f"lighting dispatch failed:{exc.code().name}"}
    finally:
        await channel.close()


async def _dispatch_headlight_intent(
    slots: Mapping[str, str],
    headlight_socket: Path,
    timeout_s: float,
) -> dict[str, Any]:
    if not HAS_PROTO_GRPC:
        return {"ok": False, "error": "grpc unavailable for headlight dispatch"}

    action_name = slots.get("action", "AUTO").upper()
    action_map = {
        "UP": int(vehicle_pb2.HEADLIGHT_ACTION_UP),
        "DOWN": int(vehicle_pb2.HEADLIGHT_ACTION_DOWN),
        "FLASH": int(vehicle_pb2.HEADLIGHT_ACTION_FLASH),
        "AUTO": int(vehicle_pb2.HEADLIGHT_ACTION_AUTO),
    }
    action = action_map.get(action_name)
    if action is None:
        return {"ok": False, "error": f"invalid headlight action:{action_name}"}

    channel = grpc.aio.insecure_channel(f"unix://{headlight_socket}")
    try:
        stub = vehicle_pb2_grpc.HeadlightServiceStub(channel)
        status = await stub.Command(
            vehicle_pb2.HeadlightCommand(
                action=action,
                user_initiated=True,
                bypass_automation=False,
                require_confirm=False,
            ),
            timeout=timeout_s,
        )
        return {
            "ok": True,
            "dispatch_target": "headlightd",
            "headlight_state": str(status.state),
            "fault_active": bool(status.fault_active),
            "fault_code": str(status.fault_code),
        }
    except grpc.aio.AioRpcError as exc:
        return {"ok": False, "error": f"headlight dispatch failed:{exc.code().name}"}
    finally:
        await channel.close()


def _dispatch_telemetry_query(slots: Mapping[str, str], snapshot_path: Path) -> dict[str, Any]:
    metric = slots.get("metric", "vehicle_speed_mps")
    if not snapshot_path.exists():
        return {"ok": False, "error": f"telemetry snapshot missing:{snapshot_path}"}

    payload = _read_json_object(snapshot_path)

    if metric == "vehicle_speed_mps":
        speed_mps = float(payload.get("vehicle_speed_mps", {}).get("value", 0.0))
        speed_mph = speed_mps * 2.2369362920544
        return {
            "ok": True,
            "dispatch_target": "telemetryd",
            "metric": metric,
            "value": speed_mps,
            "unit": "mps",
            "value_mph": speed_mph,
        }
    if metric == "trip_distance_m":
        value = float(payload.get("trip", {}).get("distance_m", 0.0))
        return {"ok": True, "dispatch_target": "telemetryd", "metric": metric, "value": value}
    if metric == "trip_duration_s":
        value = float(payload.get("trip", {}).get("duration_s", 0.0))
        return {"ok": True, "dispatch_target": "telemetryd", "metric": metric, "value": value}
    if metric in {"battery_voltage_v", "coolant_temp_c"}:
        return {"ok": False, "error": f"metric unavailable in tier1 snapshot:{metric}"}
    return {"ok": False, "error": f"unsupported telemetry metric:{metric}"}


async def dispatch_intent(
    intent_name: str,
    slots: Mapping[str, str],
    storage_socket: Path,
    lighting_socket: Path,
    headlight_socket: Path,
    telemetry_snapshot_path: Path,
    timeout_s: float,
) -> dict[str, Any]:
    if intent_name in {"trip.start", "trip.stop"}:
        return await _dispatch_trip_intent(intent_name, storage_socket, timeout_s)
    if intent_name == "lighting.set":
        return await _dispatch_lighting_intent(slots, lighting_socket, timeout_s)
    if intent_name == "headlight.command":
        return await _dispatch_headlight_intent(slots, headlight_socket, timeout_s)
    if intent_name == "telemetry.query":
        return _dispatch_telemetry_query(slots, telemetry_snapshot_path)
    if intent_name == "ui.navigate":
        page = slots.get("page", "home")
        return {
            "ok": True,
            "dispatch_target": "uicore",
            "status": "queued",
            "page": page,
        }
    return {"ok": False, "error": f"unsupported intent:{intent_name}"}


async def process_intent_payload(
    payload: Mapping[str, Any],
    storage_socket: Path,
    lighting_socket: Path,
    headlight_socket: Path,
    telemetry_snapshot_path: Path,
    dispatch_timeout_s: float,
) -> dict[str, Any]:
    parsed = dispatch_request(payload)
    if not bool(parsed.get("ok", False)):
        return parsed

    intent_name = str(parsed.get("intent_name", ""))
    slots_obj = parsed.get("slots", {})
    slots: Mapping[str, str]
    if isinstance(slots_obj, Mapping):
        slots = {str(key): str(value) for key, value in slots_obj.items()}
    else:
        slots = {}

    dispatched = await dispatch_intent(
        intent_name=intent_name,
        slots=slots,
        storage_socket=storage_socket,
        lighting_socket=lighting_socket,
        headlight_socket=headlight_socket,
        telemetry_snapshot_path=telemetry_snapshot_path,
        timeout_s=dispatch_timeout_s,
    )
    return {**parsed, **dispatched}


async def intent_request_loop(
    config: Mapping[str, Any],
    request_path: Path,
    result_path: Path,
    storage_socket: Path,
    lighting_socket: Path,
    headlight_socket: Path,
    telemetry_snapshot_path: Path,
    logger: logging.Logger,
    health_state: dict[str, Any],
) -> None:
    poll_interval_s = float(config.get("intent_poll_interval_s", 0.2))
    dispatch_timeout_s = float(config.get("dispatch_timeout_s", 1.5))
    while True:
        try:
            payload = parse_request(request_path)
            if payload is not None:
                result = await process_intent_payload(
                    payload=payload,
                    storage_socket=storage_socket,
                    lighting_socket=lighting_socket,
                    headlight_socket=headlight_socket,
                    telemetry_snapshot_path=telemetry_snapshot_path,
                    dispatch_timeout_s=dispatch_timeout_s,
                )

                result["timestamp_ms"] = int(time.time() * 1000)
                write_json_atomic(result_path, result)

                health_state["last_intent_ts_ms"] = int(result["timestamp_ms"])
                health_state["last_intent_ok"] = bool(result.get("ok", False))
                health_state["last_intent_name"] = str(result.get("intent_name", "none"))
                health_state["last_dispatch_target"] = str(
                    result.get("dispatch_target", "none")
                )
                health_state["last_command_ok"] = bool(result.get("ok", False))
                health_state["last_command_result"] = str(result.get("intent_name", "none"))
                if "error" in result:
                    health_state["last_intent_error"] = str(result.get("error", ""))
                    health_state["last_command_result"] = str(result.get("error", ""))
                if bool(result.get("ok", False)):
                    health_state["intents_ok_count"] = int(
                        health_state.get("intents_ok_count", 0)
                    ) + 1
                else:
                    health_state["intents_error_count"] = int(
                        health_state.get("intents_error_count", 0)
                    ) + 1

                with contextlib.suppress(FileNotFoundError):
                    request_path.unlink()
        except Exception as exc:  # pragma: no cover - defensive branch for runtime diagnostics
            logger.exception("intent request processing failed: %s", exc)
            error_payload = {
                "ok": False,
                "error": str(exc),
                "timestamp_ms": int(time.time() * 1000),
            }
            with contextlib.suppress(Exception):
                write_json_atomic(result_path, error_payload)
            health_state["last_intent_ok"] = False
            health_state["last_intent_error"] = str(exc)
            with contextlib.suppress(FileNotFoundError):
                request_path.unlink()
        await asyncio.sleep(poll_interval_s)


async def ptt_request_loop(
    config: Mapping[str, Any],
    request_path: Path,
    result_path: Path,
    voice_response_path: Path,
    storage_socket: Path,
    lighting_socket: Path,
    headlight_socket: Path,
    telemetry_snapshot_path: Path,
    voice_state_path: Path,
    logger: logging.Logger,
    health_state: dict[str, Any],
) -> None:
    poll_interval_s = float(config.get("ptt_poll_interval_s", 0.2))
    dispatch_timeout_s = float(config.get("dispatch_timeout_s", 1.5))
    threshold_rms = float(config.get("ptt_rms_threshold", 500.0))
    min_voiced_frames = int(config.get("ptt_min_voiced_frames", 3))
    frame_ms = int(config.get("ptt_frame_ms", 30))

    while True:
        try:
            payload = parse_request(request_path)
            if payload is not None:
                runtime_flags = resolve_voice_runtime_flags(
                    config=config,
                    payload=payload,
                    voice_state_path=voice_state_path,
                )
                health_state["mic_muted"] = bool(runtime_flags["mic_muted"])
                health_state["privacy_mode"] = bool(runtime_flags["privacy_mode"])
                health_state["cloud_enabled"] = bool(runtime_flags["cloud_enabled"])
                health_state["retain_transcripts"] = bool(runtime_flags["retain_transcripts"])
                health_state["store_raw_audio"] = bool(runtime_flags["store_raw_audio"])
                health_state["voice_state_source"] = str(runtime_flags["voice_state_source"])

                speech_detected = True
                sample_rate_hz = 0
                sample_count = 0
                wav_path_raw = str(payload.get("wav_path", "")).strip()
                if wav_path_raw:
                    wav_path = Path(wav_path_raw)
                    sample_rate_hz, samples = load_wav_pcm16_mono(wav_path)
                    sample_count = len(samples)
                    speech_detected = detect_speech_rms(
                        samples=samples,
                        sample_rate_hz=sample_rate_hz,
                        frame_ms=frame_ms,
                        threshold_rms=threshold_rms,
                        min_voiced_frames=min_voiced_frames,
                    )

                require_speech = parse_bool(payload.get("require_speech"), True)
                if bool(runtime_flags["mic_muted"]):
                    result: dict[str, Any] = {
                        "ok": False,
                        "error": "mic_muted",
                    }
                elif require_speech and not speech_detected:
                    result = {
                        "ok": False,
                        "error": "no_speech_detected",
                    }
                else:
                    utterance, stt_meta = await asyncio.to_thread(
                        resolve_ptt_utterance,
                        payload,
                        config,
                    )
                    if utterance is None:
                        result = {
                            "ok": False,
                            "error": str(stt_meta.get("error", "stt_failed")),
                            **stt_meta,
                        }
                    else:
                        result = await process_intent_payload(
                            payload={"utterance": utterance},
                            storage_socket=storage_socket,
                            lighting_socket=lighting_socket,
                            headlight_socket=headlight_socket,
                            telemetry_snapshot_path=telemetry_snapshot_path,
                            dispatch_timeout_s=dispatch_timeout_s,
                        )
                        result.update(stt_meta)
                        if bool(runtime_flags["retain_transcripts"]):
                            result["utterance"] = utterance
                            result["transcript_retained"] = True
                        else:
                            result["transcript_retained"] = False
                        response_text = build_spoken_response(result)

                        tts_output_wav_raw = str(payload.get("tts_output_wav", "")).strip()
                        tts_output_wav = Path(tts_output_wav_raw) if tts_output_wav_raw else None
                        tts_meta = await asyncio.to_thread(
                            synthesize_response,
                            response_text,
                            config,
                            tts_output_wav,
                        )
                        result["response_text"] = response_text
                        result.update(tts_meta)
                        with contextlib.suppress(Exception):
                            write_json_atomic(
                                voice_response_path,
                                {
                                    "timestamp_ms": int(time.time() * 1000),
                                    "ok": bool(result.get("ok", False)),
                                    "intent_name": str(result.get("intent_name", "")),
                                    "response_text": response_text,
                                    "tts_backend": str(tts_meta.get("tts_backend", "unknown")),
                                    "tts_ok": bool(tts_meta.get("tts_ok", False)),
                                    "tts_output_wav": str(tts_meta.get("tts_output_wav", "")),
                                    "privacy_mode": bool(runtime_flags["privacy_mode"]),
                                    "cloud_enabled": bool(runtime_flags["cloud_enabled"]),
                                },
                            )

                result["mic_muted"] = bool(runtime_flags["mic_muted"])
                result["privacy_mode"] = bool(runtime_flags["privacy_mode"])
                result["cloud_enabled"] = bool(runtime_flags["cloud_enabled"])
                result["retain_transcripts"] = bool(runtime_flags["retain_transcripts"])
                result["store_raw_audio"] = bool(runtime_flags["store_raw_audio"])
                result["voice_state_source"] = str(runtime_flags["voice_state_source"])
                result["speech_detected"] = bool(speech_detected)
                result["sample_rate_hz"] = sample_rate_hz
                result["sample_count"] = sample_count
                result["timestamp_ms"] = int(time.time() * 1000)
                write_json_atomic(result_path, result)

                health_state["last_ptt_ts_ms"] = int(result["timestamp_ms"])
                health_state["last_ptt_ok"] = bool(result.get("ok", False))
                health_state["last_ptt_speech_detected"] = bool(speech_detected)
                health_state["last_stt_backend"] = str(result.get("stt_backend", "none"))
                health_state["last_tts_backend"] = str(result.get("tts_backend", "none"))
                health_state["last_tts_ok"] = bool(result.get("tts_ok", True))
                health_state["last_command_ok"] = bool(result.get("ok", False))
                if bool(result.get("ok", False)):
                    health_state["last_command_result"] = str(result.get("intent_name", "none"))
                else:
                    health_state["last_command_result"] = str(result.get("error", "unknown_error"))
                if bool(result.get("ok", False)):
                    health_state["ptt_ok_count"] = int(health_state.get("ptt_ok_count", 0)) + 1
                else:
                    health_state["ptt_error_count"] = int(
                        health_state.get("ptt_error_count", 0)
                    ) + 1

                with contextlib.suppress(FileNotFoundError):
                    request_path.unlink()
        except Exception as exc:  # pragma: no cover
            logger.exception("ptt request processing failed: %s", exc)
            error_payload = {
                "ok": False,
                "error": str(exc),
                "timestamp_ms": int(time.time() * 1000),
            }
            with contextlib.suppress(Exception):
                write_json_atomic(result_path, error_payload)
            health_state["last_ptt_ok"] = False
            health_state["last_ptt_error"] = str(exc)
            with contextlib.suppress(FileNotFoundError):
                request_path.unlink()
        await asyncio.sleep(poll_interval_s)


def build_health_details(health_state: Mapping[str, Any]) -> list[str]:
    return [
        "voiced service loop online",
        f"diagd_probe_ok={bool(health_state.get('diagd_health_ok', False))}",
        f"diagd_probe_detail={health_state.get('diagd_detail', 'unknown')}",
        f"last_probe_ts_ms={int(health_state.get('last_probe_ts_ms', 0))}",
        f"last_intent_ok={bool(health_state.get('last_intent_ok', True))}",
        f"last_intent_name={health_state.get('last_intent_name', 'none')}",
        f"intents_ok_count={int(health_state.get('intents_ok_count', 0))}",
        f"intents_error_count={int(health_state.get('intents_error_count', 0))}",
        f"last_intent_ts_ms={int(health_state.get('last_intent_ts_ms', 0))}",
        f"last_dispatch_target={health_state.get('last_dispatch_target', 'none')}",
        f"last_ptt_ok={bool(health_state.get('last_ptt_ok', True))}",
        f"last_ptt_ts_ms={int(health_state.get('last_ptt_ts_ms', 0))}",
        f"ptt_ok_count={int(health_state.get('ptt_ok_count', 0))}",
        f"ptt_error_count={int(health_state.get('ptt_error_count', 0))}",
        f"last_command_ok={bool(health_state.get('last_command_ok', True))}",
        f"last_command_result={health_state.get('last_command_result', 'none')}",
        (
            "last_stt_backend="
            f"{health_state.get('last_stt_backend', health_state.get('stt_backend', 'none'))}"
        ),
        (
            "last_tts_backend="
            f"{health_state.get('last_tts_backend', health_state.get('tts_backend', 'none'))}"
        ),
        f"last_tts_ok={bool(health_state.get('last_tts_ok', True))}",
        f"mic_muted={bool(health_state.get('mic_muted', False))}",
        f"privacy_mode={bool(health_state.get('privacy_mode', True))}",
        f"cloud_enabled={bool(health_state.get('cloud_enabled', False))}",
        f"retain_transcripts={bool(health_state.get('retain_transcripts', False))}",
        f"store_raw_audio={bool(health_state.get('store_raw_audio', False))}",
        f"voice_state_source={health_state.get('voice_state_source', 'config')}",
    ]


def parse_args() -> tuple[
    Path,
    Path,
    Path,
    Path,
    Path,
    Path,
    Path,
    Path,
    Path,
    Path,
    Path,
    Path,
    Path,
    Path,
]:
    parser = ServiceRuntime.build_arg_parser(SERVICE_NAME)
    parser.add_argument(
        "--health-socket",
        type=Path,
        default=DEFAULT_HEALTH_SOCKET,
        help="diagd health UDS path",
    )
    parser.add_argument(
        "--grpc-socket",
        type=Path,
        default=DEFAULT_GRPC_SOCKET,
        help="Unix socket path for voiced health service",
    )
    parser.add_argument(
        "--intent-request-json",
        type=Path,
        default=DEFAULT_INTENT_REQUEST_JSON,
        help="JSON request path used for push-to-talk intent simulation",
    )
    parser.add_argument(
        "--intent-result-json",
        type=Path,
        default=DEFAULT_INTENT_RESULT_JSON,
        help="JSON response path written after intent dispatch",
    )
    parser.add_argument(
        "--ptt-request-json",
        type=Path,
        default=DEFAULT_PTT_REQUEST_JSON,
        help="JSON request path for push-to-talk audio gating",
    )
    parser.add_argument(
        "--ptt-result-json",
        type=Path,
        default=DEFAULT_PTT_RESULT_JSON,
        help="JSON response path for push-to-talk audio gating",
    )
    parser.add_argument(
        "--voice-response-json",
        type=Path,
        default=DEFAULT_VOICE_RESPONSE_JSON,
        help="JSON response path for synthesized assistant replies",
    )
    parser.add_argument(
        "--storage-socket",
        type=Path,
        default=DEFAULT_STORAGE_SOCKET,
        help="storaged gRPC UDS path for trip intents",
    )
    parser.add_argument(
        "--lighting-socket",
        type=Path,
        default=DEFAULT_LIGHTING_SOCKET,
        help="lightingd gRPC UDS path for lighting intents",
    )
    parser.add_argument(
        "--headlight-socket",
        type=Path,
        default=DEFAULT_HEADLIGHT_SOCKET,
        help="headlightd gRPC UDS path for headlight intents",
    )
    parser.add_argument(
        "--telemetry-snapshot-json",
        type=Path,
        default=DEFAULT_TELEMETRY_SNAPSHOT_JSON,
        help="telemetry snapshot JSON path used for telemetry query intents",
    )
    parser.add_argument(
        "--voice-state-json",
        type=Path,
        default=DEFAULT_VOICE_STATE_JSON,
        help="JSON state path for mic/privacy runtime controls",
    )
    args = parser.parse_args()
    return (
        args.config,
        args.heartbeat_path,
        args.health_socket,
        args.grpc_socket,
        args.intent_request_json,
        args.intent_result_json,
        args.ptt_request_json,
        args.ptt_result_json,
        args.voice_response_json,
        args.storage_socket,
        args.lighting_socket,
        args.headlight_socket,
        args.telemetry_snapshot_json,
        args.voice_state_json,
    )


async def async_main() -> int:
    (
        config_path,
        heartbeat_path,
        health_socket,
        grpc_socket,
        intent_request_json,
        intent_result_json,
        ptt_request_json,
        ptt_result_json,
        voice_response_json,
        storage_socket,
        lighting_socket,
        headlight_socket,
        telemetry_snapshot_json,
        voice_state_json,
    ) = parse_args()
    runtime = ServiceRuntime(
        ServiceRuntimeConfig(
            service_name=SERVICE_NAME,
            config_path=config_path,
            heartbeat_path=heartbeat_path,
        )
    )
    runtime.setup_logging()
    logger = logging.getLogger(SERVICE_NAME)
    config = runtime.load_config()
    runtime.install_signal_handlers()
    runtime_flags = resolve_voice_runtime_flags(
        config=config,
        payload={},
        voice_state_path=voice_state_json,
    )
    health_state: dict[str, Any] = {
        "stt_backend": str(config.get("stt_backend", "mock")),
        "tts_backend": str(config.get("tts_backend", "mock")),
        "mic_muted": bool(runtime_flags["mic_muted"]),
        "privacy_mode": bool(runtime_flags["privacy_mode"]),
        "cloud_enabled": bool(runtime_flags["cloud_enabled"]),
        "retain_transcripts": bool(runtime_flags["retain_transcripts"]),
        "store_raw_audio": bool(runtime_flags["store_raw_audio"]),
        "voice_state_source": str(runtime_flags["voice_state_source"]),
    }

    service_task = asyncio.create_task(
        service_loop(config, health_socket, logger, health_state), name=f"{SERVICE_NAME}-loop"
    )
    intent_task = asyncio.create_task(
        intent_request_loop(
            config=config,
            request_path=intent_request_json,
            result_path=intent_result_json,
            storage_socket=storage_socket,
            lighting_socket=lighting_socket,
            headlight_socket=headlight_socket,
            telemetry_snapshot_path=telemetry_snapshot_json,
            logger=logger,
            health_state=health_state,
        ),
        name=f"{SERVICE_NAME}-intent-loop",
    )
    ptt_task = asyncio.create_task(
        ptt_request_loop(
            config=config,
            request_path=ptt_request_json,
            result_path=ptt_result_json,
            voice_response_path=voice_response_json,
            storage_socket=storage_socket,
            lighting_socket=lighting_socket,
            headlight_socket=headlight_socket,
            telemetry_snapshot_path=telemetry_snapshot_json,
            voice_state_path=voice_state_json,
            logger=logger,
            health_state=health_state,
        ),
        name=f"{SERVICE_NAME}-ptt-loop",
    )
    heartbeat_task = asyncio.create_task(runtime.heartbeat_loop(), name=f"{SERVICE_NAME}-heartbeat")
    tasks = [service_task, intent_task, ptt_task, heartbeat_task]

    if HAS_PROTO_GRPC:
        health_task = asyncio.create_task(
            run_health_server(
                socket_path=grpc_socket,
                service_name=SERVICE_NAME,
                logger=logger,
                detail_provider=lambda: build_health_details(health_state),
            ),
            name=f"{SERVICE_NAME}-grpc-health",
        )
        tasks.append(health_task)
    else:
        logger.warning(GRPC_UNAVAILABLE_MSG)

    await runtime.wait_for_stop()

    for task in tasks:
        task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await asyncio.gather(*tasks, return_exceptions=True)
    logger.info("shutdown complete")
    return 0


def main() -> int:
    return asyncio.run(async_main())


if __name__ == "__main__":
    raise SystemExit(main())
