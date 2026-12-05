# Disaster recovery runbook

## Scope and default

The app-tier default is to accept single-region downtime. Aurora backup retention is seven days and database failover remains enabled. No cross-region failover is configured while `enable_second_region` is false.

## Restore from snapshot

1. Declare an incident and freeze deploys and write-capable workers.
2. Select the snapshot by timestamp and restore it into a new isolated Aurora cluster; do not overwrite the impaired cluster.
3. Create a new database URL secret version for the restored cluster, validate migrations, and point a disposable API task at it.
4. After incident approval, shift the application secret reference, deploy API and worker tasks, then watch `/readyz` and queue depth.
5. Preserve the original cluster and incident evidence until closure; rotate credentials used during recovery.

## Database failover

1. Confirm Aurora reports a writer failure rather than an application or DNS failure.
2. Allow Aurora to promote the reader; do not force a second promotion while one is active.
3. Confirm the RDS Proxy resolves a healthy writer and recycle only failed ECS tasks after the proxy is healthy.
4. Review outbox lease and idempotency records before restarting workers.

## App-tier regional outage

1. Publish that the service is unavailable in the affected region.
2. Keep write workers stopped until the primary region is restored to avoid split-brain delivery.
3. Restore ECS/API capacity in the same region, then run normal health and operational checks before reopening traffic.
4. A future second-region procedure requires `enable_second_region=true` and replicated data resources.

## Evidence

| Date | Scenario | Operator | Snapshot/cluster | Outcome | Notes |
|---|---|---|---|---|---|
