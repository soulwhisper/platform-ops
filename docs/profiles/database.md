# Database profile

The [database catalog](../../kubernetes/profiles/database.yaml) separates the CloudNativePG controller from data-bearing releases. Selecting an application does not provision a database. Agree on ownership, TLS, storage, recovery objectives, maintenance windows and mechanisms for distributing credentials **before** provisioning.

## Providers and releases

- `external`: consume an enterprise database, cache or analytics service through the application's own endpoint and Secret contract. No controllers or instances are installed.
- `existing`: reuse compatible CloudNativePG and Barman controllers. Only an explicitly enabled `postgres` binding creates resources. The site owns operator upgrades, CRDs and sidecar images.
- `managed`: install CloudNativePG in `database-system`. `plugin-barman-cloud`, `postgres`, `valkey` and `clickhouse` are opt-in releases. Include both the plugin and `postgres` in `enable` for a managed cluster. Provide cert-manager and CA injection before the plugin; do not deploy another certificate controller to satisfy a dependency.

An operator install needs approval for CRDs, webhooks and its RBAC. Scope configuration access to `database-system`; the runtime controllers need authority to reconcile Pods, Services, Secrets, PVCs and backup jobs. Require a qualified CSI storage class with a documented reclaim policy and sufficient capacity per replica. Review failure domains, actual volume placement and available nodes before claiming availability.

## PostgreSQL

Example for a **new** database; the other profiles and target remain independently configured:

```yaml
profiles:
  database: {provider: managed}
enable: [plugin-barman-cloud, postgres]
values:
  postgres:
    imageName: ghcr.io/cloudnative-pg/postgresql:19.0-system-trixie
    instances: 3
    size: 20Gi
    storageClass: enterprise-csi
    database: langfuse
    endpoint: https://objects.example.internal
    backupPath: s3://platform-recovery/postgres
    retentionPolicy: 30d
    schedule: '0 0 2 * * *'
```

Provide `db-owner` (`username` matching `database`, `password`, type `kubernetes.io/basic-auth`) and `backup-s3` (`accessKeyId`, `secretAccessKey`) in `database-system`. With private S3 roots, set `values.postgres.endpointCA` to the name of a Secret holding `ca.crt`. Use a dedicated, empty prefix in an independently recoverable object store. Never share the prefix with a second cluster. Grant scoped read/write/list and the deletion rights required by approved retention, not account administration. See the [recovery drill](recovery.md#postgresql-drill).

`postgres` creates `Cluster/platform-db`, `ObjectStore/site-backups` and `ScheduledBackup/platform-db-nightly`. Barman archives WAL continuously and starts a first backup immediately. The six-field schedule includes seconds. Clients use the read-write service `platform-db-rw.database-system.svc:5432`, verify the server CA and name, and receive their own namespaced credentials. Distribute **only** the public CA, never the signing key. Remote non-TLS PostgreSQL clients are rejected; the metrics endpoint also uses TLS. Bootstrap creates one database and owner, not one account for every application.

For a vector database use `pgvector: true` and an approved, pinned CloudNativePG-compatible `imageName` containing `vector.control` and the matching PostgreSQL major's shared library. The extension is created in the application database during `initdb`, not downloaded at runtime. Verify `SELECT extversion FROM pg_extension WHERE extname = 'vector'` from an authorized session. An initialized database requires a separate DBA migration, not another bootstrap or a flag flip. Do not remove the library while any database depends on it.

## Optional queue and analytics stores

These standalone services support [Langfuse](ai-observe.md); they are not HA clusters. Enable each **individually** on a managed site with `values.valkey` or `values.clickhouse` containing `storageClass` and `size`. Each has one retained `ReadWriteOnce` PVC, a headless Service, a non-root process without API credentials, encrypted listeners and a NetworkPolicy allowing only Langfuse Pods in `monitoring-system`. The CNI must enforce that policy. Restrict who can assign the client label. Require server certificates covering the Service DNS names and a matching trust bundle on the clients.

| Release | Secrets in `database-system` | Contract |
| --- | --- | --- |
| `valkey` | `valkey-tls`: `tls.crt`, `tls.key`, `ca.crt`; `valkey-auth`: `users.acl` | `valkey.database-system.svc:6379`, TLS only. Supply a valid ACL file enabling the `default` user with a strong password hash, necessary queue commands including Lua and pub/sub, no anonymous login or server administration. Configure the matching client password privately. AOF with one-second fsync and `noeviction` is not a backup. |
| `clickhouse` | `clickhouse-tls`: `tls.crt`, `tls.key`; `clickhouse-auth`: `password-sha256` | `clickhouse.database-system.svc`, HTTPS 8443 and native TLS 9440. Provide a 64-character lowercase SHA-256 hex digest of the strong client password, without a newline. Startup creates `langfuse`; the `langfuse` user's grants are scoped to that database. |

Authorize a rollout after credential or certificate rotation. Qualify CPU and memory headroom, capacity alarms and independently recoverable, application-consistent backups for both stores before using persistent workloads. The PostgreSQL backup and `application-backup` **do not** protect these PVCs. Choose managed enterprise services instead where HA or automated cross-site recovery is required.

## Delivery, acceptance and replacement

1. Stage the chart archives, CloudNativePG image, approved PostgreSQL image, Barman controller and sidecar, and only the selected store images for **all** target architectures. Verify the private registry mapping and offline inventory. No build or extension download should occur in the cluster.
2. Run `just plan SITE database`, `just validate SITE`, `just render --site SITE database` and `just preflight SITE database`. Inspect images, volumes, TLS and Secret references, then promote the approved export and use `just install SITE database`, or `just manual SITE database` on a manual site.
3. Check `just status SITE`, `just accept SITE`, ready replicas, read-write service, client TLS and authentication, WAL archiving, first backup and isolated restore. For selected stores verify authenticated `PING` and `SELECT 1` over TLS from approved clients; verify database access, queue persistence and certificate rejection in staging. A Ready Pod is not proof of recovery.
4. To migrate, rehearse recoveries, quiesce writes, take a final consistent copy, verify data and update client endpoints and Secret references under change control. Retain the old services and volumes read-only through the rollback window. Reconcile any intervening writes before reversing a cutover. Removing a profile is not a request to uninstall an operator, drop a database or reclaim volumes.
