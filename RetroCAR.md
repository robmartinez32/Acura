# RetroCAR Deployment Plan

Last Updated: 2026-06-03
Plan Owner: AI Coding Agent
Execution Mode: One phase at a time (strict gate model)
Current Phase: Phase 12 (System Validation: Bench + In-Car Staged Rollout) - In Progress
Next Phase: Phase 13 (Optional Feature Pack Rollout)
Current Next Step: Archive Phase 12 Stage 1 Jetson backend/headless bench evidence, then resolve `uicore` display validation by selecting/building the dashboard screen target before Stage 2 read-only in-car rollout.

## Non-Negotiable Operating Rules

1. ALWAYS keep this document up to date with every meaningful change (code, wiring, config, API/module version, deployment decision, test outcome, risk).
2. ALWAYS update phase status immediately when a phase is completed or blocked.
3. ALWAYS keep the `Current Next Step` line accurate and explicit.
4. Never start a new phase until the current phase exit criteria are met and marked complete here, unless the user explicitly requests parallel phase progression.
5. Before implementing any dependency, SDK, API, or module change, run Tavily MCP research and update the dependency baseline section with date and source.
6. For Tier 2/Tier 3 telemetry and any headlight actuation work, validate vehicle-specific wiring and signal levels first. No in-car actuation before bench validation and safety sign-off.
7. Code-first execution policy: continue implementing subsequent phases without pausing for hardware runs; mark hardware-dependent gates as `Validation Pending` until Jetson/bench execution is performed.

## Live Phase Tracker

| Phase | Name | Status | Entry Gate | Exit Gate |
|---|---|---|---|---|
| 0 | Planning and Governance | Complete | Project plan received | This document created with full phase breakdown and update rules |
| 1 | Platform and Safety Foundation | Code Complete / Validation Pending | Phase 0 complete | Jetson baseline, power safety behavior, and service scaffold validated |
| 2 | Monorepo Skeleton + Proto + IPC | Code Complete / Validation Pending | Phase 1 code complete | All core services compile/run with gRPC over UDS |
| 3 | UI Shell + Diagnostics | Code Complete / Validation Pending | Phase 2 code complete | Kiosk UI autostarts and shows live health |
| 4 | Telemetry Tier 1 (GPS/IMU/Battery) | Code Complete / Validation Pending | Phase 3 code complete | Live telemetry stream + trip basics + logging stable |
| 5 | Storage, Alerts, and Trips | Code Complete / Validation Pending (Parallel by User Request) | Phase 4 code complete | WAL DB, retention, alerting, exports validated |
| 6 | Voice Offline POC | Code Complete / Validation Pending (Parallel by User Request) | Phase 5 code complete | Push-to-talk intents control UI/services reliably |
| 7 | RGB Lighting MCU Integration | Code Complete / Validation Pending (Parallel by User Request) | Phase 6 complete | Stable lighting control with driving safety gates |
| 8 | Headlight MCU Bench Prototype | Code Complete / Validation Pending (Parallel by User Request) | Phase 7 code complete | Bench-only state machine passes fault injection |
| 9 | Telemetry Tier 2 Analog Front-End | Code Complete / Validation Pending (Parallel by User Request) | Phase 8 code complete | Calibrated analog/tach inputs with protections validated |
| 10 | Telemetry Tier 3 OBD/ECU | Code Complete / Validation Pending (Parallel by User Request) | Phase 9 complete | OBD/ECU integration with source arbitration stable |
| 11 | Security Hardening + Updates + Reliability | Code Complete / Validation Pending (Parallel by User Request) | Phase 10 complete | Hardened services, signed updates, rollback, watchdog |
| 12 | System Validation (Bench + In-Car) | In Progress: Stage 1 backend/headless Jetson bench passed; display/UI validation pending | Phase 11 complete | Controlled in-car rollout complete with safety evidence |
| 13 | Optional Feature Pack Rollout | Not Started | Phase 12 complete | Optional features delivered per priority and safety rules |

## Mandatory Update Workflow (Run on Every Meaningful Change)

1. Update `Last Updated`, `Current Phase`, and `Current Next Step`.
2. Add a row to `Change Log`.
3. Update phase status if entry/exit gates changed.
4. If dependencies/APIs/modules changed, update `Dependency and API Baseline`.
5. If safety assumptions changed, update `Risk Register`.
6. If a phase is blocked, mark status `Blocked` and include unblock criteria.

## Change Log

