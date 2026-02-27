#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="${1:-${ROOT_DIR}/.artifacts/phase7-serial-hil-$(date +%Y%m%d-%H%M%S)}"

mkdir -p "${LOG_DIR}"

cd "${ROOT_DIR}"
./scripts/bootstrap_dev.sh >/dev/null
source "${ROOT_DIR}/.venv/bin/activate"

export PYTHONPATH="${ROOT_DIR}:${ROOT_DIR}/libs/common_py:${ROOT_DIR}/gen/python${PYTHONPATH:+:${PYTHONPATH}}"
export RETROCAR_SERIAL_HIL_LOG_DIR="${LOG_DIR}"

if ! python - <<'PY'
import importlib.util
import sys

required = ("grpc", "vehicle_pb2", "vehicle_pb2_grpc", "serial")
missing = [name for name in required if importlib.util.find_spec(name) is None]
if missing:
    print(",".join(missing))
    raise SystemExit(1)
PY
then
  if [[ "${AUTO_INSTALL_PYSERIAL:-0}" == "1" ]]; then
    python -m pip install pyserial==3.5
  else
    echo "Missing dependencies for serial HIL tests."
    echo "Install in venv with:"
    echo "  source ${ROOT_DIR}/.venv/bin/activate"
    echo "  python -m pip install pyserial==3.5"
    echo "Or rerun with AUTO_INSTALL_PYSERIAL=1"
    exit 1
  fi
fi

python -m pytest \
  tests/integration/test_lightingd_transport_serial_hil.py \
  -q \
  -rA \
  --junitxml "${LOG_DIR}/pytest-junit.xml" \
  | tee "${LOG_DIR}/pytest.log"

echo "Phase 7 serial HIL test run complete."
echo "Artifacts: ${LOG_DIR}"
