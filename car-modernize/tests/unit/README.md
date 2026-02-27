# Unit Tests

Deterministic unit coverage currently includes:

- service runtime and snapshot helpers
- telemetry source/snapshot mapping (GPS/IMU + Phase 9 analog scaffold + calibration parsing)
- OBD source parsing/backoff behavior (ELM327 protocol parsing with fake serial adapter)
- telemetry rule engine checks (fuel jump clamp + low-voltage/overheat/tach-loss alert evaluation)
- calibration tooling checks (`analog_calibration_ctl.py` scalar and point-map persistence)
- storage retention helpers
- voice parser/audio/STT-TTS helpers
- RGB transport protocol framing/CRC and MCU loopback firmware scaffolding
- headlight MCU state machine safety logic (override/flash/timeout behavior)
