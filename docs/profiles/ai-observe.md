# AI observe profile

The [AI observe catalog](../../kubernetes/profiles/ai-observe.yaml) installs Langfuse web and worker in `monitoring-system` for approved client-side tracing. It neither enables [general monitoring](observe.md) nor creates databases, object storage, a model gateway, model calls or inference capacity. `managed` owns the application. An existing Langfuse installation or enterprise tracing platform remains site-owned: use `external` and configure approved clients directly. There are no controller bindings to create in `existing` mode.

## Connection contract

Set only these connection fields under `values.langfuse`. Use the same private DNS names as the certificate SANs. The browser URL requires a separately authorized HTTPS route to the web service.

```yaml
profiles:
  ai-observe: {provider: managed}
values:
  langfuse:
    langfuse:
      nextauth: {url: https://traces.apps.example.internal}
    postgresql: {host: postgres.example.internal}
    redis: {host: cache.example.internal}
    clickhouse: {host: https://analytics.example.internal}
    s3:
      endpoint: https://objects.example.internal
      bucket: trace-events
      region: us-east-1
```

| Service | Required semantics |
| --- | --- |
| PostgreSQL | DNS hostname only, TCP 5432 with verified TLS. Database and owner `langfuse`, direct migration-capable connection. Never share another application's database owner. |
| Redis-compatible queue | DNS hostname only, TLS 6379, standalone, `default` ACL user, database 0, `noeviction` and enough persistent capacity for pending work. Use a URL-safe random password because the chart constructs a connection URI. |
| ClickHouse | HTTPS hostname with no port, path or trailing slash. HTTPS 8443 for queries, secure native TCP 9440 for migrations, standalone `langfuse` database/user with schema migration rights. Cluster DDL is off. |
| S3-compatible event store | HTTPS origin, explicit region, precreated dedicated bucket and path-style access. Limit credentials to required bucket operations, encrypt storage and define retention. Do not reuse the recovery bucket or its credentials. Batch export and media upload are disabled. |

An independently commissioned [database profile](database.md) can supply `platform-db-rw.database-system.svc` if initialized for Langfuse, `valkey.database-system.svc` and `https://clickhouse.database-system.svc`. Supply all required public CA chains, including the PostgreSQL server CA. External services may replace any one of them without changing the remaining hosts. Never turn on chart-bundled stores to migrate existing data.

## Permissions and private material

The deployer must manage namespaced workloads and services. No API token is needed by Langfuse. Limit database users to this tenant and allow egress only to approved dependencies. Provision these Secrets outside the rendered release in `monitoring-system`:

- `langfuse-client`: `salt`, `encryption-key` (32 random bytes encoded as 64 hex characters), `nextauth-secret`, `postgres-password`, `redis-password`, `clickhouse-password`, `s3-access-key-id`, `s3-secret-access-key`.
- `langfuse-trust`: `ca.crt`, a PEM bundle of trusted roots for all service connections. Never copy a CA private key.
- Optional `langfuse-bootstrap`: `org-id`, `email`, `password` for a controlled first login only. Remove bootstrap access after enrollment and roll the web workload under approval. Public signup and vendor telemetry are disabled.

Protect the salt and encryption key across backups and restores; losing them can make existing API keys and encrypted columns unusable. Never capture prompts, responses, authorization headers, identities or tool arguments by default. Disable payload capture and redact at the client **before** export. Approve any wider collection, retention, access and deletion procedure separately.

## Offline installation and acceptance

Stage the pinned chart, web/worker images for the workload architectures and private trust material. Include separate offline artifacts for any selected self-hosted dependencies. Verify DNS, route, TLS, migrations, worker queue persistence and backups first. The application starts schema migrations; obtain a coordinated restore point before upgrade.

Run `just plan SITE ai-observe`, `just validate SITE` and `just preflight SITE ai-observe`. Review the rendered Secret references and ensure no bundled stores are selected. Promote the approved private export and use `just install SITE ai-observe`, or `just manual SITE ai-observe` on a manual site. Inspect `just status SITE` and `just accept SITE`. In authorized staging send a metadata-only synthetic trace; verify ingestion, worker completion, query visibility, isolation and absence of payloads. No model generation is required.

## Migration and rollback

Pause ingestion, drain or preserve queued events, coordinate PostgreSQL, ClickHouse and S3 recovery points and retain the exact credential material. Rehearse a restore in isolation. Move a test client first and reconcile event counts before switching the remaining clients. Change ownership only after the old writer stops. If rollback is needed, stop the replacement, restore the compatible application **and schema/data versions** and resume one client path. A chart downgrade cannot reverse data migrations. Retain prior evidence and stores until the data owner approves disposal.
