from __future__ import annotations

from pathlib import Path


def test_vehicle_proto_contains_health_service() -> None:
    root_dir = Path(__file__).resolve().parents[2]
    proto_file = root_dir / "proto" / "vehicle.proto"

    content = proto_file.read_text(encoding="utf-8")

    assert "service HealthService" in content
    assert "rpc GetHealth(Empty) returns (HealthReport);" in content
