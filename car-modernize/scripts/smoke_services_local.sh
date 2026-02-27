#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME_DIR="${1:-$(mktemp -d "/tmp/retrocar-smoke.XXXXXX")}"
KEEP_RUNTIME="${KEEP_RUNTIME:-0}"

declare -a PIDS=()

cleanup() {
  local pid
  for pid in "${PIDS[@]}"; do
    if kill -0 "${pid}" >/dev/null 2>&1; then
      kill "${pid}" >/dev/null 2>&1 || true
      wait "${pid}" >/dev/null 2>&1 || true
    fi
  done

  if [[ "${KEEP_RUNTIME}" != "1" ]]; then
    rm -rf "${RUNTIME_DIR}"
  fi
}
trap cleanup EXIT INT TERM

mkdir -p "${RUNTIME_DIR}"

cd "${ROOT_DIR}"
./scripts/bootstrap_dev.sh >/dev/null
source "${ROOT_DIR}/.venv/bin/activate"

export PYTHONPATH="${ROOT_DIR}:${ROOT_DIR}/libs/common_py:${ROOT_DIR}/gen/python${PYTHONPATH:+:${PYTHONPATH}}"

cat > "${RUNTIME_DIR}/diagd.json" <<EOF
{"stale_after_ms": 2000, "snapshot_interval_s": 0.5, "grpc_probe_enabled": true, "grpc_probe_timeout_s": 0.25, "service_socket_dir": "${RUNTIME_DIR}"}
EOF
echo '{"tick_interval_s": 0.5}' > "${RUNTIME_DIR}/telemetryd.json"
echo '{"tick_interval_s": 0.5}' > "${RUNTIME_DIR}/storaged.json"
echo '{"tick_interval_s": 0.5, "rgb_transport_backend": "loopback", "rgb_watchdog_timeout_s": 1.0}' > "${RUNTIME_DIR}/lightingd.json"
echo '{"tick_interval_s": 0.5}' > "${RUNTIME_DIR}/headlightd.json"
echo '{"tick_interval_s": 0.5, "intent_poll_interval_s": 0.1, "privacy_mode": true, "cloud_enabled": false, "mic_muted": false, "retain_transcripts": false, "store_raw_audio": false}' > "${RUNTIME_DIR}/voiced.json"

start_service() {
  local service_name="$1"
  shift
  python "${ROOT_DIR}/services/${service_name}/main.py" "$@" \
    >"${RUNTIME_DIR}/${service_name}.stdout.log" \
    2>"${RUNTIME_DIR}/${service_name}.stderr.log" &
  local pid="$!"
  PIDS+=("${pid}")
  echo "${pid}"
}

DIAGD_SOCK="${RUNTIME_DIR}/diagd.grpc.sock"
TELEMETRY_SOCK="${RUNTIME_DIR}/telemetryd.grpc.sock"
STORAGED_SOCK="${RUNTIME_DIR}/storaged.grpc.sock"
SNAPSHOT_FILE="${RUNTIME_DIR}/health_snapshot.json"
STORAGE_DB="${RUNTIME_DIR}/telemetry.db"
TELEMETRY_JSON="${RUNTIME_DIR}/telemetry_snapshot.json"
STORAGE_JSON="${RUNTIME_DIR}/storage_snapshot.json"
BUNDLE_DIR="${RUNTIME_DIR}/bundles"
BUNDLE_REQUEST_JSON="${RUNTIME_DIR}/bundle_request.json"
BUNDLE_RESULT_JSON="${RUNTIME_DIR}/bundle_result.json"
LIGHTING_SOCK="${RUNTIME_DIR}/lightingd.grpc.sock"
HEADLIGHT_SOCK="${RUNTIME_DIR}/headlightd.grpc.sock"
VOICED_SOCK="${RUNTIME_DIR}/voiced.grpc.sock"
VOICE_REQUEST_JSON="${RUNTIME_DIR}/voice_request.json"
VOICE_RESULT_JSON="${RUNTIME_DIR}/voice_result.json"
PTT_REQUEST_JSON="${RUNTIME_DIR}/ptt_request.json"
PTT_RESULT_JSON="${RUNTIME_DIR}/ptt_result.json"
VOICE_RESPONSE_JSON="${RUNTIME_DIR}/voice_response.json"
VOICE_STATE_JSON="${RUNTIME_DIR}/voice_state.json"
PTT_WAV="${RUNTIME_DIR}/ptt.wav"
PTT_TRANSCRIPT="${RUNTIME_DIR}/ptt.txt"

