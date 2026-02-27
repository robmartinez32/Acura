#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="${ROOT_DIR}/.venv"

python3 -m venv "${VENV_DIR}"
"${VENV_DIR}/bin/python" -m pip install --upgrade pip
PY_VERSION="$("${VENV_DIR}/bin/python" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
PY_MAJOR="${PY_VERSION%%.*}"
PY_MINOR="${PY_VERSION##*.}"

PYTEST_PIN="pytest==9.0.2"
if [[ "${PY_MAJOR}" -lt 3 || ( "${PY_MAJOR}" -eq 3 && "${PY_MINOR}" -lt 10 ) ]]; then
  PYTEST_PIN="pytest==8.4.2"
fi

"${VENV_DIR}/bin/python" -m pip install \
  grpcio==1.78.1 \
  grpcio-tools==1.78.1 \
  protobuf==6.33.5 \
  aiosqlite==0.22.1 \
  ruff==0.15.2 \
  mypy==1.19.1 \
  "${PYTEST_PIN}"

PYTHON_BIN="${VENV_DIR}/bin/python" "${ROOT_DIR}/scripts/generate_proto.sh"

echo "Bootstrap complete. Activate with: source ${VENV_DIR}/bin/activate"
