#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROTO_FILE="${ROOT_DIR}/proto/vehicle.proto"
PROTO_REL="proto/vehicle.proto"
GEN_PY_DIR="${ROOT_DIR}/gen/python"
GEN_CPP_DIR="${ROOT_DIR}/gen/cpp"
PYTHON_BIN="${PYTHON_BIN:-python3}"

mkdir -p "${GEN_PY_DIR}" "${GEN_CPP_DIR}"

if [[ ! -f "${PROTO_FILE}" ]]; then
  echo "Missing proto file: ${PROTO_FILE}" >&2
  exit 1
fi

if command -v protoc >/dev/null 2>&1 && command -v grpc_cpp_plugin >/dev/null 2>&1; then
  echo "[proto] generating C++ stubs"
  (
    cd "${ROOT_DIR}"
    protoc \
      -I "proto" \
      --cpp_out="gen/cpp" \
      --grpc_out="gen/cpp" \
      --plugin=protoc-gen-grpc="$(command -v grpc_cpp_plugin)" \
      "${PROTO_REL}"
  )
else
  echo "[proto] skipping C++ stubs (missing protoc and/or grpc_cpp_plugin)" >&2
fi

if "${PYTHON_BIN}" - <<'PY' >/dev/null 2>&1
import grpc_tools  # noqa: F401
PY
then
  echo "[proto] generating Python stubs via grpc_tools using ${PYTHON_BIN}"
  (
    cd "${ROOT_DIR}"
    "${PYTHON_BIN}" -m grpc_tools.protoc \
      -I "proto" \
      --python_out="gen/python" \
      --grpc_python_out="gen/python" \
      "${PROTO_REL}"
  )
else
  echo "grpc_tools is not installed for ${PYTHON_BIN}; skipping Python codegen" >&2
  echo "Install with: ${PYTHON_BIN} -m pip install grpcio-tools" >&2
fi

echo "[proto] done"
