#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="${1:-${ROOT_DIR}/.artifacts/phase12-local-gate-$(date +%Y%m%d-%H%M%S)}"

mkdir -p "${LOG_DIR}"

cd "${ROOT_DIR}"

./scripts/test_phase9_analog_hil.sh "${LOG_DIR}/phase9"
./scripts/test_phase10_obd_hil.sh "${LOG_DIR}/phase10"
./scripts/test_phase11_hardening_local.sh "${LOG_DIR}/phase11"
./scripts/smoke_services_local.sh > "${LOG_DIR}/smoke.log"

echo "Phase 12 local gate complete."
echo "Artifacts: ${LOG_DIR}"
