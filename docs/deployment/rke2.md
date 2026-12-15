# Deploy three RKE2 servers

Start with three fresh, already installed Linux VMs. The playbooks do not
create VMs, install an OS, manage DNS or reconfigure firewalls. No ESXi or
other provider credentials are needed.

## Prepare the machines

Use Ubuntu Server 24.04 LTS as the starting image. For a small lab, budget
4 vCPU, 8 GiB RAM and 80 GiB of SSD-backed storage **per VM**. These are
planning values, not measured capacity. Keep enough free RAM to disable swap.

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
- Provide access to Ubuntu package mirrors, GitHub release assets and the
  container registries used by RKE2. The default pod and service networks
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
[SHA-256-pinned upstream tarballs](../../infrastructure/rke2/group_vars/rke2_servers.yaml)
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