start_service diagd \
  --config "${RUNTIME_DIR}/diagd.json" \
  --heartbeat-path "${RUNTIME_DIR}/diagd.heartbeat" \
  --grpc-socket "${DIAGD_SOCK}" \
  --health-snapshot "${SNAPSHOT_FILE}" \
  --telemetry-snapshot "${TELEMETRY_JSON}" \
  --storage-snapshot "${STORAGE_JSON}" \
  --bundle-dir "${BUNDLE_DIR}" \
  --bundle-request-json "${BUNDLE_REQUEST_JSON}" \
  --bundle-result-json "${BUNDLE_RESULT_JSON}" >/dev/null

TELEMETRY_PID="$(start_service telemetryd \
  --config "${RUNTIME_DIR}/telemetryd.json" \
  --heartbeat-path "${RUNTIME_DIR}/telemetryd.heartbeat" \
  --health-socket "${DIAGD_SOCK}" \
  --grpc-socket "${TELEMETRY_SOCK}" \
  --snapshot-json "${TELEMETRY_JSON}")"

start_service storaged \
  --config "${RUNTIME_DIR}/storaged.json" \
  --heartbeat-path "${RUNTIME_DIR}/storaged.heartbeat" \
  --health-socket "${DIAGD_SOCK}" \
  --telemetry-socket "${TELEMETRY_SOCK}" \
  --grpc-socket "${STORAGED_SOCK}" \
  --storage-snapshot-json "${STORAGE_JSON}" \
  --db-path "${STORAGE_DB}" >/dev/null

start_service lightingd \
  --config "${RUNTIME_DIR}/lightingd.json" \
  --heartbeat-path "${RUNTIME_DIR}/lightingd.heartbeat" \
  --health-socket "${DIAGD_SOCK}" \
  --grpc-socket "${LIGHTING_SOCK}" >/dev/null

start_service headlightd \
  --config "${RUNTIME_DIR}/headlightd.json" \
  --heartbeat-path "${RUNTIME_DIR}/headlightd.heartbeat" \
  --health-socket "${DIAGD_SOCK}" \
  --grpc-socket "${HEADLIGHT_SOCK}" >/dev/null

start_service voiced \
  --config "${RUNTIME_DIR}/voiced.json" \
  --heartbeat-path "${RUNTIME_DIR}/voiced.heartbeat" \
  --health-socket "${DIAGD_SOCK}" \
  --grpc-socket "${VOICED_SOCK}" \
  --intent-request-json "${VOICE_REQUEST_JSON}" \
  --intent-result-json "${VOICE_RESULT_JSON}" \
  --ptt-request-json "${PTT_REQUEST_JSON}" \
  --ptt-result-json "${PTT_RESULT_JSON}" \
  --voice-response-json "${VOICE_RESPONSE_JSON}" \
  --voice-state-json "${VOICE_STATE_JSON}" \
  --storage-socket "${STORAGED_SOCK}" \
  --lighting-socket "${LIGHTING_SOCK}" \
  --headlight-socket "${HEADLIGHT_SOCK}" \
  --telemetry-snapshot-json "${TELEMETRY_JSON}" >/dev/null

sleep 3

python - <<'PY' "${SNAPSHOT_FILE}"
import json
import sys
from pathlib import Path

snapshot_path = Path(sys.argv[1])
if not snapshot_path.exists():
    raise SystemExit("health snapshot was not produced")

snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
summary = snapshot.get("summary", {})
print(f"Initial summary: ok={summary.get('ok')} stale={summary.get('stale')} missing={summary.get('missing')}")
PY

python - <<'PY' "${TELEMETRY_JSON}"
import json
import sys
from pathlib import Path

snapshot_path = Path(sys.argv[1])
if not snapshot_path.exists():
    raise SystemExit("telemetry snapshot JSON was not produced")

snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
speed = snapshot.get("vehicle_speed_mps", {}).get("value", 0.0)
sources = snapshot.get("sources_active", [])

print(f"Initial telemetry JSON speed_mps: {speed:.2f}")
print(f"Initial telemetry JSON sources: {sources}")
if not sources:
    raise SystemExit("telemetry snapshot JSON has no active sources")
PY

python - <<'PY' "${STORAGE_DB}"
import sqlite3
import sys
from pathlib import Path

db_path = Path(sys.argv[1])
if not db_path.exists():
    raise SystemExit("storage DB was not created")

with sqlite3.connect(db_path) as conn:
    rows = int(conn.execute("SELECT COUNT(*) FROM telemetry_samples").fetchone()[0])

