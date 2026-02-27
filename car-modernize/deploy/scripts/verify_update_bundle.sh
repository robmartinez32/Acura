#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  verify_update_bundle.sh --bundle <path> --manifest <path> --signature <path> --public-key <path>
EOF
}

BUNDLE_PATH=""
MANIFEST_PATH=""
SIGNATURE_PATH=""
PUBLIC_KEY=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --bundle)
      BUNDLE_PATH="$2"
      shift 2
      ;;
    --manifest)
      MANIFEST_PATH="$2"
      shift 2
      ;;
    --signature)
      SIGNATURE_PATH="$2"
      shift 2
      ;;
    --public-key)
      PUBLIC_KEY="$2"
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

if [[ -z "${BUNDLE_PATH}" || -z "${MANIFEST_PATH}" || -z "${SIGNATURE_PATH}" || -z "${PUBLIC_KEY}" ]]; then
  echo "Missing required arguments" >&2
  usage
  exit 1
fi

if [[ ! -f "${BUNDLE_PATH}" || ! -f "${MANIFEST_PATH}" || ! -f "${SIGNATURE_PATH}" || ! -f "${PUBLIC_KEY}" ]]; then
  echo "Bundle/manifest/signature/public-key path missing" >&2
  exit 1
fi

command -v openssl >/dev/null 2>&1 || { echo "openssl not found" >&2; exit 1; }
command -v sha256sum >/dev/null 2>&1 || { echo "sha256sum not found" >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "python3 not found" >&2; exit 1; }

if ! openssl dgst -sha256 -verify "${PUBLIC_KEY}" -signature "${SIGNATURE_PATH}" "${MANIFEST_PATH}" >/dev/null 2>&1; then
  echo "Manifest signature verification failed" >&2
  exit 1
fi

MANIFEST_JSON="$(python3 - "${MANIFEST_PATH}" <<'PY'
import json
import sys
from pathlib import Path

payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
print(json.dumps({
    "version": str(payload.get("version", "")),
    "bundle_file": str(payload.get("bundle_file", "")),
    "bundle_sha256": str(payload.get("bundle_sha256", "")),
}))
PY
)"

MANIFEST_VERSION="$(python3 - "${MANIFEST_JSON}" <<'PY'
import json
import sys
payload = json.loads(sys.argv[1])
print(payload.get("version", ""))
PY
)"
MANIFEST_BUNDLE_FILE="$(python3 - "${MANIFEST_JSON}" <<'PY'
import json
import sys
payload = json.loads(sys.argv[1])
print(payload.get("bundle_file", ""))
PY
)"
MANIFEST_SHA256="$(python3 - "${MANIFEST_JSON}" <<'PY'
import json
import sys
payload = json.loads(sys.argv[1])
print(payload.get("bundle_sha256", ""))
PY
)"

if [[ -z "${MANIFEST_VERSION}" || -z "${MANIFEST_BUNDLE_FILE}" || -z "${MANIFEST_SHA256}" ]]; then
  echo "Manifest missing required fields" >&2
  exit 1
fi

BUNDLE_BASENAME="$(basename "${BUNDLE_PATH}")"
if [[ "${BUNDLE_BASENAME}" != "${MANIFEST_BUNDLE_FILE}" ]]; then
  echo "Manifest bundle_file mismatch: expected ${MANIFEST_BUNDLE_FILE}, got ${BUNDLE_BASENAME}" >&2
  exit 1
fi

ACTUAL_SHA256="$(sha256sum "${BUNDLE_PATH}" | awk '{print $1}')"
if [[ "${ACTUAL_SHA256}" != "${MANIFEST_SHA256}" ]]; then
  echo "Bundle hash mismatch" >&2
  exit 1
fi

python3 - "${MANIFEST_VERSION}" "${BUNDLE_PATH}" "${ACTUAL_SHA256}" <<'PY'
import json
import sys

print(
    json.dumps(
        {
            "ok": True,
            "version": sys.argv[1],
            "bundle_path": sys.argv[2],
            "bundle_sha256": sys.argv[3],
        }
    )
)
PY
