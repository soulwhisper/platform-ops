# Data services and recovery

Choose where **each dataset** lives before deploying its consumer. A database controller is not a database, a replica is not a backup, and a snapshot in the same failure domain is not an independent copy.

| Consumer or dataset | Handoff |
| --- | --- |
| Authentik | PostgreSQL, application credentials and durable signing/configuration material. Keep emergency access outside this identity system. |
| Multica | A dedicated PostgreSQL database with the required extensions, including pgvector. Protect uploads and task metadata at a consistent point. Do not share another application's owner credentials. |
| Langfuse | PostgreSQL, Redis-compatible service, ClickHouse and S3-compatible event storage. Validate versions, TLS, migration permissions, capacity, retention and per-client secrets independently. A PostgreSQL endpoint does not supply the other services. |
| Telemetry | Size metrics, logs and indexes for actual sample volume and retention; preserve dashboard definitions and alert configuration separately. |
| Application files | Confirm PVC, volume topology and access mode. For snapshot-based transfer match the source driver, snapshot class and destination StorageClass. |

Use the [database profile](../profiles/database.md) for supported managed services or compatible bindings, or obtain an external endpoint. For CloudNativePG, agree on database owner, image and extension support, storage class, instance placement, WAL archival and scheduled backup. Check that a backup chain actually covers the requested recovery time. For [volume recovery](../profiles/recovery.md), confirm the source claim exists and the repository credentials and snapshot path work. Volume copies do not replace database-native recovery.

For the managed `database` provider, the example `postgres` binding needs CloudNativePG and `plugin-barman-cloud`; verify its certificate dependency as well. `valkey` and `clickhouse` are separate optional single-node releases, not automatic Langfuse dependencies or HA deployments. Confirm persistence, authenticated access, recovery and capacity before relying on either. Use a qualified external service where the availability requirement exceeds this topology.

## Recovery contract

1. Assign the service and restore owners. Set a maximum tolerable loss of committed data (RPO) and time until the consumer works again (RTO). Define backup interval, retention, encryption, immutability and stale-backup escalation from those limits.
2. Use independent storage and unique destinations for each writer. Scope permissions per repository. Keep decryption material, credentials and restore instructions recoverable without the workload cluster, application SSO or the operations host.
3. Follow the [restore runbook](../runbooks/backup-restore.md) in isolation. Restore into a new instance or claim, check the last recoverable transaction and attachments from a real client, and record elapsed time. A completed backup job is insufficient evidence.
4. Before replacing a service, fence writes and verify the final copy. Protect old volumes, archive prefixes and keys until the [migration](../runbooks/provider-migration.md) and rollback window are complete. Removing a profile is not a retention policy.
