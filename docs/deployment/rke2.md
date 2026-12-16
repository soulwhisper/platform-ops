# Deploy three RKE2 servers

Start with three fresh, already installed Linux VMs. The playbooks do not
create VMs, install an OS, manage DNS or reconfigure firewalls. No ESXi or
other provider credentials are needed.

Complete the [field preparation checklist](preparation.md) before bootstrap,
especially for disconnected networks and sites retaining persistent data.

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

## Prepare the machines

Follow the [host preparation guide](hosts.md) for sizing, disk mounts,
network paths, SSH and supported Linux images.

## Configure the controller

Install [mise](https://mise.jdx.dev/) with shell activation, Bash and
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
VM addresses, registration endpoint and package source before proceeding.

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
disables kube-proxy and leaves ingress unconfigured. Before starting each
server, Ansible stages the [Cilium chart configuration](../../infrastructure/rke2/files/rke2-cilium-config.yaml).
Cilium connects directly to `localhost:6443` before eBPF Service routing
is available. This is a fresh-install setting, not an in-place migration
for clusters running kube-proxy.

All three servers enable the [embedded peer mirror](https://docs.rke2.io/install/registry_mirror).
Allow TCP 5001 and 9345 between peers. Fresh nodes share cached images from
`docker.io`, `registry.k8s.io`, `quay.io` and `ghcr.io`. Registry access is
shared within the cluster: pre-stage a root-only `registries.yaml` with a
narrower `mirrors` allowlist on every server if these sources include
private images. Preflight compares each effective `mirrors` map with the
seed, including endpoints and rewrites. A fresh peer missing a custom
policy fails before host changes. Credentials under `configs` may differ.
Ansible preserves existing files and rejects empty mirror sets. Use
immutable image digests; an external registry or preload must
supply each first copy.

Each server must pass local API readiness and reach `Ready` before the next
starts. The final check queries every local API and uses the shared endpoint
to confirm the three expected control-plane/etcd node labels, Ready conditions
and Cilium rollout. It checks that Cilium replacement is enabled and no
kube-proxy pods are present. Recheck without changing cluster resources:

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
