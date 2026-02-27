# Telemetry Analog Calibration Schema (Phase 9 Scaffold)

This document defines the current JSON calibration schema used by
`telemetryd` simulated analog front-end scaffolding.

Path defaults:

- `/etc/retrocar/telemetry_analog_calibration.json` (installed by default config script)

Schema:

```json
{
  "rpm_scale": 1.0,
  "rpm_offset": 0.0,
  "coolant_scale": 1.0,
  "coolant_offset_c": 0.0,
  "fuel_scale": 1.0,
  "fuel_offset_pct": 0.0,
  "battery_scale": 1.0,
  "battery_offset_v": 0.0,
  "rpm_points": [],
  "coolant_points": [],
  "fuel_points": [],
  "battery_points": []
}
```

Notes:

- Values are applied as `calibrated = raw * scale + offset`.
- If `*_points` is provided, piecewise interpolation is used for that channel
  and scalar scale/offset is ignored for that channel.
- Out-of-range outputs are clamped in source logic with reduced confidence.
- This schema is bench-first and intended to evolve into a UI calibration wizard
  during Tier 2 analog front-end implementation.

CLI helper:

```bash
cd car-modernize
./scripts/analog_calibration_ctl.py --path /etc/retrocar/telemetry_analog_calibration.json get
./scripts/analog_calibration_ctl.py --path /etc/retrocar/telemetry_analog_calibration.json set-scalar --key rpm_scale --value 1.03
./scripts/analog_calibration_ctl.py --path /etc/retrocar/telemetry_analog_calibration.json set-points --channel fuel --points "0:0,512:52,1023:100"
```
