# Database migrations runbook

## Local/dev
The API runs migrations on start when `MIGRATE_ON_START=1`.

## Staging/prod principles
- Run migrations as a separate step (job/task) before rolling app instances.
- Ensure migrations are backward-compatible with the previous application version when possible.
- Avoid long locks; prefer additive changes and backfills in batches.

## Safety checks
- Verify migration plan in staging with a production-like dataset.
- Add a “migration dry-run” step in CI/CD (where possible) to catch syntax errors.

## Rollback guidance
- Prefer forward-fix migrations.
- Document explicit down migration steps only when safe and rehearsed.

