#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  check_update_health.sh [options]

Options:
  --state-dir <path>          Update state directory (default: /var/lib/retrocar/update)
  --target-root <path>        Application deploy root (default: /opt/retrocar)
  --rollback-script <path>    Rollback script path (default: deploy/scripts/rollback_last_update.sh)
  --restart-target <unit>     Restart target passed to rollback script (default: retrocar-stack.target)
  --service <unit>            Service unit to health-check (repeatable)
  --systemctl-bin <path>      systemctl binary (default: systemctl)
  --allow-nonpending          Run checks even when update is not pending validation
  --dry-run                   Do not execute rollback, only report status
EOF
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

STATE_DIR="/var/lib/retrocar/update"
TARGET_ROOT="/opt/retrocar"
ROLLBACK_SCRIPT="${SCRIPT_DIR}/rollback_last_update.sh"
RESTART_TARGET="retrocar-stack.target"
SYSTEMCTL_BIN="systemctl"
ALLOW_NONPENDING=0
DRY_RUN=0

SERVICES=()
DEFAULT_SERVICES=(
  "retrocar-diagd.service"
  "retrocar-python@telemetryd.service"
  "retrocar-python@storaged.service"
  "retrocar-python@lightingd.service"
  "retrocar-python@headlightd.service"
  "retrocar-python@voiced.service"
  "retrocar-uicore.service"
)

while [[ $# -gt 0 ]]; do
  case "$1" in
    --state-dir)
      STATE_DIR="$2"
      shift 2
      ;;
    --target-root)
      TARGET_ROOT="$2"
      shift 2
      ;;
    --rollback-script)
      ROLLBACK_SCRIPT="$2"
      shift 2
      ;;
    --restart-target)
      RESTART_TARGET="$2"
      shift 2
      ;;
    --service)
      SERVICES+=("$2")
      shift 2
      ;;
    --systemctl-bin)
      SYSTEMCTL_BIN="$2"
      shift 2
      ;;
    --allow-nonpending)
      ALLOW_NONPENDING=1
      shift
      ;;
    --dry-run)
      DRY_RUN=1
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

if [[ "${#SERVICES[@]}" -eq 0 ]]; then
  SERVICES=("${DEFAULT_SERVICES[@]}")
fi

STATE_FILE="${STATE_DIR}/update_state.json"
if [[ ! -f "${STATE_FILE}" ]]; then
  python3 - <<'PY'
import json
print(json.dumps({"ok": True, "action": "noop", "reason": "state_missing"}))
PY
  exit 0
fi

PENDING_VALIDATION="$(python3 - "${STATE_FILE}" <<'PY'
import json
import sys
from pathlib import Path
payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
print("true" if bool(payload.get("pending_validation", False)) else "false")
PY
)"
CURRENT_VERSION="$(python3 - "${STATE_FILE}" <<'PY'
import json
import sys
from pathlib import Path
payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
print(str(payload.get("current_version", "")))
PY
)"

if [[ "${ALLOW_NONPENDING}" -ne 1 && "${PENDING_VALIDATION}" != "true" ]]; then
  python3 - "${CURRENT_VERSION}" <<'PY'
import json
import sys
print(json.dumps({"ok": True, "action": "noop", "reason": "not_pending", "current_version": sys.argv[1]}))
PY
  exit 0
fi

if ! command -v "${SYSTEMCTL_BIN}" >/dev/null 2>&1; then
  python3 - "${CURRENT_VERSION}" <<'PY'
import json
import sys
print(json.dumps({"ok": False, "action": "noop", "reason": "systemctl_missing", "current_version": sys.argv[1]}))
PY
  exit 1
fi

FAILED_SERVICES=()
HEALTH_LINES=()
for service in "${SERVICES[@]}"; do
  status="$("${SYSTEMCTL_BIN}" is-active "${service}" 2>/dev/null || true)"
  if [[ "${status}" != "active" ]]; then
    FAILED_SERVICES+=("${service}:${status:-unknown}")
  fi
  HEALTH_LINES+=("${service}=${status:-unknown}")
done

if [[ "${#FAILED_SERVICES[@]}" -eq 0 ]]; then
  health_summary="$(printf "%s," "${HEALTH_LINES[@]}")"
  health_summary="${health_summary%,}"
  python3 - "${CURRENT_VERSION}" "${health_summary}" <<'PY'
import json
import sys
print(json.dumps({"ok": True, "action": "healthy", "current_version": sys.argv[1], "service_status": sys.argv[2]}))
PY
  exit 0
fi

failed_summary="$(printf "%s," "${FAILED_SERVICES[@]}")"
failed_summary="${failed_summary%,}"

if [[ "${DRY_RUN}" -eq 1 ]]; then
  python3 - "${CURRENT_VERSION}" "${failed_summary}" <<'PY'
import json
import sys
print(json.dumps({
    "ok": False,
    "action": "rollback_required",
    "current_version": sys.argv[1],
    "failed_services": sys.argv[2],
    "dry_run": True,
}))
PY
  exit 1
fi

if [[ ! -x "${ROLLBACK_SCRIPT}" ]]; then
  echo "Rollback script not executable: ${ROLLBACK_SCRIPT}" >&2
  exit 1
fi

reason="pending_update_health_failure:${failed_summary}"
rollback_output="$("${ROLLBACK_SCRIPT}" \
  --target-root "${TARGET_ROOT}" \
  --state-dir "${STATE_DIR}" \
  --reason "${reason}" \
  --restart-target "${RESTART_TARGET}" \
  --allow-any-state)"

python3 - "${CURRENT_VERSION}" "${failed_summary}" "${rollback_output}" <<'PY'
import json
import sys

rollback_payload = {}
try:
    rollback_payload = json.loads(sys.argv[3])
except json.JSONDecodeError:
    rollback_payload = {"raw": sys.argv[3]}

print(
    json.dumps(
        {
            "ok": False,
            "action": "rollback_executed",
            "failed_version": sys.argv[1],
            "failed_services": sys.argv[2],
            "rollback": rollback_payload,
        }
    )
)
PY

