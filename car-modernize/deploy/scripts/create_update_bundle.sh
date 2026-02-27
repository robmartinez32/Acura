#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  create_update_bundle.sh --version <version> --private-key <path> [options]

Options:
  --source-dir <path>   Source directory to archive (default: /opt/retrocar)
  --output-dir <path>   Output directory for bundle/manifest/signature (default: ./dist/updates)
  --version <value>     Bundle version label (required)
  --private-key <path>  PEM private key path used for manifest signature (required)
EOF
}

SOURCE_DIR="/opt/retrocar"
OUTPUT_DIR="./dist/updates"
VERSION=""
PRIVATE_KEY=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --source-dir)
      SOURCE_DIR="$2"
      shift 2
      ;;
    --output-dir)
      OUTPUT_DIR="$2"
      shift 2
      ;;
    --version)
      VERSION="$2"
      shift 2
      ;;
    --private-key)
      PRIVATE_KEY="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage
      exit 1
      ;;
  esac
done

if [[ -z "${VERSION}" || -z "${PRIVATE_KEY}" ]]; then
  echo "Missing required --version or --private-key" >&2
  usage
  exit 1
fi

if [[ ! -d "${SOURCE_DIR}" ]]; then
  echo "Source directory does not exist: ${SOURCE_DIR}" >&2
  exit 1
fi

if [[ ! -f "${PRIVATE_KEY}" ]]; then
  echo "Private key not found: ${PRIVATE_KEY}" >&2
  exit 1
fi

command -v openssl >/dev/null 2>&1 || { echo "openssl not found" >&2; exit 1; }
command -v sha256sum >/dev/null 2>&1 || { echo "sha256sum not found" >&2; exit 1; }
command -v tar >/dev/null 2>&1 || { echo "tar not found" >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "python3 not found" >&2; exit 1; }

mkdir -p "${OUTPUT_DIR}"

BUNDLE_BASENAME="retrocar-${VERSION}.tar.gz"
MANIFEST_BASENAME="retrocar-${VERSION}.manifest.json"
SIGNATURE_BASENAME="retrocar-${VERSION}.manifest.sig"

BUNDLE_PATH="${OUTPUT_DIR}/${BUNDLE_BASENAME}"
MANIFEST_PATH="${OUTPUT_DIR}/${MANIFEST_BASENAME}"
SIGNATURE_PATH="${OUTPUT_DIR}/${SIGNATURE_BASENAME}"

tar -C "${SOURCE_DIR}" -czf "${BUNDLE_PATH}" .
BUNDLE_SHA256="$(sha256sum "${BUNDLE_PATH}" | awk '{print $1}')"
CREATED_AT="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

python3 - "${MANIFEST_PATH}" "${VERSION}" "${BUNDLE_BASENAME}" "${BUNDLE_SHA256}" "${CREATED_AT}" <<'PY'
import json
import sys
from pathlib import Path

manifest_path = Path(sys.argv[1])
payload = {
    "version": sys.argv[2],
    "bundle_file": sys.argv[3],
    "bundle_sha256": sys.argv[4],
    "created_at_utc": sys.argv[5],
}
manifest_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
PY

openssl dgst -sha256 -sign "${PRIVATE_KEY}" -out "${SIGNATURE_PATH}" "${MANIFEST_PATH}"

python3 - "${VERSION}" "${BUNDLE_PATH}" "${MANIFEST_PATH}" "${SIGNATURE_PATH}" "${BUNDLE_SHA256}" <<'PY'
import json
import sys

print(
    json.dumps(
        {
            "ok": True,
            "version": sys.argv[1],
            "bundle_path": sys.argv[2],
            "manifest_path": sys.argv[3],
            "signature_path": sys.argv[4],
            "bundle_sha256": sys.argv[5],
        }
    )
)
PY
