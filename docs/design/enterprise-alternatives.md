# Enterprise alternatives by capability

Select **interfaces**, not a product suite. A named product is a candidate, not a tested version, entitlement or automatic fallback. Confirm the actual edition, supported topology, exposed APIs, offline operation, limits, renewal conditions, support owner and recovery evidence in private site records. A platform with every external capability can start from [minimal](../deployment/minimal.md); [enterprise](../deployment/enterprise.md) illustrates a mixture.

## Infrastructure and model services

These choices belong to the site. They do not select Kubernetes releases here.

| Capability and candidates | What can be replaced | What the site and application still need |
| --- | --- | --- |
| SmartX SKS on a supported infrastructure stack, OpenShift, managed Kubernetes | An independently operated cluster such as RKE2; cluster provisioning, upgrades and node recovery | Approved workload API and identity pins, compatible APIs, quotas, scoped RBAC, application releases and data recovery. Never target a vendor management cluster. |
| SmartX Everoute networking, Cilium or Calico with site-managed isolation | The site's Pod networking, address management and parts of network segmentation | Routed capacity, policy enforcement evidence and permitted application flows. A firewall is not a substitute for admission policy. A CNI change may require a new cluster. |
| Everoute LB with a compatible adapter, enterprise ADC or a managed Gateway | Site VIP allocation and load balancing; **only** a compatible L7 controller can also replace kgateway | Validate Gateway API listener or named Ingress class, TLS, route attachment, streaming and DNS. Keep application routes unless the network team owns them. An L4 VIP alone cannot interpret an HTTPRoute. |
| SmartX ELF CSI on supported VM nodes, ZBS CSI on qualified nodes, enterprise CSI or file service | External block storage and snapshot provisioning | Match topology, attach limits, expansion, class and access mode. Neither a typical ELF RWO volume nor ZBS iSCSI implies a shared writable filesystem. Use a qualified file service for RWX; retain independent backups. |
| Vendor registry, Harbor or Quay | Zot or another OCI image distribution service | Verify internal CA, credentials, all required image platforms and digests offline. A registry does not replace Git, signed archive retention or package hosting. |
| Standalone SmartX Sunmao AI, another private model platform or independent inference service | Model serving, accelerator scheduling and any **verified** model-side routing, quota or governance features | Keep the [model API contract](ai-services.md), client authorization, application limits, quality evaluation and permitted telemetry. Do not assume backend Kubernetes visibility, reuse internal services or request backend credentials. |

## Platform and application roles

Use `existing` only for a compatible controller that may reconcile this project's bindings. For a different API, choose `external` and arrange the resulting interface with its owner. Do not point one product's custom resources at another product.

| Candidate | Role or component displaced | Retain and verify |
| --- | --- | --- |
| Site Argo CD | Managed Argo CD bootstrap | Scoped projects, approved Git revision, resource owner, recovery access and sync review. A different reconciler is not an Argo CD endpoint. |
| Enterprise admission, Gatekeeper or existing Kyverno | `policy` controller and, if supplied, policy definitions | Namespace scope, exception owner, compliant and rejected/audited examples, network and quota controls |
| Vault, cloud secret manager, enterprise PKI | Secret backend, injection, certificate issuance or trust distribution, **separately** | A store alone does not populate Kubernetes Secrets. Keep required bindings or equivalent injection, exact key names, client trust and rotation tests. |
| Keycloak, Microsoft Entra ID or enterprise OIDC | `identity` / Authentik | Supported application login flow, client registration, stable subject and group mapping, redirect URIs and emergency login. Directory-only services need a compatible bridge. |
| Managed PostgreSQL, cache, ClickHouse and object services | Corresponding `database` resources or separately supplied dependencies | Database extensions, TLS, application migrations, scoped accounts, restore objectives and tested recovery |
| Enterprise backup platform | `recovery` / VolSync or database backup path **only where equivalent** | Application consistency, point-in-time recovery where required, independent copies and restore drills |
| Managed metrics, logs, APM and alerting | All or part of `observe` | One collector per signal and scope, dashboard queries, retention, paging, access controls and freshness |
| Enterprise AI tracing | `ai-observe` / Langfuse | Application instrumentation, redaction, sampling, deletion and access rules |
| Enterprise test pipeline | Optional `test` tools and active cases | Mandatory integrity, target, ownership and dependency checks; dated acceptance results for the selected release |
| Hosted collaboration service | `collaboration` / Multica, if deliberately replaced | Workflow and identity mapping, task history, attachment portability, runtime boundaries and user acceptance |

Even a complete infrastructure purchase does not deploy application code, define business authorization, migrate data or validate user workflows. For example, a site with SKS, Everoute, ELF and Sunmao can still deliver Multica with an external database and existing Argo CD. It must qualify each interface; it need not install local inference, a second Gateway controller or another CSI driver.

Before switching, compare the two plans, identify state and shared owners, restore an isolated copy, test consumers, then follow [provider migration](../runbooks/provider-migration.md). Keep the last accepted path through the rollback window. A second product is not a backup.
