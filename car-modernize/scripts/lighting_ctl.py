#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
GEN_PY_DIR = ROOT_DIR / "gen" / "python"
COMMON_PY_DIR = ROOT_DIR / "libs" / "common_py"

for path in (ROOT_DIR, COMMON_PY_DIR, GEN_PY_DIR):
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)

try:
    import grpc  # type: ignore[import-untyped]
    import vehicle_pb2  # type: ignore[import-not-found]
    import vehicle_pb2_grpc  # type: ignore[import-not-found]
except ImportError as exc:  # pragma: no cover - import failure path
    print(json.dumps({"ok": False, "error": f"grpc_import_failed:{exc}"}))
    raise SystemExit(1) from None


def _parse_bool(value: str) -> bool:
    lowered = value.strip().lower()
    if lowered in {"1", "true", "yes", "on"}:
        return True
    if lowered in {"0", "false", "no", "off"}:
        return False
    raise argparse.ArgumentTypeError(f"invalid boolean value: {value}")


def _resolve_mode(value: str) -> int:
    normalized = value.strip()
    try:
        mode_int = int(normalized)
    except ValueError:
        mode_int = -1
    if mode_int >= 0:
        return mode_int

    lookup = {
        "off": vehicle_pb2.LIGHTING_MODE_OFF,
        "static": vehicle_pb2.LIGHTING_MODE_STATIC,
        "breath": vehicle_pb2.LIGHTING_MODE_BREATH,
        "rainbow": vehicle_pb2.LIGHTING_MODE_RAINBOW,
        "music": vehicle_pb2.LIGHTING_MODE_MUSIC_REACTIVE,
        "music_reactive": vehicle_pb2.LIGHTING_MODE_MUSIC_REACTIVE,
        "music-reactive": vehicle_pb2.LIGHTING_MODE_MUSIC_REACTIVE,
        "lighting_mode_off": vehicle_pb2.LIGHTING_MODE_OFF,
        "lighting_mode_static": vehicle_pb2.LIGHTING_MODE_STATIC,
        "lighting_mode_breath": vehicle_pb2.LIGHTING_MODE_BREATH,
        "lighting_mode_rainbow": vehicle_pb2.LIGHTING_MODE_RAINBOW,
        "lighting_mode_music_reactive": vehicle_pb2.LIGHTING_MODE_MUSIC_REACTIVE,
    }
    key = normalized.lower()
    if key not in lookup:
        raise ValueError(f"unknown lighting mode: {value}")
    return int(lookup[key])


def _mode_name(mode_value: int) -> str:
    try:
        return str(vehicle_pb2.LightingMode.Name(int(mode_value)))
    except ValueError:
        return f"UNKNOWN_{mode_value}"


def _status_to_payload(status: Any) -> dict[str, Any]:
    command = status.active_command
    return {
        "ok": True,
        "preset_id": str(command.preset_id),
        "mode": _mode_name(int(command.mode)),
        "mode_value": int(command.mode),
        "r": int(command.r),
        "g": int(command.g),
        "b": int(command.b),
        "brightness": float(command.brightness),
        "allowed_while_driving": bool(command.allowed_while_driving),
        "unsafe_mode_enabled": bool(status.unsafe_mode_enabled),
        "timestamp_ms": int(status.timestamp_ms),
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="RetroCAR LightingService command client")
    parser.add_argument(
        "--socket",
        default="/run/retrocar/lightingd.grpc.sock",
        help="lightingd UDS socket path",
    )
    parser.add_argument(
        "--timeout-s",
        type=float,
        default=2.0,
        help="gRPC request timeout in seconds",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    set_mode = subparsers.add_parser("set-mode", help="send LightingService.SetMode")
    set_mode.add_argument("--preset-id", default="manual")
    set_mode.add_argument("--mode", default="static")
    set_mode.add_argument("--r", type=int, default=0)
    set_mode.add_argument("--g", type=int, default=0)
    set_mode.add_argument("--b", type=int, default=0)
    set_mode.add_argument("--brightness", type=float, default=0.2)
    set_mode.add_argument("--allow-while-driving", type=_parse_bool, default=False)

    subparsers.add_parser("get-status", help="call LightingService.GetStatus")
    return parser


def _run(args: argparse.Namespace) -> dict[str, Any]:
    channel = grpc.insecure_channel(f"unix://{args.socket}")
    try:
        stub = vehicle_pb2_grpc.LightingServiceStub(channel)
        if args.command == "set-mode":
            mode_value = _resolve_mode(str(args.mode))
            status = stub.SetMode(
                vehicle_pb2.LightingCommand(
                    preset_id=str(args.preset_id),
                    r=max(0, min(255, int(args.r))),
                    g=max(0, min(255, int(args.g))),
                    b=max(0, min(255, int(args.b))),
                    brightness=max(0.0, min(1.0, float(args.brightness))),
                    mode=mode_value,
                    allowed_while_driving=bool(args.allow_while_driving),
                ),
                timeout=float(args.timeout_s),
            )
            return _status_to_payload(status)

        if args.command == "get-status":
            status = stub.GetStatus(vehicle_pb2.Empty(), timeout=float(args.timeout_s))
            return _status_to_payload(status)

        raise ValueError(f"unsupported command: {args.command}")
    finally:
        channel.close()


def main() -> int:
    parser = _build_parser()
    args = parser.parse_args()
    try:
        payload = _run(args)
    except Exception as exc:  # pragma: no cover - exercised in integration paths
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1

    print(json.dumps(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
