# RetroCAR Monorepo Scaffold

This directory contains the code-first implementation scaffold for RetroCAR phases.

## Current state

- Phase 1: code complete, hardware validation pending.
- Phase 2: code complete, hardware/systemd validation pending.
- Phase 3: code complete, hardware/display validation pending.
- Phase 4: code complete, hardware telemetry validation pending.
- Phase 5: code complete, validation pending.
- Phase 6: code complete, validation pending (voice dispatch + PTT gate + STT/TTS adapters + diagnostics surfacing).
- Phase 7: code complete, validation pending (lighting transport + safety gating + live UI command path).
- Phase 8: code complete, validation pending (headlight bench MCU state machine + UI/operator controls + HIL runner).
- Phase 9: code complete, validation pending (analog calibration/rules + diagnostics surfacing).
- Phase 10: code complete, validation pending (OBD serial backend + arbitration + PID diagnostics).
- Phase 11: code complete, Jetson backend validation passed for signed apply/rollback tooling, hardening verification, and watchdog-style rollback checks.
- Phase 12: in progress. Jetson backend/headless Stage 1 bench validation passed; `uicore` display/kiosk validation remains pending until `/opt/retrocar/bin/uicore` is built and installed for the selected display.

## Layout

- `proto/`: protobuf contracts (`vehicle.proto`).
- `services/`: Python service daemons (`diagd`, `telemetryd`, `storaged`, `lightingd`, `headlightd`, `voiced`).
- `ui/uicore/`: Qt/QML shell scaffold.
- `mcus/`: MCU firmware placeholder directories.
- `libs/common_py/`: shared Python runtime helpers.
- `scripts/`: proto/codegen/bootstrap scripts.
- `tests/`: unit/integration/HIL placeholders.

## Quick start (code-only)

```bash
cd car-modernize
./scripts/bootstrap_dev.sh
./scripts/test_phase2_local.sh
./scripts/smoke_services_local.sh
./scripts/test_phase7_serial_hil.sh
./scripts/test_phase8_headlight_hil.sh
./scripts/test_phase9_analog_hil.sh
./scripts/test_phase10_obd_hil.sh
./scripts/test_phase11_update_signing.sh
./scripts/test_phase11_hardening_local.sh
./scripts/test_phase12_local_gate.sh
```

## Notes

- Hardware-dependent validation (Jetson, power, bench harness) is tracked separately and remains required before safety-critical deployment. Phase 12 Stage 1 backend/headless Jetson validation passed on `nanorob`; display/kiosk, power-cycle, and vehicle-coupled validation remain pending.
- Each core Python service now exposes `HealthService` over UDS while also probing `diagd` health.
- `diagd` publishes `/run/retrocar/health_snapshot.json` for the Qt diagnostics page model.
- `telemetryd` now emits `TelemetryService.StreamSnapshots` and `storaged` ingests snapshots into SQLite.
- `storaged` also exposes `TripService`, persists alert events, and applies retention pruning policies.
- `telemetryd` also publishes `/run/retrocar/telemetry_snapshot.json` for current UI telemetry bindings.
- `storaged` publishes `/run/retrocar/storage_snapshot.json` with schema version, retention policy, counts, and recent alerts/trips for UI diagnostics.
- `diagd` supports request-driven diagnostic bundle export with default redaction via JSON request/result files.
- `diagd` now enriches heartbeat snapshots with per-service gRPC health details when sockets are available.
- `lightingd` and `headlightd` now expose command services (`LightingService`, `HeadlightService`) alongside health endpoints.
- `lightingd` now applies a driving-state safety gate that downgrades unsafe lighting modes to safe static mode when moving (or telemetry state is unknown), includes RGB transport scaffolding with loopback/serial backend support, and has a dedicated serial HIL bench runner (`scripts/test_phase7_serial_hil.sh`).
- `uicore` lighting controls now send live `LightingService` set/get requests via `scripts/lighting_ctl.py` and persist override toggles through configurable settings.
- `headlightd` now uses a bench MCU loopback state machine for motion/override/fault behavior, includes UI control/status integration via `scripts/headlight_ctl.py`, and has a dedicated headlight HIL runner (`scripts/test_phase8_headlight_hil.sh`).
- `telemetryd` now includes Phase 9 scaffolding for a simulated analog front-end source (RPM/coolant/fuel/battery), calibration persistence tooling (`scripts/analog_calibration_ctl.py`), plausibility/fault rules, and telemetry alert queueing.
- `telemetryd` now includes Phase 10 OBD implementation with simulated + optional ELM327 serial backends, reconnect/backoff behavior, confidence-aware OBD arbitration, and PID freshness/latency diagnostics surfaced in JSON and health details.
- Phase 11 update pipeline now includes signed bundle creation/verification plus apply/mark-good/rollback scripts and a pending-update health gate (`check_update_health.sh`) with integration coverage in `scripts/test_phase11_update_signing.sh`.
- Phase 11 hardening checks now include `deploy/scripts/check_systemd_hardening.sh` for directive/allowlist verification and optional `systemd-analyze security` report capture.
- Phase 11 checklist and evidence expectations are tracked in `docs/security-phase11-checklist.md`.
- Phase 12 staged validation scenarios and required artifacts are tracked in `docs/phase12-validation-matrix.md`.
- `retrocar-uicore.service` may be intentionally disabled during headless bench validation when `/opt/retrocar/bin/uicore` is not installed. That produces a missing `uicore` heartbeat in diagnostics, but it is not a backend stack failure; fix by building/installing the Qt UI binary and re-enabling the service for display validation.
- `voiced` now supports request/result JSON intent processing with rule-based utterance parsing, allowlisted gRPC command dispatch, push-to-talk WAV speech gating, pluggable STT/TTS adapter hooks, and runtime mic/privacy/cloud state controls.
