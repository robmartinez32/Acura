# RetroCAR Deploy Artifacts

This directory contains deployment-time artifacts for the RetroCAR platform.

## Contents

- `scripts/provision_jetson.sh`: one-time Jetson baseline provisioning (packages, users, hardening defaults).
- `scripts/install_systemd_units.sh`: install/update `systemd` target + unit templates.
- `systemd/`: `systemd` target, service template, and service-specific drop-ins.

## Recommended order on target Jetson

1. Run provisioning:
```bash
sudo ./deploy/scripts/provision_jetson.sh --allow-ssh
```

2. Install units:
```bash
sudo ./deploy/scripts/install_systemd_units.sh --enable
```

3. Start target after binaries/config exist:
```bash
sudo ./deploy/scripts/install_systemd_units.sh --enable --start
```

## Safety notes

- Provisioning defaults to secure settings (firewall deny-inbound, SSH keys-only policy).
- Service units are hardened by default and can block missing device/network capabilities.
- Tune drop-ins per hardware setup before in-car testing.
