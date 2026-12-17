# Deploy customer SKS extensions

Obtain a trusted **single-context** kubeconfig for the existing user-facing
workload cluster. Do not use the SKS management cluster. Sunmao is an independent
product: its backend is normally invisible here. Never request its kubeconfig,
enumerate its workloads, manage its nodes or integrate with its internal storage.
No AI credential, service check or vendor management connection is part of install.

## Prepare the controller

Use the versioned ZIP or install the tools in `.mise.toml` and run `just charts`
from a connected checkout. For [offline operation](air-gapped.md), prefix commands
with `bash scripts/offline/run.sh` and do not fetch charts. Protect rendered files.

```bash
umask 077
export SITE=/srv/private/customer-apps
mkdir -m 700 "$SITE"
cp kubernetes/site.example.yaml "$SITE/site.yaml"
read -rp 'Approved customer SKS kubeconfig path: ' APP_KUBECONFIG
install -m 600 "$APP_KUBECONFIG" "$SITE/kubeconfig"
```

Obtain the expected `server` (HTTPS origin), `context`, exact `kubeVersion`
(numeric patch without vendor suffix) and `namespaceUID` of the pre-existing
`networking-system` namespace independently from the SKS owner. Check the
kubectl client is within one minor of the server. Set `target: customer-sks`
and `workloadArchitectures` for eligible application workers, **not** model
servers. Replace example addresses and remove unused example overlays. Only
isolated labs may set `useExampleLab: true` to allow `example.internal`.
A rebuilt namespace or cluster requires renewed approval. The pins prevent
mistargeting; they do not prove product identity or grant authorization.

## Plan ownership

Select `profiles` from [applications](../../kubernetes/profiles.yaml) and
[telemetry](../../kubernetes/telemetry.yaml). `enable` adds optional releases;
`skip` excludes existing controllers. Neither removes an installed release.
Review CRDs, RBAC and webhooks with the owner before granting installation
rights. If `kube-system` is restricted, skip Reloader and use site automation.
Pre-create namespaces for referenced Secrets and labels. Never put credentials
in the YAML. List overrides replace defaults.

| Profile | Required handoff |
| --- | --- |
| `core` | Label only approved namespaces `platform-ops/reload=enabled` and annotate workloads for Reloader. Supply `site-roots` ConfigMap (`ca.crt`) in the trust-manager trust namespace, normally `security-system`. Label consumers `platform-ops/trust=enabled`. Use enterprise issuers and scoped External Secrets stores. Skip existing cert-manager, trust-manager or external-secrets controllers. |
| `security` | Kyverno and a namespaced baseline Audit policy. Label `servitor-apps` with `platform-ops/policy=audit`. Review reports before any enforcement. |
| `database` | CNPG; enable `postgres` and `plugin-barman-cloud` together for the example. Provide `database-system/db-owner` basic-auth with username matching the database, and `backup-s3` with `accessKeyId`, `secretAccessKey`. Use a fresh independent prefix and a supported storage class. Verify immediate and scheduled backups and WAL restore. |
| `identity` | Optional Authentik. Supply `security-system/authentik-config` with `AUTHENTIK_SECRET_KEY` and `AUTHENTIK_POSTGRESQL__HOST`, `__NAME`, `__USER`, `__PASSWORD` under the same prefix. |
| `collaboration` | Separate PostgreSQL with pgvector, `servitor-apps/multica-secrets` with `JWT_SECRET`, `DATABASE_URL` and login credentials. Restrict allowed emails. Run the Runtime on a separate isolated worker. |
| `recovery` | VolSync and a scheduled Restic snapshot of an existing `servitor-apps` PVC. Supply compatible snapshot/storage classes and repository Secret with `RESTIC_REPOSITORY`, `RESTIC_PASSWORD` and scoped destination credentials. Check last successful sync and rehearse recovery into a new claim. |

For recovery set `values.application-backup.repository` to the Secret name
(`application-restic` in `servitor-apps` in the example).

For Multica include `core`, `collaboration` and the `edge` release. Set the
HTTPS app URL to one label below `values.edge.domain`. In `gateway` mode name
an existing Gateway in `networking-system` and its HTTPS listener. In `ingress`
mode set `ingressClass`, `tlsSecret` and `annotations` from the LB owner.
Set `entryServiceAnnotation` to the annotation key whose value names the
existing LoadBalancer Service in `servitor-apps`. Neither mode creates a VIP pool.
Enable `external-dns` only for a delegated zone with unique TXT owner and
`networking-system/external-dns` Secret (`tsig-secret`). Static DNS needs no controller.

## Preflight access

`just preflight` and `just install` both run the [target checks](../../kubernetes/releases.py)
against the customer SKS API. Allow API discovery, `GET /version` and `get` on
the `networking-system` Namespace for its UID. Grant the additional reads below
only for selected releases. These are not the write permissions needed for install.

| Selection | Additional reads |
| --- | --- |
| `multica-route` with Gateway | Get the named Gateway in `networking-system` to check the HTTPS listener. |
| `multica-route` with Ingress | Get the cluster-scoped IngressClass and the named TLS Secret and entry Service in `servitor-apps`. Restrict Secret access by resource name: checking its type still requires permission to read the entire Secret. |
| `postgres` or Multica uploads with a storage class | Get the referenced cluster-scoped StorageClass. |
| `application-backup` in `recovery` | Get the named StorageClass and VolumeSnapshotClass (both cluster-scoped) and the source PersistentVolumeClaim in `servitor-apps`. |
| `observability-full` or `external-telemetry` with a metrics agent | Helm lists releases in `monitoring-system` to detect a competing agent. With Helm's default storage this requires listing Secrets in that namespace. Review this broader permission separately. |

## Render and deploy

```bash
just render --site "$SITE" > "$SITE/rendered.yaml"
just images "$SITE"
just preflight "$SITE"
# Only after review and deployment approval:
just install "$SITE"
```

Without a site, `just render` exercises optional examples, not the default
installation. To stage a subset append release names. Keep `edge multica
multica-route` together. Preflight renders before checking target identity,
version and referenced route/storage prerequisites. Install repeats preflight
before Helmfile sync. Inspect [application acceptance](../design/core.md#acceptance).
Rollback requires prior values, matching CRDs and independent backups; Helm
rollback does not restore data. See [fallback](../runbooks/fallback.md).

## Optional Sunmao API acceptance

Use a separate private directory, no kubeconfig. Create `inference.yaml` with
only `baseURL: https://models.example.internal/v1` (replace with the authorized
HTTPS API base) and `model: approved-alias`. Provision `inference.token` with
a scoped application token, mode 0600, and optionally `inference-ca.crt`.

- `just check-inference /srv/private/model-client` checks the alias via GET `/models`.
- Only with approval, `just test-inference /srv/private/model-client` sends one
  synthetic chat request, consumes quota and checks for a nonempty reply.

No retries, redirects, public fallback or response logging. Confirm provider
routing and prompt retention policy before use. A successful call does not
certify hardware, driver support, quality or recovery.
