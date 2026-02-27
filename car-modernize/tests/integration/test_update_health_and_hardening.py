from __future__ import annotations

import json
import stat
import subprocess
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
HEALTH_SCRIPT = ROOT_DIR / "deploy" / "scripts" / "check_update_health.sh"
HARDENING_SCRIPT = ROOT_DIR / "deploy" / "scripts" / "check_systemd_hardening.sh"


def _run(cmd: list[str], *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )


def test_check_update_health_executes_rollback_with_failed_service(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    target_root = tmp_path / "target"
    backup_root = state_dir / "backups" / "snapshot-v1"
    state_dir.mkdir(parents=True)
    target_root.mkdir(parents=True)
    backup_root.mkdir(parents=True)

    (target_root / "version.txt").write_text("v2", encoding="utf-8")
    (backup_root / "version.txt").write_text("v1", encoding="utf-8")

    state_payload = {
        "current_version": "2.0.0",
        "previous_version": "1.0.0",
        "previous_release_path": str(backup_root),
        "pending_validation": True,
    }
    (state_dir / "update_state.json").write_text(
        json.dumps(state_payload, indent=2),
        encoding="utf-8",
    )

    fake_systemctl = tmp_path / "fake-systemctl.sh"
    fake_systemctl.write_text(
        """#!/usr/bin/env bash
if [[ "$1" == "is-active" && "$2" == "retrocar-diagd.service" ]]; then
  echo "failed"
  exit 3
fi
echo "active"
exit 0
""",
        encoding="utf-8",
    )
    fake_systemctl.chmod(fake_systemctl.stat().st_mode | stat.S_IXUSR)

    result = _run(
        [
            str(HEALTH_SCRIPT),
            "--state-dir",
            str(state_dir),
            "--target-root",
            str(target_root),
            "--systemctl-bin",
            str(fake_systemctl),
            "--service",
            "retrocar-diagd.service",
        ]
    )
    assert result.returncode == 0, result.stderr

    payload = json.loads(result.stdout.strip())
    assert payload["action"] == "rollback_executed"
    assert "retrocar-diagd.service:failed" in payload["failed_services"]
    assert (target_root / "version.txt").read_text(encoding="utf-8") == "v1"

    updated_state = json.loads((state_dir / "update_state.json").read_text(encoding="utf-8"))
    assert updated_state["current_version"] == "1.0.0"
    assert updated_state["pending_validation"] is False
    assert updated_state["last_operation"] == "rollback"


def test_check_systemd_hardening_reports_failures_and_success(tmp_path: Path) -> None:
    unit_dir = tmp_path / "units"
    unit_dir.mkdir(parents=True)

    good_unit = unit_dir / "retrocar-good.service"
    good_unit.write_text(
        """[Unit]
Description=Good
[Service]
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
LockPersonality=true
RestrictSUIDSGID=true
RestrictRealtime=true
RestrictNamespaces=true
SystemCallArchitectures=native
SystemCallFilter=@system-service
RestrictAddressFamilies=AF_UNIX
ReadWritePaths=/run/retrocar /var/lib/retrocar /var/log/retrocar
""",
        encoding="utf-8",
    )

    bad_unit = unit_dir / "retrocar-bad.service"
    bad_unit.write_text(
        """[Unit]
Description=Bad
[Service]
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
LockPersonality=true
RestrictSUIDSGID=true
RestrictRealtime=true
RestrictNamespaces=true
SystemCallArchitectures=native
SystemCallFilter=@system-service
RestrictAddressFamilies=AF_UNIX
ReadWritePaths=/etc
""",
        encoding="utf-8",
    )

    failed = _run([str(HARDENING_SCRIPT), "--unit-dir", str(unit_dir)])
    assert failed.returncode == 1
    failed_payload = json.loads(failed.stdout.strip())
    assert failed_payload["ok"] is False
    results = {item["unit"]: item for item in failed_payload["results"]}
    assert results["retrocar-bad.service"]["ok"] is False
    assert "ProtectHome" in results["retrocar-bad.service"]["missing_directives"]
    assert "/etc" in results["retrocar-bad.service"]["unexpected_readwrite_paths"]

    bad_unit.unlink()
    passed = _run([str(HARDENING_SCRIPT), "--unit-dir", str(unit_dir)])
    assert passed.returncode == 0
    passed_payload = json.loads(passed.stdout.strip())
    assert passed_payload["ok"] is True
