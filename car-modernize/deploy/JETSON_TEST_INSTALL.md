# Jetson Test Install (Bench Validation)

This guide installs the current RetroCAR stack on a Jetson Nano for bench testing.
It is non-destructive and intended for bench/HIL validation, not in-car deployment.

Before running this on the Nano, complete local gates on your dev machine:

```bash
cd car-modernize
./scripts/bootstrap_dev.sh
./scripts/smoke_services_local.sh
./scripts/test_phase7_serial_hil.sh
./scripts/test_phase8_headlight_hil.sh
./scripts/test_phase9_analog_hil.sh
./scripts/test_phase10_obd_hil.sh
./scripts/test_phase11_update_signing.sh
./scripts/test_phase11_hardening_local.sh
./scripts/test_phase12_local_gate.sh
```

## 1) Prepare the Jetson host

```bash
sudo apt-get update
sudo apt-get install -y python3 python3-venv rsync build-essential cmake pkg-config
```

Optional serial transport dependency (required for `rgb_transport_backend=serial` or `obd_backend=elm327_serial`):

```bash
sudo apt-get install -y python3-serial
```

Optional UI build dependencies (if testing `uicore` on-device):

```bash
sudo apt-get install -y qt6-base-dev qml6-module-qtquick qml6-module-qtquick-controls
```

## 2) Create service users and directories

```bash
sudo groupadd --system retrocar || true
sudo useradd --system --home /opt/retrocar --shell /usr/sbin/nologin --gid retrocar retrocar || true
sudo useradd --system --home /opt/retrocar --shell /usr/sbin/nologin --gid retrocar retrocar-ui || true

sudo mkdir -p /opt/retrocar /var/lib/retrocar/storaged /var/log/retrocar /etc/retrocar
sudo chown -R retrocar:retrocar /opt/retrocar /var/lib/retrocar /var/log/retrocar
sudo chmod 0755 /opt/retrocar
```

## 3) Sync code to `/opt/retrocar`

From your dev machine (replace host alias as needed):

```bash
rsync -a --delete ./car-modernize/ <jetson-host>:/opt/retrocar/
```

On Jetson:

```bash
cd /opt/retrocar
./scripts/bootstrap_dev.sh
```

## 4) Install default configs and systemd units

```bash
cd /opt/retrocar
sudo ./deploy/scripts/install_default_configs.sh
sudo ./deploy/scripts/install_systemd_units.sh --enable
```

If you are testing headless (no Qt binary yet), disable UI unit for now:

```bash
sudo systemctl disable --now retrocar-uicore.service
```

## 5) Start and verify services

```bash
sudo systemctl daemon-reload
sudo systemctl start retrocar-stack.target
systemctl status retrocar-stack.target retrocar-diagd.service retrocar-python@telemetryd.service retrocar-python@storaged.service retrocar-python@voiced.service --no-pager
systemctl status retrocar-update-healthcheck.timer --no-pager
```

Check runtime snapshots:

```bash
cat /run/retrocar/health_snapshot.json
cat /run/retrocar/telemetry_snapshot.json
cat /run/retrocar/storage_snapshot.json
```

## 6) Voice command sanity checks (current mock-first setup)

Intent request:

```bash
cat > /run/retrocar/voice_intent_request.json <<'EOF'
{"utterance":"set lights to blue at 20 percent"}
EOF
sleep 1
cat /run/retrocar/voice_intent_result.json
```

PTT request (WAV + sidecar transcript):

```bash
# Provide a mono PCM16 WAV and sidecar transcript file
cat > /run/retrocar/voice_ptt_request.json <<'EOF'
{"wav_path":"/tmp/ptt.wav","require_speech":true}
EOF
sleep 1
cat /run/retrocar/voice_ptt_result.json
cat /run/retrocar/voice_response.json
```

Mute/privacy runtime control (optional):

```bash
cat > /run/retrocar/voice_state.json <<'EOF'
{"mic_muted": true, "privacy_mode": true, "cloud_enabled": false}
EOF
# Next PTT request should return error "mic_muted"
cat /run/retrocar/voice_ptt_result.json
```

