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


def _resolve_action(value: str) -> int:
    normalized = value.strip()
    try:
        action_int = int(normalized)
    except ValueError:
        action_int = -1
    if action_int >= 0:
        return action_int

    lookup = {
        "up": vehicle_pb2.HEADLIGHT_ACTION_UP,
        "down": vehicle_pb2.HEADLIGHT_ACTION_DOWN,
        "flash": vehicle_pb2.HEADLIGHT_ACTION_FLASH,
        "auto": vehicle_pb2.HEADLIGHT_ACTION_AUTO,
        "unspecified": vehicle_pb2.HEADLIGHT_ACTION_UNSPECIFIED,
    }
    key = normalized.lower()
    if key not in lookup:
        raise ValueError(f"unknown headlight action: {value}")
    return int(lookup[key])


def _status_to_payload(status: Any) -> dict[str, Any]:
    return {
        "ok": True,
        "state": str(status.state),
        "oem_override_active": bool(status.oem_override_active),
        "fault_active": bool(status.fault_active),
        "fault_code": str(status.fault_code),
        "timestamp_ms": int(status.timestamp_ms),
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="RetroCAR HeadlightService command client")
    parser.add_argument(
        "--socket",
        default="/run/retrocar/headlightd.grpc.sock",
        help="headlightd UDS socket path",
    )
    parser.add_argument(
        "--timeout-s",
        type=float,
        default=2.0,
        help="gRPC request timeout in seconds",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    command = subparsers.add_parser("command", help="send HeadlightService.Command")
    command.add_argument("--action", default="up")
    command.add_argument("--user-initiated", type=_parse_bool, default=True)
    command.add_argument("--bypass-automation", type=_parse_bool, default=False)
    command.add_argument("--require-confirm", type=_parse_bool, default=False)

    subparsers.add_parser("status", help="call HeadlightService.Status")
    return parser


def _run(args: argparse.Namespace) -> dict[str, Any]:
    channel = grpc.insecure_channel(f"unix://{args.socket}")
    try:
        stub = vehicle_pb2_grpc.HeadlightServiceStub(channel)
        if args.command == "command":
            action = _resolve_action(str(args.action))
            status = stub.Command(
                vehicle_pb2.HeadlightCommand(
                    action=action,
                    user_initiated=bool(args.user_initiated),
                    bypass_automation=bool(args.bypass_automation),
                    require_confirm=bool(args.require_confirm),
                ),
                timeout=float(args.timeout_s),
            )
            return _status_to_payload(status)

        if args.command == "status":
            status = stub.Status(vehicle_pb2.Empty(), timeout=float(args.timeout_s))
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
