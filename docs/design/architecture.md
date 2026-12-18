# Architecture and ownership

`platform-ops` delivers applications and shared services **to an existing Kubernetes cluster**. The cluster may be managed, commercial or self-operated. The platform needs infrastructure interfaces, not administrative access to the systems behind them.

```mermaid
flowchart TD
    Site[Private site declaration] --> Plan[Plan selected releases]
    Catalog[Public profiles and pinned artifacts] --> Plan
    Plan --> Export[Reviewed manifests in private Git]
    Export --> Argo[Argo CD]
    Plan --> Manual[Manual Helmfile]
    Argo -->|one owner per resource| Workloads[Applications and selected services]
    Manual -->|alternative owner| Workloads
    Workloads --> Cluster[Kubernetes, network and storage]
    Workloads --> Services[Existing and external service interfaces]
    Workloads -->|optional HTTPS| Models[Independent model API]
```

| Owner | Responsible for | Not supplied by that layer |
| --- | --- | --- |
| Infrastructure team | Supported Kubernetes API, nodes, scheduling capacity, network and isolation, CSI, address allocation, failure domains, cluster recovery | Application-level data recovery or a working application route |
| Site team | DNS, time, root trust, artifact distribution, bootstrap access and independent backup destinations | Site credentials in a release or Git export |
| Platform operator | [Delivery engine](gitops.md), selected controllers, bindings, staged changes and acceptance | Implicit ownership of preinstalled APIs, CRDs or other tenants |
| Service providers | [Contracted interfaces](contracts.md), availability, rotation, support and recovery evidence | Permission to change a consumer's configuration |
| Application team | Release choice, URLs, authorization, migrations, telemetry, runtime isolation and end-to-end checks | Access to inference hosts or accelerator management |

The public release contains reusable definitions and examples. Keep infrastructure automation, site inputs, approvals and restore records private. Keep credentials in their issuing systems. `model-factory` is an independent model-engineering project, not a deployment dependency.

Choose a [preset and providers](profiles.md), then a delivery method. Changing clusters requires a new handoff; changing a provider requires a [migration](../runbooks/provider-migration.md). Neither action is an upgrade of the other. See [enterprise alternatives](enterprise-alternatives.md) for what a product can replace and what operators must retain.
