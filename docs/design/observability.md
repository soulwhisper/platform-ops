# Observability by service boundary

Choose **one writer per signal and scope**. Record the source, destination, access owner, retention and maximum acceptable age before enabling collection. Avoid collecting node, control-plane or other tenants' data without specific rights.

| Selection under `profiles.observe` | Intended ownership |
| --- | --- |
| `provider: managed`, `mode: full` | Local metrics and log backends, collection, dashboards and alerting. Size storage and assign notification owners. |
| `provider: managed`, `mode: light` | Application collection, probes and dashboards with approved remote metrics storage. |
| `provider: managed`, `mode: forward` | Send approved signals to site destinations without installing a local monitoring stack. |
| `provider: existing` | Only compatible configuration bindings for the selected mode. Confirm target operators, selectors and consumers with their owner. |
| `provider: external` | The site owns collection, queries, alert delivery and evidence. `external` is a provider, not a mode. |

See [observe](../profiles/observe.md) for the actual releases, optional collectors and credentials and [deployment](../deployment/observability.md) for setup. Version dashboard JSON and stable UIDs; package plugins before disconnection. Avoid editing managed dashboards only in the UI.

## What must the operator be able to answer?

| Question | Useful evidence and action |
| --- | --- |
| Did the intended revision arrive? | Compare Argo CD revision, sync and health or Helm history against the approved plan. Pause promotion on unexplained drift; inspect [delivery failures](../runbooks/fallback.md). |
| Is the application working for clients? | Compare HTTPS probes, request rate, errors, latency and certificate lifetime with the service objective. Check DNS, route, TLS and backend before attributing failure to Kubernetes. |
| Is monitoring itself working? | Compare source timestamps to the newest queryable sample, exporter failures and queued data. Verify the destination and authorization before changing collectors. No samples does not mean zero errors. |
| Can data be recovered? | Measure age of the last recoverable point and restore-drill outcome, not just job completion. Escalate approaching RPO or certificate deadlines to the designated owner. |

Use bounded service and outcome labels. Keep request identifiers in authorized logs or traces only. Never record credentials or unapproved user data. Keep prompts, responses and tool arguments out of ordinary observability. [AI tracing](../profiles/ai-observe.md#permissions-and-private-material) is a separate opt-in with metadata only by default. Any content exception requires its own approval, client-side redaction and retention controls. Monitor the approved model API from the consumer side only.

Tune alert thresholds and durations against measured service limits. Assign owner, severity, grouping and action. Verify delivery, resolution and freshness through an approved exercise; record any missing signal as unverified.
