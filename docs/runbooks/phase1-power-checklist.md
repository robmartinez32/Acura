# Phase 1 Power/IGN Checklist

Use this checklist to drive Phase 1 to completion. Attach evidence in `docs/evidence/power/` and link in Acura.md.

- Requirements captured: hold-up target (15-30s), IGN sense path, shutdown handshake (MCU -> Jetson -> power cut).
- Component selection: fuses/RPP/TVS/LC, buck/boost rails, hold-up caps + timer; derating and thermal checks recorded.
- Schematic review: protection elements placed; IGN sense filtering; relay/PSU enable wiring; reference design notes captured.
- Calculation sheet: hold-up math (load current, voltage window, capacitance, ESR, discharge profile) with assumptions.
- Bench plan: cold-crank/load-dump simulations defined; instrumentation (scope/ch9 data) listed; pass/fail criteria set.
- Test evidence: hold-up timing, IGN drop logs, shutdown sequence logs, fsck outputs after pull-power; stored under dated run directories.
- Risks/open items tracked with owners/dates; updated in Acura.md running log.
