# Key rotation runbook

## Keys/secrets in scope
- `SESSION_PASSWORD` (iron-session cookie sealing)
- `BFF_JWT_SECRET` (API auth JWT for BFF→API)
- OIDC client secret (`OIDC_CLIENT_SECRET`)
- S3 credentials (`S3_ACCESS_KEY`, `S3_SECRET_KEY`)

## Rotation principles
- Rotate one system at a time.
- Prefer dual-key/overlap windows where possible.
- Audit log who rotated, when, and which environment.

## Recommended approach
- Store secrets in a managed secret store (KMS/Secrets Manager/Vault).
- Roll deployments to pick up new secrets.

## Known limitations (current code)
- `SESSION_PASSWORD` rotation may invalidate existing sessions (requires overlap support if needed).
- `BFF_JWT_SECRET` rotation will invalidate in-flight tokens (typically acceptable).

