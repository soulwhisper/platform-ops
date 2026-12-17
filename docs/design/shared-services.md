# Shared service choices

Choose [profiles](../deployment/platform.md) for application needs, not to
replicate vendor infrastructure. Prefer existing independent services when
available. Never treat Sunmao internal data stores or telemetry as shared
endpoints. A chart install alone does not provide credentials, backups or HA.

| Profile | Prerequisites and acceptance |
| --- | --- |
| `database` | CloudNativePG with approved RWO storage and independent S3 backups. Verify WAL continuity, point-in-time recovery to a separate instance and a client query. |
| `identity` | Authentik with PostgreSQL, directory access, trusted redirects and private secrets. Verify sign-in, logout and emergency access independent of the identity service. |
| `collaboration` | Multica with PostgreSQL. Verify HTTPS, sign-in and a task on an isolated runtime, preferably a dedicated worker or VM. |
| `observability` | Grafana Operator, managed dashboards, OpenTelemetry Collector and approved blackbox probes. Verify fresh application data and endpoint health. |
| `observability-full` | Add independent VictoriaMetrics, logs and alerting when local retention is needed. Size storage and verify notification, silence and resumption. |
| `external-telemetry` | Forward to approved TLS destinations instead of local backends. Confirm delivery without duplicate collection. |
| `ai-observability` | Langfuse with external PostgreSQL, Redis-compatible service, ClickHouse, S3 and scoped secrets. Verify sanitized application traces; exclude prompts, responses and tokens by default. |

[Choose one collection path](../deployment/observability.md) per signal and
assign retention and access owners. Use application-side measurements for
model calls. Do not scrape vendor internals.

Removing a profile does not move data. Before replacement, restore a copy,
validate clients, fence writers for final synchronization and retain a
recoverable old endpoint through the agreed rollback window.
