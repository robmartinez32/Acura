# Phase 0 Sign-off Checklist

Use this to close the Phase 0 gate. Link evidence and approvals back into Acura.md.

## Owner roster (fill in)
- Program lead:
- Safety lead:
- Firmware lead:
- Jetson owner:
- UI lead:
- Hardware lead:
- QA lead:
- Ops/Support lead:

## Sign-off steps
- Review RACI/approvals, hazard log, fault tree, and test matrix with named owners; record approvals (names and date).
- Confirm safety PR checklist is enforced for impacted areas (MCU, power, IPC, Show Mode, Jetson shutdown, harness).
- Confirm test evidence storage path is agreed (docs/runbooks/test-evidence-map.md) and at least one example run directory is created.
- Document rollback and release branching expectations (who tags, who cuts release branches).
- Record any open risks or follow-up tasks with owners and target dates.
- Update Acura.md: status, Next step date, and running log with sign-off outcome and links.

## Example follow-up actions (adjust to actual owners/dates)
- Evidence runs uploaded (power/mcu/harness/jetson/ipc/ui/ops) - Owners per matrix - Due: 2026-01-20
- Safety PR checklist enforced in repos - Safety owner - Due: 2026-01-15
- Safety backup added to release approvals list - Program owner - Due: 2026-01-15

## Template to paste into Acura.md running log
- 2026-01-__ (Phase 0 sign-off): RACI/hazard log/fault tree/test matrix approved by <names>. Evidence example at `docs/evidence/...`. Outstanding risks: <short list with owners/dates>. Next step: <next dated action>.
