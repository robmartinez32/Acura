#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
COMMON_PY_DIR = ROOT_DIR / "libs" / "common_py"
GEN_PY_DIR = ROOT_DIR / "gen" / "python"

for path in (ROOT_DIR, COMMON_PY_DIR, GEN_PY_DIR):
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)

from services.telemetryd.sources import (  # noqa: E402
    AnalogCalibrationProfile,
    load_analog_calibration,
    save_analog_calibration,
)

DEFAULT_CALIBRATION_PATH = Path("/etc/retrocar/telemetry_analog_calibration.json")


def _parse_points(raw: str) -> tuple[tuple[float, float], ...]:
    if not raw.strip():
        return ()
    points: list[tuple[float, float]] = []
    for entry in raw.split(","):
        parts = entry.strip().split(":")
        if len(parts) != 2:
            raise ValueError(f"invalid point entry: {entry}")
        points.append((float(parts[0]), float(parts[1])))
    points.sort(key=lambda item: item[0])
    return tuple(points)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="RetroCAR analog calibration utility")
    parser.add_argument(
        "--path",
        type=Path,
        default=DEFAULT_CALIBRATION_PATH,
        help="calibration JSON path",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("get", help="print calibration JSON")

    set_scalar = subparsers.add_parser("set-scalar", help="update scalar calibration value")
    set_scalar.add_argument(
        "--key",
        required=True,
        choices=[
            "rpm_scale",
            "rpm_offset",
            "coolant_scale",
            "coolant_offset_c",
            "fuel_scale",
            "fuel_offset_pct",
            "battery_scale",
            "battery_offset_v",
        ],
    )
    set_scalar.add_argument("--value", type=float, required=True)

    set_points = subparsers.add_parser(
        "set-points",
        help="set piecewise map points as raw:calibrated comma list",
    )
    set_points.add_argument(
        "--channel",
        required=True,
        choices=["rpm", "coolant", "fuel", "battery"],
    )
    set_points.add_argument(
        "--points",
        required=True,
        help="example: 0:0,512:50,1023:100",
    )
    return parser


def _payload(profile: AnalogCalibrationProfile) -> dict[str, Any]:
    return {
        "ok": True,
        "calibration": profile.to_dict(),
    }


def main() -> int:
    parser = _build_parser()
    args = parser.parse_args()

    profile = load_analog_calibration(args.path)
    payload = profile.to_dict()

    if args.command == "set-scalar":
        payload[args.key] = float(args.value)
        profile = AnalogCalibrationProfile.from_mapping(payload)
        save_analog_calibration(args.path, profile)
    elif args.command == "set-points":
        key = f"{args.channel}_points"
        points = _parse_points(str(args.points))
        payload[key] = [[x, y] for x, y in points]
        profile = AnalogCalibrationProfile.from_mapping(payload)
        save_analog_calibration(args.path, profile)
    elif args.command == "get":
        pass
    else:
        print(json.dumps({"ok": False, "error": f"unsupported command:{args.command}"}))
        return 1

    print(json.dumps(_payload(profile)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
