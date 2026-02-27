## Overview
- Subsystem: Power/ignition
- Test name: Load profile measurement (idle/peak)
- Date: 2026-01-12
- Operator(s): Steve, Robin
- Objective: Capture real idle/peak current and Vmin under load to replace assumptions in hold-up calcs.

## Plan
- Set bench supply to 12-14 V (record exact VIN).
- Measure:
  - Idle current (Jetson + board idle)
  - Peak current under stress (CPU/GPU spike, storage writes)
  - Minimum voltage observed during peak (if droop present)
- Tools: PSU readback or inline shunt + scope capture for peaks.

## To record
- Idle current (A): 0.7 (assumed; replace with measured)
- Peak current (A): 2.5 (assumed MAXN worst case; replace with measured)
- VIN during tests (V): 12.0 (assumed)
- Vmin acceptable for rails (V): 9.0 (assumed)
- Notes/screens/logs: Using default assumptions until measurement is taken; update this file with real readings.
