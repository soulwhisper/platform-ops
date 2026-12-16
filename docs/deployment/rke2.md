# Deploy three RKE2 servers

Start with three fresh, already installed Linux VMs. The playbooks do not
create VMs, install an OS, manage DNS or reconfigure firewalls. No ESXi or
other provider credentials are needed.

## Field installation

Download the field pack and its checksum from the same trusted release.
Set `TAG` to that release's version. From the download directory:

```sh
TAG=v0.1.0
sha256sum -c "platform-ops-$TAG.tar.gz.sha256" &&
  tar -xzf "platform-ops-$TAG.tar.gz" &&
  cd "platform-ops-$TAG"
```

Stop if verification fails. Keep the hidden `.mise.toml` and `.cache/`
when moving the extracted directory. Both RKE2 architectures are bundled.
Controller tools, Python dependencies, Ubuntu packages and container images
still require separate access or pre-staging. Follow the steps below from
the extracted directory instead of a repository checkout. Keep your private
inventory separate from release assets and never publish a used directory.

Maintainers: after merging, select **Actions → Release field pack → Run
workflow** on `main` and enter a new `vMAJOR.MINOR.PATCH` tag. The workflow
publishes the verified archive, checksum and GitHub-generated release notes
for that commit. A release does not deploy or upgrade servers.

## Prepare the machines

Use Ubuntu Server 24.04 LTS as the starting image. Choose a starting size
for **each of the three VMs**. These are planning estimates, not measured
capacity or profiles that Ansible provisions.

| Workload | vCPU per VM | RAM per VM | OS disk | RKE2 disk | Optional workload disk | Total VM RAM |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Bootstrap and network tests | 4 | 8 GiB | 80 GiB | On OS disk | None | 24 GiB |
| Shared services lab | 6 | 16 GiB | 60 GiB | 150 GiB | 200 GiB | 48 GiB |
| Data-heavy integration tests | 8 | 32 GiB | 80 GiB | 250 GiB | 500 GiB | 96 GiB |

Start with the first row for Kubernetes alone. Increase RAM before adding
databases or monitoring; size workload storage separately for retained data.
Allow additional host RAM for the hypervisor and other VMs. Do not rely on
swap or memory ballooning to meet the budget. Model weights and inference
memory are not included.

### Disk layout

One SSD-backed disk is enough for bootstrap. Additional virtual disks are
optional and must be provisioned and mounted **before the first bootstrap**:

- Keep the OS, logs and `/var/lib/kubelet` on the root disk. Leave headroom
  for pod ephemeral storage and package downloads.
- For growing container images and etcd data, mount a low-latency SSD-backed
  filesystem at `/var/lib/rancher/rke2`. This includes embedded etcd, local
  snapshots and containerd. Use persistent mounts by UUID and make
  `rke2-server.service` depend on the mount with
  `RequiresMountsFor=/var/lib/rancher/rke2` in a systemd `[Unit]` drop-in.
  Verify with `findmnt --mountpoint /var/lib/rancher/rke2` after a reboot.
- For local application volumes, use a separate mount such as `/srv/data`
  and configure the storage provisioner to use it. Skip this disk for
  external CSI storage. Bootstrap does not format disks or create a StorageClass.

Separate virtual disks on one datastore isolate capacity, not physical
failures or necessarily I/O contention. Never mount an empty disk over an
initialized server's data directory.

### Host prerequisites

- Assign each VM a unique machine ID, MAC and stable IPv4 address. Use a
  clean image, not a clone of an initialized server. Complete cloud-init,
  synchronize clocks and check DNS before connecting.
