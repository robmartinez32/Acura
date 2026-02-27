# RetroCAR systemd Layout

## Files

- `retrocar.target`: starts/stops all RetroCAR services as a unit.
- `retrocar@.service`: hardened service template for each daemon instance.
- `dropins/`: service-specific overrides where hardware/network access is required.

## Service instances

- `retrocar@diagd.service`
- `retrocar@telemetryd.service`
- `retrocar@storaged.service`
- `retrocar@lightingd.service`
- `retrocar@headlightd.service`
- `retrocar@voiced.service`
- `retrocar@uicore.service`

## Installation

Use:
```bash
sudo ./deploy/scripts/install_systemd_units.sh --enable
```

Then verify:
```bash
systemctl status retrocar.target
systemctl status retrocar@telemetryd.service
```

## Notes

- Base template blocks most host access by default.
- Hardware-facing services get explicit drop-ins that relax only what is needed.
- Update drop-ins when actual `/dev` usage is finalized during bench bring-up.
