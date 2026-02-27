# uicore (Qt/QML)

This is the active Qt/QML UI module for RetroCAR.

Current state:

- application shell with Home and Diagnostics pages
- lighting control page wired to live `LightingService` command requests via `scripts/lighting_ctl.py`, including persisted safety-override toggles
- headlight bench page wired to live `HeadlightService` command requests via `scripts/headlight_ctl.py`, including explicit state/fault/OEM-override status
- storage page bound to live storage snapshot model (counts + retention policy + recent alerts/trips)
- diagnostics page bound to live health snapshot model with service gRPC-enriched details (voice runtime + lighting transport + structured headlight + telemetry analog/OBD/alert cards)
- home page bound to live telemetry snapshot model, including analog/engine fields plus OBD link/freshness telemetry
- telemetry/health data currently bridged via JSON snapshots (gRPC UI bindings pending)

Build example:

```bash
cmake -S . -B build
cmake --build build -j
```
