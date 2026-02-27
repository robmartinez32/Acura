#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="${1:-${ROOT_DIR}/.artifacts/phase9-analog-hil-$(date +%Y%m%d-%H%M%S)}"

mkdir -p "${LOG_DIR}"

cd "${ROOT_DIR}"
./scripts/bootstrap_dev.sh >/dev/null
source "${ROOT_DIR}/.venv/bin/activate"

export PYTHONPATH="${ROOT_DIR}:${ROOT_DIR}/libs/common_py:${ROOT_DIR}/gen/python${PYTHONPATH:+:${PYTHONPATH}}"

python -m pytest \
  tests/unit/test_telemetry_sources.py \
  tests/unit/test_telemetry_snapshot.py \
  tests/unit/test_telemetry_alert_rules.py \
  tests/unit/test_analog_calibration_ctl.py \
  tests/integration/test_telemetry_analog_scaffold.py \
  -q \
  -rA \
  --junitxml "${LOG_DIR}/pytest-junit.xml" \
  | tee "${LOG_DIR}/pytest.log"

echo "Phase 9 analog HIL test run complete."
echo "Artifacts: ${LOG_DIR}"
