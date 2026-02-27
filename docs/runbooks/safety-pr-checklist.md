# Safety-Touching PR Checklist

Use this checklist for any change that can affect safety-critical behavior (MCU firmware, power path, IPC contracts, Show Mode gating, hardware harness, Jetson shutdown path).

- Scope clearly states the safety-critical surfaces touched and why the change is needed.
- Hazard log updated with new hazards, changed mitigations, or test status; link to evidence or note "no change" with rationale.
- Test matrix rows impacted are updated with planned/actual coverage; attach bench/HIL logs or screenshots where applicable.
- Approvals: safety owner + accountable owner sign off; include reviewer names in the PR description.
- Rollback plan documented (firmware version, Jetson image/tag, how to revert config flags).
- Contracts stable: protobuf/schema changes versioned and noted in release notes; backward-compatibility impact called out.
- Logs/telemetry: ensure faults and safety events are logged and exported; add new log fields if the change introduces new states.
- Configuration changes: defaults remain safe (fail-closed). Feature flags documented with safe defaults and scope of enablement.
- Bench/vehicle validation steps listed when applicable (e.g., IGN cycle, power cut, stall/overcurrent, Show Mode lockouts).
- Post-merge owner for follow-up tests named, with target date.

> Tip: copy `docs/runbooks/safety-pr-template.md` into PR descriptions to keep reviewers aligned.