## Notes

- Default `voiced.json` uses `stt_backend=mock` and `tts_backend=mock`.
- Default voice policy is private/offline: `privacy_mode=true`, `cloud_enabled=false`, `retain_transcripts=false`.
- Default `lightingd.json` sets `rgb_transport_backend=disabled` (safe for no-MCU benches).
- For protocol bench-loop simulation, set `rgb_transport_backend=loopback`.
- For real MCU link, set `rgb_transport_backend=serial` and configure `rgb_serial_device`/`rgb_serial_baud_rate`.
- `uicore` lighting/headlight controls call `scripts/lighting_ctl.py` and `scripts/headlight_ctl.py`; defaults are provided in `/etc/retrocar/uicore.env` and lighting toggle state persists to `/var/lib/retrocar/uicore/lighting_settings.json`.
- `headlightd` currently runs with a simulated MCU state machine for bench validation; keep all headlight work bench-only until wiring and legal/safety sign-off are complete.
- Tier 2 analog telemetry scaffolding is now available behind config; enable `enable_simulated_analog_frontend=true` in `/etc/retrocar/telemetryd.json` and tune `/etc/retrocar/telemetry_analog_calibration.json` for bench calibration rehearsal.
- Use `scripts/analog_calibration_ctl.py` to inspect/update analog calibration values and point maps.
- Phase 10 OBD testing options in `/etc/retrocar/telemetryd.json`:
  - bench simulation: set `obd_backend="simulated"`.
  - real adapter: set `obd_backend="elm327_serial"` and configure `obd_serial_device`, `obd_serial_baud_rate`, `obd_command_timeout_s`.
  - disabled/default: `obd_backend="disabled"`.
- Phase 11 update signing scripts are available in `deploy/scripts`:
  - `create_update_bundle.sh` / `verify_update_bundle.sh` (bundle signature/hash verification).
  - `apply_update_bundle.sh` (verified apply + backup + pending-validation state).
  - `check_update_health.sh` (auto-rollback gate for pending updates).
  - `mark_update_good.sh` / `rollback_last_update.sh` (confirm or revert).
  - `check_systemd_hardening.sh` (unit directive + path allowlist verification).
- For real STT/TTS on Nano, update `/etc/retrocar/voiced.json` with backend/tool settings.
- Keep this install bench-only until hardware safety gates are validated.

## Optional: Phase 11 bench update workflow

```bash
# 1) Create keys once (keep private key off-device for production)
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out /tmp/retrocar-update-private.pem
openssl rsa -pubout -in /tmp/retrocar-update-private.pem -out /tmp/retrocar-update-public.pem

# 2) Build signed bundle on build host
./deploy/scripts/create_update_bundle.sh \
  --source-dir /opt/retrocar \
  --output-dir /tmp/retrocar-updates \
  --version 0.1.0-test \
  --private-key /tmp/retrocar-update-private.pem

# 3) Apply on Jetson
sudo ./deploy/scripts/apply_update_bundle.sh \
  --bundle /tmp/retrocar-updates/retrocar-0.1.0-test.tar.gz \
  --manifest /tmp/retrocar-updates/retrocar-0.1.0-test.manifest.json \
  --signature /tmp/retrocar-updates/retrocar-0.1.0-test.manifest.sig \
  --public-key /tmp/retrocar-update-public.pem \
  --restart-target retrocar-stack.target

# 4) If stable, mark good; if unstable, rollback
sudo ./deploy/scripts/mark_update_good.sh --state-dir /var/lib/retrocar/update --expect-version 0.1.0-test
# or:
sudo ./deploy/scripts/rollback_last_update.sh --state-dir /var/lib/retrocar/update --target-root /opt/retrocar --reason manual_bench_revert --restart-target retrocar-stack.target

# Optional hardening audit (unit directive/allowlist checks)
./deploy/scripts/check_systemd_hardening.sh --unit-dir ./deploy/systemd
```
