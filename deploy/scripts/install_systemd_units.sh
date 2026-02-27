#!/usr/bin/env bash
set -euo pipefail

DRY_RUN=0
ENABLE_UNITS=0
START_TARGET=0

SERVICES=(diagd telemetryd storaged lightingd headlightd voiced uicore)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
SRC_DIR="${REPO_ROOT}/deploy/systemd"
DST_DIR="/etc/systemd/system"

usage() {
  cat <<'EOF'
Usage: install_systemd_units.sh [options]

Options:
  --enable      Enable retrocar target + service instances
  --start       Start retrocar target after install
  --dry-run     Print commands without applying changes
  -h, --help    Show this help
EOF
}

log() {
  printf '[retrocar-systemd] %s\n' "$*"
}

run_cmd() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf '+'
    printf ' %q' "$@"
    printf '\n'
    return 0
  fi
  "$@"
}

ensure_root() {
  if [[ "${EUID}" -ne 0 ]]; then
    echo "This script must be run as root." >&2
    exit 1
  fi
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --enable)
        ENABLE_UNITS=1
        shift
        ;;
      --start)
        START_TARGET=1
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
}

install_base_units() {
  log "Installing base systemd units"
  run_cmd install -Dm0644 "${SRC_DIR}/retrocar.target" "${DST_DIR}/retrocar.target"
  run_cmd install -Dm0644 "${SRC_DIR}/retrocar@.service" "${DST_DIR}/retrocar@.service"
}

install_dropins() {
  if [[ ! -d "${SRC_DIR}/dropins" ]]; then
    return 0
  fi
  log "Installing systemd drop-ins"
  while IFS= read -r -d '' src; do
    rel="${src#${SRC_DIR}/dropins/}"
    dst="${DST_DIR}/${rel}"
    run_cmd install -Dm0644 "$src" "$dst"
  done < <(find "${SRC_DIR}/dropins" -type f -name '*.conf' -print0)
}

reload_systemd() {
  log "Reloading systemd daemon"
  run_cmd systemctl daemon-reload
}

enable_units() {
  log "Enabling retrocar target and services"
  run_cmd systemctl enable retrocar.target
  local svc
  for svc in "${SERVICES[@]}"; do
    run_cmd systemctl enable "retrocar@${svc}.service"
  done
}

start_target() {
  log "Starting retrocar target"
  run_cmd systemctl start retrocar.target
}

main() {
  parse_args "$@"
  ensure_root

  install_base_units
  install_dropins
  reload_systemd

  if [[ "$ENABLE_UNITS" -eq 1 ]]; then
    enable_units
  fi
  if [[ "$START_TARGET" -eq 1 ]]; then
    start_target
  fi

  log "Done."
  log "Check status: systemctl status retrocar.target"
}

main "$@"
