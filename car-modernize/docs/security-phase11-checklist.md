# Phase 11 Security and Reliability Checklist

Status legend:
- `pending`: not implemented
- `implemented`: implemented in code/scripts
- `validated-local`: validated on dev host
- `validated-jetson`: validated on Jetson bench

## System hardening

- [x] (`validated-local`) `systemd` service hardening directives present in deploy unit files.
- [x] (`validated-local`) Unit write-path allowlist checks via `deploy/scripts/check_systemd_hardening.sh`.
- [ ] (`validated-jetson`) Run `systemd-analyze security` reports on installed units and archive outputs.
- [ ] (`validated-jetson`) Verify required runtime device/path access under hardening on Nano.

## Update safety

- [x] (`validated-local`) Signed bundle creation (`create_update_bundle.sh`) and verification (`verify_update_bundle.sh`).
- [x] (`validated-local`) Apply flow with staging + backup + pending-validation state (`apply_update_bundle.sh`).
- [x] (`validated-local`) Mark-good flow (`mark_update_good.sh`).
- [x] (`validated-local`) Rollback flow (`rollback_last_update.sh`).
- [x] (`validated-local`) Pending-update health gate + rollback trigger (`check_update_health.sh` + timer unit).
- [ ] (`validated-jetson`) End-to-end update drill on Nano (apply -> induced failure -> auto-rollback).

## Key management

- [x] (`implemented`) Private signing key is external to runtime scripts (must be provided explicitly).
- [ ] (`validated-jetson`) Operational key custody procedure documented and dry-run exercised.
- [ ] (`validated-jetson`) Public verification key installation path documented and locked down.

## Reliability and power handling

- [x] (`implemented`) Service heartbeat + health snapshot model in place.
- [x] (`implemented`) Periodic pending-update health monitor (`retrocar-update-healthcheck.timer`).
- [ ] (`validated-jetson`) Brownout/restart loop drills executed on Nano with evidence.
- [ ] (`validated-jetson`) Ignition-off clean shutdown behavior validated with bench harness.

## Evidence locations

- Local test artifacts:
  - `/tmp/retrocar-phase11-*`
  - `/tmp/retrocar-phase10-*`
  - `/tmp/retrocar-phase9-*`
- Jetson evidence (recommended):
  - `docs/evidence/jetson/<date>-phase11-security/`
  - Include:
    - `systemctl status` snapshots
    - `journalctl` excerpts
    - `systemd-analyze security` reports
    - update apply/rollback command logs
