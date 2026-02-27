# Incident response runbook

## Scope
Applies to production incidents for:
- `web` (Next.js + BFF routes)
- `api` (Go HTTP API)
- `worker` (asynq worker)
- dependencies (Postgres, Redis, object storage, o11y)

## First 5 minutes
1. Confirm impact and blast radius:
   - What’s broken? (login, search, kiosk, publish, uploads, AI jobs)
   - Which tenant(s) and which environment(s)?
2. Check current deploy state:
   - most recent deployment time / version
3. Check telemetry quickly:
   - Grafana RED dashboard (errors + latency)
   - Alertmanager firing alerts (if configured)
4. Decide: rollback vs mitigate vs investigate.

## Triage checklist
- **Auth**: spikes in 401/403, OIDC callback errors, session cookie issues.
- **API**: p95 latency regression, elevated 5xx, increased DB query time.
- **DB**: connection saturation, lock contention, slow queries.
- **Redis**: rate limiting failures, asynq queue backlog.
- **S3**: upload failures, presign errors.
- **Worker**: queue depth rising, job failures, provider timeout.

## Mitigation actions
Pick the smallest change that reduces user impact:
- Roll back last deploy.
- Disable kiosk (`KIOSK_MODE_ENABLED=0`) if privacy issue suspected.
- Disable AI apply/queue endpoints temporarily (feature flag / route block).
- Rate-limit more aggressively at edge/WAF if abuse suspected.
- Scale out `api`/`worker` if CPU bound and safe.

## Communication
- Post initial update (impact + mitigation ETA) within 15 minutes.
- Provide user-facing guidance if kiosk/public display is affected.

## Post-incident
- Write a short incident report: what happened, detection, timeline, fixes, follow-ups.
- Add/adjust alerts and runbooks.

