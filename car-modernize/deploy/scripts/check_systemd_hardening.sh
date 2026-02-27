#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  check_systemd_hardening.sh [options]

Options:
  --unit-dir <path>          Directory containing RetroCAR unit files (default: deploy/systemd)
  --report-dir <path>        Optional directory for security reports (`systemd-analyze security`)
  --run-systemd-analyze      Run `systemd-analyze security` when available
EOF
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

UNIT_DIR="${REPO_ROOT}/deploy/systemd"
REPORT_DIR=""
RUN_SYSTEMD_ANALYZE=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --unit-dir)
      UNIT_DIR="$2"
      shift 2
      ;;
    --report-dir)
      REPORT_DIR="$2"
      shift 2
      ;;
    --run-systemd-analyze)
      RUN_SYSTEMD_ANALYZE=1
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

if [[ ! -d "${UNIT_DIR}" ]]; then
  echo "Unit directory missing: ${UNIT_DIR}" >&2
  exit 1
fi

if [[ -n "${REPORT_DIR}" ]]; then
  mkdir -p "${REPORT_DIR}"
fi

required_directives=(
  "NoNewPrivileges="
  "PrivateTmp="
  "ProtectSystem="
  "ProtectHome="
  "ProtectKernelTunables="
  "ProtectKernelModules="
  "ProtectControlGroups="
  "LockPersonality="
  "RestrictSUIDSGID="
  "RestrictRealtime="
  "RestrictNamespaces="
  "SystemCallArchitectures="
  "SystemCallFilter="
  "RestrictAddressFamilies="
  "ReadWritePaths="
)

allowed_rw_prefixes=(
  "/opt/retrocar"
  "/run/retrocar"
  "/var/lib/retrocar"
  "/var/log/retrocar"
)

unit_paths="$(find "${UNIT_DIR}" -maxdepth 1 -type f -name 'retrocar-*.service' | sort)"
if [[ -z "${unit_paths}" ]]; then
  echo "No RetroCAR service units found in ${UNIT_DIR}" >&2
  exit 1
fi

overall_ok=true
results_json="["
first_result=1

while IFS= read -r unit_path; do
  [[ -z "${unit_path}" ]] && continue
  unit_name="$(basename "${unit_path}")"
  missing=""
  rw_bad_paths=""
  unit_ok=true

  for directive in "${required_directives[@]}"; do
    if ! grep -Eq "^[[:space:]]*${directive}" "${unit_path}"; then
      if [[ -n "${missing}" ]]; then
        missing="${missing},"
      fi
      missing="${missing}${directive%*=}"
      unit_ok=false
    fi
  done

  rw_line="$(grep -E "^[[:space:]]*ReadWritePaths=" "${unit_path}" | tail -n 1 || true)"
  rw_values="${rw_line#*=}"
  for raw_path in ${rw_values}; do
    [[ -z "${raw_path}" ]] && continue
    path_ok=false
    for prefix in "${allowed_rw_prefixes[@]}"; do
      if [[ "${raw_path}" == "${prefix}"* ]]; then
        path_ok=true
        break
      fi
    done
    if [[ "${path_ok}" == "false" ]]; then
      if [[ -n "${rw_bad_paths}" ]]; then
        rw_bad_paths="${rw_bad_paths},"
      fi
      rw_bad_paths="${rw_bad_paths}${raw_path}"
      unit_ok=false
    fi
  done

  analyze_report=""
  if [[ "${RUN_SYSTEMD_ANALYZE}" -eq 1 ]] && command -v systemd-analyze >/dev/null 2>&1; then
    if [[ -n "${REPORT_DIR}" ]]; then
      analyze_report="${REPORT_DIR}/${unit_name}.security.txt"
      systemd-analyze security "${unit_name}" > "${analyze_report}" 2>&1 || true
    else
      analyze_report="inline"
    fi
  fi

  if [[ "${unit_ok}" == "false" ]]; then
    overall_ok=false
  fi

  item_json="$(python3 - "${unit_name}" "${unit_ok}" "${missing}" "${rw_bad_paths}" "${analyze_report}" <<'PY'
import json
import sys
print(
    json.dumps(
        {
            "unit": sys.argv[1],
            "ok": sys.argv[2].lower() == "true",
            "missing_directives": [x for x in sys.argv[3].split(",") if x],
            "unexpected_readwrite_paths": [x for x in sys.argv[4].split(",") if x],
            "systemd_analyze_report": sys.argv[5],
        }
    )
)
PY
)"

  if [[ "${first_result}" -eq 0 ]]; then
    results_json="${results_json},"
  fi
  first_result=0
  results_json="${results_json}${item_json}"
done <<< "${unit_paths}"

results_json="${results_json}]"

python3 - "${overall_ok}" "${UNIT_DIR}" "${RUN_SYSTEMD_ANALYZE}" "${results_json}" <<'PY'
import json
import sys

print(
    json.dumps(
        {
            "ok": sys.argv[1].lower() == "true",
            "unit_dir": sys.argv[2],
            "systemd_analyze_requested": sys.argv[3] == "1",
            "results": json.loads(sys.argv[4]),
        }
    )
)
PY

if [[ "${overall_ok}" == "false" ]]; then
  exit 1
fi
