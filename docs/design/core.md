# Stage one: Core infrastructure

## Release boundary

Production downloads a specific [field pack](../deployment/rke2.md#field-installation),
verifies its checksum and adds site configuration and applications privately.
No repository checkout, in-cluster Git synchronizer or continuous upstream
access is required. Operators promote a new release explicitly. Record the
pack tag, checksum and site configuration revision together for each deployment.

The pack includes [Talos provisioning](../deployment/talos.md), Ansible,
both RKE2 binary archives, [pinned charts](../../platform/charts.lock.yaml),
CRDs, dashboard sources and defaults. `just bootstrap` operates on the GPU
cluster only. Each three-member etcd group needs two members for quorum.
A shared hypervisor remains a single failure domain.

Use [release commands](../deployment/platform.md) for image discovery and
component installation. Keep the release defaults intact. Apply
site values separately and install site applications only after Core passes
its checks. The site supplies image mirrors, secrets, storage and addressing.
A binary pack alone is not an offline image or OS package repository.

## Cluster boundaries

Use independent control planes, credentials and recovery plans. The Talos
cluster hosts shared services. The GPU cluster runs RKE2 on Ubuntu Server
22.04 LTS. It consumes approved infrastructure endpoints over authenticated
connections, not through shared Kubernetes credentials or cluster-local DNS.
Machine provisioning does not install shared applications. The operator
selects Helm releases explicitly; no controller tracks this Git repository.

Neither cluster hosts an image registry (Harbor, Zot, Hangar or equivalent).
Use an external registry or preloaded images. RKE2's built-in P2P mirror
shares cached images between eligible peers; it does not supply the first
copy or replace the authoritative registry. No separate P2P chart is needed.

## Namespace and component ownership

CRDs and classes are cluster-scoped. Install a single compatible owner per
cluster. Keep enterprise CSI controllers in their vendor-supported namespace.

| Namespace | Infrastructure (Talos) | GPU (RKE2) |
| --- | --- | --- |
| `kube-system` | Cilium, CoreDNS, Metrics Server, Descheduler, Reloader | RKE2-managed Cilium, CoreDNS and Metrics Server; built-in P2P image sharing |
| `network-system` | MetalLB (Layer 2), Gateway API CRDs, kgateway CRDs and kgateway, ExternalDNS | Consume site-routable endpoints |
| `storage-system` | SeaweedFS, snapshot-controller and snapshot CRDs, VolSync | Consume SeaweedFS through approved endpoints |
| `security-system` | cert-manager, trust-manager, Authentik | Provision site trust independently for initial connections |
| `database-system` | CloudNativePG operator and CRDs | No shared database operator |
| `monitoring-system` | VictoriaMetrics, VictoriaLogs, Grafana and integrations below | VMAgent, node-exporter, kube-state-metrics and log forwarding |
| `servitor-apps` | Multica web and backend | No required runtime placement |

Use MetalLB as the sole Layer 2 advertiser. Restrict ExternalDNS to delegated
zones. Use cert-manager for issuance and trust-manager for public CA bundles
in selected namespaces, not private keys. Bundle distribution stops at the
cluster boundary. Authentik may use CNPG or an external PostgreSQL endpoint.

Run the Multica runtime wherever it can securely reach the backend. Prefer
one dedicated worker initially, inside or outside Kubernetes. The web and
backend deployments do not require that worker to host a control plane.

### Storage policy

Back SeaweedFS master, volume server and filer metadata storage with enterprise
CSI volumes. Provide S3 through the S3 gateway and filesystem access through
the filer. Assign separate volume collections for each [replication policy](https://github.com/seaweedfs/seaweedfs/wiki/Replication):

- Standard workloads: `000`, one total data copy.
- Important workloads: `001`, two total copies on distinct volume servers
  in the same logical rack. Schedule those servers on different nodes.

These are data copies, not pod counts or CSI redundancy settings. Monitor
under-replication and test repair. Back up filer metadata and data outside
the primary storage failure domain. Neither replication nor CSI snapshots
replace independent backups. Use VolSync for eligible PVCs.

## Monitoring components

Adapt the `home-ops` monitoring layout without importing site endpoints,
credentials or routing rules.

| Component | Stage-one scope |
| --- | --- |
| `prometheus-crds` and VictoriaMetrics Operator | Install required CRDs before monitors and rules. Run one operator with Prometheus resource conversion enabled; disable the stack's duplicate operator. |
| `victoria-metrics-k8s-stack` | VMAgent scrapes metrics, VMSingle stores them, VMAuth controls access and VMAlert evaluates rules. Use the stack's bundled Alertmanager, not a second installation. |
| `node-exporter` and `kube-state-metrics` | Install separately and disable their bundled copies. Collect host saturation, node readiness and workload availability. |
| `blackbox-exporter` | Probe approved DNS, HTTP and TLS endpoints from inside the cluster. |
| `smartctl-exporter` | Enable only where disks expose SMART data. |
| `victoria-logs` | Collect logs from both clusters through authenticated ingestion. Label logs and metrics by cluster, redact secrets before forwarding and define retention separately. |
| `ServiceMonitor`, `PodMonitor`, `ScrapeConfig` and `PrometheusRule` | Cover the API server, kubelets, exporters and selected workloads. Adapt external scrape targets to each site. Omit kube-proxy targets. |
| `silence-operator` and `webhook-relay` | Manage time-limited maintenance silences and relay Alertmanager notifications to approved receivers. |

### Grafana and dashboard sources

Run one Grafana instance managed by Grafana Operator. Disable the VictoriaMetrics
chart's Grafana and default dashboards. Provision VictoriaMetrics as the
Prometheus-compatible data source through `GrafanaDatasource`. Provision
VictoriaLogs separately with its Grafana data source plugin.

- **Release maintainers:** the five boards in `platform/dashboards/source/`
  are original [MIT-licensed](../../LICENSE) sources pinned by the release
  revision. Vendir stages local files; its directory lock does not hash them.
  The pack includes their `platform/dashboards/SHA256SUMS`. For any future
  external board, pin its upstream revision and digest and include its license.
- **Provisioning:** use Kustomize `configMapGenerator` with `disableNameSuffixHash: true`.
  Group dashboards with `GrafanaFolder` and reference each JSON key through
  `GrafanaDashboard.spec.configMapRef`. Map dashboard inputs to VictoriaMetrics.
- **Production teams:** maintain your own JSON in private site configuration.
  Use separate folders and unique dashboard UIDs for service objectives,
  application latency and accelerator utilization. Copy a baseline board under
  a new UID before customizing it; reconciliation can overwrite UI edits.

## Installation order and acceptance

1. **Baseline.** Verify Talos and RKE2 independently. Run `just verify` only against RKE2. Confirm peer image sharing after preloading one eligible node. On Talos, test Reloader with an opted-in deployment.
2. **Storage.** Test provisioning and remounting a PVC through enterprise CSI. Where enabled, restore a snapshot to a new PVC and independently restore a VolSync copy. Compare file contents. Neither test replaces an etcd backup.
3. **Service exposure.** Reserve unused addresses outside DHCP, node IPs and the RKE2 API endpoint. Confirm the network permits speaker failover. Test a LoadBalancer IP from another host before bringing up kgateway.
4. **HTTPS.** Install cert-manager and configure the issuer, then create the Gateway and a test HTTPRoute. Require `Programmed` and `Accepted` respectively, and verify the hostname and certificate chain from an external client.
5. **Database and identity.** Restore a CNPG backup into an isolated cluster and verify data before accepting the database service. Test Authentik sign-in against a sample client.
6. **Monitoring.** Confirm fresh samples from every node and expected scrape target. Trigger a test alert, verify delivery through the relay, check that a scoped silence suppresses it and confirm delivery resumes after expiry.

7. **Dashboards and logs.** With public egress blocked, verify fresh metrics and a test log from each cluster. Reapply the baseline and confirm a site-owned dashboard remains unchanged.
8. **Shared services.** From a GPU client, test S3 and filesystem reads and writes, inspect both volume copy policies and run one Multica task on the designated worker.

**Accelerator hosts:** target [standalone Ascend servers on Ubuntu 22.04](../deployment/hosts.md#standalone-ascend-servers).
Keep vendor drivers and NPU integration separate from the common network
and storage baseline. No Fusion or SuperNode topology is assumed.

Stage two adds model serving and accelerator scheduling. NPU drivers and
runtime integrations remain site-owned.
