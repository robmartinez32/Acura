#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="${1:-${ROOT_DIR}/.artifacts/phase8-headlight-hil-$(date +%Y%m%d-%H%M%S)}"

mkdir -p "${LOG_DIR}"

cd "${ROOT_DIR}"
./scripts/bootstrap_dev.sh >/dev/null
source "${ROOT_DIR}/.venv/bin/activate"

export PYTHONPATH="${ROOT_DIR}:${ROOT_DIR}/libs/common_py:${ROOT_DIR}/gen/python${PYTHONPATH:+:${PYTHONPATH}}"
export RETROCAR_HEADLIGHT_HIL_LOG_DIR="${LOG_DIR}"

if ! python - <<'PY'
import importlib.util

required = ("grpc", "vehicle_pb2", "vehicle_pb2_grpc")
missing = [name for name in required if importlib.util.find_spec(name) is None]
if missing:
    print(",".join(missing))
    raise SystemExit(1)
PY
then
  echo "Missing dependencies for headlight HIL tests."
  echo "Run:"
  echo "  source ${ROOT_DIR}/.venv/bin/activate"
  echo "  ./scripts/bootstrap_dev.sh"
  exit 1
fi

python -m pytest \
  tests/unit/test_headlight_mcu_firmware.py \
  tests/integration/test_headlightd_state_machine.py \
  -q \
  -rA \
  --junitxml "${LOG_DIR}/pytest-junit.xml" \
  | tee "${LOG_DIR}/pytest.log"

echo "Phase 8 headlight HIL test run complete."
echo "Artifacts: ${LOG_DIR}"
