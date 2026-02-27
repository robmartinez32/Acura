# IPC Versioning Policy (Draft)

## Scope

This policy governs protobuf/gRPC contracts between RetroCAR services over Unix Domain Sockets.

## Rules

1. Package versioning uses `retrocar.v<major>` namespace.
2. Existing field numbers are never reused.
3. Removing fields requires deprecation window and release notes.
4. New fields must be optional-by-default from receiver perspective.
5. Unknown enum values must map to safe behavior.
6. Service method removals require one major version bump.

## Compatibility requirements

- New producer + old consumer: must not crash.
- Old producer + new consumer: must behave safely with defaults.
- Cross-service skew tests are required before release tags.

## Change process

1. Update `proto/vehicle.proto`.
2. Regenerate stubs.
3. Run `scripts/test_phase2_local.sh` (or at minimum proto + integration tests).
4. Document migration in release notes.
