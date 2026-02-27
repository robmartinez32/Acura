# Phase 1 Jetson Platform Checklist (RetroCAR)

Use this checklist to execute and verify the Phase 1 platform/safety foundation on actual Jetson hardware.

## Scope

- Jetson baseline provisioning and hardening
- Service account model
- Hardened `systemd` templates and target wiring
- Evidence capture under `docs/evidence/jetson/`

## Preconditions

- Jetson Nano is flashed and bootable.
- You can run commands as `root` (or with `sudo`).
- Repo is present on target.
- If provisioning over remote SSH, pass `--allow-ssh` so the script does not disable SSH service.

## Execution

1. Verify Jetson baseline:
```bash
head -n 1 /etc/nv_tegra_release
```

2. Provision host:
```bash
sudo ./deploy/scripts/provision_jetson.sh --allow-ssh
```

3. Install `systemd` units:
```bash
sudo ./deploy/scripts/install_systemd_units.sh --enable
```

4. Start target after service binaries/config exist:
```bash
sudo ./deploy/scripts/install_systemd_units.sh --enable --start
```

## Verification checklist

- [ ] `ufw status verbose` shows default deny inbound and expected allow rules.
- [ ] SSH policy file exists: `/etc/ssh/sshd_config.d/90-retrocar.conf`.
- [ ] AppArmor service is active: `systemctl status apparmor.service`.
- [ ] Service users exist: `getent passwd retrocar-telemetryd` (repeat for all services).
- [ ] `retrocar.target` is enabled: `systemctl is-enabled retrocar.target`.
- [ ] Unit hardening present: `systemctl cat retrocar@.service`.
- [ ] No unexpected write access outside `/var/lib/retrocar`, `/var/log/retrocar`, `/run/retrocar`.

## Evidence capture

- Create a dated run directory: `docs/evidence/jetson/<yyyymmdd>-phase1-platform/`.
- Include:
  - command transcript/output snapshots
  - `systemctl status` outputs
  - firewall status output
  - notes on any drop-in adjustments required for hardware

## Exit criteria mapping to RetroCAR Phase 1

- Reboot reliability confirmed (record at least one reboot cycle with services enabled).
- Hardened service scaffold installed and status documented.
- Initial shutdown path artifacts captured for later IGN simulation work.
