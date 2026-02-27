from __future__ import annotations

from pathlib import Path

from common_py import ServiceRuntime, ServiceRuntimeConfig


def test_load_config_missing_file_returns_empty(tmp_path: Path) -> None:
    cfg = ServiceRuntimeConfig(
        service_name="testsvc",
        config_path=tmp_path / "missing.json",
        heartbeat_path=tmp_path / "hb",
    )
    runtime = ServiceRuntime(cfg)
    runtime.setup_logging()

    result = runtime.load_config()

    assert result == {}


def test_load_config_with_json_returns_mapping(tmp_path: Path) -> None:
    config_file = tmp_path / "service.json"
    config_file.write_text('{"tick_interval_s": 1.5}', encoding="utf-8")

    cfg = ServiceRuntimeConfig(
        service_name="testsvc",
        config_path=config_file,
        heartbeat_path=tmp_path / "hb",
    )
    runtime = ServiceRuntime(cfg)
    runtime.setup_logging()

    result = runtime.load_config()

    assert result["tick_interval_s"] == 1.5
