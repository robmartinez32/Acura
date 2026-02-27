# Backup/restore runbook

## Postgres
### Backups
- Enable automated backups (provider-managed, or scheduled `pg_dump` for self-hosted).
- Verify retention and point-in-time recovery (PITR) where supported.

### Restore drill (staging)
1. Restore backup to a new staging instance.
2. Run application migrations (if needed) and smoke-test:
   - login
   - floor viewer
   - people search
   - publish snapshot read path
3. Measure restore time and document RTO/RPO.

## Object storage (S3/MinIO)
- Ensure bucket versioning is enabled where available.
- Test restoring a specific floorplan version object.

## Redis
- Treat Redis as cache/queue; persistence strategy depends on deployment.
- For asynq: document queue durability expectations and replay strategy.

