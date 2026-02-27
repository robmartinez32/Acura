#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  mark_update_good.sh [options]

Options:
  --state-dir <path>        Update state directory (default: /var/lib/retrocar/update)
  --expect-version <value>  Optional expected current version guard
  --keep-backups <count>    Number of backup directories to keep (default: 5)
EOF
}

STATE_DIR="/var/lib/retrocar/update"
EXPECT_VERSION=""
KEEP_BACKUPS=5

while [[ $# -gt 0 ]]; do
  case "$1" in
    --state-dir)
      STATE_DIR="$2"
      shift 2
      ;;
    --expect-version)
      EXPECT_VERSION="$2"
      shift 2
      ;;
    --keep-backups)
      KEEP_BACKUPS="$2"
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

command -v python3 >/dev/null 2>&1 || { echo "python3 not found" >&2; exit 1; }

STATE_FILE="${STATE_DIR}/update_state.json"
BACKUPS_DIR="${STATE_DIR}/backups"

if [[ ! -f "${STATE_FILE}" ]]; then
  echo "State file missing: ${STATE_FILE}" >&2
  exit 1
fi

CURRENT_VERSION="$(python3 - "${STATE_FILE}" <<'PY'
import json
import sys
from pathlib import Path
payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
print(str(payload.get("current_version", "")))
PY
)"

if [[ -z "${CURRENT_VERSION}" ]]; then
  echo "Current version missing in state file" >&2
  exit 1
fi

if [[ -n "${EXPECT_VERSION}" && "${EXPECT_VERSION}" != "${CURRENT_VERSION}" ]]; then
  echo "Expected version ${EXPECT_VERSION} but state has ${CURRENT_VERSION}" >&2
  exit 1
fi

CONFIRMED_AT="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
python3 - "${STATE_FILE}" "${CONFIRMED_AT}" <<'PY'
import json
import sys
from pathlib import Path

state_path = Path(sys.argv[1])
payload = json.loads(state_path.read_text(encoding="utf-8"))
payload["pending_validation"] = False
payload["last_known_good_version"] = str(payload.get("current_version", ""))
payload["last_confirmed_at_utc"] = sys.argv[2]
payload["last_operation"] = "mark_good"
state_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
PY

if [[ -d "${BACKUPS_DIR}" ]]; then
  if [[ "${KEEP_BACKUPS}" =~ ^[0-9]+$ ]]; then
    backup_paths="$(ls -1dt "${BACKUPS_DIR}"/* 2>/dev/null || true)"
    index=0
    while IFS= read -r path; do
      [[ -z "${path}" ]] && continue
      index=$((index + 1))
      if [[ "${index}" -le "${KEEP_BACKUPS}" ]]; then
        continue
      fi
      rm -rf "${path}"
    done <<< "${backup_paths}"
  fi
fi

python3 - "${CURRENT_VERSION}" "${STATE_FILE}" <<'PY'
import json
import sys

print(
    json.dumps(
        {
            "ok": True,
            "action": "mark_good",
            "current_version": sys.argv[1],
            "state_file": sys.argv[2],
            "pending_validation": False,
        }
    )
)
PY
