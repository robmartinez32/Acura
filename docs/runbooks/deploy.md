# Deployment runbook (container images)

## Release images (GitHub Container Registry)
This repo publishes versioned images to GHCR on tag push.

Workflow:
- `.github/workflows/release.yml`

Images:
- `ghcr.io/<owner>/<repo>/office-api:<tag>`
- `ghcr.io/<owner>/<repo>/office-worker:<tag>`
- `ghcr.io/<owner>/<repo>/office-web:<tag>`

Tags:
- `vX.Y.Z` (git tag; also published as an image tag)
- `X.Y.Z` (semver image tag)
- `X.Y` and `X` (moving tags)
- `sha-<gitsha>`

To release:
1. Create an annotated tag: `git tag -a vX.Y.Z -m "vX.Y.Z"`
2. Push tags: `git push --tags`

## Deploy sequence (staging/prod)
Recommended order:
1. Run DB migrations as a separate step (see `docs/runbooks/migrations.md`).
2. Roll out `office-api` and verify `/healthz`.
3. Roll out `office-worker`.
4. Roll out `office-web`.
5. Verify dashboards/alerts (Tempo/Prometheus/Loki).

## Azure (easy path)
For Azure Container Apps, see `infra/azure/README.md`.

## AWS (easy path)
For AWS ECS (Fargate) + CloudFormation, see `infra/aws/README.md`.

## Required environment configuration (prod)
At minimum:
- Postgres connection: `DATABASE_URL` (api/worker)
- Redis: `REDIS_URL` (recommended; supports TLS) or `REDIS_ADDR` (+ optional `REDIS_PASSWORD`/`REDIS_TLS=1`) (api/worker)
- Object storage: `S3_ENDPOINT`/`S3_REGION`/`S3_BUCKET`/`S3_ACCESS_KEY`/`S3_SECRET_KEY` (api)
- Secrets: `BFF_JWT_SECRET` (api/web), `SESSION_PASSWORD` (web)
- Telemetry: `OTEL_EXPORTER_OTLP_ENDPOINT` and `OTEL_SERVICE_NAME` (optional but recommended)
