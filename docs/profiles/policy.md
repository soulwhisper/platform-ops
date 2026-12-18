# Policy profile

Use [policy](../../kubernetes/profiles/policy.yaml) to evaluate Pods in `servitor-apps`. A policy decision is not a network or quota decision. Only the admission checks start in audit; the optional native controls take effect immediately.

## Ownership and prerequisites

| Provider | Delivered here | Site responsibilities |
| --- | --- | --- |
| `managed` | Kyverno admission and reports in `policy-system`, plus `application-audit` | Approve installation of CRDs, cluster roles and webhook configuration. Provide API-server connectivity to the webhook and capacity for reports. |
| `existing` | Same namespaced policy, no Kyverno install | Serve `policies.kyverno.io/v1` `NamespacedValidatingPolicy`, admit Pod requests in the namespace and expose policy reports. |
| `external` | No policy, network or quota resources | Supply equivalent site policy, e.g. Gatekeeper or native admission and CNI controls. Agree on decisions, scope, exceptions and evidence. |

For the first two providers authorize policy writes only in the application namespace. Allow readers to inspect policy status and reports. Review the managed controller's cluster reads and webhook privileges separately; protect its own namespace, where it maintains TLS Secrets. The supplied controller is for validation, not generation, background mutation or cleanup. Do not install it alongside another admission owner.

The reports controller needs read-only `get`, `list` and `watch` permission for `pods/ephemeralcontainers` as well as Pods. Without it Kyverno can register the webhook while reporting `RBACPermissionsGranted=False`; do not treat that as ready.

## Install in audit

The namespace owner must provision `servitor-apps` and set `platform-ops/policy=audit` before admission testing. Managed webhooks select this label, not every namespace. Do not label system namespaces. Keep the label even after promotion: it selects the webhook, not the policy action. Review the equivalent filters with an existing operator.

```yaml
profiles:
  policy: {provider: managed}
values:
  application-audit:
    registry: registry.example.internal
    tenant: platform
```

The [shipped CEL policy](../../kubernetes/policies/application-security.yaml) checks four things:

- `workload`: Pod Security Baseline controls including host access, privileged containers, capabilities, security profiles, sysctls and probe hosts.
- `images`: a literal registry FQDN or `host:port`, followed by `/`, for regular, init and ephemeral containers. Unqualified images fail. This is not signature verification.
- `resources`: CPU and memory requests **and** limits on regular and init containers. Admission defaulting may supply some fields.
- `ownership`: the Pod label `platform-ops/tenant` must equal the assigned tenant. Set it on workload Pod templates. A label is not authentication or a substitute for tenant-specific RBAC.

Use `just plan "$SITE" policy`, `just render --site "$SITE" policy` and `just preflight "$SITE" policy`. Follow [deployment](../deployment/platform.md) for the same scope, controller before bindings. For an [offline](../deployment/air-gapped.md) **managed** installation, include the pinned Kyverno chart and all images from `just inventory "$SITE" policy`. This includes the `kyverno-cli` image for the chart's `kyverno-check-legacy-policies` Job. An `existing` provider installs neither the controller nor its hooks. Include the [test tools](test.md) for local fixtures. No registry lookup is needed for these CEL rules.

## Verify and promote

`kyverno test tests/policies` evaluates the actual policy file with its example literals. Review every positive and negative [fixture](../../tests/policies/kyverno-test.yaml). The renderer supplies the release namespace and site literals. Check those separately against the rendered manifest.

```sh
kubectl --kubeconfig "$SITE/kubeconfig" -n servitor-apps get namespacedvalidatingpolicies.policies.kyverno.io
kubectl --kubeconfig "$SITE/kubeconfig" -n servitor-apps get policyreports.wgpolicyk8s.io
```

Confirm policy readiness, a compliant Pod and an audit finding for each violation in an approved test environment. Verify unrelated namespaces are unaffected. Use the [isolated admission suite](test.md#authorized-admission-test) for an actual denial. Record the policy revision, exceptions, owner and expiry. Absence of a report is not a pass.

After resolving violations and approving a change window, add e.g. `enforce: [workload, images]` under `values.application-audit`. This keeps `application-security` in `Audit` with failure policy `Ignore` and adds `application-enforce` in `Deny` with failure policy `Fail` for just those checks. A webhook outage can now block Pod writes. Verify replacements, rollouts and debugging access before approving more controls.

## Optional namespace controls

Add `application-network` and/or `application-quota` to top-level `enable` only after separate review. Both are bindings, available with either compatible provider. Allow writes to `NetworkPolicy`, `ResourceQuota` and `LimitRange` as applicable.

- `application-network` selects all Pods. By default it allows only same-namespace Pod ingress and leaves egress unchanged. Other NetworkPolicies are additive. Override `values.application-network.ingress` with the complete approved rule list, including the actual Gateway and probes. Supplying `egress` also isolates egress; `[]` allows none through this policy. Include DNS and every external dependency. Test allowed and denied traffic in both directions with a CNI that enforces NetworkPolicy.
- `application-quota` sets aggregate Pod, CPU and memory ceilings and default per-container requests and limits. Size `hard`, `defaultRequest` and `defaultLimit` for existing use, surge and recovery. Check admitted Pod resources, quota usage and an over-budget denial in isolation.

## Migration and rollback

Kyverno 1.20 does **not** execute legacy `kyverno.io/v1 Policy`. Inventory all legacy policies, compare decisions with the CEL replacement in isolation and arrange uninterrupted equivalent protection before retiring them. The legacy-resource check intentionally blocks installation if any remain. Do not bypass it or install two controllers. Storage-version migration and webhook cleanup are explicit operator tasks, not GitOps hooks. Verify stored versions before retiring a served version and remove stale blocking webhooks under approval before stopping the last admission endpoint.

Follow the [provider handoff](../runbooks/provider-migration.md). To reduce enforcement restore the approved check list. To return fully to audit, first change the live deny policy to audit through the approved owner or explicitly retire it; omitting it from Git does not prune it. Likewise verify native controls are actually reverted. Removing a LimitRange will not rewrite existing Pods. Keep the old decision path recoverable until the replacement and unrelated namespaces pass acceptance.
