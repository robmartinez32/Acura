# systemd assets

Phase 3 code-first units:

- `retrocar-stack.target`: top-level target for service orchestration.
- `retrocar-diagd.service`: diagnostics daemon (health snapshot producer).
- `retrocar-python@.service`: template for Python daemons (`telemetryd`, `storaged`, `lightingd`, `headlightd`, `voiced`).
- `retrocar-uicore.service`: Qt UI process.
- `retrocar-update-healthcheck.service`: oneshot pending-update health gate (rollback trigger on failed services).
- `retrocar-update-healthcheck.timer`: periodic runner for update health checks while pending validation.

Install helper:

- `../scripts/install_systemd_units.sh`

Notes:

- Unit paths assume deployed layout under `/opt/retrocar`.
- Hardware/display validation is still pending on Jetson bench hardware.
