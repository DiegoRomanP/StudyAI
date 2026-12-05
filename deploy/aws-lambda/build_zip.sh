#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
BACKEND_DIR="${REPO_ROOT}/backend"
REQ_FILE="${BACKEND_DIR}/requirements-lambda.txt"
DIST_DIR="${SCRIPT_DIR}/dist"
OUTPUT_ZIP="${OUTPUT_ZIP:-${DIST_DIR}/studyai-lambda.zip}"
DRY_RUN=0

for arg in "$@"; do
  case "$arg" in
    --dry-run)
      DRY_RUN=1
      ;;
    *)
      echo "Unknown argument: $arg" >&2
      exit 2
      ;;
  esac
done

PYTHON_BIN="${PYTHON_BIN:-}"
if [ -z "$PYTHON_BIN" ]; then
  if [ -x "${BACKEND_DIR}/.venv/bin/python" ]; then
    PYTHON_BIN="${BACKEND_DIR}/.venv/bin/python"
  else
    PYTHON_BIN="python3"
  fi
fi

"$PYTHON_BIN" - "$REQ_FILE" <<'PY'
import re
import sys
from pathlib import Path

excluded = {"boto3", "botocore", "uvicorn", "uvloop", "alembic", "pytest", "onnxruntime", "numpy", "openai"}
lines = Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
for raw in lines:
    line = raw.strip()
    if not line or line.startswith("#"):
        continue
    name = re.split(r"[<>=!~;\[\s]", line, maxsplit=1)[0].strip().lower()
    if name in excluded:
        raise SystemExit(f"Forbidden package in requirements-lambda.txt: {name}")
PY

STAGE_DIR="$(mktemp -d)"
trap 'rm -rf "$STAGE_DIR"' EXIT

if [ "$DRY_RUN" -eq 0 ]; then
  "$PYTHON_BIN" -m pip install \
    --no-cache-dir \
    --target "$STAGE_DIR" \
    --platform manylinux2014_aarch64 \
    --platform manylinux_2_28_aarch64 \
    --python-version 3.14 \
    --implementation cp \
    --abi cp314 \
    --only-binary=:all: \
    -r "$REQ_FILE"
fi

cp -R "${BACKEND_DIR}/app" "${STAGE_DIR}/app"
cp "${BACKEND_DIR}/main.py" "${STAGE_DIR}/main.py"
cp "${BACKEND_DIR}/lambda_handler.py" "${STAGE_DIR}/lambda_handler.py"
cp "${BACKEND_DIR}/worker_handler.py" "${STAGE_DIR}/worker_handler.py"

find "$STAGE_DIR" -depth -type d \( -name "__pycache__" -o -name "tests" -o -name "test" -o -name "licenses" \) -exec rm -rf {} +
find "$STAGE_DIR" -type f \( -name "*.pyc" -o -name "*.pyo" -o -name "*.pyi" \) -delete
find "$STAGE_DIR" -path "*.dist-info/*" -type f \( -name "RECORD" -o -name "WHEEL" -o -name "INSTALLER" -o -name "direct_url.json" -o -name "REQUESTED" \) -delete

for forbidden in boto3 botocore uvicorn uvloop alembic pytest onnxruntime numpy openai; do
  if [ -e "${STAGE_DIR}/${forbidden}" ]; then
    echo "Forbidden package found in staging dir: ${forbidden}" >&2
    exit 1
  fi
done

UNPACKED_BYTES="$("$PYTHON_BIN" - "$STAGE_DIR" <<'PY'
import sys
from pathlib import Path

root = Path(sys.argv[1])
total = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
print(total)
PY
)"

MAX_BYTES=$((240 * 1024 * 1024))
if [ "$UNPACKED_BYTES" -ge "$MAX_BYTES" ]; then
  echo "Unpacked Lambda package too large: ${UNPACKED_BYTES} bytes (limit < ${MAX_BYTES} bytes)" >&2
  exit 1
fi

mkdir -p "$(dirname "$OUTPUT_ZIP")"
"$PYTHON_BIN" - "$STAGE_DIR" "$OUTPUT_ZIP" <<'PY'
import sys
import zipfile
from pathlib import Path

stage = Path(sys.argv[1])
out_zip = Path(sys.argv[2])
with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
    for file_path in sorted(stage.rglob("*")):
        if file_path.is_file():
            zf.write(file_path, file_path.relative_to(stage).as_posix())
PY

ZIP_BYTES="$("$PYTHON_BIN" - "$OUTPUT_ZIP" <<'PY'
import sys
from pathlib import Path

print(Path(sys.argv[1]).stat().st_size)
PY
)"

echo "Built ${OUTPUT_ZIP} (dry_run=${DRY_RUN}, unpacked_bytes=${UNPACKED_BYTES}, zip_bytes=${ZIP_BYTES})"
