# Secret, certificate and trust profile

The [catalog](../../kubernetes/profiles/secret.yaml) delivers references, not credential values. It does not install a secret backend or root CA. Supply registry trust, private Git access, cluster recovery and other bootstrap credentials **before** deploying this profile. Never put secret material, even base64, in the site values, rendered manifests, release archive or Argo CD.

## Providers and permissions

- **Managed:** install External Secrets Operator (ESO) in `security-system`, scoped to `servitor-apps`, and deploy `secret-bindings`. Authorize its CRD installation separately. The operator can read and change Secrets in the application namespace. Cluster stores, cluster generators, push and cluster-wide reconciliation are disabled. The chart uses native v1 CRD validation without the optional ESO admission and conversion webhooks. Do not use this installation to convert older API versions.
- **Existing:** install `secret-bindings` only, plus any explicitly selected certificate or trust bindings. The site operates compatible controllers and grants them access. Supply the actual `controllerNamespace`, `controllerServiceAccount` and, where used, `controllerClass` under `values.secret-bindings`. Confirm the controller watches this namespace. Do not enable another controller release.
- **External:** install nothing. The enterprise secret injector, PKI and trust owner supply consumer-ready namespaced Secrets, certificates and roots, with rotation and revocation evidence. A CSI file alone cannot satisfy a `secretKeyRef`.

For either binding mode, provision `servitor-apps` before the controller creates namespaced RBAC. Restrict writes to `SecretStore`, `ExternalSecret`, the token Role/RoleBinding and ServiceAccount to trusted operators. Treat Pod creation and store edits as credential access. Reserve `application-store` for ESO and prevent workloads from assuming it. Its token is not mounted automatically. The binding allows the named ESO controller to request a short-lived token for **that account only**. No Vault token Secret is required.

## Configure the store

Use a Vault-compatible OpenBao or Vault endpoint with KV v2 and Kubernetes authentication. Bind the backend role to `system:serviceaccount:servitor-apps:application-store`, require audience `vault`, configure token review at the backend and allow read only on the agreed KV path. Restrict network egress to the approved backend. No other namespace, wildcard path or root token is needed.

```yaml
profiles:
  secret: {provider: managed}
values:
  secret-bindings:
    server: https://vault.example.internal
    role: platform-apps
    path: secret
    mountPath: kubernetes
    audience: vault
    caConfigMap: vault-roots
    remoteKey: apps/platform
    target: application-credentials
    keys: [username, password]
    refreshInterval: 1h
```

Here `secret` is the KV mount, `apps/platform` the relative item, and `keys` the exact top-level properties and target key names. Use simple names with letters, digits, `_` or `-`. The example requires read access to `secret/data/apps/platform`. Pre-provision `servitor-apps/vault-roots` with public `ca.crt`, or omit `caConfigMap` when system trust suffices. Never fetch the backend's own trust anchor through an untrusted connection. Match the target name and keys to the actual consumer; these bindings do not provision other namespaces or the Authentik bootstrap database.

The [binding](../../kubernetes/resources/templates/secret.yaml) sets `creationPolicy: Orphan`, `deletionPolicy: Retain` and periodic refresh. Check for an existing target before sync: the operator can overwrite it. Reserve a new name for each distinct producer, including TLS. A missing remote item may leave stale credentials, not revoke them.

## Optional components

Use top-level `enable` for each release. The following adds all four PKI releases in managed mode. Add `reloader` separately only if required.

```yaml
enable: [cert-manager, application-certificate, trust-manager, trust-bundle]
values:
  application-certificate:
    issuer: site-issuer
    issuerKind: Issuer
    dnsNames: [multica.apps.example.internal]
    secretName: multica-tls
  trust-bundle:
    roots: site-roots
```

Merge this with the store values above, not a second `values` key. With existing controllers, select only the desired bindings (`application-certificate`, `trust-bundle`).

| Release | Authority and prerequisite |
| --- | --- |
| `cert-manager` | Optional cluster-wide CRDs, webhooks and controller in `cert-manager`. Explicitly approve cluster Secret access and certificate issuance permissions. Keep issuance under site approval policy. |
| `application-certificate` | Namespaced `Certificate/application-tls` in `servitor-apps`. A ready site `Issuer` there or approved `ClusterIssuer` must exist. The controller writes the TLS Secret and rotates its private key. This does not configure a Gateway listener. |
| `trust-manager` | Optional controller in `trust-system` with cert-manager issuing webhook TLS. Managed targets are scoped to `servitor-apps`; Secret targets are disabled. Restrict the trust namespace, where the controller can read Secrets. |
| `trust-bundle` | Cluster-scoped `Bundle/platform-ops-roots` reads **public roots only** from `ca.crt` in the named ConfigMap in the controller's trust namespace. The namespace owner must label `servitor-apps` with `platform-ops/trust=enabled`. Only that namespace matches. Consumers must actually mount and use the resulting `platform-ops-roots` ConfigMap. |
| `reloader` | Optional managed controller **in `servitor-apps` only**. It can watch local Secrets and ConfigMaps and patch workloads. Opt in on workload metadata with e.g. `secret.reloader.stakater.com/reload: application-credentials`. No automatic namespace-wide reload; Jobs and CronJobs are excluded. Review Pod-template annotation drift with the delivery owner. |

## Delivery and verification

Run `just plan "$SITE" secret`, `just render --site "$SITE" secret` and `just preflight "$SITE" secret`. Review the namespace and controller grants before [promotion](../deployment/platform.md). Wait for controller APIs before bindings. The cert-manager startup check runs after install and upgrade. For [offline delivery](../deployment/air-gapped.md), include selected pinned charts, CRDs, controller and hook images and the ACME solver image if installing cert-manager. A mirrored image does not make a public ACME endpoint reachable; qualify local PKI and backend connectivity independently.

```sh
kubectl --kubeconfig "$SITE/kubeconfig" -n servitor-apps get secretstore application-store
kubectl --kubeconfig "$SITE/kubeconfig" -n servitor-apps get externalsecret application-credentials
```

Require `Ready=True`, current refresh time and a successful consumer connection. Check an unauthorized namespace and backend path are denied in isolation. If selected, confirm Certificate readiness, Bundle `Synced=True`, served TLS chain and successful reload. Follow the [rotation runbook](../runbooks/secret-rotation.md) for runtime evidence; do not print Secret data.

## Migration and rollback

Move former `edge.roots` to `values.trust-bundle.roots`. The Bundle retains the old name, **not** the old release owner. Inventory the prior Helm record, trust source namespace, all target namespaces and ConfigMap owner references. Arrange separate continued distribution for previous consumers outside `servitor-apps`. Do not let the new release adopt the old Bundle implicitly.

Follow the [provider handoff](../runbooks/provider-migration.md). Inspect creation/deletion policies, actual target owner references, finalizers and any shared CRDs. `Retain` alone does not prevent Kubernetes garbage collection on owner deletion. Stage an independently named target, verify reload, switch consumers, fence the old writer and retain a protected rollback path. Before revocation revert consumer references to a still-valid old target if needed. After revocation issue new material; never restore compromised credentials or blindly remove the old controller.
