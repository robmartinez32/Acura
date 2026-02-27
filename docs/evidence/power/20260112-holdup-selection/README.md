## Overview
- Subsystem: Power/ignition
- Test name: Hold-up component selection notes
- Date: 2026-01-12
- Version/commit or firmware hash: N/A (design notes)
- Operator(s): Steve, Robin, Rob (review), Tegra (sign-off)
- Objective: Capture chosen hold-up caps/timer and rail parts with derating rationale.

## Summary (draft selections)
- Load assumption: 25-30 W worst case (2.1-2.5 A @ 12 V), Vmin 9 V, Vmax 12 V, hold-up 20 s nominal.
- Proposed supercap: ~20 F, 16 V module (Eaton XVM-16V-15F or larger) with balancing/OV.
- Ideal diode/hot-swap: LTC4359 or TPS2598x; set ILIM to protect supercap inrush and load.
- Timer/supervisor: TLV803 (or RC + comparator) to enforce 15-30 s window.
- Rails: 12 -> 5 V (MPQ4470 candidate), 12 -> 3.3 V (MPQ8620 or LMR33630) with 30% margin.
- Protection: Fuse 15 A ATO (revise after measured load), TVS SMBJ58A, LC filter TBD.
- Derating: 20% energy margin assumed; confirm at measured load.

## Links
- Hold-up calcs: `docs/runbooks/phase1-holdup-calcs.md`
- Parts list: `docs/runbooks/phase1-parts-list.md`

## Follow-ups
- Measure actual load current and refine cap/fuse/RPP/TVS selections (see `docs/evidence/power/20260112-load-profile/`).
- Confirm inrush limiting/precharge and OVP thresholds.
- Record safety/derating review outcome and sign-off (Rob/Tegra).
- Note: defaults in use until real measurements are captured; update summary and parts once measured.
