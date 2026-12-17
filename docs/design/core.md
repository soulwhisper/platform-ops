# Stage 1: cluster core

On three schedulable servers RKE2 owns Cilium (kube-proxy replacement),
CoreDNS, Metrics Server and embedded peer-to-peer image distribution. Do not
install duplicate charts. P2P needs an initial image source. No in-cluster
registry, Git reconciler or default ingress controller is required.

| Namespace | Responsibility |
| --- | --- |
| `kube-system` | Reloader for opted-in workloads. Descheduler is optional; avoid evicting long-running accelerator workloads. |
| `networking-system` | MetalLB L2, Gateway API and kgateway CRDs, kgateway, Gateway, ExternalDNS. No BGP, FRR or Cilium L2 advertisements. |
| `security-system` | cert-manager issues certificates. trust-manager distributes public trust bundles, not private keys. Hosts need initial trust independently. |
| `storage-system` | Integrate enterprise CSI. Use one owner for snapshot CRDs and controller. VolSync requires an independent repository. |
| `monitoring-system` | node-exporter and kube-state-metrics. Choose local observability or external forwarding, not both. |

Select site values and approved profiles as described in [deployment](../deployment/platform.md).
Shared [database, storage and identity examples](shared-services.md) are optional.
Cluster-scoped CRDs, classes and admission webhooks need a single owner, even
when the components using them live in different namespaces.

## Acceptance

1. Run `just verify`. Confirm DNS from a Pod and Service reachability from a different node. Test peer pulls with one eligible preloaded peer.
2. Confirm Reloader restarts an opted-in test workload only after its referenced configuration changes.
3. Provision and remount an enterprise CSI volume. Where enabled, restore a snapshot and an independent VolSync copy to new volumes; compare contents.
4. Verify MetalLB reachability and speaker failover from a LAN client. Check Gateway `Programmed`, route `Accepted`, external DNS and the certificate chain. Limit DNS writes to delegated zones.
5. Verify fresh samples on every node and send a test log. Trigger an alert, exercise a scoped silence and check that notifications resume. Repeat with public egress blocked.

## Grafana and dashboard sources

The [local observability example](shared-services.md) uses Grafana Operator,
not the stack's bundled Grafana. Vendir stages the original JSON under
`kubernetes/dashboards/source/`. The release records SHA-256 checksums;
Kustomize builds stable ConfigMaps for GrafanaDashboard references. Stage the
VictoriaLogs plugin inside the approved Grafana image before disconnecting.
Keep production dashboards in private configuration, with distinct UIDs and
folders. Do not rely on UI edits to managed dashboards surviving reconciliation.
