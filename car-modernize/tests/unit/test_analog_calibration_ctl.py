from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]


def _run(*args: str) -> dict[str, object]:
    result = subprocess.run(
        [sys.executable, str(ROOT_DIR / "scripts" / "analog_calibration_ctl.py"), *args],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
    return payload


def test_analog_calibration_ctl_set_scalar_and_points(tmp_path: Path) -> None:
    calibration_path = tmp_path / "calibration.json"

    payload = _run(
        "--path",
        str(calibration_path),
        "set-scalar",
        "--key",
        "rpm_scale",
        "--value",
        "1.04",
    )
    calibration = payload["calibration"]
    assert isinstance(calibration, dict)
    assert calibration["rpm_scale"] == 1.04

    payload = _run(
        "--path",
        str(calibration_path),
        "set-points",
        "--channel",
        "fuel",
        "--points",
        "0:0,500:52,1023:100",
    )
    calibration = payload["calibration"]
    assert isinstance(calibration, dict)
    assert calibration["fuel_points"] == [[0.0, 0.0], [500.0, 52.0], [1023.0, 100.0]]

    payload = _run("--path", str(calibration_path), "get")
    calibration = payload["calibration"]
    assert isinstance(calibration, dict)
    assert calibration["rpm_scale"] == 1.04
