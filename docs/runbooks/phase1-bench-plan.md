# Phase 1 Bench Test Plan (Power/IGN)

Outline the tests for hold-up, IGN drop, and power fault simulations.

- Tests: cold-crank, load-dump, hold-up timing, IGN drop with shutdown handshake, fsck after pull-power.
- Instrumentation: scope channels, current probes, logging setup, power source details.
- Pass/fail criteria: timing windows, voltage thresholds, shutdown ordering, fs integrity.
- Sequence/steps: list step-by-step for each test case.
- Data capture: where logs/screens/measurements will be stored under `docs/evidence/power/` (use dated run dirs).
- Risks/notes: expected failure modes, safety precautions; confirm inrush limiting for supercap charge.