| Date | Change | Phase | Impact | Next Step Update |
|---|---|---|---|---|
| 2026-02-21 | Initial RetroCAR deployment plan created | 0 | Established gated phase plan, dependency policy, and safety controls | Start Phase 1 platform bring-up |
| 2026-02-21 | Started Phase 1 with deploy scaffolding: Jetson provisioning script, systemd target/template/drop-ins, and platform checklist runbook | 1 | Phase 1 execution can now be run repeatably on target hardware | Execute scripts on Jetson and collect verification evidence |
| 2026-02-21 | Switched to code-first phase progression by request; Phase 1 marked validation-pending and Phase 2 started | 1/2 | Implementation can continue without waiting for hardware access while preserving deferred validation gates | Deliver Phase 2 code scaffolding now |
| 2026-02-21 | Added `car-modernize/` monorepo scaffold, protobuf contract draft, proto/codegen scripts, Python service runtime scaffolding, and Qt UI shell scaffold | 2/3 | Phase 2 and Phase 3 code work can continue in parallel while hardware validation stays deferred | Implement first end-to-end gRPC-over-UDS health path |
| 2026-02-21 | Implemented first gRPC-over-UDS health path scaffold (`diagd` server + `telemetryd` probe client), plus initial unit/integration test files | 2 | Phase 2 now has real IPC path skeleton beyond process-only stubs | Generate stubs in local venv and wire diagnostics page to health stream data |
| 2026-02-21 | Completed Phase 2 code path: fixed venv-aware proto generation, generated Python stubs, added shared health helper, and exposed per-service UDS `HealthService` endpoints for core daemons | 2 | Core services now provide executable IPC health surfaces instead of scaffold-only stubs | Run lint/type/integration suite and finalize phase status update |
| 2026-02-21 | Added integration coverage for all core non-`diagd` health endpoints, added proto-codegen presence test, and added `car-modernize/scripts/test_phase2_local.sh` (passing) | 2 | Local pre-car validation is now one command and reproducible | Move to Phase 3 kiosk/autostart hardening tasks |
| 2026-02-21 | Added Phase 3 resilience groundwork: `diagd` now snapshots service heartbeats from configurable runtime directory, added `test_diagd_snapshot.py`, and added `scripts/smoke_services_local.sh` (passing) | 3 | Local service failure/restart behavior is now testable before Jetson/car install | Implement kiosk autostart and UI startup/restart policy artifacts |
| 2026-02-21 | Added Phase 3 deployment artifacts: `retrocar-stack.target`, `retrocar-diagd.service`, `retrocar-python@.service`, `retrocar-uicore.service`, and install script under `car-modernize/deploy/scripts/install_systemd_units.sh` | 3 | Kiosk/service startup and restart policy definitions are now codified for deployment-time validation | Add UI diagnostics behavior smoke checks and transition into Phase 4 interface work |
| 2026-02-21 | Started Phase 4 scaffolding: added `SensorSource` API, source manager, simulated GPS/IMU sources, and integrated them into `telemetryd` with health detail reporting | 4 | Telemetry development can proceed offline with deterministic simulated data before hardware coupling | Add telemetry snapshot stream scaffolding and storage consumer wiring |
| 2026-02-21 | Added Phase 4 source tests (`test_telemetry_sources.py`) and validated full quality gate (`ruff`, `mypy`, `pytest`) remains green | 4 | Phase 4 base layer is testable and regression-protected | Build telemetry snapshot contract mapping and trip-state scaffolding |
| 2026-02-21 | Implemented telemetry streaming: `telemetryd` now serves `TelemetryService.StreamSnapshots`, maps simulated GPS/IMU frames into protobuf snapshots, and tracks basic trip state fields | 4 | Telemetry contracts are now executable for downstream consumers | Connect `storaged` to live stream and persist in WAL SQLite |
| 2026-02-21 | Started Phase 5 storage path: `storaged` now ingests `telemetryd` stream, batches rows into SQLite WAL, and publishes ingest counters in health details | 5 | End-to-end telemetry durability path exists in local runtime without hardware coupling | Add trip session persistence APIs and retention controls |
| 2026-02-21 | Added `test_storage_ingest.py` integration test and updated smoke harness to verify stored row growth (`Initial stored telemetry rows > 0`) | 5 | Storage ingestion behavior is regression-tested before Jetson/car deployment | Build trip/session schema and export-ready query APIs |
| 2026-02-21 | Added `trip_sessions` table and implemented `TripService` in `storaged` (`StartTrip`/`StopTrip`/`GetTrips`) with SQLite persistence | 5 | Trip lifecycle is now API-addressable and persisted locally | Add retention policies + alert/event storage + diagnostics export paths |
| 2026-02-21 | Added `test_storage_trip_service.py` and expanded Phase 5 validation (all tests + smoke pass) | 5 | Storage and trip APIs are now covered by automated integration checks | Implement retention and event persistence work items |
| 2026-02-21 | Added alert-event persistence path in `storaged` by ingesting `TelemetryService.StreamAlerts` and writing `alert_events` records with batched flush | 5 | Alert durability is now implemented in the same WAL-backed storage pipeline as telemetry | Add retention pruning and validate alert ingestion end-to-end |
| 2026-02-21 | Implemented retention loop + policy helper (`apply_retention`) for telemetry samples, trip sessions, and alert events; added integration and unit tests | 5 | Retention behavior is now configurable and regression-tested locally | Move to UI integration and diagnostic/export surfacing |
| 2026-02-21 | Added telemetry snapshot JSON emission in `telemetryd` and wired `uicore` Home page to live speed/confidence/source/trip fields | 4/5 | UI now displays live telemetry confidence/source indicators before full gRPC UI integration | Add storage diagnostics views and export tooling |
| 2026-02-21 | Expanded smoke validation to verify telemetry JSON snapshot output alongside health and storage checks | 4/5 | Local pre-car validation now confirms telemetry-to-UI bridge artifacts are produced | Continue with diagnostics/export phase tasks |
| 2026-02-22 | Expanded storage diagnostics payload/export: `storaged` snapshot now includes `recent_alerts` and `recent_trips` arrays (configurable limits) | 5 | Storage diagnostics now support richer UI panels and downstream export context | Wire UI storage page to new recent-entry fields |
| 2026-02-22 | Added storage diagnostics UI detail surfacing via `StorageSnapshotModel` + `StoragePage` repeaters for recent alerts/trips | 5 | Operators can inspect storage health context without direct DB access | Implement diagnostic bundle export path in `diagd` with redaction defaults |
| 2026-02-22 | Implemented `diagd` request-driven diagnostic bundle export (tar.gz) with default redaction controls, plus tests and smoke validation | 5 | Export bundles now include redacted health/telemetry/storage snapshots and request metadata by default | Add retention settings/config UX + DB schema versioning before phase completion |
| 2026-02-22 | Added `storaged` schema versioning (`PRAGMA user_version`) and surfaced retention policy + schema metadata into storage diagnostics snapshots/UI | 5 | Phase 5 deliverables now include migration baseline and retention visibility for operators | Mark Phase 5 code complete and begin Phase 6 implementation |
| 2026-02-22 | Started Phase 6: added rule-based utterance parser (`voiced`) and request/result JSON intent dispatch loop with strict intent allowlist | 6 | Offline intent handling path is now testable without audio hardware and rejects non-whitelisted actions | Add push-to-talk audio capture/VAD and downstream service dispatch |
| 2026-02-22 | Added `LightingService` (`lightingd`) and `HeadlightService` (`headlightd`) gRPC command endpoints with in-memory command/state models | 6/7/8 | Voice and UI command integrations now have executable service endpoints before MCU/hardware coupling | Wire `voiced` dispatch to these service sockets and validate |
| 2026-02-22 | Implemented `voiced` allowlisted gRPC dispatch to `storaged`/`lightingd`/`headlightd` plus telemetry-query JSON reads, and expanded smoke/integration coverage | 6 | Phase 6 now includes real command routing instead of parse-only responses | Build push-to-talk audio capture + VAD input path next |
| 2026-02-22 | Refreshed voice/dependency baseline via Tavily (official PyPI/GitHub sources) for Phase 6 module selection | 6 | Current module/API choices documented with staleness/licensing signals before new dependency adds | Select and integrate audio capture + VAD components with explicit tradeoffs |
| 2026-02-22 | Added push-to-talk WAV speech gating path in `voiced` (RMS-based VAD) with dedicated PTT request/result loop, tests, and smoke validation | 6 | Voice pipeline now enforces speech-presence gating prior to intent dispatch even before full STT integration | Integrate STT/TTS backend into this gated path |
| 2026-02-22 | Integrated STT/TTS adapters into PTT path (`mock` + command hooks + Piper path), added synthesized response JSON output, and expanded integration/unit coverage | 6 | PTT flow now executes transcript resolution + spoken response generation end-to-end with offline defaults | Add explicit diagnostics surfacing for voice runtime state and privacy/mute controls |
| 2026-02-22 | Added runtime mic/privacy/cloud enforcement in `voiced` (including mic-mute rejection), surfaced voice status in diagnostics UI, and added Jetson bench install runbook updates | 6 | Phase 6 exit criteria are met in code with visibility/enforcement and privacy-safe defaults | Mark Phase 6 code complete and start Phase 7 lighting safety work |
| 2026-02-22 | Started Phase 7 with `lightingd` moving-state safety gate (unsafe mode downgrade + telemetry-loss fail-safe), added integration/unit tests, and extended smoke coverage | 7 | Lighting safety gating is now enforced in service logic before MCU transport integration | Implement Jetson-to-RGB-MCU serial transport and firmware protocol decoder |
| 2026-02-22 | Re-ran quality and regression gates after Phase 6 completion and Phase 7 start (`ruff`, `mypy --explicit-package-bases`, `pytest`, `scripts/smoke_services_local.sh`) | 6/7 | Current branch remains green with voice + lighting safety changes integrated | Proceed with Phase 7 serial transport + RGB MCU protocol scaffolding |
| 2026-02-22 | Implemented Phase 7 transport scaffolding: shared RGB framed protocol (`crc16`, encoder/decoder), `lightingd` transport backends (`disabled`/`loopback`/`serial`) with reconnect backoff, and loopback MCU firmware decoder/watchdog scaffold | 7 | Jetson-to-MCU command path now has executable protocol plumbing with health/error telemetry before hardware coupling | Add HIL-grade serial disconnect/reconnect validation and UI surfacing |
| 2026-02-22 | Added transport validation coverage (`test_rgb_protocol.py`, `test_rgb_transport.py`, `test_rgb_mcu_firmware.py`, `test_lightingd_transport_loopback.py`) and extended smoke/install docs for loopback vs serial modes | 7 | Transport-level regressions (framing, ack path, watchdog fallback, link health fields) are now covered in automated tests and smoke runs | Continue with pseudo-TTY serial fault tests and diagnostics UX integration |
| 2026-02-22 | Upgraded `diagd` snapshot pipeline to enrich heartbeat entries with per-service gRPC health details; added integration/unit coverage to verify lighting transport fields reach diagnostics snapshot | 7 | UI diagnostics can now display live service-level detail strings (voice and lighting transport) instead of heartbeat-only state | Add pseudo-TTY serial reconnect fault tests and map new transport detail keys into dedicated diagnostics widgets |
| 2026-02-22 | Added timeout-triggered serial retry scheduling in `lightingd` transport runtime and implemented pseudo-TTY serial HIL integration test (`test_lightingd_transport_serial_hil.py`) for reconnect/backoff recovery | 7 | Serial link failure/recovery behavior is now covered with near-real transport semantics when `pyserial` is present | Add dedicated bench script/target for running serial HIL suite |
| 2026-02-22 | Expanded diagnostics UI with lighting transport summaries and added initial Lighting safety page prototype (movement lockout + override state indicators) | 7 | Phase 7 UX now exposes transport link health and safety posture to operators during bench validation | Wire Lighting page controls to live command path and persistent settings |
| 2026-02-22 | Completed Phase 7 command/UI loop: added `scripts/lighting_ctl.py`, wired `LightingPage.qml` to live `LightingService` set/get calls via new `LightingControlModel`, persisted override toggles via UI settings file, and added serial HIL bench runner `scripts/test_phase7_serial_hil.sh` with artifact capture | 7 | Phase 7 exit criteria are now met in code, including command-path UX, serial bench validation entrypoint, and install-time defaults for UI bridge env | Mark Phase 7 code complete and begin Phase 8 bench state-machine implementation |
| 2026-02-22 | Started Phase 8 bench prototype: implemented `mcus/headlight_mcu/firmware.py` state machine (motion states, timeout faults, flash safety, OEM override) and integrated `headlightd` to use this loopback MCU model with expanded health details | 8 | Headlight control path moved from placeholder state toggles to safety-oriented state-machine behavior suitable for bench-only validation | Add explicit headlight fault-injection bench script and UI diagnostics/status surfacing |
| 2026-02-22 | Added Phase 8 automated coverage: `test_headlight_mcu_firmware.py` unit tests and `test_headlightd_state_machine.py` integration tests (override precedence + move-timeout fault), all passing with full regression and smoke suites | 8 | Bench validation confidence increased for safety interlocks before any in-car wiring/actuation | Extend diagnostics/UI with structured headlight state cards and ignition/retract traces |
| 2026-02-22 | Completed Phase 8 operator/validation loop: added `scripts/headlight_ctl.py`, new `HeadlightControlModel`, `HeadlightPage.qml`, structured headlight diagnostics cards, and `scripts/test_phase8_headlight_hil.sh` with artifact capture | 8 | Phase 8 now has bench operator controls, explicit state visibility, and reproducible fault-injection harness matching exit criteria | Mark Phase 8 code complete and begin Phase 9 analog front-end work |
| 2026-02-22 | Hardened headlight bench determinism by adding shared controller locking across `headlightd` service loop and gRPC command/status handlers, plus smoke checks for headlight command + health details | 8 | Reduces race risk during concurrent tick/command paths and strengthens reproducibility before hardware coupling | Proceed with Tier 2 analog telemetry scaffolding |
| 2026-02-22 | Started Phase 9 scaffolding: added simulated analog front-end source + calibration schema loader (`analog.py`), integrated analog fields into telemetry snapshots/health, added calibration schema doc, and added unit/integration coverage (`test_telemetry_analog_scaffold.py`) | 9 | Tier 2 development now has bench-safe RPM/coolant/fuel/battery scaffolding and calibration-path foundations before real wiring | Implement analog calibration persistence workflow and plausibility/fault rule engine |
| 2026-02-22 | Completed Phase 9 code path: delivered calibration persistence (`analog_calibration_ctl.py`, point-map schema), fuel-jump clamp + alert rules, telemetry health enrichment, and UI analog surfacing (`HomePage.qml`, diagnostics cards) with passing `test_phase9_analog_hil.sh` | 9 | Tier 2 now has reproducible calibration + plausibility logic and bench-safe validation artifacts; hardware coupling remains deferred pending wiring/signaling validation | Mark Phase 9 code complete/validation pending and begin Phase 10 OBD implementation |
| 2026-02-22 | Completed Phase 10 code path: added ELM327 serial OBD backend with reconnect/backoff (`Elm327ObdSource`), confidence-gated OBD arbitration, PID freshness/latency diagnostics, telemetry JSON/health surfacing, and OBD UI status rows with passing `test_phase10_obd_hil.sh` | 10 | Tier 3 OBD integration now includes adapter resilience and observable arbitration behavior for bench testing without destabilizing telemetry loops | Mark Phase 10 code complete/validation pending and begin Phase 11 hardening/update work |
| 2026-02-22 | Installed local UI build prerequisites (`cmake`, `qt` via Homebrew), rebuilt `uicore` successfully, and re-ran core smoke/HIL gates after OBD/UI changes | 10 | Local dev/bench toolchain is now aligned for UI compilation and regression checks prior to Jetson deployment | Proceed to Phase 11 signed update and hardening implementation |
| 2026-02-22 | Started Phase 11 implementation: added signed update bundle tooling (`create_update_bundle.sh`, `verify_update_bundle.sh`), added integration tamper test (`test_update_bundle_signing.py`), and added Phase 11 runner `scripts/test_phase11_update_signing.sh` | 11 | Security/update baseline now has executable signing and verification artifacts to build rollback strategy on top of | Continue Phase 11 with apply/rollback flow, systemd hardening audits, and Jetson evidence capture |
| 2026-02-22 | Extended Phase 11 update safety path: implemented `apply_update_bundle.sh`, `mark_update_good.sh`, `rollback_last_update.sh`, and `check_update_health.sh` with pending-update health timer units (`retrocar-update-healthcheck.service/.timer`) | 11 | Signed updates now include staged apply, backup, pending validation, and automatic rollback trigger capability | Add hardening verification and full integration coverage for update health/rollback flows |
| 2026-02-22 | Added hardening verification and coverage: implemented `check_systemd_hardening.sh`, added integration tests (`test_update_apply_rollback.py`, `test_update_health_and_hardening.py`), and added `test_phase11_hardening_local.sh` gate | 11 | Phase 11 now has executable local verification for unit hardening plus rollback behaviors beyond signature-only checks | Mark Phase 11 code complete/validation pending and start Phase 12 staged validation prep |
| 2026-02-22 | Started Phase 12 execution prep: added validation matrix (`docs/phase12-validation-matrix.md`) and aggregate local gate (`scripts/test_phase12_local_gate.sh`) with passing artifacts | 12 | Bench/in-car validation is now structured with reproducible local preflight before Jetson and vehicle campaigns | Run Stage 1 Jetson bench scenarios and collect evidence bundles |
| 2026-06-03 | Completed Phase 12 Stage 1 Jetson backend/headless bench validation on `nanorob`: stack boot, hardening check, signed update apply/mark-good, induced bad-update rollback, and 30-minute soak all passed with six backend services active | 12 | Jetson backend stack is validated for bench use; `uicore` was intentionally disabled because `/opt/retrocar/bin/uicore` is not built/installed yet, so display/kiosk validation remains pending | Archive evidence tarballs (`retrocar-phase12-stage1-evidence.tar.gz`, `retrocar-phase12-stage1-soak-evidence.tar.gz`) and build/validate `uicore` with chosen display before Stage 2 |

