# Security and trust boundaries

## Break bootstrap cycles

Before the first pull, site operators supply trusted time, DNS, node registry trust, signed artifact verification material and independently controlled Kubernetes access. For Argo CD, supply private Git trust, repository credentials and a recovery login independent of the application identity service. An issuer or secret store reachable only through a broken control plane cannot be the only way to recover it.

Separate artifact production, change approval, repository write, sync and recovery privileges. Limit the operator kubeconfig to the approved workload target. Give repo-server read access to the deployment repository, not site administration. Review cluster-scoped RBAC, CRDs, admission webhooks and operators separately from ordinary application resources. API discovery is not permission to install them.

## Protect consumers

- [Policy](../profiles/policy.md): restrict rules to approved tenants. Start admission changes in audit, check both compliant and noncompliant workloads in isolation, then approve enforcement separately. Verify actual NetworkPolicy enforcement, DNS and webhook reachability before isolating traffic.
- [Secret](../profiles/secret.md): keep only references in configuration and Git. Scope secret stores and access to the consuming namespace and keys. Kubernetes Secret `data` is reversible, not a safe export. Even metadata checks that require Secret `get` can reveal the whole object. Restrict release-state reads too.
- [Identity](../profiles/identity.md): register each supported client and exact callback independently. Validate issuer, audience, subject continuity, group mapping, least privilege and logout. An issuer URL is not proof that a chart supports OIDC.
- Distribute verified public roots, never signing keys. Plan overlapping trust for [certificate and secret rotation](../runbooks/secret-rotation.md); confirm running clients use the new material before revocation.

Keep kubeconfigs, tokens, key material, dumps, rendered files and unredacted diffs out of logs, public artifacts and incident reports. Restrict access to private site records. Record operator, target, approved revision, scope, outcome and time. Escalate unexpected credentials or ownership in a render; do not remove safety checks or grant broader roles to get past a denial.
