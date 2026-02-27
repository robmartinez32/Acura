# Deploy (Monorepo-local)

This directory contains monorepo-local deployment assets used during code-first phases.

Current contents:

- `systemd/`: Phase 3 stack target and service units.
- `scripts/install_systemd_units.sh`: unit installer for Jetson/Linux hosts.
- `scripts/install_default_configs.sh`: non-destructive default config installer (`/etc/retrocar`).
- `JETSON_TEST_INSTALL.md`: bench test deployment and verification runbook.
- `security/`: hardening notes placeholder (expanded in later phases).

Root-level deployment assets remain the host-wide baseline and can coexist with these
monorepo-specific units.
