# Application observability

Start with the [observe profile](../profiles/observe.md) to choose the owner and mode. Use only approved targets. Establish the tenant, retention, operator access and notification route before sending data. [AI tracing](../profiles/ai-observe.md) is separate; no model credentials, prompts, completions or user identifiers belong in this pipeline.

## Configure a single collection path

For managed full or light, build Grafana with the VictoriaLogs plugin on a connected staging host. Select every workload platform in `GRAFANA_PLATFORMS` (for example `linux/amd64,linux/arm64`) and a unique staging tag in `GRAFANA_IMAGE`. Use a Buildx builder supporting those platforms. **Only after publication approval**, publish through the site's image process, for example:

```sh
docker buildx build --platform "$GRAFANA_PLATFORMS" --tag "$GRAFANA_IMAGE" --push kubernetes/dashboards
docker buildx imagetools inspect "$GRAFANA_IMAGE"
```

Verify every selected platform is present after promotion to the destination registry. Record the destination reference, platforms and top-level digest in the private site records. For multiple architectures pin the image index, not one platform's manifest. Replace the illustrative digest below with that approved digest.

Load the dashboard ConfigMaps from the release bundle, not an online dashboard repository. Protect Grafana access and operator-generated admin credentials; anonymous access and analytics are disabled. Keep private dashboards in a separate folder with unique UIDs.

Example full configuration, **only** where all signal sources are approved and available:

```yaml
profiles:
  observe: {provider: managed, mode: full}
values:
  observability:
    grafanaImage: registry.example.internal/platform/grafana-with-logs@sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef
    probe: https://app.example.internal/health
    modelProbe: https://models.example.internal/health
  alerts:
    signals: {argo: true, certificate: true, telemetry: true, recovery: true, model: true}
    argoProject: platform
```

`signals` controls rule evaluation, **not** discovery. Omit unapproved or unavailable signals. The two application probe rules are always present in `alerts`. With `existing`, provide equivalent metrics and routing; a `PrometheusRule` without a matching rule evaluator does nothing. The optional model URL must accept an unauthenticated GET and must not perform generation, incur usage charges or disclose input. No endpoint requires a query string or follows a redirect.

- **Full:** provision `relay-token` (`token`) and `relay-target` (`NOTIFICATION_URL`) in `monitoring-system`. Restrict the relay destination and its egress; use a trusted, encrypted internal network for cluster-local HTTP between the collector, storage, Grafana, Alertmanager and relay. Do not expose those services directly. The single OTLP collector also owns the Blackbox probes and its own loopback exporter counters. The stack VMAgent consumes only approved monitor objects, not those same jobs. VMAlert selects `platform-ops/rules=approved`.
- **Light:** in `values.observability` add `metricsQuery` (HTTPS Prometheus base) and `metricsWrite` (HTTPS remote-write endpoint). Provide `app-metrics-reader` and `app-metrics-writer` Secrets, each with its own `token` in `monitoring-system`. Ensure the Grafana, Blackbox and collector runtimes trust their respective server CAs. Use separate read and write grants for one tenant. No local rule evaluator runs.
- **Forward:** the [profile example](../profiles/observe.md) uses `contracts.telemetry.metrics`; set `.logs` separately if shipping logs. Both are HTTPS origins. Mount a private `telemetry-client` Secret in `monitoring-system` containing `ca.crt` and `token`, authorized only for the selected destinations. Use trusted HTTPS scrape targets and explicit jobs. No application collector, Grafana or second remote-write agent should own those jobs.

With managed full/light, label **both** approved namespaces and Pods `platform-ops/metrics=approved`. Send OTLP/HTTP metrics to `application-collector.monitoring-system.svc:4318/v1/metrics` on the protected network. The only application metric accepted is a cumulative `http.server.request.duration` histogram in seconds (`s`), without exemplars. Include resource `service.name` and `service.instance.id` using stable, non-sensitive identifiers (1–63 letters, digits, dots, underscores or hyphens). Provide only `http.response.status_code` (100–599) on each datapoint. Do not rely on downstream redaction. After changing the collector ConfigMap, ensure the Deployment was rolled under approval if no authorized reloader is present.

Optional `victoria-logs-collector` filters container metadata before reading files. Restrict approval labels to vetted `servitor-apps` workloads. In staging verify an approved synthetic log reaches the intended tenant and that an otherwise identical unapproved source does not. The filter does not redact message bodies. Do not activate an additional node agent if enterprise logging already covers these Pods.

## Connect optional metrics

The default is **no cross-namespace discovery**. Use pre-existing approved feeds or opt in once with `values.alerts.collect`, not both. The managed agent's service account needs scoped `get`, `list` and `watch` on Pods in the source namespace, provisioned by its owner. Do not grant cluster-admin or cross-namespace Secret access. Check the VM operator's Prometheus conversion, the agent's allowed discovery namespaces and NetworkPolicies; if restricted, use the existing feed instead. Select only PodMonitors labeled `platform-ops/scrape=approved`.

