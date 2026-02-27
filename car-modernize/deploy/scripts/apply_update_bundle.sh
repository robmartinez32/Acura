#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  apply_update_bundle.sh --bundle <path> --manifest <path> --signature <path> --public-key <path> [options]

Options:
  --target-root <path>      Application deploy root (default: /opt/retrocar)
  --state-dir <path>        Update state directory (default: /var/lib/retrocar/update)
  --verify-script <path>    Verification script path (default: deploy/scripts/verify_update_bundle.sh)
  --restart-target <unit>   Optional systemd target/service to restart after apply
  --skip-restart            Do not restart any unit after apply
  --force                   Replace existing staged release dir for this version
EOF
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERIFY_SCRIPT="${SCRIPT_DIR}/verify_update_bundle.sh"

BUNDLE_PATH=""
MANIFEST_PATH=""
SIGNATURE_PATH=""
PUBLIC_KEY_PATH=""
TARGET_ROOT="/opt/retrocar"
STATE_DIR="/var/lib/retrocar/update"
RESTART_TARGET=""
SKIP_RESTART=0
FORCE_STAGE_REPLACE=0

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
      PUBLIC_KEY_PATH="$2"
      shift 2
      ;;
    --target-root)
      TARGET_ROOT="$2"
      shift 2
      ;;
    --state-dir)
      STATE_DIR="$2"
      shift 2
      ;;
    --verify-script)
      VERIFY_SCRIPT="$2"
      shift 2
      ;;
    --restart-target)
      RESTART_TARGET="$2"
      shift 2
      ;;
    --skip-restart)
      SKIP_RESTART=1
      shift
      ;;
    --force)
      FORCE_STAGE_REPLACE=1
      shift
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

if [[ -z "${BUNDLE_PATH}" || -z "${MANIFEST_PATH}" || -z "${SIGNATURE_PATH}" || -z "${PUBLIC_KEY_PATH}" ]]; then
  echo "Missing required bundle/manifest/signature/public-key arguments" >&2
  usage
  exit 1
fi

if [[ ! -x "${VERIFY_SCRIPT}" ]]; then
  echo "Verify script not executable: ${VERIFY_SCRIPT}" >&2
  exit 1
fi

command -v python3 >/dev/null 2>&1 || { echo "python3 not found" >&2; exit 1; }
command -v rsync >/dev/null 2>&1 || { echo "rsync not found" >&2; exit 1; }
command -v tar >/dev/null 2>&1 || { echo "tar not found" >&2; exit 1; }

"${VERIFY_SCRIPT}" \
  --bundle "${BUNDLE_PATH}" \
  --manifest "${MANIFEST_PATH}" \
  --signature "${SIGNATURE_PATH}" \
  --public-key "${PUBLIC_KEY_PATH}" >/dev/null

MANIFEST_VERSION="$(python3 - "${MANIFEST_PATH}" <<'PY'
import json
import sys
from pathlib import Path

payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
print(str(payload.get("version", "")))
PY
)"

if [[ -z "${MANIFEST_VERSION}" ]]; then
  echo "Manifest version is missing" >&2
  exit 1
fi

STATE_FILE="${STATE_DIR}/update_state.json"
RELEASES_DIR="${STATE_DIR}/releases"
BACKUPS_DIR="${STATE_DIR}/backups"
STAGED_RELEASE_PATH="${RELEASES_DIR}/${MANIFEST_VERSION}"
mkdir -p "${RELEASES_DIR}" "${BACKUPS_DIR}"

PREVIOUS_VERSION=""
if [[ -f "${STATE_FILE}" ]]; then
  PREVIOUS_VERSION="$(python3 - "${STATE_FILE}" <<'PY'
import json
import sys
from pathlib import Path

payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
print(str(payload.get("current_version", "")))
PY
)"
fi

if [[ -d "${STAGED_RELEASE_PATH}" ]]; then
  if [[ "${FORCE_STAGE_REPLACE}" -eq 1 ]]; then
    rm -rf "${STAGED_RELEASE_PATH}"
  else
    echo "Staged release already exists: ${STAGED_RELEASE_PATH} (use --force to replace)" >&2
    exit 1
  fi
fi

mkdir -p "${STAGED_RELEASE_PATH}"
tar -C "${STAGED_RELEASE_PATH}" -xzf "${BUNDLE_PATH}"

BACKUP_PATH=""
if [[ -d "${TARGET_ROOT}" ]] && [[ -n "$(ls -A "${TARGET_ROOT}" 2>/dev/null)" ]]; then
  backup_tag="$(date -u +%Y%m%dT%H%M%SZ)"
  previous_label="${PREVIOUS_VERSION:-preupdate}"
  BACKUP_PATH="${BACKUPS_DIR}/${backup_tag}-${previous_label}"
  mkdir -p "${BACKUP_PATH}"
  rsync -a --checksum --delete "${TARGET_ROOT}/" "${BACKUP_PATH}/"
fi

mkdir -p "${TARGET_ROOT}"
rsync -a --checksum --delete "${STAGED_RELEASE_PATH}/" "${TARGET_ROOT}/"

restart_attempted=false
restart_ok=false
if [[ "${SKIP_RESTART}" -eq 0 && -n "${RESTART_TARGET}" ]]; then
  restart_attempted=true
  if command -v systemctl >/dev/null 2>&1; then
    systemctl daemon-reload || true
    if systemctl restart "${RESTART_TARGET}"; then
      restart_ok=true
    fi
  fi
fi

APPLIED_AT="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
python3 - "${STATE_FILE}" "${MANIFEST_VERSION}" "${PREVIOUS_VERSION}" "${BACKUP_PATH}" "${APPLIED_AT}" "${RESTART_TARGET}" "${restart_attempted}" "${restart_ok}" <<'PY'
import json
import sys
from pathlib import Path

state_path = Path(sys.argv[1])
payload = {
    "current_version": sys.argv[2],
    "previous_version": sys.argv[3],
    "previous_release_path": sys.argv[4],
    "pending_validation": True,
    "applied_at_utc": sys.argv[5],
    "restart_target": sys.argv[6],
    "restart_attempted": sys.argv[7].lower() == "true",
    "restart_ok": sys.argv[8].lower() == "true",
    "last_operation": "apply",
}
state_path.parent.mkdir(parents=True, exist_ok=True)
state_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
PY

python3 - "${MANIFEST_VERSION}" "${TARGET_ROOT}" "${STATE_FILE}" "${BACKUP_PATH}" <<'PY'
import json
import sys

print(
    json.dumps(
        {
            "ok": True,
            "action": "apply",
            "current_version": sys.argv[1],
            "target_root": sys.argv[2],
            "state_file": sys.argv[3],
            "backup_path": sys.argv[4],
            "pending_validation": True,
        }
    )
)
PY
