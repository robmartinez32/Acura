#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run as root: sudo $0" >&2
  exit 1
fi

CONFIG_DIR="/etc/retrocar"
mkdir -p "${CONFIG_DIR}"
mkdir -p /var/lib/retrocar/uicore

if getent passwd retrocar-ui >/dev/null 2>&1 && getent group retrocar >/dev/null 2>&1; then
  chown -R retrocar-ui:retrocar /var/lib/retrocar/uicore
fi

write_if_missing() {
  local path="$1"
  local payload="$2"
  if [[ -f "${path}" ]]; then
    echo "exists: ${path}"
    return 0
  fi
  printf '%s\n' "${payload}" > "${path}"
  chmod 0644 "${path}"
  echo "created: ${path}"
}

write_if_missing "${CONFIG_DIR}/diagd.json" \
'{"stale_after_ms": 6000, "snapshot_interval_s": 1.0, "bundle_poll_interval_s": 1.0, "grpc_probe_enabled": true, "grpc_probe_timeout_s": 0.3, "service_socket_dir": "/run/retrocar"}'

write_if_missing "${CONFIG_DIR}/telemetryd.json" \
'{"tick_interval_s": 0.2, "stream_interval_s": 0.2, "source_read_timeout_s": 1.0, "simulated_gps_interval_s": 0.2, "simulated_imu_interval_s": 0.1, "enable_simulated_analog_frontend": false, "simulated_analog_interval_s": 0.2, "analog_calibration_path": "/etc/retrocar/telemetry_analog_calibration.json", "obd_backend": "disabled", "enable_simulated_obd_source": false, "obd_interval_s": 0.1, "simulated_obd_interval_s": 0.1, "obd_serial_device": "/dev/ttyUSB0", "obd_serial_baud_rate": 38400, "obd_command_timeout_s": 0.25, "obd_reconnect_backoff_initial_s": 0.5, "obd_reconnect_backoff_max_s": 8.0, "obd_pid_max_age_ms": 3000, "fuel_jump_clamp_pct_per_s": 0.8, "alert_cooldown_ms": 10000, "low_voltage_threshold_v": 11.8, "low_voltage_hold_ms": 5000, "overheat_threshold_c": 108.0, "overheat_hold_ms": 3000, "tach_lost_speed_threshold_mps": 3.0, "tach_lost_rpm_threshold": 200.0, "tach_lost_hold_ms": 2500}'

write_if_missing "${CONFIG_DIR}/storaged.json" \
'{"ingest_batch_size": 25, "ingest_flush_interval_s": 1.0, "alert_batch_size": 20, "alert_flush_interval_s": 1.0, "retention_interval_s": 60.0, "telemetry_retention_s": 604800, "trip_retention_s": 7776000, "alert_retention_s": 2592000, "storage_snapshot_interval_s": 2.0}'

write_if_missing "${CONFIG_DIR}/lightingd.json" \
'{"tick_interval_s": 1.0, "driving_speed_threshold_mps": 1.0, "safe_mode_brightness_cap": 0.15, "assume_moving_on_telemetry_loss": true, "rgb_transport_backend": "disabled", "rgb_serial_device": "/dev/ttyACM0", "rgb_serial_baud_rate": 115200, "rgb_ack_timeout_s": 0.35, "rgb_reconnect_backoff_initial_s": 0.5, "rgb_reconnect_backoff_max_s": 8.0}'

write_if_missing "${CONFIG_DIR}/headlightd.json" \
'{"tick_interval_s": 0.2, "headlight_move_timeout_s": 1.8, "headlight_simulate_limit_switches": true, "headlight_simulated_move_duration_s": 0.35, "headlight_reversal_cooldown_s": 0.25, "headlight_flash_hold_s": 0.18}'

write_if_missing "${CONFIG_DIR}/voiced.json" \
'{"tick_interval_s": 1.0, "intent_poll_interval_s": 0.2, "ptt_poll_interval_s": 0.2, "ptt_rms_threshold": 500.0, "ptt_min_voiced_frames": 3, "ptt_frame_ms": 30, "stt_backend": "mock", "tts_backend": "mock", "mic_muted": false, "privacy_mode": true, "cloud_enabled": false, "retain_transcripts": false, "store_raw_audio": false}'

write_if_missing "${CONFIG_DIR}/telemetry_analog_calibration.json" \
'{"rpm_scale": 1.0, "rpm_offset": 0.0, "coolant_scale": 1.0, "coolant_offset_c": 0.0, "fuel_scale": 1.0, "fuel_offset_pct": 0.0, "battery_scale": 1.0, "battery_offset_v": 0.0}'

write_if_missing "${CONFIG_DIR}/uicore.env" \
'RETROCAR_PYTHON_BIN=/opt/retrocar/.venv/bin/python
RETROCAR_LIGHTING_CTL_PATH=/opt/retrocar/scripts/lighting_ctl.py
RETROCAR_HEADLIGHT_CTL_PATH=/opt/retrocar/scripts/headlight_ctl.py
RETROCAR_UI_LIGHTING_SETTINGS_PATH=/var/lib/retrocar/uicore/lighting_settings.json'

cat <<'EOF'
Default RetroCAR configs installed (non-destructive).

Config directory:
  /etc/retrocar

Notes:
  - Existing files were not overwritten.
  - Adjust telemetry/voice thresholds per hardware and cabin noise.
  - Set telemetry `obd_backend` to `simulated` or `elm327_serial` to enable Tier 3 OBD ingestion.
  - For real STT/TTS, update voiced.json (stt_backend/tts_backend and command/model settings).
  - uicore.env includes lighting command bridge defaults for live LightingService controls.
EOF
