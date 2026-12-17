# Application observability

Use only approved application signals. No Sunmao internal database, exporter,
cluster access or administrative credentials. Scope all secrets below to
`monitoring-system`. Review [the release catalog](../../kubernetes/telemetry.yaml).

- `observability`: build `docker build -t "$GRAFANA_IMAGE" kubernetes/dashboards`
  and push the plugin image before staging. Set `grafanaImage`, a non-sensitive
  HTTPS `probe`, `metricsQuery` and `metricsWrite` for the same authorized
  tenant. Supply Secrets `app-metrics-reader` and `app-metrics-writer` with
  separate `token` keys. Trust the endpoints' CAs. Approve OTLP HTTP metrics
  sources with `platform-ops/metrics=approved` on both namespace and Pod.
  Send cumulative `http.server.request.duration` histograms (unit `s`) without
  exemplars. The sole datapoint attribute must be `http.response.status_code`;
  supply `service.name` and `service.instance.id` on the resource.
  Do not include prompts, URLs or user IDs.
- `observability-full` includes the above but uses local VictoriaMetrics and
  VictoriaLogs. Provide `relay-token` (`token`) and `relay-target` (`NOTIFICATION_URL`)
  for Alertmanager. Review storage and retention. Skip existing CRD owners.
  Enable exporters only with permission. Infrastructure boards need corresponding
  data; keep private dashboards in separate folders with unique UIDs.
- `external-telemetry`: standalone agent with explicit customer scrape jobs,
  `externalTelemetry` HTTPS origin and `telemetry-client` (`ca.crt`, `token`).
  Never run alongside full. Retire the old agent explicitly before switching.
  Enable `victoria-logs-collector` only after validating filtering and marking
  permitted Pods `platform-ops/logs=approved`.
- `ai-observability`: separate Langfuse with externally managed PostgreSQL,
  Redis-compatible service, ClickHouse and S3. Use the exact site fields in
  [the example](../../kubernetes/site.example.yaml). Provide `langfuse-client`
  keys `salt`, `encryption-key`, `nextauth-secret`, `postgres-password`,
  `redis-password`, `clickhouse-password`, `s3-access-key-id`, `s3-secret-access-key`.
  Provision bootstrap access privately (`langfuse-bootstrap`: `org-id`, `email`,
  `password`). No signup. Review migrations and backups. Instrument only approved
  application clients and disable prompt capture at source unless authorized.

## Probe response

Application operations owns warnings after five minutes of failed or missing
samples. Check freshness and collector/export errors first, then DNS, TLS,
DFW, VIP and backend readiness. Escalate network failures to the SKS owner.
Rehearse notification and recovery in staging; verify new samples and alert
resolution before closing. Missing samples are not evidence of availability.
