# Shared service examples

Use these profiles for validation when equivalent services are unavailable.
For production, prefer independent infrastructure with stable endpoints and
separate recovery plans. [Select profiles](../deployment/platform.md) explicitly;
a chart installation alone does not provide credentials, backups or high availability.

| Profile | Namespace | Site responsibilities |
| --- | --- | --- |
| `database` | `database-system` | CloudNativePG. For a managed database, configure PostgreSQL storage and Barman backups; restore a copy and test a client. |
| `storage` | `storage-system` | SeaweedFS on enterprise CSI. Prefer the external S3 service for normal use. |
| `identity` | `security-system` | Authentik with a private configuration secret, PostgreSQL, directory integration and a tested emergency login. |
| `collaboration` | `servitor-apps` | Multica web and backend with PostgreSQL. Verify HTTPS, sign-in and a task on a separate runtime, preferably one dedicated worker. |
| `observability` | `monitoring-system` | Local metrics, logs, dashboards, alert routing and retention. |
| `external-telemetry` | `monitoring-system` | Instead of local backends, forward metrics and logs to authorized TLS endpoints. |

## SeaweedFS

Protect filer metadata as well as volumes. Standard collections use `000` (one
copy); important collections use `001` (two volume servers in the same logical
rack). Schedule the two servers on distinct nodes. These are data copies, not
Pod counts or CSI replica settings. Test under-replication repair and independent
restoration. Do not provision model or artifact buckets here.

## Local observability

Use a single VictoriaMetrics Operator with Prometheus resource conversion,
Prometheus CRDs and the stack's bundled Alertmanager. Use the stack agent instead
of a second standalone VMAgent. Keep node-exporter and kube-state-metrics separate.
Use blackbox-exporter for approved probes and smartctl-exporter only with access
to suitable disks. Verify silence-operator and webhook-relay against a test receiver.
Set retention for VictoriaLogs separately. Check [dashboard provisioning](core.md#grafana-and-dashboard-sources)
and confirm site-owned dashboards survive a reapply.
