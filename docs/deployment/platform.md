# Install and operate RKE2 applications

Start from the verified ZIP. It contains digest-locked charts in `.cache/charts`
and the generated dashboard ConfigMaps. From a checkout, first run `just charts`
on a connected host. This uses Helm, vendir and `kubectl kustomize`; rendering
and installing use the local archives, not a chart repository. Use the pinned
Helm and Helmfile tools, Python 3.14 and PyYAML 6.0.3. Keep the site directory
and its backups outside the checkout and the ZIP.

**Disconnected controllers:** follow the [offline setup](air-gapped.md) first.
Prefix every `just` command below with `bash scripts/offline/run.sh`, for example
`bash scripts/offline/run.sh just render "$SITE"` and
`bash scripts/offline/run.sh just install "$SITE"`. The launcher sets
`PLATFORM_OFFLINE=1` to use the bundled `python3` instead of `uv run` and
prepares the required tools and wheels. Do not run `just charts` offline.

## Select a site

Set `SITE` to a private absolute directory. After [verifying RKE2](rke2.md),
initialize **a new site only**:

```sh
umask 077
mkdir -m 700 "$SITE"
cp kubernetes/site.example.yaml "$SITE/site.yaml"
just kubeconfig
install -m 600 infrastructure/rke2/kubeconfig "$SITE/kubeconfig"
```

Use a trusted, single-context kubeconfig. Its API URL must match `server`
exactly, including the port. The installer checks the endpoint and Ubuntu
22.04 node OS images. Replace example domains, addresses, storage classes,
identity and registry settings, or remove unused example values. Keep secrets
out of `site.yaml`, rendered output shared with others and command histories.

Only for an isolated lab using the supplied `ops-01` DNS zone, explicitly set
`useExampleLab: true` in the private site file to allow `example.internal`.
The kubeconfig and node checks still apply. Do not set this on production sites.

The [example](../../kubernetes/site.example.yaml) selects `core`. It installs
Reloader, certificate and trust management, MetalLB, Gateway API, kgateway,
the application edge, snapshot controller, VolSync, node-exporter and
kube-state-metrics. RKE2 manages Cilium, CoreDNS and Metrics Server. The
example DNS server has a static zone: **ExternalDNS is skipped**. Point the
application wildcard at the Gateway address. For a writable delegated zone,
remove `external-dns` from `skip`, supply the provider's scoped credentials,
set `domainFilters` and choose a unique `txtOwnerId`.

## Choose profiles

`profiles` selects groups from the [ordered catalog](../../kubernetes/profiles.yaml).
Keep `core` in the list unless those prerequisites are managed separately.
`enable` opts into additional releases in the selected profiles. `skip` omits
site-owned components. Neither changing a profile nor skipping a release
uninstalls it. `values` maps release names to Helm overrides; lists replace
chart defaults. Review the [shared service examples](../design/shared-services.md)
before moving workloads into this cluster.