print(f"Initial stored telemetry rows: {rows}")
if rows <= 0:
    raise SystemExit("storaged did not persist telemetry rows")
PY

python - <<'PY' "${STORAGE_JSON}"
import json
import sys
from pathlib import Path

snapshot_path = Path(sys.argv[1])
if not snapshot_path.exists():
    raise SystemExit("storage snapshot JSON was not produced")

snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
counts = snapshot.get("counts", {})
schema_version = int(snapshot.get("schema_version", 0))
print(f"Storage snapshot counts: {counts}")
if int(counts.get("telemetry_samples", 0)) <= 0:
    raise SystemExit("storage snapshot telemetry_samples count is empty")
if schema_version <= 0:
    raise SystemExit("storage snapshot schema_version is invalid")
PY

python - <<'PY' "${BUNDLE_REQUEST_JSON}" "${BUNDLE_RESULT_JSON}"
import json
import sys
import time
from pathlib import Path

request_path = Path(sys.argv[1])
result_path = Path(sys.argv[2])
request_path.write_text(json.dumps({"reason": "smoke-test"}), encoding="utf-8")

deadline = time.time() + 10
payload = None
while time.time() < deadline:
    if result_path.exists():
        payload = json.loads(result_path.read_text(encoding="utf-8"))
        if payload.get("ok"):
            break
    time.sleep(0.2)

if payload is None:
    raise SystemExit("diagnostic bundle result was not produced")
if not payload.get("ok"):
    raise SystemExit(f"diagnostic bundle export failed: {payload}")

bundle_path = Path(str(payload.get("bundle_path", "")))
print(f"Diagnostic bundle path: {bundle_path}")
if not bundle_path.exists():
    raise SystemExit("diagnostic bundle file missing")
PY

python - <<'PY' "${VOICE_REQUEST_JSON}" "${VOICE_RESULT_JSON}"
import json
import sys
import time
from pathlib import Path

request_path = Path(sys.argv[1])
result_path = Path(sys.argv[2])
request_path.write_text(
    json.dumps({"intent_name": "lighting.set", "slots": {"color": "cyan", "brightness_pct": "25"}}),
    encoding="utf-8",
)

deadline = time.time() + 10
payload = None
while time.time() < deadline:
    if result_path.exists():
        payload = json.loads(result_path.read_text(encoding="utf-8"))
        if payload.get("ok"):
            break
    time.sleep(0.2)

if payload is None:
    raise SystemExit("voice intent result was not produced")
if not payload.get("ok"):
    raise SystemExit(f"voice intent dispatch failed: {payload}")
if payload.get("dispatch_target") != "lightingd":
    raise SystemExit(f"unexpected voice dispatch target: {payload.get('dispatch_target')}")
print(f"Voice dispatch target: {payload.get('dispatch_target')}")
PY

python - <<'PY' "${PTT_WAV}" "${PTT_REQUEST_JSON}" "${PTT_RESULT_JSON}"
import array
import json
import sys
import time
import wave
from pathlib import Path

wav_path = Path(sys.argv[1])
request_path = Path(sys.argv[2])
result_path = Path(sys.argv[3])

samples = array.array("h", [1400] * 1600)
with wave.open(str(wav_path), "wb") as wav_file:
    wav_file.setnchannels(1)
    wav_file.setsampwidth(2)
    wav_file.setframerate(16000)
    wav_file.writeframes(samples.tobytes())
wav_path.with_suffix(".txt").write_text("set lights to blue at 20 percent", encoding="utf-8")

request_path.write_text(
    json.dumps(
        {
            "wav_path": str(wav_path),
            "require_speech": True,
        }
    ),
    encoding="utf-8",
)

deadline = time.time() + 10
payload = None
while time.time() < deadline:
    if result_path.exists():
        payload = json.loads(result_path.read_text(encoding="utf-8"))
        if payload.get("ok"):
            break
    time.sleep(0.2)

if payload is None:
    raise SystemExit("ptt result was not produced")
if not payload.get("ok"):
    raise SystemExit(f"ptt dispatch failed: {payload}")
if payload.get("speech_detected") is not True:
    raise SystemExit(f"expected speech_detected=true, got: {payload}")
if payload.get("stt_source") != "sidecar":
    raise SystemExit(f"expected sidecar stt source, got: {payload}")
print("PTT dispatch succeeded with speech detection")
PY

python - <<'PY' "${VOICE_RESPONSE_JSON}"
import json
import sys
from pathlib import Path

response_path = Path(sys.argv[1])
if not response_path.exists():
    raise SystemExit("voice response JSON was not produced")
