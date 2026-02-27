from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
CREATE_SCRIPT = ROOT_DIR / "deploy" / "scripts" / "create_update_bundle.sh"
VERIFY_SCRIPT = ROOT_DIR / "deploy" / "scripts" / "verify_update_bundle.sh"


def _run(cmd: list[str], *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )


@pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl is required")
def test_create_and_verify_update_bundle(tmp_path: Path) -> None:
    source_dir = tmp_path / "source"
    output_dir = tmp_path / "out"
    source_dir.mkdir(parents=True)
    (source_dir / "VERSION").write_text("v-test", encoding="utf-8")
    (source_dir / "service.py").write_text("print('retrocar')\n", encoding="utf-8")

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

    create = _run(
        [
            str(CREATE_SCRIPT),
            "--source-dir",
            str(source_dir),
            "--output-dir",
            str(output_dir),
            "--version",
            "1.2.3-test",
            "--private-key",
            str(private_key),
        ],
        env=os.environ.copy(),
    )
    assert create.returncode == 0, create.stderr

    payload = json.loads(create.stdout.strip())
    bundle_path = Path(str(payload["bundle_path"]))
    manifest_path = Path(str(payload["manifest_path"]))
    signature_path = Path(str(payload["signature_path"]))
    assert bundle_path.exists()
    assert manifest_path.exists()
    assert signature_path.exists()

    verify = _run(
        [
            str(VERIFY_SCRIPT),
            "--bundle",
            str(bundle_path),
            "--manifest",
            str(manifest_path),
            "--signature",
            str(signature_path),
            "--public-key",
            str(public_key),
        ]
    )
    assert verify.returncode == 0, verify.stderr
    verify_payload = json.loads(verify.stdout.strip())
    assert verify_payload["ok"] is True
    assert verify_payload["version"] == "1.2.3-test"

    with bundle_path.open("ab") as handle:
        handle.write(b"tamper")

    verify_tampered = _run(
        [
            str(VERIFY_SCRIPT),
            "--bundle",
            str(bundle_path),
            "--manifest",
            str(manifest_path),
            "--signature",
            str(signature_path),
            "--public-key",
            str(public_key),
        ]
    )
    assert verify_tampered.returncode != 0
