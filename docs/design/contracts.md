# Site contract

`SITE` is a protected directory outside the release containing `site.yaml` and, for live checks, the target kubeconfig. Start with the [public example](../../kubernetes/site.example.yaml). Use `apiVersion: platform-ops/v1`. The [site schema](../../schemas/site.schema.json) defines accepted fields; the [compatibility record](../../compatibility.yaml) describes release assumptions, not certification of a particular provider.

| Input | Decision |
| --- | --- |
| `preset` | Starting combination of providers. Default `minimal`. |
| `target` | Exact workload API `server`, kubeconfig `context`, pre-existing `identityNamespace` and its `namespaceUID`, numeric `kubeVersion`, eligible worker `architectures` (`amd64` and/or `arm64`). Not the operator host architecture. |
| `delivery` | `engine: argocd` by default or `manual`. `delivery.argocd` describes instance ownership, namespace, project, private repository, approved revision, API server and HA choice. Its server is not the Kubernetes API. |
| `profiles` | Mapping from role to `provider`; optional mode where supported. See [selection rules](profiles.md). |
| `applications` | Explicit `enabled` switches for `collaboration` and `model-access`. |
| `contracts` | Interfaces needed by selected consumers. Do not include bearer tokens, client passwords or credential-bearing URLs. |
| `enable`, `values` | Explicit optional release names and non-secret chart overlays keyed by release. An overlay alone does not select a release. |

## Consumer handoff

A service owner must confirm the following **when consumed**, even if the provider is external. These are acceptance obligations, not a claim that schema validation contacts a service or provisions accounts.

| Interface | Required agreement |
| --- | --- |
| Kubernetes | Independently supplied identity, trusted CA, supported APIs, approved namespaces, capacity, RBAC and existing resource owners. A recreated identity namespace requires a new handoff. |
| `contracts.routing` | [Gateway listener or Ingress class](networking.md), hostname, DNS, TLS, backend reachability and renewals. The Gateway namespace need not be the target identity namespace. |
| `contracts.storage.storageClass` | Volume mode, topology, access, quota, expansion and reclaim behavior. Separately qualify any snapshot class and restore path. |
| `contracts.database.secretRef` | Agreed namespaced Secret, exact consumer keys, reachable endpoint, database, TLS and supported extensions. A reference does not copy a Secret across namespaces. |
| `contracts.identity.issuer` | Trusted issuer, supported client flow, audience, subject, groups and redirects. Provision client credentials independently. |
| `contracts.telemetry` | For forwarding, approved HTTPS `metrics` and `logs` origins as applicable, authorization and per-signal ownership. |
| `contracts.registry` | HTTPS `server`, trusted CA, pull routing and a scoped `pullSecret` where required. Verify actual worker access. |
| `contracts.objectStorage` | HTTPS `endpoint` and `secretRef`. Agree on bucket, path style, retention and access policy separately for each client. |
| Recovery, application secrets and models | Independent backup storage and restore access, exact namespaced credential references and an optional [authorized model API](ai-services.md). Provision these through the selected service or site-specific inputs. |

## Moving a legacy site

Do not edit the only working copy. Start a new v1 site from the matching release. Replace a string target and flat pins with `target` above; map `workloadArchitectures` to `target.architectures`. Replace profile lists and `skip` with explicit ownership per role. Split former core integrations across `secret` and `gateway`, move route inputs from `values.edge` to `contracts.routing`, and select one [observe mode](observability.md) rather than combining telemetry profiles. Review optional releases and copy only still-applicable overlays. Keep existing Helm ownership by choosing `manual` until a separate handoff is approved. Compare the old live inventory with the candidate plan before any promotion; see [migration safeguards](../runbooks/provider-migration.md).