| Selection | Private inputs and decisions |
| --- | --- |
| `core` | Reserve an unused MetalLB L2 range and a delegated application domain. In `security-system` create `site-issuing-ca` (intermediate CA TLS Secret) and `site-roots` (ConfigMap key `ca.crt`). Label consuming namespaces `platform-ops/trust=enabled`. For the example RFC 2136 provider, put Secret `external-dns`, key `tsig-secret`, in `networking-system`. |
| `core` storage and scheduling | Provide enterprise CSI; skip `snapshot-controller` if the CSI installation already owns it and the snapshot CRDs. Configure VolSync sources and destinations privately. Only add `descheduler` to `enable` after reviewing eviction policy. |
| `database` | CloudNativePG operator. To create a database, enable both `plugin-barman-cloud` and `postgres`. In `database-system` create `db-owner` (basic-auth, username matching the database owner) and `backup-s3` (`accessKeyId`, `secretAccessKey`). Reserve a fresh off-cluster prefix. |
| `identity` | In `security-system` supply `authentik-config` with `AUTHENTIK_SECRET_KEY` and `AUTHENTIK_POSTGRESQL__HOST`, `AUTHENTIK_POSTGRESQL__NAME`, `AUTHENTIK_POSTGRESQL__USER`, `AUTHENTIK_POSTGRESQL__PASSWORD`. Use external PostgreSQL or wait for `platform-db-rw.database-system.svc` first. |
| `storage` | Optional in-cluster SeaweedFS, not required for external S3. In `storage-system` create `seaweedfs-s3`, key `seaweedfs_s3_config`, with scoped [identities](https://github.com/seaweedfs/seaweedfs/wiki/Amazon-S3-API). Provide three eligible nodes and persistent CSI storage for master, filer and volumes. |
| `collaboration` | Provide a separate Multica database with pgvector. In `servitor-apps` create `multica-secrets` with `JWT_SECRET`, `DATABASE_URL` and the chosen login integration keys. Restrict allowed emails; keep public signup disabled. |
| `observability` | In `monitoring-system` create `relay-token` (`token`) and `relay-target` (`NOTIFICATION_URL`, a Chaski Apprise URL). Configure the probe, CA trust and Grafana image. Enable `smartctl-exporter` only on suitable hardware. |
| `external-telemetry` | Set `externalTelemetry` to a private HTTPS origin. In `monitoring-system` create `telemetry-client` with `ca.crt` and a write-only `token`. Authorize `/api/v1/write` for metrics and `/insert/native` for logs. |

For example, to add a local database and collaboration:

```yaml
profiles: [core, database, collaboration]
enable: [plugin-barman-cloud, postgres]
skip: [external-dns]
```

Pre-create namespaces needed for these private inputs. Limit write access to
namespaces running privileged speakers, exporters or host log collectors.
Set `values.postgres.imageName` to the approved PostgreSQL image before creating
`platform-db`. The example matches CloudNativePG 1.31.0's default. Keep the
database major version stable across operator updates. If using a different
repository, allow it in Zot or import it before deployment.
The first PostgreSQL backup starts immediately. Configure
`values.postgres.retentionPolicy` (default `30d`) and `values.postgres.schedule`
(six fields including seconds, default `0 0 2 * * *`). Verify WAL archiving,
backup completion and restore to a separate database.

Choose **one** telemetry mode. `observability` uses the stack's VMAgent and
local VictoriaLogs. `external-telemetry` uses standalone VMAgent and the same
collector release with remote destinations. Both use the core exporters.
Before switching, plan retention, back up local data and retire the old agent
or stack under separate approval. The installer rejects a conflicting release;
it does not remove one. Scope RBAC and filter sensitive logs at source.

For local observability, build and publish the Grafana image while connected:

```sh
docker build -t "$GRAFANA_IMAGE" kubernetes/dashboards
docker push "$GRAFANA_IMAGE"
```

The [Dockerfile](../../kubernetes/dashboards/Dockerfile) verifies the VictoriaLogs
plugin archive. Set `values.observability.grafanaImage` to the staged image,
provide pull credentials and keep custom boards in separate folders with
unique UIDs.

## Render, install and verify

```sh
just render "$SITE" > "$SITE/rendered.yaml"
just images "$SITE"
just render --site "$SITE" edge
just install "$SITE"
```

Run the equivalent `python3 kubernetes/releases.py` commands with the same
arguments (`prepare` instead of `charts`) when using preinstalled tools.
Without a site, `render` exercises the compatible examples, including optional
releases and local observability. Use `just render victoria-metrics-agent victoria-logs-collector`
to inspect external forwarding instead. `just images` inventories both modes,
excluding the private Grafana build. With a site, `images` includes configured
images for that selection. It lists literal `image` and `imageName` fields,
including the PostgreSQL image. Also stage RKE2 images, Gateway proxies, backup
tools, VolSync movers and other images created at runtime by operators.
Rehearse with public egress blocked.

Installation requires an explicit site. Helmfile renders the entire selection
before applying releases in catalog order. To stage a subset, name the releases,
for example `just install "$SITE" cert-manager trust-manager`. Include dependencies
or provision them first. For `multica-route`, always select both dependencies
in the same command: `just install "$SITE" edge multica multica-route`. The full
run omits the route if either dependency is skipped. Set
`values.multica.backend.config.appUrl` to HTTPS on port 443 exactly one DNS label
below `values.edge.domain`, for example `https://multica.apps.example.internal`.

Helm success does not imply operator-managed resources are ready. Follow the
[core acceptance checks](../design/core.md#acceptance). Verify local dashboards
or fresh metrics and logs at the remote destination, including a sample from
each node. For Multica, register a runtime on a dedicated worker and complete
a task. For SeaweedFS, verify both `standard` and `important` buckets; never
expose the raw filer or master API publicly.

On failure, inspect Helm status, events and resource conditions with
`$SITE/kubeconfig`. Correct and reapply the affected selection. Before upgrading,
back up data and review CRD changes separately. Helm rollback does not revert
CRDs or restore databases. Do not rerun machine bootstrap to upgrade releases.
