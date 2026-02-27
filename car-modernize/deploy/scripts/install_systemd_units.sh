#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run as root: sudo $0 [--enable]" >&2
  exit 1
fi

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
UNIT_SRC_DIR="${ROOT_DIR}/deploy/systemd"
UNIT_DST_DIR="/etc/systemd/system"
ENABLE_UNITS=0

if [[ "${1:-}" == "--enable" ]]; then
  ENABLE_UNITS=1
fi

install -m 0644 "${UNIT_SRC_DIR}/retrocar-stack.target" "${UNIT_DST_DIR}/retrocar-stack.target"
install -m 0644 "${UNIT_SRC_DIR}/retrocar-diagd.service" "${UNIT_DST_DIR}/retrocar-diagd.service"
install -m 0644 "${UNIT_SRC_DIR}/retrocar-python@.service" "${UNIT_DST_DIR}/retrocar-python@.service"
install -m 0644 "${UNIT_SRC_DIR}/retrocar-uicore.service" "${UNIT_DST_DIR}/retrocar-uicore.service"
install -m 0644 "${UNIT_SRC_DIR}/retrocar-update-healthcheck.service" "${UNIT_DST_DIR}/retrocar-update-healthcheck.service"
install -m 0644 "${UNIT_SRC_DIR}/retrocar-update-healthcheck.timer" "${UNIT_DST_DIR}/retrocar-update-healthcheck.timer"

systemctl daemon-reload

if [[ "${ENABLE_UNITS}" -eq 1 ]]; then
  systemctl enable retrocar-stack.target
  systemctl enable retrocar-diagd.service
  systemctl enable retrocar-python@telemetryd.service
  systemctl enable retrocar-python@storaged.service
  systemctl enable retrocar-python@lightingd.service
  systemctl enable retrocar-python@headlightd.service
  systemctl enable retrocar-python@voiced.service
  systemctl enable retrocar-uicore.service
  systemctl enable --now retrocar-update-healthcheck.timer
fi

cat <<'EOF'
Installed RetroCAR systemd units.

Next:
  systemctl start retrocar-stack.target
  systemctl status retrocar-stack.target retrocar-diagd.service retrocar-uicore.service retrocar-update-healthcheck.timer
EOF
