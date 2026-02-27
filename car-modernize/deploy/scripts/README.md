# deploy scripts

- `install_systemd_units.sh`: installs Phase 3 systemd assets into `/etc/systemd/system`.
- `install_default_configs.sh`: installs non-destructive default JSON configs into `/etc/retrocar`.
- `create_update_bundle.sh`: creates a signed update bundle (`tar.gz` + manifest + signature).
- `verify_update_bundle.sh`: verifies signed manifest and bundle hash before rollout.
- `apply_update_bundle.sh`: verifies, stages, backs up current deploy root, and applies a signed bundle.
- `rollback_last_update.sh`: restores the previous backup and updates state metadata.
- `mark_update_good.sh`: marks the currently running update as validated and prunes old backups.
- `check_update_health.sh`: checks core service health for pending updates and auto-rolls back on failure.
- `check_systemd_hardening.sh`: verifies unit hardening directives and optional `systemd-analyze security` reports.

Usage:

```bash
sudo ./deploy/scripts/install_systemd_units.sh --enable
sudo ./deploy/scripts/install_default_configs.sh

# create/update bundle signing
./deploy/scripts/create_update_bundle.sh \
  --source-dir /opt/retrocar \
  --output-dir ./dist/updates \
  --version 0.1.0 \
  --private-key ./keys/update_private.pem

./deploy/scripts/verify_update_bundle.sh \
  --bundle ./dist/updates/retrocar-0.1.0.tar.gz \
  --manifest ./dist/updates/retrocar-0.1.0.manifest.json \
  --signature ./dist/updates/retrocar-0.1.0.manifest.sig \
  --public-key ./keys/update_public.pem

# apply + rollback workflow
sudo ./deploy/scripts/apply_update_bundle.sh \
  --bundle ./dist/updates/retrocar-0.1.0.tar.gz \
  --manifest ./dist/updates/retrocar-0.1.0.manifest.json \
  --signature ./dist/updates/retrocar-0.1.0.manifest.sig \
  --public-key ./keys/update_public.pem \
  --restart-target retrocar-stack.target

sudo ./deploy/scripts/check_update_health.sh --state-dir /var/lib/retrocar/update --target-root /opt/retrocar
sudo ./deploy/scripts/mark_update_good.sh --state-dir /var/lib/retrocar/update --expect-version 0.1.0

# optional hardening check
./deploy/scripts/check_systemd_hardening.sh --unit-dir ./deploy/systemd
```