## Dependency and API Baseline (Tavily-Verified)

Baseline verification date: 2026-02-22

### Platform and Core Runtime

- Jetson Nano latest supported JetPack line: JetPack 4.6.6 with Jetson Linux (L4T) 32.7.6 (Nano supported).
- SQLite latest stable found: 3.51.2 (2026-01-09).
- Qt latest stable release found: 6.10.2 (2026-01-29).
- OpenSSL CLI is required for Phase 11 signed update manifest generation/verification scripts.

### IPC and Schema

- gRPC project latest release observed: 1.78.x line.
- Python gRPC package (`grpcio`) latest found: 1.78.1 (2026-02-20).
- Python protobuf package latest stable found: 6.33.5 (2026-01-29). 7.x appears as RC.
- Protoc install docs example references 30.2 binary naming.

### Voice Stack

- `whisper.cpp` official repo (`ggml-org/whisper.cpp`) README currently lists stable line `v1.8.1`; use official repo as source of truth and pin commit/tag in integration.
- `piper-tts` latest found: `1.4.1` (2026-02-05).
- `openwakeword` latest found: `0.6.0` (2024-02-11) and appears stale; keep as optional only.
- `vosk` latest found on PyPI: `0.3.45` (2023-04-07), mature but less actively updated.
- `sounddevice` latest found: `0.5.5` (2026-01-23), recommended candidate for Python-side audio capture.
- `webrtcvad` package is stale (`2.0.10`, 2017); avoid as primary VAD for new integration.
- `silero-vad` latest found: `6.2.0` (2025-11-06), but license is `CC BY-NC 4.0`; review commercial-use constraints before adoption.

