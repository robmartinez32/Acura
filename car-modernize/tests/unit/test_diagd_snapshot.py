from __future__ import annotations

import os
import time
from pathlib import Path

from services.diagd.main import (
    TRACKED_SERVICES,
    _merge_grpc_service_reports,
    build_health_snapshot,
)


def _write_heartbeat(path: Path, timestamp_s: float) -> None:
    path.write_text("1\n", encoding="utf-8")
    os.utime(path, (timestamp_s, timestamp_s))


def test_build_health_snapshot_counts_ok_stale_missing(tmp_path: Path) -> None:
    now_s = time.time()
    _write_heartbeat(tmp_path / "diagd.heartbeat", now_s)
    _write_heartbeat(tmp_path / "telemetryd.heartbeat", now_s - 12)

    snapshot = build_health_snapshot(stale_after_ms=2000, heartbeat_dir=tmp_path)
    summary = snapshot["summary"]

    assert summary["ok"] == 1
    assert summary["stale"] == 1
    assert summary["missing"] == len(TRACKED_SERVICES) - 2

    services = {entry["service_name"]: entry for entry in snapshot["services"]}
    assert services["diagd"]["status"] == "ok"
    assert services["telemetryd"]["status"] == "stale"
    assert services["uicore"]["status"] == "missing"


def test_merge_grpc_service_reports_updates_details() -> None:
    snapshot = {
        "services": [
            {"service_name": "lightingd", "status": "ok", "details": []},
            {
                "service_name": "uicore",
                "status": "missing",
                "details": ["heartbeat file not found"],
            },
        ]
    }
    reports = {
        "lightingd": {
            "ok": True,
            "service_name": "lightingd",
            "status_level": 1,
            "timestamp_ms": 123,
            "version": "0.1.0",
            "details": ["lightingd service loop online", "transport_link_state=online"],
        },
        "uicore": {"ok": False, "error": "socket_missing"},
    }

    _merge_grpc_service_reports(snapshot, reports)

    services = {entry["service_name"]: entry for entry in snapshot["services"]}
    assert services["lightingd"]["grpc_status"] == "ok"
    assert services["lightingd"]["details"] == [
        "lightingd service loop online",
        "transport_link_state=online",
    ]
    assert services["uicore"]["grpc_status"] == "error"
    assert "grpc_health=socket_missing" in services["uicore"]["details"]
