# Metrics strategy (decision doc)

## Current state (dev)
Local observability uses:
- traces to Tempo (OTLP)
- span-derived RED metrics to Prometheus (collector `spanmetrics`)
- Grafana dashboards + local alert rules

This is intentionally lightweight and requires minimal manual instrumentation.

In addition, the Go services can now export OTLP metrics to the collector when `OTEL_EXPORTER_OTLP_ENDPOINT` is set (same env var as tracing). The first explicit business metrics are emitted from the worker for AI job throughput and latency.

## Production options
### Option A: traces-only + spanmetrics for RED (lowest effort)
Pros:
- fast to ship; spans already exist
- consistent RED metrics across services

Cons:
- limited to what spans expose; business metrics still needed
- cardinality risk if `span.name` contains high-cardinality values
- latency histogram buckets are generic and may not match SLOs

### Option B: explicit OTel metrics + Prometheus/Mimir (recommended baseline)
Emit first-class metrics for:
- request counts/latency/error rate at stable route level
- queue depth / job throughput (asynq)
- critical domain KPIs (publish snapshots, uploads, assignments)

Pros:
- clearer SLOs and alerting
- lower cost than “everything from traces” at scale
- easier to reason about cardinality and labels

Cons:
- more work: choose metric names/labels and maintain dashboards

## Recommended direction
- Keep spanmetrics enabled as a safe “RED baseline”.
- Add explicit metrics for business KPIs and high-value operational signals.
- Enforce low-cardinality labels (no user IDs, emails, raw URLs).

## Next decisions needed
- Metrics backend for prod: Prometheus + remote_write (Grafana Mimir) vs managed metrics provider.
- Log aggregation (Loki/ELK/managed) and retention policy.
- Trace sampling policy per environment.