### Lighting / Serial Transport

- `pyserial` PyPI project currently lists latest release `3.5` (stable, older but still the active line); keep serial backend optional and fail-safe when missing.

### Python Tooling

- `aiosqlite`: 0.22.1 (2025-12-23).
- `ruff`: 0.15.2 (2026-02-19).
- `mypy`: 1.19.1 (2025-12-15).
- `pytest`: 9.0.2 (2025-12-06) for Python >=3.10; bootstrap fallback pin is 8.4.2 for Python 3.9 environments.

### Optional Node/NPM Tooling (if needed for tooling/web admin components)

- `@grpc/grpc-js`: 1.14.3
- `@grpc/proto-loader`: 0.8.0
- `protobufjs`: 8.0.0
- `serialport`: 13.0.0
- `better-sqlite3`: 12.6.2
- `zod`: 4.3.6
- `typescript`: 5.9.3
- `eslint`: 10.0.1

### Dependency Policy

1. Pin exact versions in lockfiles.
2. Re-check Tavily before introducing or upgrading dependencies.
3. Prefer actively maintained modules unless legacy stability is required and justified.
4. Run security checks in CI (`pip-audit`, `npm audit --omit=dev` when applicable, SCA/SBOM).
5. Record every accepted dependency risk in this file.

## Target Architecture (Implementation Baseline)

### Hardware Topology

- Compute: NVIDIA Jetson Nano Dev Kit.
- Display/touch: HDMI + USB touch preferred.
- Audio: USB audio interface + USB mic with physical mute.
- Sensors: GPS + IMU + protected ADC front-end via MCU for analog.
- RGB: Jetson -> RGB MCU -> WS2812/APA102 with level shifting and fused 5V rail.
- Headlights: Jetson -> Headlight Safety MCU -> isolated driver stage -> OEM-safe interface.
- Power: automotive buck + ignition sense + optional UPS/supercap.

### Service Topology (systemd-managed, no Docker)

- `telemetryd`, `storaged`, `uicore`, `voiced`, `lightingd`, `headlightd`, `diagd`.
- IPC: gRPC over Unix Domain Sockets only.
- DB: SQLite in WAL mode with batching and retention controls.

### Schema Baseline

- `TelemetrySnapshot`, `AlertEvent`, `LightingCommand`, `HeadlightCommand`, `SystemSetting`, `VoiceIntent` in `proto/vehicle.proto`.
- Backward-compatible protobuf evolution only.

## Phase-by-Phase Execution Plan

## Phase 1: Platform and Safety Foundation

Objective: Establish stable Jetson runtime and safe power behavior before feature development.

Scope:
- Flash JetPack 4.6.6/L4T 32.7.6 baseline.
- Configure users, SSH policy, firewall default deny inbound.
- Configure service accounts and filesystem layout.
- Implement ignition-off shutdown signaling path design (MCU contract stub).

Deliverables:
- Provisioning scripts in `deploy/scripts/`.
- Initial hardened `systemd` templates in `deploy/systemd/`.
- Bring-up checklist in docs.

Progress (2026-02-22):
- Added `deploy/scripts/provision_jetson.sh`.
- Added `deploy/scripts/install_systemd_units.sh`.
- Added `deploy/systemd/retrocar.target`, `deploy/systemd/retrocar@.service`, and hardware-facing drop-ins.
- Added `docs/runbooks/phase1-jetson-platform-checklist.md`.
- Added evidence kickoff stub at `docs/evidence/jetson/20260221-phase1-platform-kickoff/README.md`.

Exit Criteria:
- Reboot reliability confirmed.
- `systemd` services can be launched/restarted cleanly.
- Jetson shutdown path from ignition simulation documented and tested on bench.

## Phase 2: Monorepo Skeleton + Proto + IPC

Objective: Create executable service skeletons with shared contracts.

Scope:
- Create monorepo structure for services/UI/MCUs/tests/deploy.
- Define `proto/vehicle.proto`.
- Generate Python and C++ protobuf/gRPC stubs.
- Implement health endpoints for all services over UDS.

Deliverables:
- Build scripts for proto generation.
- Base service processes with logging and watchdog hooks.
- IPC versioning policy doc.

Progress (2026-02-21):
- Added monorepo scaffold under `car-modernize/` with recommended directory split.
- Added `car-modernize/proto/vehicle.proto` with telemetry, alerts, control messages, and service definitions.
- Added `car-modernize/scripts/generate_proto.sh` and `car-modernize/scripts/bootstrap_dev.sh`.
- Added shared Python service runtime in `car-modernize/libs/common_py/common_py/service_runtime.py`.
- Added base service process scaffolds in `car-modernize/services/*/main.py`.
- Added IPC policy draft in `car-modernize/docs/ipc-versioning.md`.
- Added initial real IPC implementation scaffold in `car-modernize/services/diagd/main.py` and `car-modernize/services/telemetryd/main.py` using gRPC-over-UDS contract imports.
- Added initial tests under `car-modernize/tests/` (runtime config + proto contract presence).
- Fixed proto generation scripts to use the local project venv interpreter reliably.
- Generated Python gRPC/protobuf stubs into `car-modernize/gen/python/`.
- Added shared health runtime helper in `car-modernize/libs/common_py/common_py/health_probe.py`.
- Extended `telemetryd`, `storaged`, `lightingd`, `headlightd`, and `voiced` to expose their own UDS `HealthService` endpoints.
- Added integration tests for `diagd` and all non-`diagd` health sockets.
- Added `car-modernize/scripts/test_phase2_local.sh` and validated full local pipeline (`ruff`, `mypy`, `pytest`) passes.

