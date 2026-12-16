# Field preparation checklist

Use this before scheduling an installation. Keep the completed copy in the
site's private records, not in the release pack. For each item record the
owner, resource ID or endpoint, capacity or version, verification date and
evidence. Record secret references, never credentials. Mark optional items
not applicable with a reason.

## Two-cluster prerequisites

- [ ] Reserve distinct Talos infrastructure and Ubuntu Server 22.04 LTS RKE2
  GPU environments. Separate API endpoints, credentials, network ranges and
  etcd backups. Store Talos machine configuration and recovery keys securely.
- [ ] Provide DNS, TLS trust and scoped routes for SeaweedFS S3 and filesystem
  access, telemetry ingestion and Multica runtime connections. Test access
  without relying on another cluster's internal DNS.
- [ ] Supply images externally or preload both environments. For RKE2 P2P,
  allow TCP 5001 and 9345 between participating nodes. Keep peer traffic private.

## Before RKE2 bootstrap

- [ ] **Release owner:** select an approved pack tag and checksum. Retain the
  original archive, site configuration revision and last known-good release.
  Identify who can approve changes and who can recover the environment.
- [ ] **Compute:** reserve [three servers](hosts.md), CPU, RAM, SSD capacity,
  datastore headroom and physical failure domains. Record machine identities,
  OS, architecture, kernel, disk UUIDs and mounts. Confirm console access and
  reboot persistence before installing. Budget separately for image imports,
  logs, local snapshots and concurrent workloads.
- [ ] **Controller:** provide a trusted management host with SSH, verified host
  keys, non-interactive sudo on each server and a secure location for the
  private [inventory](inventory.md), admin kubeconfig and recovery material.
- [ ] **Addressing:** reserve three fixed node IPs, hostnames, VLAN, gateway and
  DNS records. Check pod and Service ranges against site routes, VPNs and
  other clusters. Verify forward resolution and synchronized time using site
  DNS and NTP servers. Check the effective MTU including VXLAN overhead.
- [ ] **Connectivity:** test the [required network paths](hosts.md#network-paths)
  in both directions where applicable. For a stable API endpoint, provision
  TCP forwarding on 6443 and 9345 before bootstrap. Confirm the seed can
  serve as the only healthy backend. Exclude internal endpoints and cluster
  ranges from outbound proxies.
- [ ] **Supply and trust:** verify access from the actual controller and nodes
  to their package sources, registries and backup destinations. Distribute
  trusted CA roots and scoped credentials. For disconnected sites complete
  the offline checks below before starting any server.

## Backup and recovery destinations

Choose destinations outside the cluster and its primary storage failure
domain. They must remain accessible when Kubernetes and in-cluster identity
services are unavailable. Bootstrap does not configure these backups.

| Protect | Suggested site destination | Recovery evidence |
| --- | --- | --- |
| RKE2 etcd snapshots | Encrypted, versioned off-cluster S3-compatible bucket or secured backup server | Restore a snapshot in an isolated environment and verify API objects. |
| Matching RKE2 server token, backup keys and CA recovery material | Independently accessible secret vault with restricted emergency access | Retrieve the token version matching the snapshot and verify decryption. |
| Persistent volumes | VolSync repository on independent storage; CSI snapshots for short-term recovery | Restore a new PVC and compare file contents. A snapshot on the same array is not an independent backup. |
| PostgreSQL and identity data | Database-native backups and WAL archive in a separate protected bucket | Restore to a chosen time and verify application login. |
| Site configuration and release artifacts | Private versioned configuration store and immutable artifact archive | Rebuild the controller inputs and verify checksums without public access. |

- [ ] Agree on acceptable data loss (RPO), restore time (RTO), schedules,
  retention, encryption, immutability and capacity for each dataset. Assign
  an owner for failed or stale backups. Test write, read and restore access.
- [ ] Before accepting persistent workloads, record a recovery exercise with
  the actual elapsed time and recovered data timestamp. See [recovery
  boundaries](rke2.md#retry-and-recovery-boundaries).

## Air-gapped images and artifacts

The pack includes both RKE2 **binary** archives, not the container images.
Prepare a transfer manifest with source, version, architecture, digest and
internal destination. Verify it before export and after import.

- [ ] **Controller:** stage Bash, OpenSSH, mise, the [pinned tools](../../.mise.toml),
  Python 3.14, the [exact Ansible and lint dependencies](../../justfile) and
  their transitive packages. Preload the tool caches for the deployment user
  or provide internal mirrors. Include a compatible kubectl for operator use.
- [ ] **Hosts:** provide approved OS images, signed APT metadata and the full
  dependency set for [Ubuntu preparation](../../infrastructure/rke2/tasks/ubuntu.yaml).
  Include kernel modules for each installed kernel and CPU architecture.
- [ ] **RKE2:** obtain the [pinned release](../../infrastructure/rke2/version.yaml)
  image bundles and checksums for each target architecture. Include core and
  Cilium images, not just the default CNI. Follow the [RKE2 air-gap guide](https://docs.rke2.io/install/airgap)
  to preload archives in `/var/lib/rancher/rke2/agent/images/` on every node
  before first start, or populate an external site registry and provision
  `/etc/rancher/rke2/registries.yaml` with mirror and trust settings. The
  controller's tarball cache does not mirror images.
- [ ] **Selected add-ons:** stage versioned Helm charts, dependencies, CRDs,
  values and all referenced images, including hooks, init containers, CSI
  sidecars, backup movers and test workloads. Include the issuer chain and
  any required license files. Do not depend on a registry installed later.
- [ ] **Rehearsal:** with public egress blocked, test a clean controller and
  fresh nodes. Confirm package installation, image imports, `just verify`
  and a test workload. Run `just check-release` on the connected staging
  host, not inside the disconnected network.

## Before enabling site-dependent components

These are prerequisites for the [Core design](../design/core.md), not
requirements for an empty cluster.

- [ ] **Storage:** obtain the enterprise CSI driver, StorageClass names,
  access modes, quotas, snapshot support and a VolSync destination.
- [ ] **SeaweedFS:** reserve enterprise CSI capacity for standard and doubled
  data copies, metadata and growth. Test independent data and metadata recovery.
- [ ] **Multica:** select a runtime host, preferably one dedicated worker.
  Verify backend authentication and task execution from that host.
- [ ] **Exposure:** reserve a MetalLB address pool outside DHCP, node and
  API addresses. Confirm Layer 2 reachability, ARP failover, speaker traffic
  between nodes, application DNS, load balancer ports and TLS issuer access.
  Reserve an ExternalDNS ownership ID and zone-scoped provider credentials.
- [ ] **Database and identity:** reserve CNPG storage and an independent backup
  destination or supply an existing PostgreSQL endpoint. Prepare Authentik
  secrets, directory access, redirect URLs, trust and emergency access.
- [ ] **Monitoring:** size VMSingle and VictoriaLogs retention, identify scrape and probe
  targets, authorize exporter access and supply an Alertmanager relay
  destination for test alerts. Assign owners for maintenance silences.
- [ ] **Grafana:** stage the operator and Grafana images, required plugins and
  [managed dashboard JSON](../design/core.md#grafana-and-dashboard-sources).
  Assign folder permissions and keep production boards in private site
  configuration. Test imports without access to public dashboard catalogs.
- [ ] **Operations:** assign namespace owners, RBAC, resource quotas, metrics
  retention, notification contacts and maintenance windows.
- [ ] **Standalone Ascend:** stage approved Ubuntu 22.04 media, matching
  firmware, driver, runtime integration, device plugin and NPU test image.
  Check [host compatibility](hosts.md#standalone-ascend-servers) separately.
