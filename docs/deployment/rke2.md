# Deploy one RKE2 cluster

Start with three fresh Ubuntu Server 22.04 machines and any dedicated
workers. The servers run etcd, the control plane and workloads; independent
workers run `rke2-agent`. Ansible does not create VMs, install an OS,
manage DNS or NTP, provision the API VIP or reconfigure firewalls.

Complete the [field preparation checklist](preparation.md) before bootstrap,
especially for disconnected networks and sites retaining persistent data.

## Field installation

**Disconnected site:** follow the [internal ZIP instructions](air-gapped.md)
to verify the signed delivery, preload images and activate the offline
controller. Set `rke2_offline: true` in your [private inventory](inventory.md).
Skip the connected tool installation. Run every `just` command on this page
through the launcher, including [bootstrap](#bootstrap-and-verify):
`bash scripts/offline/run.sh just preflight`, then
`bash scripts/offline/run.sh just bootstrap`. Bare `just` uses `uvx` without
the launcher's `PLATFORM_OFFLINE=1`. Do not run `mise install`, `uvx` or
`just lint` on the disconnected controller.

**Connected site:** download the public ZIP and checksum from a trusted
release. Set `TAG` to that release's version. From the download directory:

```sh
TAG=v0.1.0
sha256sum -c "platform-ops-$TAG.zip.sha256" &&
  unzip "platform-ops-$TAG.zip" &&
  cd "platform-ops-$TAG"
```

Stop if verification fails. Keep the hidden `.mise.toml` and `.cache/`
when moving the extracted directory. Both RKE2 binary architectures are bundled.
Controller tools, Python dependencies, Ubuntu packages and container images
still require separate access or pre-staging. Follow the steps below from
the extracted directory instead of a repository checkout. Keep your private
inventory separate from release assets and never publish a used directory.

## Prepare the machines

Follow the [host preparation guide](hosts.md) for sizing, disk mounts,
network paths, SSH and Ubuntu prerequisites. The example uses `ops-01`
at `172.19.162.11` as the controller, `172.19.162.100` for host DNS/NTP
and `172.19.162.20` as the registration and API frontend. The frontend
must route to `cp-01` while it is the only server online.

## Configure the controller

For connected installs, install [mise](https://mise.jdx.dev/) with shell activation, Bash and
OpenSSH. Review [the tool pins](../../.mise.toml) before trusting the project.
Run from the extracted pack or repository root. `uvx` provisions the pinned Ansible CLI and
uses Python 3.14, downloading it if necessary. No Galaxy collections are
required.

```sh
mise trust
mise install
just --list
just lint
cp -n infrastructure/rke2/inventory.example.yaml infrastructure/rke2/inventory.yaml
```

[Configure your private inventory](inventory.md) with the SSH user, three
server addresses, optional workers, registration endpoint and package source.

## Bootstrap and verify

```sh
just preflight
just bootstrap
```

Preflight checks the complete inventory, SSH and sudo access, Ubuntu release,
network addresses, machine identities, installed versions and existing
cluster state. In offline mode it checks the local binary and image digests
and looks for the matching OS packages. It does not install packages or
prove that the staged dependency set is complete. `just bootstrap` repeats
these checks before modifying any node. Do not run overlapping bootstraps
or limit the play to one host.

Ansible installs prerequisites, disables swap now and in `/etc/fstab`,
loads kernel modules and enables IPv4 forwarding, unless host preparation
is disabled. It installs the [pinned binaries](../../infrastructure/rke2/version.yaml)
and, offline, stages the image archives on every node before first start.

The seed initializes etcd. The other servers join one at a time, then the
workers join through TCP 9345. The servers share a dedicated agent secret
so workers never receive a server token or admin kubeconfig. Ansible copies
the seed's secure join token for each role over SSH to a root-only file.
Do not put credentials in Git or command-line arguments.

The [server configuration](../../infrastructure/rke2/templates/config.yaml.j2)
sets pod CIDR `10.10.0.0/16`, Service CIDR `10.110.0.0/16`, DNS
`10.110.0.10` and domain `cluster.local`. It disables kube-proxy and the
bundled ingress controller. Before starting each server, Ansible stages the
[Cilium chart configuration](../../infrastructure/rke2/files/rke2-cilium-config.yaml).
Cilium reaches `localhost:6443` before eBPF Service routing is available.
These are fresh-install settings, not an in-place migration.

The [embedded peer mirror](https://docs.rke2.io/install/registry_mirror)
uses TCP 5001 and 9345 between all nodes. Without an internal registry,
connected nodes share `docker.io`, `registry.k8s.io`, `quay.io` and
`ghcr.io` by default. For a different connected policy, pre-stage a
root-only `registries.yaml` on **every** node. Preflight compares the full
nonempty `mirrors` maps, including endpoints and rewrites, before allowing
any join. Credentials can differ. For Zot, Forgejo, private CA trust and
disabling public fallback see [registry settings](inventory.md#offline-packages-and-registry-trust).

Each server must pass local API readiness. Every node must register and
reach `Ready` before the next join. The final check verifies the expected
systemd service on each machine, all local APIs and the shared endpoint.
It checks exact membership, node IPs, pod subnets, server versus worker
roles, Kubernetes Service and DNS addresses, ready DNS backends and Cilium
rollout. It also checks kube-proxy replacement and the absence of kube-proxy
pods. Recheck without changing cluster resources:

```sh
just verify
```

For local access, install a compatible `kubectl` and explicitly export the
admin kubeconfig. This replaces only the ignored project copy, not
`~/.kube/config`. Confirm the context before issuing any mutating command.

```sh
just kubeconfig
export KUBECONFIG="$PWD/infrastructure/rke2/kubeconfig"
kubectl config current-context
kubectl get nodes -o wide
kubectl -n kube-system get pods -o wide
```

Expect three Ready servers with both control-plane and etcd roles, all
inventory workers Ready without either role, and one Ready Cilium agent
per node. The exported file is a cluster-admin credential
(mode `0600`); protect it and export it again after certificate renewal.

## Retry and recovery boundaries

- On failure, inspect `sudo systemctl status rke2-server` and
  `sudo journalctl -u rke2-server -b -n 100 --no-pager` on the affected
  server. Substitute `rke2-agent` for a worker.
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
  matching `/var/lib/rancher/rke2/server/token` off-cluster. Preserve the
  servers' `/etc/rancher/rke2/agent-secret` in the site's secure recovery
  store. Back up workload volumes separately. See [token management](https://docs.rke2.io/security/token)
  and [snapshot recovery](https://docs.rke2.io/datastore/backup_restore).
  Reverting Git does not undo changes on the VMs. For a disposable rebuild,
  use three fresh VMs after confirming that the old data can be discarded.
  Never revert a single etcd VM snapshot into a running cluster.
