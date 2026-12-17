# SmartX application platform

Deploy only to the **existing user-facing SKS VM workload cluster**. The
operator pins the API server, context, `networking-system` namespace UID
and Kubernetes version in private site configuration. No other cluster is
a deployment target.

| Owner | Responsibility | Handoff to applications |
| --- | --- | --- |
| SmartX infrastructure operators | CloudTower, SMTX OS/ELF, SKS lifecycle, capacity, node replacement and infrastructure recovery | Supported cluster, scoped access, availability and recovery evidence |
| Network and storage operators | Everoute EIC, IPAM, DFW, LB and adapter; ELF CSI and snapshots | [Routed connectivity and entry point](networking.md), existing classes and quotas |
| Site operations | DNS, NTP, PKI, Vault, artifact distribution and independent S3 | [External services](../deployment/ops-01.md), trust roots and secret references |
| Application operators | [Core integration](core.md), [shared services](shared-services.md), workload configuration, acceptance and data recovery | Versioned releases and service contracts |
| Sunmao AI service owner | Standalone AI platform, including its own Kubernetes, compute and inference | Authorized HTTPS model API only; [decision catalog](stage-2.md) |

By default the user-facing SKS cluster does not see the standalone Sunmao
backend. This is an access boundary, not a claim about its Kubernetes
distribution or topology. Installation requires no Sunmao access or discovery.
An optional model API check is a separate operation. Never obtain the
backend kubeconfig, use SSH to access the backend, inspect or configure its
components, install drivers, or reuse its internal services. This boundary
applies to deployment, diagnostics and recovery.

Field changes are manual: verify the [signed release](artifacts.md) from
private Forgejo, review the site-specific plan and apply approved profiles.
No Git reconciliation or internal dependency updater changes the site.
Purchased options remain cold until separately approved; see the
[fallback runbook](../runbooks/fallback.md). A vendor alternative is not an
independent disaster recovery copy.
