# Phase 12 Validation Matrix

This matrix defines the staged validation campaign before any in-car safety-critical enablement.

## Stage 0: Local preflight (dev host)

Run:

```bash
./scripts/test_phase12_local_gate.sh
```

Pass criteria:
- All Phase 9/10/11 local gates pass.
- `smoke_services_local.sh` passes.
- No regressions in telemetry/voice/lighting/headlight control paths.

## Stage 1: Jetson bench (no vehicle wiring actuation)

Baseline setup:
- Jetson Nano with RetroCAR stack installed per `deploy/JETSON_TEST_INSTALL.md`.
- Bench harness for power/ignition simulation and service restarts.
- No headlight motor or OEM wiring attached for autonomous actuation.

Scenarios:
1. `stack_boot`:
   - Start `retrocar-stack.target`.
   - Verify all services healthy and snapshots generated.
2. `update_apply_mark_good`:
   - Apply signed update.
   - Verify health remains stable.
   - Mark update good.
3. `update_apply_auto_rollback`:
   - Apply signed update.
   - Induce service failure during pending state.
   - Verify `retrocar-update-healthcheck.timer` triggers rollback.
4. `telemetry_sources`:
   - Validate GPS/IMU stream and simulated analog/OBD modes.
   - Confirm UI telemetry diagnostics and confidence indicators.
5. `power_cycle_recovery`:
   - Controlled restart loops.
   - Verify state persistence and no crash loop lock-in.

Required artifacts:
- `systemctl status` dumps for stack + timer units.
- `journalctl` logs for update health checks and rollback events.
- `/run/retrocar/*.json` snapshots at each scenario step.
- Command transcript with timestamps and expected/actual results.

Status (2026-06-03):
- Backend/headless Stage 1 passed on Jetson host `nanorob`.
- `stack_boot` passed with six backend services active: `diagd`, `telemetryd`, `storaged`, `lightingd`, `headlightd`, and `voiced`.
- Systemd hardening check passed with `check_systemd_hardening.sh --run-systemd-analyze`.
- Signed update apply + mark-good passed for `0.1.0-jetson-good-20260602145743`.
- Induced bad-update rollback passed for `0.1.0-jetson-bad-20260602150011`; update healthcheck detected `telemetryd` failure and rollback restored last-known-good.
- 30-minute backend soak passed with all six backend services active, stable memory, and 0B swap use. Services also remained healthy during extended overnight observation.
- Evidence archives: `/home/rob/retrocar-phase12-stage1-evidence.tar.gz` and `/home/rob/retrocar-phase12-stage1-soak-evidence.tar.gz`.

Known Stage 1 gap:
- `retrocar-uicore.service` was intentionally disabled for headless bench because `/opt/retrocar/bin/uicore` was not built/installed. Display/kiosk validation must be run after selecting the HDMI/USB display, building `uicore`, and re-enabling the service.

## Stage 2: Vehicle read-only rollout

Scope:
- Read-only telemetry + UI + logging only.
- Lighting/headlight automation disabled or OEM-only.

Scenarios:
1. `startup_shutdown_drive` (multiple ignition cycles).
2. `sensor_dropout` (disconnect/reconnect external telemetry inputs).
3. `thermal_observation` (dashboard heat and service stability).

Pass criteria:
- No critical service crashes.
- No unsafe actuation.
- Data integrity preserved across ignition cycles.

## Stage 3: Vehicle controlled feature rollout

Order:
1. Lighting controls (with driving safety gates).
2. Headlight assisted mode last, with OEM override always reachable.

Mandatory prerequisites before headlight assisted mode:
- Verified wiring diagrams/tap points.
- Bench-tested timeout/override behavior.
- Jurisdiction/legal review complete for any flash behavior.

## Exit conditions for Phase 12

- All Stage 1 scenarios pass with artifacts archived.
- Stage 2 read-only in-car scenarios pass without critical defects.
- Stage 3 rollout passes with no unresolved critical safety findings.