- Use x86-64 or ARM64, systemd, a Cilium-compatible kernel (5.10 or newer),
  Python 3.9–3.15, `ip` and an SSH account with non-interactive root sudo.
  Ubuntu Server's default systemd-networkd works without a NetworkManager
  override. If using NetworkManager, [exclude CNI interfaces](https://docs.rke2.io/known_issues#networkmanager).
- Verify the SSH host keys against a trusted source on first login. Test
  `ssh ubuntu@192.0.2.11 'sudo -n true'` with each real user and IP. Use
  an SSH agent or `~/.ssh/config` for key selection. Do not disable host key
  checking or put passwords in the inventory.
- Provide VM access to Ubuntu package mirrors and the container registries
  used by RKE2. The default pod and service networks
  (`10.42.0.0/16` and `10.43.0.0/16`) must not overlap existing routes.

### Network paths

| Source | Destination | Required traffic |
| --- | --- | --- |
| Controller | Each VM | TCP 22 for SSH |
| Controller running kubectl | API endpoint | TCP 6443 |
| Servers | Registration endpoint and servers | TCP 9345 (supervisor), 6443 (API) |
| Server peers | Each other | TCP 2379–2381 (etcd), 10250 (kubelet) |
| Server peers | Each other | UDP 8472 (Cilium VXLAN), TCP 4240 and ICMP echo (health) |

Keep etcd and VXLAN on the private network. Allow forwarded pod traffic.
Review the [RKE2 requirements](https://docs.rke2.io/install/requirements)
for optional features such as NodePort. Preflight cannot prove connectivity
between services that have not started yet.

## Configure the controller

Install [mise](https://mise.jdx.dev/) with shell activation, Bash and
OpenSSH. Review [the tool pins](../../.mise.toml) before trusting the project.
Run from the repository root. `uvx` provisions the pinned Ansible CLI and
uses Python 3.14, downloading it if necessary. No Galaxy collections are
required.

```sh
mise trust
mise install
just --list
just lint
cp -n infrastructure/rke2/inventory.example.yaml infrastructure/rke2/inventory.yaml
```

Edit the ignored `infrastructure/rke2/inventory.yaml`. The
[example](../../infrastructure/rke2/inventory.example.yaml) uses documentation
addresses. Replace all three with the VMs' own reachable IPv4 addresses.
`ansible_host` doubles as the Kubernetes node IP. The inventory aliases are
Kubernetes node names, not necessarily the OS hostnames. Use lowercase DNS
labels. **The first entry is the seed.** Preserve the order, names and
addresses after initialization.

### Distribute the RKE2 package

By default the **Ansible controller** downloads the pinned tarball from
GitHub once per version and CPU architecture. Ansible verifies SHA-256,
reuses the ignored `.cache/rke2/` directory and copies the archive over
SSH to `/var/cache` on each server needing installation. Only the controller
needs GitHub release access. To pre-stage the download, put the upstream
tarball in `.cache/rke2/` as `rke2-<version>-<arch>.tar.gz`, using the
[exact tag and architecture](../../infrastructure/rke2/version.yaml)
(`amd64` or `arm64`). A matching cached file needs no network request.

To distribute from **another host**, set the following under
`rke2_servers.vars` in your private inventory:

```yaml
rke2_package_mirror: https://packages.example.org/rke2
```

Each VM then downloads directly from the mirror, bypassing the controller
cache. Serve the unmodified release at
`<mirror>/<version>/rke2.linux-<arch>.tar.gz` with the literal `+` in the
version directory (requested as `%2B`). Use a base URL without credentials
or a trailing slash. Prefer HTTPS; HTTP is supported for isolated lab
networks. Both paths enforce the same pinned SHA-256. A mirror failure
does not fall back to GitHub. This distributes the RKE2 binary bundle only:
OS packages and container images still need their own sources.

### Registration and API access

Choose the endpoint **before bootstrap**:

- For a disposable lab, leave `rke2_endpoint` unset. Peers register through
  the seed IP and the exported kubeconfig uses it. Losing that VM removes
  this access path even if the other two etcd members retain quorum.
- For a stable endpoint, set `rke2_endpoint` under `rke2_servers.vars` to a
  bare DNS name or IPv4 address, without scheme or port. Provision a VIP or
  TCP load balancer separately. Forward 9345 and 6443 without TLS termination
  to healthy servers, including the seed **while it is the only backend**.
  All VMs must be able to reach the frontend. The endpoint is included in
  every server certificate. See [RKE2 high availability](https://docs.rke2.io/install/ha).

### Other Linux images

Set `rke2_prepare_os: false` under an individual host or the group `vars`
only for preconfigured machines. This skips the [Ubuntu tasks](../../infrastructure/rke2/tasks/ubuntu.yaml),
not installation or verification. Provide CA roots, GNU tar, gzip, iptables
or nftables, systemd with `/usr/local/lib/systemd/system` in its search path,
a writable `/usr/local` and `/var/cache`, and kernel support for overlayfs,
bridge netfilter, eBPF and VXLAN. Persist IPv4 forwarding and disable swap
including any zram or systemd swap units. SELinux enforcing hosts need
additional policy and RKE2 configuration and are outside this tarball path.
Check the [Cilium requirements](https://docs.cilium.io/en/stable/operations/system_requirements/)
for your image. This is not a claim of validation on every Linux distribution.

## Bootstrap and verify

```sh
just preflight
just bootstrap
```

Preflight checks the complete inventory, SSH and sudo access, host facts,
machine identities, installed versions and existing cluster state. It does
not install packages. `just bootstrap` repeats those checks before modifying
any server. Do not run overlapping bootstraps or limit the play to one host.

On Ubuntu, Ansible installs prerequisites, disables swap now and in
`/etc/fstab`, loads kernel modules and enables IPv4 forwarding. It installs
[SHA-256-pinned upstream tarballs](../../infrastructure/rke2/version.yaml)
and enables `rke2-server`. The seed creates the cluster and generates its
own secure server token. Ansible transfers it over SSH to root-only files on
the peers. No token belongs in Git or in command-line arguments. The
[server configuration](../../infrastructure/rke2/templates/config.yaml.j2)
selects Cilium, retains kube-proxy and leaves ingress unconfigured.

Each server must pass local API readiness and reach `Ready` before the next
starts. The final check queries every local API and uses the shared endpoint
to confirm the three expected control-plane/etcd node labels, Ready conditions
and Cilium rollout. Recheck without changing cluster resources:

```sh
just verify
```

For local access, install a compatible `kubectl` and explicitly export the
admin kubeconfig. This replaces only the ignored project copy, not
`~/.kube/config`. The project mise environment sets `KUBECONFIG` to that
file. Confirm the context before issuing any mutating command.

```sh
just kubeconfig
kubectl get nodes -o wide
kubectl -n kube-system get pods -o wide
```

Expect three Ready servers, each with control-plane and etcd roles, and one
Ready Cilium agent per node. The exported file is a cluster-admin credential
(mode `0600`); protect it and export it again after certificate renewal.

## Stage two: component selection

The following is a proposed **Core** installation order, not a list of
services installed by `just bootstrap`. Start with `just verify`. After
exporting the kubeconfig, inspect the cluster before assigning ownership:

```sh
kubectl -n kube-system get helmcharts.helm.cattle.io
kubectl -n kube-system get deployments,daemonsets
kubectl get crd,storageclass
```

Keep embedded etcd, the control plane, Cilium and kube-proxy under RKE2.
Check for packaged CoreDNS, metrics-server, snapshot controllers and
Gateway API CRDs before adding charts. Do not give two controllers ownership
of the same release or CRDs. Ingress is disabled; the API registration
endpoint is not an application load balancer.

| Order | Proposed component | Installation decision | Acceptance check |
| --- | --- | --- | --- |
| 1 | Flux Operator and FluxInstance | Choose a reachable, read-only source: a site Git repository or a versioned OCI artifact. Supply trust and credentials outside the pack. | Flux reports the intended revision Ready and restores a deliberately changed test object. |
| 2 | Local Path Provisioner **or** NFS CSI | Use local storage for disposable, node-bound data. Choose NFS CSI for shared volumes only with an existing export. Reuse a suitable site CSI driver instead when available. | A test PVC binds, a pod writes data and a replacement pod reads it. Test cross-node access only for shared storage. |
| 3 | Gateway API CRDs, kgateway CRDs and kgateway | Reuse compatible Gateway API CRDs. Choose a site load balancer or a lab NodePort and a test DNS name before exposing applications. | A Gateway is Programmed, an HTTPRoute is Accepted and a request from outside the cluster reaches the test service. |
| 4 | cert-manager and an issuer | Start with a lab CA or an approved site issuer. Choose a trust distribution method before enabling HTTPS. | A Certificate becomes Ready and a client verifies the HTTPS hostname and chain without disabling TLS checks. |
| 5 | VictoriaMetrics, node-exporter and kube-state-metrics | Reuse an existing monitoring backend if available. Otherwise start with a single instance, a bound PVC and limited retention. | Fresh samples cover all three nodes and a query for unavailable replicas identifies a failing test workload. |

The field pack supplies RKE2, not a Flux source or a chart registry. Without
a reachable source, stop before step 1. Decide where to mirror charts and
images and which versions to promote before enabling reconciliation.

**Optional integrations:** add ExternalDNS only with a delegated zone and
scoped credentials. Add External Secrets Operator only when an approved
secret store is available; do not make Flux depend on secrets it must
first reconcile. Evaluate a registry mirror or Spegel if image pulls are a
constraint. A peer cache does not supply the first copy of an image.

**Later stages:** reserve Harbor, Keycloak, CloudNativePG, S3, OpenBao and
centralized logging for the shared platform. Evaluate LiteLLM, MLflow,
Multica, Langfuse, model jobs and accelerator scheduling after those
dependencies are available. None is required to accept Core.

## Review a release update

Renovate tracks each architecture's version and SHA-256 as a pair in
[version.yaml](../../infrastructure/rke2/version.yaml). Both pairs belong
in one PR. Patch and RKE2 revision updates can open automatically; minor
and major updates require dashboard approval. Do not automerge releases.

Run `just lint` to check that both tags match, then `just check-release`
to compare both hashes with the official GitHub release assets. Neither
command connects to the VMs. Refresh any private mirror before deploying.
New pins affect fresh installs only; bootstrap refuses an installed version
mismatch rather than performing an upgrade.

## Retry and recovery boundaries

- On failure, inspect `sudo systemctl status rke2-server` and
  `sudo journalctl -u rke2-server -b -n 100 --no-pager` on the affected VM.
  For registration failures, check the seed and TCP 9345. For NotReady nodes,
  check image pulls, Cilium, kernel modules and firewall rules. Redact
  credentials before sharing diagnostics.
- Fix the cause and rerun `just bootstrap` with the same inventory. Matching
  installs are reused and running services are not restarted. Bootstrap is
  not an upgrade, node replacement or configuration migration tool. A different
  binary version, conflicting configuration or missing original seed beside
  existing etcd data requires investigation, not deleting state to bypass checks.
- For an on-demand lab, start all three VMs with their original disks and
  addresses, then run `just verify`. Two of three members are needed for
  quorum. This does not protect against loss of their shared physical host.
- Before retaining important data, securely back up an etcd snapshot and its
  matching `/var/lib/rancher/rke2/server/token` off-cluster. Back up workload
  volumes separately. See [token management](https://docs.rke2.io/security/token)
  and [snapshot recovery](https://docs.rke2.io/datastore/backup_restore).
  Reverting Git does not undo changes on the VMs. For a disposable rebuild,
  use three fresh VMs after confirming that the old data can be discarded.
  Never revert a single etcd VM snapshot into a running cluster.
