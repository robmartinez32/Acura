# Safety-Touching PR Template (snippet)

Copy this into the PR description when a change touches safety surfaces (MCU, power path, IPC contracts, Show Mode gating, Jetson shutdown, hardware harness).

- [ ] Scope: describe safety-critical surfaces touched and why.
- [ ] Hazard log updated (or "no change" with rationale); link entry/evidence.
- [ ] Test matrix rows updated; evidence directory linked.
- [ ] Approvals: safety owner + accountable owner tagged.
- [ ] Rollback plan documented (firmware/image/tag/flags).
- [ ] Contracts versioned/backward-compat assessed; notes added.
- [ ] Logging/telemetry updated for new faults/states.
- [ ] Config defaults remain safe; flags documented.
- [ ] Validation steps listed (bench/vehicle/IGN/stall/etc.).
- [ ] Post-merge owner + target date for follow-up tests named.
