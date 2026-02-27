# Local development runbook

## 1) Start dependencies
From repo root:
- `docker compose up -d`

Services exposed locally:
- Postgres: `localhost:5432` (db `office`, user/pass `office`)
- Redis: `localhost:6379`
- MinIO S3: `http://localhost:9000` (console `http://localhost:9001`)

Optional: run the full app stack via containers (web + api + worker):
- `docker compose --profile app up -d --build`
- Web UI: `http://localhost:3000`

Optional observability stack (Grafana + Tempo + Prometheus + OTel Collector):
- `docker compose --profile o11y up -d`
- Grafana: `http://localhost:3001` (anonymous admin)
  - Add Tempo data source: `Tempo` (provisioned)
  - Add Prometheus data source: `Prometheus` (provisioned)
  - Open dashboard: `Office / Office — Observability (RED)`
  - Alertmanager: `http://localhost:9093`

## 2) Configure environment
- Copy: `cp .env.example .env` (used by `docker compose` and as a reference for local env)
- Adjust values if your ports differ.
- Set `SESSION_PASSWORD` and `BFF_JWT_SECRET` to 32+ character secrets.
- Optional (insecure): set `AUTH_DISABLED=1` to bypass login and API auth while you focus on core functionality.
- Optional (testing): set `LOCAL_AUTH_USERNAME` / `LOCAL_AUTH_PASSWORD` to enable a simple local sign-in form (use only for testing).
- If running the o11y profile, set `OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318` so traces show up in Grafana (Tempo).
  - For containerized app profile, use `OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318` instead.

## 3) Start the app services
- Install the JS package manager (pnpm via Corepack): `corepack enable && corepack prepare pnpm@10.26.0 --activate`
- Install deps: `pnpm install`
- Web: `pnpm -C web dev` (or `pnpm dev` to run all dev tasks via Turbo)
- API: `go -C api run ./cmd/api`
- Worker: `go -C worker run ./cmd/worker`

Notes:
- If you run `pnpm -C web dev`, Next.js reads env from `web/.env.local` (recommended).
  - Convenience: the repo also tries to load the repo-root `.env` automatically for the web app, so you can usually just keep a single `.env` in the repo root.
- If you run via containers (`docker compose --profile app up -d --build`), it reads `.env` from repo root automatically.

## 4) Health checks
- API: `GET http://localhost:8080/healthz`

## 5) Sign in (Phase 1)
- Open `http://localhost:3000/login`
- If `DEV_AUTH=1`, you can use `http://localhost:3000/api/auth/dev-login` for a local admin session.