Exit Criteria:
- All services start under `systemd`.
- Health RPC passes end-to-end for each service.
- UI and diagnostics can connect over UDS.

## Phase 3: UI Shell + Diagnostics

Objective: Boot directly into a usable Qt/QML shell with diagnostics.

Scope:
- Build `uicore` shell with navigation and themes.
- Implement diagnostics page consuming health RPCs.
- Configure kiosk startup and crash recovery behavior.

Deliverables:
- Functional pages: Home, Diagnostics placeholder panels.
- Service status tiles with refresh.
- UI state management skeleton.

Progress (2026-02-21):
- Added Qt CMake target scaffold in `car-modernize/ui/uicore/CMakeLists.txt`.
- Added application bootstrap in `car-modernize/ui/uicore/src/main.cpp`.
- Added `Main.qml` with page navigation and two initial pages.
- Added diagnostics page service tiles placeholder model.
- Added `ServiceHealthModel` in `car-modernize/ui/uicore/src/servicehealthmodel.*`.
- Connected diagnostics page to live health snapshot data (`/run/retrocar/health_snapshot.json`) with periodic refresh.
- Updated `diagd` snapshot logic to use configurable heartbeat directories for local and deployment parity.
- Added `car-modernize/tests/unit/test_diagd_snapshot.py` to validate `ok/stale/missing` summary behavior.
- Added `car-modernize/scripts/smoke_services_local.sh` to simulate service stop/failure and verify diagnostics degradation signaling.
- Added monorepo-local Phase 3 systemd units in `car-modernize/deploy/systemd/` and installer script in `car-modernize/deploy/scripts/install_systemd_units.sh`.

Exit Criteria:
- Device boots to UI automatically.
- Diagnostics show live service states.
- UI remains responsive while services restart/fail.

## Phase 4: Telemetry Tier 1 (GPS/IMU/Battery)

Objective: Deliver reliable baseline telemetry without ECU integration.

Scope:
- Implement sensor plugin interface and plugins for GPS/IMU/battery ADC path.
- Add filtering, confidence, and stale-source detection.
- Stream telemetry to UI and storage.
- Trip start/stop logic (ignition + movement).

Deliverables:
- `telemetryd` with source arbitration and smoothing.
- Live speed/g-force/battery widgets.
- Basic alerts (e.g., sustained low voltage).

Progress (2026-02-21):
- Added source plugin contract in `car-modernize/services/telemetryd/sources/base.py`.
- Added `SourceManager` orchestration in `car-modernize/services/telemetryd/sources/manager.py`.
- Added deterministic simulated GPS/IMU sources in `car-modernize/services/telemetryd/sources/simulated.py`.
- Integrated source manager + simulated sources into `car-modernize/services/telemetryd/main.py`.
- Added source unit coverage in `car-modernize/tests/unit/test_telemetry_sources.py`.
- Added executable telemetry gRPC server in `car-modernize/services/telemetryd/main.py` with `HealthService` + `TelemetryService`.
- Added snapshot mapping logic (`SensorFrame` -> `TelemetrySnapshot`) including confidence fields and basic trip-distance/trip-duration updates.
- Added telemetry snapshot unit coverage in `car-modernize/tests/unit/test_telemetry_snapshot.py`.
- Added JSON snapshot emitter in `car-modernize/services/telemetryd/main.py` for UI bridge consumption (`/run/retrocar/telemetry_snapshot.json` by default).
- Added `TelemetrySnapshotModel` and bound Home page indicators in `car-modernize/ui/uicore/src/telemetrysnapshotmodel.*` and `car-modernize/ui/uicore/qml/pages/HomePage.qml`.

Exit Criteria:
- Stable telemetry stream at target rates.
- Data quality checks and confidence flags functioning.
- Trip sessions are persisted and recover after restart.

## Phase 5: Storage, Alerts, and Trips

Objective: Make telemetry durable, queryable, and exportable.

Scope:
- Implement SQLite WAL schema and batched writes.
- Add retention controls and log rotation coordination.
- Build alert/event persistence and trip summaries.
- Add diagnostic bundle export.

Deliverables:
- `storaged` and storage APIs.
- Export bundle generator in `diagd`.
- DB migration/versioning mechanism.

Progress (2026-02-21):
- Reworked `car-modernize/services/storaged/main.py` to consume `TelemetryService.StreamSnapshots` from `telemetryd`.
- Added SQLite WAL initialization and batched inserts into `telemetry_samples`.
- Added storage ingest health indicators (`rows_received`, `rows_written`, `telemetry_stream`) on `storaged` health endpoint.
- Added end-to-end integration test `car-modernize/tests/integration/test_storage_ingest.py`.
- Updated `car-modernize/scripts/smoke_services_local.sh` to verify telemetry rows are persisted locally.
- Added `trip_sessions` schema and `TripService` methods (`StartTrip`, `StopTrip`, `GetTrips`) in `storaged`.
- Added `car-modernize/tests/integration/test_storage_trip_service.py` to verify trip API round-trip persistence.
- Added `alert_events` schema and alert ingestion loop from `TelemetryService.StreamAlerts`.
- Added retention pruning loop with configurable windows for telemetry, trips, and alerts.
- Added `car-modernize/tests/integration/test_storage_alert_ingest.py` and `car-modernize/tests/unit/test_storaged_retention.py`.
- Expanded storage snapshot payload with `recent_alerts` and `recent_trips` arrays for UI/export consumers.
- Extended `StorageSnapshotModel` + `StoragePage` to show recent alerts/trips in the touchscreen diagnostics view.
- Implemented `diagd` diagnostic bundle export loop (request/result JSON files) with redaction defaults for location, tokens, and SSIDs.
- Added `car-modernize/tests/unit/test_diagd_bundle_utils.py` and `car-modernize/tests/integration/test_diagd_bundle_export.py`.
- Expanded smoke script to trigger and validate diagnostic bundle generation (`diag-bundle-*.tar.gz`).
- Added DB schema versioning baseline in `storaged` (`CURRENT_SCHEMA_VERSION`, `PRAGMA user_version`) with test coverage.
- Surfaced retention-policy metadata and schema version in `storage_snapshot.json` and UI storage diagnostics view.

Exit Criteria:
- Crash-safe DB behavior validated.
- Exported bundles contain required diagnostics with redaction defaults.
- Storage wear-conscious behavior demonstrated.

## Phase 6: Voice Offline POC

Objective: Add offline push-to-talk voice control and TTS response.

Scope:
- Implement audio capture + VAD + STT path.
- Rule-based intent parser and gRPC command dispatch.
- Add TTS responses and UI mic indicators.
- Privacy controls: no raw audio retention by default.

Deliverables:
- `voiced` service with whitelisted intents.
- Working commands for navigation and telemetry queries.
- Voice settings page controls.

