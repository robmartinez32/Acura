from __future__ import annotations

import json
import tarfile
from pathlib import Path

from services.diagd.main import export_diagnostic_bundle


def _read_bundle_json(bundle_path: Path, member_name: str) -> dict[str, object]:
    with tarfile.open(bundle_path, "r:gz") as archive:
        with archive.extractfile(member_name) as member:
            assert member is not None
            return json.loads(member.read().decode("utf-8"))


def test_export_diagnostic_bundle_redacts_sensitive_fields(tmp_path: Path) -> None:
    health_snapshot_path = tmp_path / "health_snapshot.json"
    telemetry_snapshot_path = tmp_path / "telemetry_snapshot.json"
    storage_snapshot_path = tmp_path / "storage_snapshot.json"
    bundle_dir = tmp_path / "bundles"

    health_snapshot_path.write_text(
        json.dumps({"summary": {"ok": 2, "stale": 0, "missing": 0}}),
        encoding="utf-8",
    )
    telemetry_snapshot_path.write_text(
        json.dumps({"lat": 37.7749, "lon": -122.4194, "speed_mps": 12.3}),
        encoding="utf-8",
    )
    storage_snapshot_path.write_text(
        json.dumps({"wifi_ssid": "garage", "api_token": "abc123"}),
        encoding="utf-8",
    )

    result = export_diagnostic_bundle(
        health_snapshot={},
        health_snapshot_path=health_snapshot_path,
        telemetry_snapshot_path=telemetry_snapshot_path,
        storage_snapshot_path=storage_snapshot_path,
        bundle_dir=bundle_dir,
        request={"reason": "unit-test"},
        include_exact_locations=False,
        include_tokens=False,
        include_ssids=False,
    )

    assert result["ok"] is True
    bundle_path = Path(str(result["bundle_path"]))
    assert bundle_path.exists()

    telemetry = _read_bundle_json(bundle_path, "telemetry_snapshot.json")
    assert telemetry["lat"] == "[REDACTED]"
    assert telemetry["lon"] == "[REDACTED]"

    storage = _read_bundle_json(bundle_path, "storage_snapshot.json")
    assert storage["wifi_ssid"] == "[REDACTED]"
    assert storage["api_token"] == "[REDACTED]"

