from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
CREATE_SCRIPT = ROOT_DIR / "deploy" / "scripts" / "create_update_bundle.sh"
APPLY_SCRIPT = ROOT_DIR / "deploy" / "scripts" / "apply_update_bundle.sh"
MARK_GOOD_SCRIPT = ROOT_DIR / "deploy" / "scripts" / "mark_update_good.sh"
ROLLBACK_SCRIPT = ROOT_DIR / "deploy" / "scripts" / "rollback_last_update.sh"


def _run(cmd: list[str], *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )


def _read_state(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl is required")
def test_apply_mark_good_and_rollback_flow(tmp_path: Path) -> None:
    source_v1 = tmp_path / "source-v1"
    source_v2 = tmp_path / "source-v2"
    output_dir = tmp_path / "bundles"
    state_dir = tmp_path / "state"
    target_root = tmp_path / "target"
    source_v1.mkdir(parents=True)
    source_v2.mkdir(parents=True)
    target_root.mkdir(parents=True)

    (target_root / "version.txt").write_text("legacy", encoding="utf-8")

    (source_v1 / "version.txt").write_text("v1", encoding="utf-8")
    (source_v1 / "service.py").write_text("print('v1')\n", encoding="utf-8")
    (source_v2 / "version.txt").write_text("v2", encoding="utf-8")
    (source_v2 / "service.py").write_text("print('v2')\n", encoding="utf-8")

    private_key = tmp_path / "private.pem"
    public_key = tmp_path / "public.pem"
    gen_private = _run(
        [
            "openssl",
            "genpkey",
            "-algorithm",
            "RSA",
            "-pkeyopt",
            "rsa_keygen_bits:2048",
            "-out",
            str(private_key),
        ]
    )
    assert gen_private.returncode == 0, gen_private.stderr
    gen_public = _run(
        [
            "openssl",
            "rsa",
            "-pubout",
            "-in",
            str(private_key),
            "-out",
            str(public_key),
        ]
    )
    assert gen_public.returncode == 0, gen_public.stderr

    create_v1 = _run(
        [
            str(CREATE_SCRIPT),
            "--source-dir",
            str(source_v1),
            "--output-dir",
            str(output_dir),
            "--version",
            "1.0.0",
            "--private-key",
            str(private_key),
        ]
    )
    assert create_v1.returncode == 0, create_v1.stderr
    payload_v1 = json.loads(create_v1.stdout.strip())

    apply_v1 = _run(
        [
            str(APPLY_SCRIPT),
            "--bundle",
            str(payload_v1["bundle_path"]),
            "--manifest",
            str(payload_v1["manifest_path"]),
            "--signature",
            str(payload_v1["signature_path"]),
            "--public-key",
            str(public_key),
            "--target-root",
            str(target_root),
            "--state-dir",
            str(state_dir),
            "--skip-restart",
            "--force",
        ],
        env=os.environ.copy(),
    )
    assert apply_v1.returncode == 0, apply_v1.stderr
    assert (target_root / "version.txt").read_text(encoding="utf-8") == "v1"

    state_file = state_dir / "update_state.json"
    state = _read_state(state_file)
    assert state["current_version"] == "1.0.0"
    assert state["pending_validation"] is True

    mark_good = _run(
        [
            str(MARK_GOOD_SCRIPT),
            "--state-dir",
            str(state_dir),
            "--expect-version",
            "1.0.0",
        ]
    )
    assert mark_good.returncode == 0, mark_good.stderr
    state = _read_state(state_file)
    assert state["pending_validation"] is False
    assert state["last_known_good_version"] == "1.0.0"

    create_v2 = _run(
        [
            str(CREATE_SCRIPT),
            "--source-dir",
            str(source_v2),
            "--output-dir",
            str(output_dir),
            "--version",
            "2.0.0",
            "--private-key",
            str(private_key),
        ]
    )
    assert create_v2.returncode == 0, create_v2.stderr
    payload_v2 = json.loads(create_v2.stdout.strip())

    apply_v2 = _run(
        [
            str(APPLY_SCRIPT),
            "--bundle",
            str(payload_v2["bundle_path"]),
            "--manifest",
            str(payload_v2["manifest_path"]),
            "--signature",
            str(payload_v2["signature_path"]),
            "--public-key",
            str(public_key),
            "--target-root",
            str(target_root),
            "--state-dir",
            str(state_dir),
            "--skip-restart",
            "--force",
        ]
    )
    assert apply_v2.returncode == 0, apply_v2.stderr
    assert (target_root / "version.txt").read_text(encoding="utf-8") == "v2"

    state = _read_state(state_file)
    assert state["current_version"] == "2.0.0"
    assert state["pending_validation"] is True
    assert Path(str(state["previous_release_path"])).exists()

    rollback = _run(
        [
            str(ROLLBACK_SCRIPT),
            "--target-root",
            str(target_root),
            "--state-dir",
            str(state_dir),
            "--reason",
            "test",
            "--skip-restart",
        ]
    )
    assert rollback.returncode == 0, rollback.stderr
    assert (target_root / "version.txt").read_text(encoding="utf-8") == "v1"

    state = _read_state(state_file)
    assert state["current_version"] == "1.0.0"
    assert state["pending_validation"] is False
    assert state["last_operation"] == "rollback"