Progress (2026-02-22):
- Added rule-based utterance parser in `car-modernize/services/voiced/intent_parser.py` for navigation, telemetry query, lighting, headlight, and trip intents.
- Added strict allowlist intent dispatch path in `car-modernize/services/voiced/main.py` with request/result JSON contract and rejection of non-whitelisted intents.
- Added intent dispatch health counters/details (`last_intent_name`, success/error counters) on `voiced` health endpoint.
- Added `car-modernize/tests/unit/test_voice_intents.py` and `car-modernize/tests/integration/test_voiced_intent_request.py`.
- Added gRPC command services in `car-modernize/services/lightingd/main.py` and `car-modernize/services/headlightd/main.py` for `LightingService` and `HeadlightService`.
- Wired `voiced` to dispatch allowlisted intents over UDS gRPC to `storaged`, `lightingd`, and `headlightd`; telemetry query intent now reads `telemetry_snapshot.json`.
- Added integration test `car-modernize/tests/integration/test_voiced_dispatch_lighting.py` and expanded smoke harness to validate live voice dispatch.
- Added `car-modernize/services/voiced/audio_gate.py` and push-to-talk request loop (`--ptt-request-json`, `--ptt-result-json`) with RMS-based speech gating over mono PCM WAV input.
- Added `car-modernize/tests/unit/test_voice_audio_gate.py` and `car-modernize/tests/integration/test_voiced_ptt_request.py`.
- Integrated STT/TTS adapter execution in PTT flow via `car-modernize/services/voiced/stt_tts.py` (`mock`, `command`, and `piper` backends) and wrote synthesized response metadata to `voice_response.json`.
- Added runtime voice policy controls (`mic_muted`, `privacy_mode`, `cloud_enabled`, `retain_transcripts`, `store_raw_audio`) with optional state-file override, and enforced `mic_muted` rejection for PTT requests.
- Expanded diagnostics rendering in `car-modernize/ui/uicore/qml/pages/DiagnosticsPage.qml` to show voice-specific counters/state (PTT pass/fail, last command, STT/TTS backend, mic/privacy/cloud indicators).
- Added `car-modernize/tests/unit/test_voice_health_details.py` and updated PTT integration coverage to validate mute enforcement and response output behavior.

Exit Criteria:
- End-to-end PTT command execution meets latency target.
- Mic mute state is clearly visible and enforced.
- No arbitrary command execution path exists.

## Phase 7: RGB Lighting MCU Integration

Objective: Deliver robust ambient lighting control with driving safety gates.

Scope:
- Implement serial protocol (CRC/framing) Jetson <-> RGB MCU.
- Add presets, brightness caps, and safe fallback modes.
- Add driving-state gating for strobe/high-motion effects.

Deliverables:
- `lightingd` + `rgb_mcu` firmware.
- Lighting UI page with safety warnings.
- Fuzz and disconnect handling tests.

Progress (2026-02-22):
- Added moving-state safety gating in `car-modernize/services/lightingd/main.py` that downgrades unsafe modes to safe static mode while moving.
- Added telemetry-loss fail-safe behavior (`assume_moving_on_telemetry_loss=true` by default) so unsafe modes do not activate when driving state is unknown.
- Surfaced safety decision metadata through health details (`last_safety_override`, `last_safety_reason`, `vehicle_moving`, `telemetry_speed_reason`).
- Added unit tests in `car-modernize/tests/unit/test_lighting_safety_gate.py`, integration coverage in `car-modernize/tests/integration/test_lightingd_safety_integration.py`, and smoke harness verification.
- Added shared RGB transport protocol layer in `car-modernize/libs/common_py/common_py/rgb_protocol.py` (framing, CRC16-CCITT, payload encode/decode).
- Added `car-modernize/services/lightingd/rgb_transport.py` with transport backends (`disabled`, `loopback`, `serial`), serial reconnect/backoff handling, and health snapshots.
- Integrated transport dispatch into `lightingd` command path with transport-specific health fields (`transport_link_state`, ack/error counters, RTT, last error, retry timers).
- Added `car-modernize/mcus/rgb_mcu/firmware.py` loopback firmware scaffold (command decode, ack responses, watchdog fallback).
- Added coverage for transport/protocol behavior (`test_rgb_protocol.py`, `test_rgb_transport.py`, `test_rgb_mcu_firmware.py`, `test_lightingd_transport_loopback.py`) and extended smoke checks for loopback transport health.
- Enhanced `diagd` health snapshot loop to probe service gRPC sockets and merge service detail payloads into snapshot entries, enabling diagnostics UI to surface voice/lighting runtime detail fields.
- Added pseudo-TTY serial HIL coverage in `test_lightingd_transport_serial_hil.py` to verify disconnect/backoff/reconnect behavior with a simulated MCU bridge (runs when `pyserial` is available).
- Extended diagnostics UI (`DiagnosticsPage.qml`) with lighting transport link/ack/error/retry summaries.
- Added initial `LightingPage.qml` safety UX for movement lockout state, override indicators, and explicit warning copy.
- Added `car-modernize/scripts/lighting_ctl.py` gRPC client and new `LightingControlModel` bridge in `uicore` to issue live `LightingService.SetMode`/`GetStatus` requests from `LightingPage.qml`.
- Added persisted lighting safety toggles via UI settings file (`RETROCAR_UI_LIGHTING_SETTINGS_PATH`) and install-time `uicore.env` defaults in `deploy/scripts/install_default_configs.sh`.
- Added `car-modernize/scripts/test_phase7_serial_hil.sh` bench runner with dependency checks/optional auto-install (`AUTO_INSTALL_PYSERIAL=1`), artifact export (`RETROCAR_SERIAL_HIL_LOG_DIR`), and dedicated serial HIL execution.
- Added `test_lighting_ctl_cli.py` integration coverage for live command/set/get CLI path and added process-log artifact capture to `test_lightingd_transport_serial_hil.py`.

Exit Criteria:
- Lighting remains stable under serial errors/reconnects.
- Safety gating is enforced while moving.
- Fail-safe static dim mode on telemetry loss.

## Phase 8: Headlight MCU Bench Prototype (No In-Car Actuation Yet)

Objective: Prove safety logic in isolation before any vehicle coupling.

Scope:
- Implement headlight state machine primarily on MCU.
- Implement `headlightd` policy layer and status API.
- Add bench harness with simulated OEM override, ignition, limit events.

Deliverables:
- `headlight_mcu` firmware with timeouts/interlocks.
- UI page with explicit status and OEM override indicator.
- Fault injection test artifacts.

Progress (2026-02-22):
- Added `car-modernize/mcus/headlight_mcu/firmware.py` with deterministic MCU-style state machine (`DOWN`, `MOVING_UP`, `UP`, `MOVING_DOWN`, `FAULT`, `OEM_OVERRIDE`), move-timeout protection, flash user-initiation guard, ignition-off retract request, and reversal cooldown.
- Reworked `car-modernize/services/headlightd/main.py` to delegate headlight commands to the loopback MCU firmware model and expose expanded health fields (`auto_mode_enabled`, `ignition_on`, `last_command_result`, `last_command_accepted`, etc.).
- Added shared async controller locking in `headlightd` so service-loop ticks and gRPC command/status paths are serialized for deterministic bench behavior.
- Added unit test coverage in `car-modernize/tests/unit/test_headlight_mcu_firmware.py` for core safety paths (timeout, OEM override precedence, flash guard).
- Added integration fault-injection coverage in `car-modernize/tests/integration/test_headlightd_state_machine.py` for override precedence and simulated stuck-motor timeout (`MOVE_TIMEOUT`).
- Added command CLI `car-modernize/scripts/headlight_ctl.py` and UI bridge model/page (`HeadlightControlModel` + `HeadlightPage.qml`) for explicit bench command/status operation, including OEM override indicator.
- Extended diagnostics UI with structured headlight state cards (`state`, `oem_override_active`, `fault_active`, `last_command_result`, ignition/retract status).
- Added dedicated headlight HIL runner `car-modernize/scripts/test_phase8_headlight_hil.sh` with JUnit/log artifact output and integrated headlight command/health checks into `scripts/smoke_services_local.sh`.
- Added integration test `test_headlight_ctl_cli.py` for live CLI command/status flow.
- Updated phase docs/readmes and default bench config values for the new headlight state-machine parameters in `deploy/scripts/install_default_configs.sh`.

