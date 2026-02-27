# Rollback runbook

## When to rollback
- New deployment correlates with elevated errors/latency.
- Data correctness is at risk.
- A security/privacy regression is suspected.

## Rollback steps (containers)
1. Identify the last known-good image tags for:
   - `office-web`
   - `office-api`
   - `office-worker`
2. Roll back services in this order:
   - `web` first (stop new bad traffic patterns)
   - `api`
   - `worker`
3. Validate:
   - `/healthz` on API
   - login flow works
   - publish viewer renders expected snapshot
   - asynq jobs progress

## Migration safety
If a migration ran during the bad deploy:
- Prefer a forward-fix migration rather than down-migrating in production.
- If a down migration is required, document and rehearse it in staging first.

## After rollback
- Keep the bad build artifacts for analysis.
- Add CI guards/tests for the regression class.

