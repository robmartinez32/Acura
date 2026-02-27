# SLOs (draft)

These targets are intended for staging/production. Local dev is for functional validation only.

## Availability
- **API availability:** 99.9% monthly (all `/v1/*` read + write paths).
- **Web availability:** 99.9% monthly (core pages + BFF auth/session routes).

## Latency
- **People search:** p95 < 150ms (steady 5k people dataset).
- **API general:** p95 < 500ms (span-derived baseline; tighten per endpoint once explicit metrics exist).

## Errors
- **API error rate:** < 1% over 5 minutes (exclude expected 4xx like auth failures).
- **Auth failures:** alert on spikes in failed callbacks/token exchange (TBD once explicit metrics added).

## Queue/worker health
- **AI throughput:** no sustained stall (alert if `ai.detect_map_objects` spans drop to ~0 for 30m during expected operating hours).
- **Backlog:** alert on queue depth growth (TBD once explicit asynq metrics are exported).

## Mapping to current alerts (dev)
The local `o11y` profile provides starter alerts in `infra/o11y/alerts.yml`:
- `OfficeHighErrorRate` (error ratio)
- `OfficeHighP95Latency` (p95 span duration baseline)
- `OfficeWorkerAIDetectStalled` (AI processing stall)
- `OTelCollectorSpanExportFailures` (collector export failures)

## Next improvements
- Add explicit metrics (route-level latency, queue depth, publish ops, uploads) to support tighter SLOs.
- Add alert routing policies (Slack/email/PagerDuty) in Alertmanager for staging/prod.
