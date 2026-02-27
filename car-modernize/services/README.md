# RetroCAR Services

Each service currently provides a production-shaped process runtime with:

- per-service config path
- structured logging
- signal-based graceful shutdown
- heartbeat file for external watchdogs

Current implementation status:

- `diagd`: `HealthService` over UDS + heartbeat snapshot publisher + gRPC health-detail enrichment + diagnostic bundle exporter (request/result JSON with redaction defaults).
- `telemetryd`: simulated GPS/IMU sources, optional simulated analog front-end source (with scalar + point-map calibration profile loading), OBD backends (`simulated` and optional `elm327_serial` with reconnect/backoff), confidence-aware source arbitration, Tier 2 plausibility/fuel-clamp alert rules, and `TelemetryService`/`HealthService` over UDS.
- `storaged`: telemetry and alert stream ingestion, SQLite WAL writes, schema-versioned DB init, `TripService`, retention pruning, and storage diagnostics snapshot export.
- `lightingd`: `LightingService` + `HealthService` over UDS with in-memory mode/brightness state, moving-state safety gating, and RGB transport scaffold (`disabled`/`loopback`/`serial`) with framed protocol + reconnect/backoff health reporting (including timeout-driven retry scheduling).
- `headlightd`: `HeadlightService` + `HealthService` over UDS backed by a bench MCU state machine loopback (UP/DOWN motion states, OEM override, flash safety guard, and move-timeout fault path).
- `voiced`: health-capable runtime + request/result JSON intent dispatch loop with rule-based utterance parsing, allowlisted intent validation, gRPC dispatch to service sockets, push-to-talk WAV speech gating, STT/TTS backend adapters (`mock`, `command`, `piper` for TTS), and runtime mic/privacy/cloud policy enforcement.
