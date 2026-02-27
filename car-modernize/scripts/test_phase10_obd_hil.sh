#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="${1:-${ROOT_DIR}/.artifacts/phase10-obd-hil-$(date +%Y%m%d-%H%M%S)}"

mkdir -p "${LOG_DIR}"

cd "${ROOT_DIR}"
./scripts/bootstrap_dev.sh >/dev/null
source "${ROOT_DIR}/.venv/bin/activate"

export PYTHONPATH="${ROOT_DIR}:${ROOT_DIR}/libs/common_py:${ROOT_DIR}/gen/python${PYTHONPATH:+:${PYTHONPATH}}"

python -m pytest \
  tests/unit/test_obd_source.py \
  tests/integration/test_telemetry_obd_scaffold.py \
  -q \
  -rA \
  --junitxml "${LOG_DIR}/pytest-junit.xml" \
  | tee "${LOG_DIR}/pytest.log"

echo "Phase 10 OBD HIL test run complete."
echo "Artifacts: ${LOG_DIR}"