Exit Criteria:
- Timeout, stall, and override cases land in safe state deterministically.
- Manual OEM override path always wins.
- Documented sign-off that in-car work is still blocked pending wiring validation.

## Phase 9: Telemetry Tier 2 Analog Front-End

Objective: Add conditioned analog taps safely (tach/coolant/fuel/voltage as applicable).

Scope:
- Implement MCU analog/tach capture with protection/isolation.
- Add calibration wizard flows in UI.
- Add plausibility and sensor fault logic.

Deliverables:
- Calibration mapping persistence.
- Enhanced telemetry fields and confidence handling.
- Analog hardware validation report.

Progress (2026-02-22):
- Added `car-modernize/services/telemetryd/sources/analog.py` with scalar + multi-point calibration mapping (`AnalogCalibrationProfile`), atomic save/load support, and simulated analog frame generation for bench development.
- Added calibration operator CLI `car-modernize/scripts/analog_calibration_ctl.py` (`get`, `set-scalar`, `set-points`) and documented schema/usage in `car-modernize/docs/telemetry-analog-calibration.md`.
- Implemented Tier 2 plausibility/fault rules in `telemetryd` including `LOW_VOLTAGE`, `OVERHEAT`, `TACH_SIGNAL_LOST`, and fuel jump clamping (`FUEL_SENSOR_JUMP_CLAMPED`) with alert queueing + cooldown controls.
- Surfaced analog telemetry/health in UI (`HomePage.qml`, `DiagnosticsPage.qml`, `TelemetrySnapshotModel`) and enriched telemetry health details for calibration path + analog enable state.
- Added/updated validation assets: `tests/unit/test_telemetry_alert_rules.py`, `tests/unit/test_analog_calibration_ctl.py`, and `scripts/test_phase9_analog_hil.sh` (passing).

Exit Criteria:
- Calibrated values stable and plausible across test scenarios.
- Faults are detected and surfaced clearly.
- No adverse interaction with OEM gauges/systems observed on bench.

## Phase 10: Telemetry Tier 3 OBD/Aftermarket ECU

Objective: Integrate best-effort ECU/OBD feed and arbitration.

Scope:
- Implement OBD/ECU adapter module with reconnect/backoff.
- Prioritize PIDs and merge with existing telemetry sources.
- Expose diagnostics for PID freshness and latency.

Deliverables:
- OBD/ECU plugin(s) with robust timeout handling.
- UI diagnostics panel for live PIDs.
- Source-priority policy implementation.

Progress (2026-02-22):
- Added `car-modernize/services/telemetryd/sources/obd.py` ELM327 serial backend (`Elm327ObdSource`) with AT init handshake, PID polling, link-state health, reconnect backoff, and stale-data confidence decay.
- Kept `SimulatedObdSource` for bench/offline development and added unified source diagnostics reporting (`SourceManager.diagnostics_summary`).
- Updated telemetry source configuration to support `obd_backend` modes (`disabled`, `simulated`, `elm327_serial`) plus serial tuning keys (`obd_serial_device`, baud, timeout, backoff, PID max age).
- Implemented confidence-gated OBD arbitration in snapshot mapping (`OBD_OVERRIDE_MIN_CONFIDENCE`) and surfaced OBD diagnostics in telemetry JSON (`obd` block), health details, and diagnostics UI rows.
- Added OBD unit/integration coverage: `tests/unit/test_obd_source.py`, `tests/integration/test_telemetry_obd_scaffold.py`, and passing Phase 10 runner `scripts/test_phase10_obd_hil.sh`.

Exit Criteria:
- OBD disconnect/reconnect does not destabilize system.
- Arbitration rules consistently applied and observable.
- ECU connectivity and latency indicators are accurate.

## Phase 11: Security Hardening, Updates, and Reliability

Objective: Make system production-safe for long-term automotive use.

Scope:
- Apply per-service `systemd` sandboxing and AppArmor profiles.
- Implement signed update bundles and rollback policy.
- Add watchdog heartbeat (software and optional MCU-assisted).
- Finalize clean shutdown and brownout handling.

Deliverables:
- Hardened service unit files.
- Update verifier and rollback scripts.
- Security checklist and threat model evidence.

Progress (2026-02-22):
- Added signed update tooling under `car-modernize/deploy/scripts/`:
  - `create_update_bundle.sh`: produces versioned tar bundle + signed manifest.
  - `verify_update_bundle.sh`: verifies manifest signature and bundle hash before rollout.
- Added signed apply/rollback lifecycle tooling:
  - `apply_update_bundle.sh`: verify + stage + backup + apply with pending-validation state.
  - `mark_update_good.sh`: confirm current release as last-known-good.
  - `rollback_last_update.sh`: restore previous backup and update state metadata.
  - `check_update_health.sh`: pending-update service health gate with rollback trigger.
- Added update health automation units:
  - `deploy/systemd/retrocar-update-healthcheck.service`
  - `deploy/systemd/retrocar-update-healthcheck.timer`
- Added hardening verification tool `deploy/scripts/check_systemd_hardening.sh` (directive + write-path allowlist checks; optional `systemd-analyze security` report capture).
- Added integration coverage:
  - `tests/integration/test_update_bundle_signing.py`
  - `tests/integration/test_update_apply_rollback.py`
  - `tests/integration/test_update_health_and_hardening.py`
- Added Phase 11 local gates:
  - `scripts/test_phase11_update_signing.sh`
  - `scripts/test_phase11_hardening_local.sh`
- Added security evidence checklist at `docs/security-phase11-checklist.md`.

Exit Criteria:
- Services run least-privilege with verified restrictions.
- Bad update rollback is demonstrably functional.
- Brownout/power-cut resilience tests pass defined threshold.

## Phase 12: System Validation (Bench + In-Car Staged Rollout)

Objective: Validate end-to-end behavior under realistic fault and driving conditions.

Scope:
- Bench HIL campaign (power dips, disconnects, stale sensors, MCU faults).
- In-car rollout sequence: read-only telemetry -> lighting -> headlight control last.
- Collect logs and produce acceptance report.

Deliverables:
- Validation report with pass/fail by scenario.
- Known issues list with severity and mitigations.
- Production readiness recommendation.

Progress (2026-02-22):
- Added staged validation plan `car-modernize/docs/phase12-validation-matrix.md` covering Stage 0 (local), Stage 1 (Jetson bench), Stage 2 (read-only in-car), and Stage 3 (controlled feature rollout).
- Added aggregate local preflight gate `car-modernize/scripts/test_phase12_local_gate.sh` chaining Phase 9/10/11 suites plus smoke checks; passing artifacts captured at `/tmp/retrocar-phase12-local-gate-latest`.
- Updated install/runbook docs so Jetson bring-up includes Phase 11/12 validation gate paths and update rollback drills.

