#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

cd "${ROOT_DIR}"
./scripts/bootstrap_dev.sh

source "${ROOT_DIR}/.venv/bin/activate"

python -m ruff check libs services tests
python -m mypy --explicit-package-bases libs/common_py services
python -m pytest tests -q

echo "Phase 2 local validation passed."