payload = json.loads(response_path.read_text(encoding="utf-8"))
if payload.get("tts_ok") is not True:
    raise SystemExit(f"voice response tts failed: {payload}")
print(f"Voice response backend: {payload.get('tts_backend')}")
PY

python - <<'PY' "${LIGHTING_SOCK}"
import sys

import grpc
import vehicle_pb2
import vehicle_pb2_grpc

socket_path = sys.argv[1]
channel = grpc.insecure_channel(f"unix://{socket_path}")
try:
    stub = vehicle_pb2_grpc.LightingServiceStub(channel)
    status = stub.SetMode(
        vehicle_pb2.LightingCommand(
            preset_id="smoke-rainbow",
            r=255,
            g=255,
            b=255,
            brightness=0.8,
            mode=vehicle_pb2.LIGHTING_MODE_RAINBOW,
            allowed_while_driving=False,
        ),
        timeout=2.0,
    )
finally:
    channel.close()

if int(status.active_command.mode) != int(vehicle_pb2.LIGHTING_MODE_STATIC):
    raise SystemExit("expected lighting safety gate to downgrade rainbow to static while moving")
print("Lighting safety gate enforced for moving-state unsafe mode")
PY

python - <<'PY' "${LIGHTING_SOCK}"
import sys

import grpc
import vehicle_pb2
import vehicle_pb2_grpc

socket_path = sys.argv[1]
channel = grpc.insecure_channel(f"unix://{socket_path}")
try:
    stub = vehicle_pb2_grpc.HealthServiceStub(channel)
    health = stub.GetHealth(vehicle_pb2.Empty(), timeout=2.0)
finally:
    channel.close()

details = list(health.details)
if "transport_backend=loopback" not in details:
    raise SystemExit(f"missing loopback transport detail: {details}")
if not any(item.startswith("transport_ack_count=") and int(item.split("=", 1)[1]) > 0 for item in details):
    raise SystemExit(f"expected transport ack count > 0, got: {details}")
print("Lighting transport loopback health is reporting")
PY

python - <<'PY' "${HEADLIGHT_SOCK}"
import sys

import grpc
import vehicle_pb2
import vehicle_pb2_grpc

socket_path = sys.argv[1]
channel = grpc.insecure_channel(f"unix://{socket_path}")
try:
    stub = vehicle_pb2_grpc.HeadlightServiceStub(channel)
    status = stub.Command(
        vehicle_pb2.HeadlightCommand(
            action=vehicle_pb2.HEADLIGHT_ACTION_UP,
            user_initiated=True,
            bypass_automation=False,
        ),
        timeout=2.0,
    )
finally:
    channel.close()

if status.state not in {"MOVING_UP", "UP"}:
    raise SystemExit(f"unexpected headlight state after UP command: {status.state}")
print("Headlight command path is responding")
PY

python - <<'PY' "${HEADLIGHT_SOCK}"
import sys

import grpc
import vehicle_pb2
import vehicle_pb2_grpc

socket_path = sys.argv[1]
channel = grpc.insecure_channel(f"unix://{socket_path}")
try:
    stub = vehicle_pb2_grpc.HealthServiceStub(channel)
    health = stub.GetHealth(vehicle_pb2.Empty(), timeout=2.0)
finally:
    channel.close()

details = list(health.details)
if not any(item.startswith("headlight_state=") for item in details):
    raise SystemExit(f"missing headlight state detail: {details}")
if not any(item.startswith("last_command_result=") for item in details):
    raise SystemExit(f"missing headlight command detail: {details}")
print("Headlight health details are reporting")
PY

kill "${TELEMETRY_PID}" >/dev/null 2>&1 || true
wait "${TELEMETRY_PID}" >/dev/null 2>&1 || true
sleep 3

python - <<'PY' "${SNAPSHOT_FILE}"
import json
import sys
from pathlib import Path

snapshot_path = Path(sys.argv[1])
snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))

services = {entry["service_name"]: entry for entry in snapshot.get("services", [])}
telemetry_status = services.get("telemetryd", {}).get("status")
print(f"Post-stop telemetryd status: {telemetry_status}")

if telemetry_status == "ok":
    raise SystemExit("telemetryd should not remain OK after process stop")
PY

echo "Service smoke test passed (runtime: ${RUNTIME_DIR})"
if [[ "${KEEP_RUNTIME}" != "1" ]]; then
  echo "Runtime directory removed automatically."
else
  echo "Runtime directory kept at ${RUNTIME_DIR}"
fi
