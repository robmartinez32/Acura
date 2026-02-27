#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="${1:-${ROOT_DIR}/.artifacts/phase11-hardening-local-$(date +%Y%m%d-%H%M%S)}"

mkdir -p "${LOG_DIR}"

cd "${ROOT_DIR}"

./scripts/test_phase11_update_signing.sh "${LOG_DIR}/phase11-update-tests"

./deploy/scripts/check_systemd_hardening.sh \
  --unit-dir "${ROOT_DIR}/deploy/systemd" \
  > "${LOG_DIR}/systemd-hardening-report.json"

echo "Phase 11 local hardening gate complete."
echo "Artifacts: ${LOG_DIR}"