Progress (2026-06-03):
- Installed and ran the RetroCAR backend stack on Jetson host `nanorob` in headless bench mode. `retrocar-uicore.service` was disabled because no `/opt/retrocar/bin/uicore` binary/display target was installed.
- Verified stack boot with six backend services active (`diagd`, `telemetryd`, `storaged`, `lightingd`, `headlightd`, `voiced`) and runtime snapshots under `/run/retrocar/`.
- Captured systemd hardening evidence with `check_systemd_hardening.sh --run-systemd-analyze`; reported `ok=true` for RetroCAR service units.
- Created and applied a signed update bundle, confirmed all backend services healthy, and marked version `0.1.0-jetson-good-20260602145743` as last-known-good.
- Applied an intentionally broken signed update (`0.1.0-jetson-bad-20260602150011`), verified update healthcheck detected `telemetryd` failure, and confirmed rollback restored last-known-good with all backend services active.
- Completed a 30-minute backend soak. Final sample showed all six backend services active, 0B swap use, and stable memory; the stack was still healthy during an extended overnight observation.
- Evidence archives were created on the Jetson as `/home/rob/retrocar-phase12-stage1-evidence.tar.gz` and `/home/rob/retrocar-phase12-stage1-soak-evidence.tar.gz` and copied to the operator Mac desktop for preservation.

Known Stage 1 gaps:
- Display/kiosk validation is pending. Build/install `uicore` for the selected HDMI/USB display and re-enable `retrocar-uicore.service`.
- Tier 2 analog and Tier 3 OBD inputs remained disabled/simulated during this backend bench. Vehicle-specific wiring and signal validation are still required before Stage 2/3.

Exit Criteria:
- Safety-critical scenarios pass.
- In-car phase progression completed without unresolved critical defects.
- OEM override accessibility and behavior proven in-car.

## Phase 13: Optional Feature Pack Rollout

Objective: Add secondary features without destabilizing core safety/telemetry stack.

Candidate features:
- Dashcam with event capture ring buffer.
- Reverse camera auto-switch + overlay.
- Maintenance reminders and driver alerts expansion.
- Offline navigation.
- Local hotspot mode.
- Bluetooth phone/audio integration.
- Valet mode/tamper logs.
- Track mode exports and overlays.

Exit Criteria:
- Each feature has isolated acceptance tests.
- Security/privacy defaults remain intact.
- No regression in startup time, thermal limits, or core service reliability.

## Non-Negotiable Validation Before Tier 2/3 or Headlight Actuation 

1. Verify exact vehicle wiring diagrams and safe tap points from service documentation.
2. Verify tach signal type and voltage characteristics with instruments.
3. Verify ECU/OBD protocol compatibility and adapter behavior.
4. Validate grounding and EMI behavior in this specific vehicle.
5. Validate dash thermal and mounting constraints.

## Testing Strategy by Layer

1. Unit: service logic, protobuf contracts, parsers, state machines.
2. Integration: gRPC UDS connectivity, DB writes, UI subscriptions, service restart behavior.
3. HIL: MCU serial fuzzing, sensor simulation, ignition/power events, fault injection.
4. In-car staged: read-only first, then non-safety actuation, then safety-critical only after sign-off.

## Risk Register (Live)

| Risk | Severity | Status | Mitigation |
|---|---|---|---|
| Jetson Nano software base (Ubuntu 18.04 lineage) is aging | High | Open | Harden aggressively, minimize exposed surface, pin updates, consider platform migration path |
| Qt6 availability/performance on Jetson Nano may be constrained | Medium | Open | Validate Qt6 packaging early; keep Qt5 fallback decision documented if needed |
| Jetson bench backend passed with `uicore` intentionally disabled | Medium | Open | Select display target, build `/opt/retrocar/bin/uicore`, re-enable `retrocar-uicore.service`, and capture UI/kiosk evidence before read-only in-car rollout |
| Strict service hardening may block required device access on first boot | Medium | Open | Use per-service drop-ins and capture required device access in evidence before in-car use |
| Wake word package staleness (`openwakeword`) | Medium | Open | Re-checked via Tavily on 2026-02-22; keep optional and evaluate alternatives before lock-in |
| VAD candidate licensing (`silero-vad` CC BY-NC 4.0) may conflict with commercial use | High | Open | Perform licensing review before adoption; keep fallback VAD plan |
| In-car noise/EMI affects sensor reliability | High | Open | Isolated front-end design, filtering, bench HIL before in-car |
| Automated update health rollback could trigger on transient service startup delays | Medium | Open | Tune timer cadence and service failure thresholds on Jetson bench; require evidence from repeated restart drills before production enablement |
| Lighting driving-state gate currently depends on telemetry snapshot freshness | Medium | Open | Add direct telemetry subscription/heartbeat checks in Phase 7 transport integration and keep telemetry-loss fail-safe enabled |
| Serial backend dependency (`pyserial`) is mature but old/stable line | Medium | Open | Keep backend optional, include loopback fallback for dev/bench, and validate device permissions/behavior on Jetson images |
| Serial HIL integration tests require `pyserial` availability and are skipped otherwise | Medium | Mitigated (Partial) | Added `scripts/test_phase7_serial_hil.sh` with dependency check + optional auto-install (`AUTO_INSTALL_PYSERIAL=1`) and artifact capture; still require bench profile to run consistently |
| Update signing key compromise or poor key custody could invalidate trust model | Critical | Open | Keep private signing keys off-device, use dedicated CI secret store/HSM where possible, rotate keys, and enforce manifest signature verification before installs |
| UI lighting command bridge depends on Python/script path environment | Medium | Open | Ship defaults in `/etc/retrocar/uicore.env`, validate on Jetson image, and add diagnostics surfacing for script/socket errors |
| UI headlight command bridge depends on Python/script path environment | Medium | Open | Ship defaults in `/etc/retrocar/uicore.env`, keep `headlight_ctl.py` in deployed bundle, and validate in Jetson bench install checklist |
| Headlight actuation safety/legal ambiguity | Critical | Open | Bench-first safety MCU, OEM override hard switch, conservative defaults |
| Tier 2 analog telemetry currently simulated and may diverge from vehicle-specific electrical behavior | High | Open | Bench harness validation with protected analog front-end, calibration wizard, and plausibility/fault checks before in-car coupling |
| Storage wear on flash media | Medium | Open | WAL batching, retention controls, prefer SSD for production |

## Immediate Next Steps

1. Archive Phase 12 Stage 1 backend/headless Jetson evidence under `docs/evidence/jetson/<date>-phase12-validation/` or another durable project evidence store.
2. Select the dashboard display, build/install `/opt/retrocar/bin/uicore`, re-enable `retrocar-uicore.service`, and capture display/kiosk validation evidence on Jetson.
3. Prepare Phase 12 Stage 2 read-only in-car campaign (power/display/telemetry/UI/logging only) before enabling lighting, analog/OBD coupling, or headlight actuation.

## Baseline Source Links (2026-02-22)

- https://developer.nvidia.com/jetpack-sdk-466
- https://developer.nvidia.com/embedded/linux-tegra-r3276
- https://developer.nvidia.com/embedded/jetpack-archive
- https://www.qt.io/blog/qt-6.10.2-released
- https://grpc.io/docs/what-is-grpc/faq/
- https://pypi.org/project/grpcio/
- https://pypi.org/project/protobuf/
- https://sqlite.org/
- https://github.com/ggml-org/whisper.cpp
- https://pypi.org/project/piper-tts/
- https://pypi.org/project/openwakeword/
- https://pypi.org/project/vosk/
- https://pypi.org/project/sounddevice/
- https://pypi.org/project/silero-vad/
- https://pypi.org/project/webrtcvad/
- https://pypi.org/project/pyserial/
- https://www.openssl.org/source/
- https://www.freedesktop.org/software/systemd/man/latest/systemd-analyze.html
- https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html
- https://www.npmjs.com/package/@grpc/grpc-js
- https://www.npmjs.com/package/protobufjs
- https://www.npmjs.com/package/serialport
