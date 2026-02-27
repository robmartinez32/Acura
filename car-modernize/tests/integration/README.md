# Integration Tests

Current coverage:

- `test_health_uds.py`: `diagd` `GetHealth` over UDS.
- `test_service_health_endpoints.py`: non-`diagd` service health sockets.
- `test_storage_ingest.py`: end-to-end `telemetryd` stream ingestion into `storaged` SQLite WAL.
- `test_storage_trip_service.py`: `storaged` `TripService` start/stop/list persistence lifecycle.
- `test_storage_alert_ingest.py`: end-to-end `telemetryd` alert stream ingestion into `storaged`.
- `test_storage_snapshot_export.py`: verifies `storaged` JSON diagnostics snapshot export.
- `test_diagd_bundle_export.py`: verifies `diagd` diagnostic bundle export request/result flow with redaction defaults.
- `test_voiced_intent_request.py`: verifies `voiced` request/result intent dispatch flow using utterance parsing.
- `test_voiced_dispatch_lighting.py`: verifies `voiced` gRPC dispatch for `lighting.set` updates `lightingd` state.
- `test_voiced_ptt_request.py`: verifies `voiced` push-to-talk request flow (WAV + speech gate) dispatches intents when speech is detected and rejects when mic is muted.
- `test_lightingd_safety_integration.py`: verifies `lightingd` blocks unsafe lighting modes while moving and reports safety override details.
- `test_lightingd_transport_loopback.py`: verifies `lightingd` loopback RGB transport path updates transport health details after command dispatch.
- `test_lightingd_transport_serial_hil.py`: pseudo-TTY serial HIL test for `lightingd` backoff/reconnect behavior with MCU loopback bridge.
- `test_lighting_ctl_cli.py`: verifies `scripts/lighting_ctl.py` can set/get live `LightingService` state over UDS.
- `test_headlight_ctl_cli.py`: verifies `scripts/headlight_ctl.py` can command/query live `HeadlightService` state over UDS.
- `test_headlightd_state_machine.py`: verifies headlight loopback MCU state transitions, OEM override precedence, and move-timeout fault behavior.
- `test_telemetry_analog_scaffold.py`: verifies telemetry analog scaffold emits RPM/coolant/fuel/battery fields and analog source enum when enabled.
- `test_telemetry_obd_scaffold.py`: verifies OBD source exposure/arbitration, OBD health detail surfacing, and telemetry alert-stream rule output.
- `test_update_bundle_signing.py`: verifies signed update bundle generation/verification scripts and tamper detection.
- `test_update_apply_rollback.py`: verifies apply -> mark-good -> rollback flow with signed bundles and state tracking.
- `test_update_health_and_hardening.py`: verifies pending-update health gate rollback behavior and systemd hardening checker pass/fail detection.
- `test_diagd_health_enrichment.py`: verifies `diagd` enriches snapshot details with service gRPC health payloads (including lighting transport fields).
- `test_proto_codegen.py`: generated Python protobuf/gRPC stubs exist.
- `test_proto_contract.py`: core proto health service contract is present.
