# Test Evidence Map (where to store results)

Use this layout to keep safety and validation evidence discoverable. Link specific runs from PRs and Acura.md.

**Directory pattern**
- `docs/evidence/<subsystem>/<yyyymmdd>-<test-name>-<version>/`
  - Include raw logs, screenshots, photos, scope captures, CSV exports, fsck outputs, and a short `README.md` summarizing the run (setup, steps, result, issues).
  - Keep filenames descriptive and timestamped where applicable.

**Subsystem locations**
| Subsystem | Path | Examples to store |
| --- | --- | --- |
| Power/ignition board | `docs/evidence/power/` | Cold-crank/load-dump captures, hold-up timing measurements, fsck outputs after pull-power, shutdown sequence logs |
| MCU firmware & protocol | `docs/evidence/mcu/` | Unit/integration test logs, watchdog/fault injection results, protocol fuzz traces, versioned binary hashes |
| Headlight relay/motor harness | `docs/evidence/harness/` | Relay endurance cycles, stall/overcurrent current traces, NC passthrough verification photos/videos |
| Jetson OS & services | `docs/evidence/jetson/` | IGN cycle logs, overlayfs integrity checks, systemd sandboxing verifications, hardening checklist artifacts |
| IPC/gRPC contracts | `docs/evidence/ipc/` | UDS load tests, backpressure metrics, version-skew compatibility results |
| Qt UI/voice gating | `docs/evidence/ui/` | Show Mode gating demos, service dropout simulations, latency measurements, usability notes in low-light conditions |
| Ops/support | `docs/evidence/ops/` | Incident playbooks, alert runbooks dry-runs, backup/restore drills, logging/export validation |

**Linking guidance**
- In PRs: add a bullet under "Evidence" pointing to the specific run directory and key files.
- In Acura.md: when marking tests complete for a phase, link the run directory and note the date/version tested.
- If a test fails, keep the artifacts and add a `known-issues.md` in the run directory with owner and next steps.
- Template: copy `docs/evidence/template-run.md` into each run directory to keep structure consistent.
- Example paths (replace with real data as runs are completed):
  - `docs/evidence/power/20260110-hold-up-baseline/`
  - `docs/evidence/power/20260112-holdup-selection/`
  - `docs/evidence/power/20260112-load-profile/`
  - `docs/evidence/mcu/20260110-firmware-baseline/`
  - `docs/evidence/harness/20260110-harness-baseline/`
  - `docs/evidence/jetson/20260110-jetson-baseline/`
  - `docs/evidence/ipc/20260110-ipc-baseline/`
  - `docs/evidence/ui/20260110-ui-baseline/`
  - `docs/evidence/ops/20260110-ops-baseline/`
