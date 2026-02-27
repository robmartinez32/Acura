from __future__ import annotations

from pathlib import Path


def test_python_proto_stubs_generated() -> None:
    root_dir = Path(__file__).resolve().parents[2]
    gen_dir = root_dir / "gen" / "python"

    vehicle_pb2 = gen_dir / "vehicle_pb2.py"
    vehicle_pb2_grpc = gen_dir / "vehicle_pb2_grpc.py"

    assert vehicle_pb2.exists(), (
        "Missing gen/python/vehicle_pb2.py; run scripts/generate_proto.sh"
    )
    assert vehicle_pb2_grpc.exists(), (
        "Missing gen/python/vehicle_pb2_grpc.py; run scripts/generate_proto.sh"
    )
