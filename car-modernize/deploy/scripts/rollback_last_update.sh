#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  rollback_last_update.sh [options]

Options:
  --target-root <path>     Application deploy root (default: /opt/retrocar)
  --state-dir <path>       Update state directory (default: /var/lib/retrocar/update)
  --reason <text>          Rollback reason label
  --restart-target <unit>  Optional systemd target/service restart after rollback
  --skip-restart           Do not restart after rollback
  --allow-any-state        Allow rollback even if update is not pending validation
EOF
}

TARGET_ROOT="/opt/retrocar"
STATE_DIR="/var/lib/retrocar/update"
ROLLBACK_REASON="unspecified"
RESTART_TARGET=""
SKIP_RESTART=0
ALLOW_ANY_STATE=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target-root)
      TARGET_ROOT="$2"
      shift 2
      ;;
    --state-dir)
      STATE_DIR="$2"
      shift 2
      ;;
    --reason)
      ROLLBACK_REASON="$2"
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
    --allow-any-state)
      ALLOW_ANY_STATE=1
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

command -v python3 >/dev/null 2>&1 || { echo "python3 not found" >&2; exit 1; }
command -v rsync >/dev/null 2>&1 || { echo "rsync not found" >&2; exit 1; }

STATE_FILE="${STATE_DIR}/update_state.json"
if [[ ! -f "${STATE_FILE}" ]]; then
  echo "State file missing: ${STATE_FILE}" >&2
  exit 1
fi

STATE_JSON="$(python3 - "${STATE_FILE}" <<'PY'
import json
import sys
from pathlib import Path
print(json.dumps(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))))
PY
)"

CURRENT_VERSION="$(python3 - "${STATE_JSON}" <<'PY'
import json
import sys
print(str(json.loads(sys.argv[1]).get("current_version", "")))
PY
)"
PREVIOUS_VERSION="$(python3 - "${STATE_JSON}" <<'PY'
import json
import sys
print(str(json.loads(sys.argv[1]).get("previous_version", "")))
PY
)"
PREVIOUS_RELEASE_PATH="$(python3 - "${STATE_JSON}" <<'PY'
import json
import sys
print(str(json.loads(sys.argv[1]).get("previous_release_path", "")))
PY
)"
PENDING_VALIDATION="$(python3 - "${STATE_JSON}" <<'PY'
import json
import sys
payload = json.loads(sys.argv[1])
print("true" if bool(payload.get("pending_validation", False)) else "false")
PY
)"

if [[ "${ALLOW_ANY_STATE}" -ne 1 && "${PENDING_VALIDATION}" != "true" ]]; then
  echo "Rollback aborted: update is not pending validation" >&2
  exit 1
fi

if [[ -z "${PREVIOUS_RELEASE_PATH}" || ! -d "${PREVIOUS_RELEASE_PATH}" ]]; then
  echo "Rollback source missing: ${PREVIOUS_RELEASE_PATH}" >&2
  exit 1
fi

mkdir -p "${TARGET_ROOT}"
rsync -a --checksum --delete "${PREVIOUS_RELEASE_PATH}/" "${TARGET_ROOT}/"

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

ROLLED_BACK_AT="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
python3 - "${STATE_FILE}" "${CURRENT_VERSION}" "${PREVIOUS_VERSION}" "${PREVIOUS_RELEASE_PATH}" "${ROLLBACK_REASON}" "${ROLLED_BACK_AT}" "${RESTART_TARGET}" "${restart_attempted}" "${restart_ok}" <<'PY'
import json
import sys
from pathlib import Path

state_path = Path(sys.argv[1])
failed_version = sys.argv[2]
rolled_back_to = sys.argv[3]
backup_path = sys.argv[4]
reason = sys.argv[5]
rolled_back_at = sys.argv[6]
restart_target = sys.argv[7]
restart_attempted = sys.argv[8].lower() == "true"
restart_ok = sys.argv[9].lower() == "true"

payload = json.loads(state_path.read_text(encoding="utf-8"))
payload["pending_validation"] = False
payload["failed_version"] = failed_version
payload["current_version"] = rolled_back_to
payload["last_known_good_version"] = rolled_back_to
payload["last_rollback_source_path"] = backup_path
payload["last_rollback_reason"] = reason
payload["last_rollback_at_utc"] = rolled_back_at
payload["restart_target"] = restart_target
payload["restart_attempted"] = restart_attempted
payload["restart_ok"] = restart_ok
payload["last_operation"] = "rollback"
state_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
PY

python3 - "${CURRENT_VERSION}" "${PREVIOUS_VERSION}" "${STATE_FILE}" <<'PY'
import json
import sys

print(
    json.dumps(
        {
            "ok": True,
            "action": "rollback",
            "failed_version": sys.argv[1],
            "current_version": sys.argv[2],
            "state_file": sys.argv[3],
            "pending_validation": False,
        }
    )
)
PY