| Signal | Required source |
| --- | --- |
| `argo` | [Application controller metrics](https://argo-cd.readthedocs.io/en/stable/operator-manual/metrics/) `argocd_app_info` and `argocd_app_sync_total` for the approved project or its hyphenated subprojects. `collect.argo: true` targets the `application-controller` component's `metrics` port in `argoNamespace` (default `argocd`). Reserve the `argoProject` prefix (default `platform`) for one platform. |
| `certificate` | `probe_ssl_earliest_cert_expiry` from the application HTTPS probe. This measures the chain actually served, not every cluster certificate. |
| `telemetry` | `otelcol_exporter_send_failed_metric_points` and enqueue failures, with or without the `_total` suffix, under `job="application-collector"`. Complete write-path loss can also hide these counters. |
| `recovery` | Barman's [last available backup timestamp](https://cloudnative-pg.io/plugin-barman-cloud/docs/observability/) for `database-system/platform-db` Pods. `collect.postgres: true` requires the enabled `postgres` release and a `monitoring-system/platform-db-ca` ConfigMap containing the public `ca.crt` for the TLS metrics endpoint. The optional [VolSync out-of-sync gauge](https://volsync.readthedocs.io/en/latest/usage/metrics/index.html) must come from an authorized, TLS-verified feed; no unsecured VolSync scraper is created. |
| `model` | `probe_success` and `probe_duration_seconds` for `job="model-probe"`. Set `modelProbe` or supply equivalent observations. Probe duration is **not** model generation latency. |

## Verify and route

Run the [static alert fixtures](../profiles/test.md#static-checks) against the all-signals render. Tests consume the generated rule spec with one-minute evaluations. At the site, verify a recent `probe_success{job="site-probe"}`, `time() - timestamp(probe_success{job="site-probe"})`, expected target count, dashboard access, rule selection and actual receipt of a firing **and resolved** notification in authorized staging. Alertmanager groups by cluster, owner and alert name. Use one tenant per site or enforce equivalent site isolation. Check independently that the monitoring and notification services themselves are reachable. A missing sample is not a healthy measurement.

The following thresholds are the packaged operating assumptions. Review them against the approved schedule and service objectives before enabling a rule. Probes run every 30 seconds, rules every minute; delivery adds evaluation and notification delays. Absence rules inspect the preceding window and can fire on a newly commissioned, empty backend. Do not suppress sustained absence as a deployment artifact.

## Probe response

Application operations owns `SiteProbeFailed` (five continuous minutes of failed checks) and `SiteProbeMissing` (no samples in five minutes). First check collector health, sample age and write errors. Compare DNS, certificate chain, route, load balancer and backend readiness. Escalate a network failure to the network owner. Platform operations owns `SiteCertificateExpiring` when the earliest certificate in the chain is less than 14 days from expiry for five minutes. Inspect the live chain and renewal status; coordinate rotation with the certificate owner. Verify the replacement chain at the public endpoint and fresh successful samples before closure.

## Delivery response

Platform operations owns `ArgoSyncFailed` (failure/error counter increased in five minutes, excluding dry runs), `ArgoAppDrift` (out of sync or unknown for 30 minutes), `ArgoAppDegraded` (degraded, missing or unknown for five minutes) and `ArgoMetricsMissing` (no scoped status for ten minutes). Check the approved SHA, project, operation history, health conditions, controller discovery and sync window. Distinguish intentional pending approval from rollout failure. Escalate to the release owner; do not force a sync, prune resources or override the revision. Confirm health, sync and the intended revision after the approved remediation.

## Telemetry response

Platform operations owns `TelemetryDeliveryFailed` when send or enqueue failures increase over five minutes. Inspect queue pressure, remote-write response class, tenant authorization, token rotation, certificate validation and backend availability. Compare the latest sample with a read from the destination. If delivery stopped completely, investigate the missing probe and the collector's local diagnostics even when no counter arrived. Do not publish payloads or credentials in tickets. Restore the approved route, check loss and backlog, and verify fresh samples without a second writer.

## Recovery response

Data operations owns `BackupStale` (critical after 26 hours without an available backup: daily schedule plus two hours), `BackupMetricsMissing` (no timestamp in 15 minutes) and `VolumeOutOfSync` (the selected file source behind for five minutes). Compare the **available backup timestamp**, last successful sync, WAL coverage, repository objects and current schedule. Check CSI snapshot readiness and access to the independent destination. Missing VolSync telemetry requires separate inspection of `status.lastSyncTime`. Escalate a threatened recovery objective immediately. Preserve prior recovery points and follow the [isolated recovery drill](../profiles/recovery.md); do not initiate a production restore from an alert.

## Model response

Application operations owns `ModelProbeFailed`, `ModelProbeMissing` and `ModelProbeSlow` (five minutes of failure, no samples within five minutes, or successful checks taking over two seconds for five minutes). Check transport, certificate, route, provider status and sample freshness. Escalate to the API owner with timestamps and aggregate latency, not request data. Do not submit a prompt to diagnose an outage. Close only after the approved endpoint is reachable and latency and delivery have recovered.
