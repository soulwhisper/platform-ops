# Install and operate platform releases

Start from the verified archive. It includes digest-locked charts and five
original Grafana boards. A checkout needs `just charts` on a connected host
first. Pre-stage mise tools, Python 3.14 and PyYAML 6.0.3 in the controller's
uv cache. Set `UV_OFFLINE=1` for isolated installs. The clusters never need
access to this repository or a chart source.

## Select a target

Use a private absolute directory (`$SITE`) outside the pack with
[site.yaml](../../platform/site.example.yaml), `infra/kubeconfig` from
[Talos](talos.md) and `gpu/kubeconfig` from [RKE2](rke2.md). After
`just kubeconfig`, copy the GPU file with `install -m 600 infrastructure/rke2/kubeconfig "$SITE/gpu/kubeconfig"`.
Use trusted single-context kubeconfigs. Each server URL must exactly match
its `site.yaml` entry. The installer also checks node OS names.

Replace all example domains, addresses, identity settings and CSI classes.
`values` maps release names to Helm overrides. Lists replace defaults. `enable`
opts into optional releases; `skip` excludes existing site-owned controllers
or dependencies. Neither uninstalls anything. Keep secrets out of values and
rendered logs. The catalogs define installation order:
[infra](../../platform/infra.yaml) and [gpu](../../platform/gpu.yaml).

```sh
just render infra --site "$SITE" > "$SITE/infra/rendered.yaml"
just images infra --site "$SITE"
just images gpu --site "$SITE"
```

Omit `--site` to use the examples, including optional charts. Append release
names to limit output, for example `just render infra cilium`. Installation
always requires a private site directory.

`images` lists literal image fields, not images chosen dynamically by operators.
Also stage Talos/RKE2 images, kgateway proxies, database, backup, VolSync mover,
VictoriaMetrics operator-managed images and your Grafana build. Rehearse in
an isolated network. Keep a dedicated backup of all site inputs.

## Site prerequisites

Pre-create the namespaces listed in the [inventory](../design/core.md#namespace-and-component-ownership)
for enabled components. On Talos, review Pod Security exemptions for MetalLB
speakers, node exporters and host log collectors. Where required label only
`network-system` and `monitoring-system` with `pod-security.kubernetes.io/enforce=privileged`
and restrict write access. Provide a default enterprise CSI StorageClass.

| Namespace | Private inputs before installation |
| --- | --- |
| `security-system` | `site-issuing-ca` TLS Secret for an intermediate CA; `site-roots` ConfigMap key `ca.crt`. Label consuming namespaces `platform-ops/trust=enabled`. `authentik-config` Secret with `AUTHENTIK_SECRET_KEY`, `AUTHENTIK_POSTGRESQL__HOST`, `AUTHENTIK_POSTGRESQL__NAME`, `AUTHENTIK_POSTGRESQL__USER` and `AUTHENTIK_POSTGRESQL__PASSWORD`. |
| `network-system` | Reserved L2 pool and delegated zone. Replace the example ExternalDNS provider and Secret reference with a scoped account. |
| `storage-system` | `seaweedfs-s3` Secret key `seaweedfs_s3_config` containing [S3 identities](https://github.com/seaweedfs/seaweedfs/wiki/Amazon-S3-API) with scoped permissions. Check three eligible nodes for volume placement. Configure VolSync sources and destinations privately for selected PVCs. |
| `database-system` | For `postgres`, enable `plugin-barman-cloud`. Provide `db-owner` basic-auth Secret (`username` matching database owner, `password`) and `backup-s3` (`accessKeyId`, `secretAccessKey`). Reserve a fresh off-cluster prefix. Test restore and WAL archiving. Authentik can use `platform-db-rw.database-system.svc`; skip both optional releases for external PostgreSQL. |
| `monitoring-system` | On infra create `relay-token` (`token`), `relay-target` (`NOTIFICATION_URL`, Chaski Apprise URL). Share one dedicated `telemetry-client` Secret key `token` across both clusters, adding `ca.crt` on GPU. Keep separate from administrator credentials. Expose only the two authenticated VMAuth write paths over TLS. |
| `servitor-apps` | Supply a separate Multica database with pgvector. Create `multica-secrets` with `JWT_SECRET`, `DATABASE_URL` and the optional integration keys referenced by the chart. Configure allowed emails and an approved login method. Do not enable public signup. |

Build the Grafana image on a connected machine with `docker build -t "$GRAFANA_IMAGE" platform/dashboards` and publish it to your external registry. Set `observability.grafanaImage` to that image. Supply any required registry pull credentials. The [Dockerfile](../../platform/dashboards/Dockerfile) verifies the VictoriaLogs plugin ZIP. Keep custom boards under different UIDs and folders.

The first CNPG backup starts immediately. Set `postgres.retentionPolicy`
(default `30d`) and `postgres.schedule` (six fields including seconds,
default `0 0 2 * * *`) under `infra.values`. Confirm that the first backup
completed before attempting a restore.

## Apply and check

```sh
just install infra "$SITE"
just install gpu "$SITE"
```

The installer validates and renders selected charts before making Helm changes.
To stage only specific releases, append names, for example `just install infra "$SITE" cert-manager trust-manager`. Include their dependencies first.

When selecting `multica-route`, include both dependencies in the same command:
`just install infra "$SITE" edge multica multica-route`. A full run omits the
route if either dependency is skipped. Set `multica.backend.config.appUrl`
to an HTTPS URL on port 443 exactly one label below `edge.domain`. For
`apps.example.org`, use `https://multica.apps.example.org`, not the domain
itself or a nested host such as `team.multica.apps.example.org`.

Wait for operator-managed resources separately: Helm success does not imply
PostgreSQL, Gateways or dashboards are ready. Follow the [acceptance checks](../design/core.md#installation-order-and-acceptance).

Register the Multica runtime on one dedicated worker using the site backend
URL. Provide secure, site-routable access to SeaweedFS; never expose the raw
filer or master API publicly. Test both `standard` and `important` buckets.
For telemetry, verify GPU-originated data at the destination before relying
on alerts. Scope monitoring RBAC and filter sensitive application logs at source.

On failure stop at the affected release. Inspect Helm status, events and CR
conditions with the matching kubeconfig. Reapply the corrected selection.
Before promoting another pack, back up data and review CRD changes separately;
Helm rollback does not revert CRDs or restore databases. Do not use the
machine bootstrap steps to upgrade an existing cluster.
