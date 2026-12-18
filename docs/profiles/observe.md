# Observe profile

Use the [observe catalog](../../kubernetes/profiles/observe.yaml) to assign collection, storage, dashboards and notifications to one owner per signal. [AI tracing](ai-observe.md) is a separate application. This profile does not install inference services, inspect databases behind third-party APIs or collect arbitrary traces.

## Providers and prerequisites

Set `profiles.observe.provider` and, for a local deployment, one `mode`. An omitted mode selects `full`.

| Provider / mode | Delivered here | Site responsibilities |
| --- | --- | --- |
| `managed` / `full` | VictoriaMetrics Operator, Prometheus CRDs, VMSingle, VMAgent, VMAlert, Alertmanager, Chaski, VictoriaLogs, Grafana Operator, Grafana, OpenTelemetry, Blackbox, dashboards and rules | Approve CRD ownership, cert-manager API and CA injection, persistent volumes, relay Secrets and endpoint access. |
| `managed` / `light` | Grafana Operator, Grafana, dashboards, OpenTelemetry and Blackbox | Supply compatible HTTPS remote-write and Prometheus query endpoints for the same tenant, trust and separate read/write Secrets. Site owns alerting. |
| `managed` / `forward` | A standalone vmagent with explicit static HTTPS jobs; optional log forwarding | Supply the remote origin(s), approved scrape targets and a scoped telemetry Secret. No local storage, dashboard stack, rule evaluator or OTLP receiver. |
| `existing` / `full` or `light` | `dashboards`; `full` also delivers `alerts` | Provide a compatible Grafana Operator, Grafana labeled `instance=platform`, data source UID `platform-metrics`, and, for `full`, a PrometheusRule consumer and notification route. No Grafana instance, exporters, backend or agent is installed. |
| `external` | Nothing | Enterprise collection, retention, visualizations and alerts, including any required acceptance evidence. |

For managed full/light set `values.observability.grafanaImage` and `.probe` to the approved Grafana image and an unauthenticated HTTPS application health URL. `modelProbe` is a separately authorized, read-only HTTPS health URL, not an inference call. For light also set `metricsQuery` and `metricsWrite`. Do not embed credentials, URL parameters or private paths. See [operating instructions](../deployment/observability.md) for Secrets, signal selection and troubleshooting.

Example of **forwarding only**; omit `logs` unless explicitly enabling the collector:

```yaml
profiles:
  observe: {provider: managed, mode: forward}
contracts:
  telemetry:
    metrics: https://ingest.example.internal
values:
  victoria-metrics-agent:
    config:
      scrape_configs:
        - job_name: application
          scheme: https
          static_configs: [{targets: ['metrics.apps.example.internal:443']}]
```

The planner binds `/api/v1/write` and, for logs, `/insert/native`. Do not add a second destination, discovery job or independent sidecar for the same targets. `victoria-logs-collector` is off unless listed in `enable` in managed full or forward. It reads only `servitor-apps` Pods labeled `platform-ops/logs=approved`; authorize who can assign this label. Remove sensitive content **before** writing stdout/stderr.

## Permissions and offline delivery

The configuration releases write only their own resources in `monitoring-system`. Managed operators require approval for CRDs, admission webhooks and RBAC. The Grafana and VM operators watch `monitoring-system`. Restrict permission to create monitors and set approval labels. Cross-namespace discovery requires an explicit read grant in each source namespace, not Secret access. The forward agent disables Kubernetes discovery RBAC and token mounting. The optional log DaemonSet requires host log access and metadata discovery; node, kube-state and smartctl exporters have separate host or API permissions and require individual approval in `enable`. Restrict internal services to trusted clients, enforce NetworkPolicy and use encrypted service transport for internal hops.

Stage the selected chart archives, operator-created workload images, `resources/boards.yaml` generated from the [dashboard sources](../../kubernetes/dashboards/source), the site Grafana image, private roots and every selected architecture. No in-cluster dashboard download job runs. Confirm the site's storage classes and retention capacity before commissioning local metrics/logs. The default metrics claim requests 20 GiB; logs retain 14 days. Configure `values.victoria-metrics-k8s-stack.vmsingle.spec.storage.storageClassName` and `values.victoria-logs-single.server.persistentVolume.storageClassName` when not using a qualified default class.

## Installation and acceptance

1. Run `just plan SITE observe`, `just validate SITE`, `just render --site SITE observe` and `just preflight SITE observe`. Confirm the intended owners, permitted targets and no second collector. Resolve conflicting existing CRDs through the provider selection, not a takeover.
2. Approve and promote the private export, then `just install SITE observe`. On a separately configured manual site use `just manual SITE observe` instead. Wait for operators and CRDs before configurations. `dashboards` and `alerts` are independently selectable releases after prerequisites are ready.
3. Check `just status SITE`, `just accept SITE`, actual sample timestamps, a dashboard query, notification and recovery in authorized staging, and denial of unapproved sources. Require one series per intended target and no duplicate notifications. Empty infrastructure panels without approved exporters do not prove a fault. Do not treat a successful sync as delivery evidence.

## Replacement and rollback

Inventory active agents, scrape ownership, tenants, dashboard UIDs, alert routes, data retention and queued writes. Qualify the new path using disjoint test targets. Stop and drain the old writer under change approval before switching a target; verify externally managed agents as well as Argo and Helm releases. Transfer dashboards and rules only after detaching the former owner. Switching to `external` does not retire agents or delete data. To roll back, quiesce the replacement first, restore the prior approved scope, credentials and routing, then verify timestamps and alert deduplication. Preserve previous data and volumes through the rollback window.
