# Prepare the RKE2 hosts

Use Ubuntu Server 22.04 LTS for all RKE2 servers and optional workers.
Choose a starting size for **each of the three schedulable servers**.
These planning estimates exclude independent workers, accelerator workloads
and `ops-01`. Ansible does not provision machines.

| Workload | vCPU per VM | RAM per VM | OS disk | RKE2 disk | Total VM RAM |
| --- | ---: | ---: | ---: | ---: | ---: |
| Bootstrap and network tests | 4 | 8 GiB | 80 GiB | On OS disk | 24 GiB |
| Shared services lab | 6 | 16 GiB | 60 GiB | 150 GiB | 48 GiB |
| Data-heavy integration tests | 8 | 32 GiB | 80 GiB | 250 GiB | 96 GiB |

Start with the first row for Kubernetes alone. Increase RAM before adding
databases or monitoring; size workload storage separately for retained data.
Allow additional host RAM for the hypervisor and other VMs. Do not rely on
swap or memory ballooning to meet the budget. Model weights and inference
memory are not included.

## Disk layout

One SSD-backed disk is enough for bootstrap. Additional virtual disks are
optional and must be provisioned and mounted **before the first bootstrap**:

- Keep the OS, logs and `/var/lib/kubelet` on the root disk. Leave headroom
  for pod ephemeral storage and package downloads.
- For growing container images and etcd data, mount a low-latency SSD-backed
  filesystem at `/var/lib/rancher/rke2`. This includes embedded etcd, local
  snapshots and containerd. Use persistent mounts by UUID and make
  `rke2-server.service` (or `rke2-agent.service` on workers) depend on the mount with
  `RequiresMountsFor=/var/lib/rancher/rke2` in a systemd `[Unit]` drop-in.
  Verify with `findmnt --mountpoint /var/lib/rancher/rke2` after a reboot.
- Request persistent application volumes through the site's enterprise CSI
  driver. Confirm capacity, access modes and snapshot support with the
  storage team. Bootstrap does not format disks or create a StorageClass.

Separate virtual disks on one datastore isolate capacity, not physical
failures or necessarily I/O contention. Never mount an empty disk over an
initialized server's data directory.

## Host prerequisites

- Assign each node a unique machine ID, MAC and stable IPv4 address. Use a
  clean image, not a clone of an enrolled node. Complete cloud-init and
  configure the site's upstream DNS and NTP (`172.19.162.100` in the
  example). Check `resolvectl status`, `timedatectl status` and
  `ip route show default`. [RKE2 needs a default route](https://docs.rke2.io/install/airgap)
  even when the gateway does not permit Internet access.
- Use x86-64 or ARM64, systemd, a Cilium-compatible kernel (5.10 or newer),
  the Ubuntu system Python 3, `ip` and an SSH account with non-interactive root sudo.
  Ubuntu Server's default systemd-networkd works without a NetworkManager
  override. If using NetworkManager, [exclude CNI interfaces](https://docs.rke2.io/known_issues#networkmanager).
- Verify the SSH host keys against a trusted source on first login. Test
  `ssh ubuntu@172.19.162.21 'sudo -n true'` with each real user and IP. Use
  an SSH agent or `~/.ssh/config` for key selection. Do not disable host key
  checking or put passwords in the inventory.
- Provide Ubuntu package and image sources, or [stage them offline](inventory.md#offline-packages-and-registry-trust).
  Allow space for compressed archives, SSH temporary copies, extracted images
  and containerd snapshots. The pod network `10.10.0.0/16` and Service
  network `10.110.0.0/16` must not overlap node, storage, VPN or routed
  networks. Reserve `10.110.0.10` for cluster DNS, not host DNS.

## Network paths

| Source | Destination | Required traffic |
| --- | --- | --- |
| Controller (`172.19.162.11`) | Every node | TCP 22 for SSH |
| Controller running kubectl | API endpoint (`172.19.162.20`) | TCP 6443 |
| Every node | Registration endpoint and servers | TCP 9345 (supervisor), 6443 (API) |
| Server peers | Each other | TCP 2379–2381 (etcd) |
| All nodes | Each other | TCP 10250 (kubelet), UDP 8472 (Cilium VXLAN), TCP 4240 and ICMP echo (health) |
| All nodes | Each other | TCP 5001 and 9345 (embedded image distribution) |
| Controller and nodes | DNS/NTP (`172.19.162.100`) | UDP/TCP 53 and UDP 123 |
| Controller and nodes | Internal registries (`172.19.162.11`) | TCP 443 for HTTPS |

Keep etcd and VXLAN on the private network. Allow forwarded pod traffic.
Review the [RKE2 requirements](https://docs.rke2.io/install/requirements)
for optional features such as NodePort. Preflight cannot prove connectivity
between services that have not started yet.

## Standalone Ascend servers

Use Ubuntu Server 22.04 LTS for standalone Ascend NPU servers, not Fusion
or SuperNode systems. Select the RKE2 archive by host CPU (AMD64 or ARM64),
not by accelerator model. Preserve the vendor-approved kernel and confirm
that it supports Cilium eBPF Service routing, including socket load balancing.
Do not upgrade the kernel independently of the Ascend driver support matrix.

For a vendor-prepared host, use `rke2_prepare_os: false` only after meeting
the prerequisites below. Verify `npu-smi info` before and after host setup.
The site supplies compatible firmware, drivers, container runtime integration
and a device plugin. Verify advertised NPU resources and run a test workload
before accepting accelerator support. Node readiness alone is insufficient.

Use `rke2_agents` for dedicated workers, including standalone Ascend or
K100AI machines. The [address plan](../design/networking.md) reserves
`.31`–`.39` for general workers, `.41`–`.49` for Ascend and `.51`–`.59`
for K100AI. A worker runs `rke2-agent`, not the API server or etcd.
Bootstrap does not install vendor drivers, runtimes or device plugins.

## Preconfigured Ubuntu images

Set `rke2_prepare_os: false` on a host only when its Ubuntu 22.04 image
is already prepared. This skips the [Ubuntu tasks](../../infrastructure/rke2/tasks/ubuntu.yaml),
not installation or verification. Provide CA roots, GNU tar, gzip, iptables
or nftables, systemd with `/usr/local/lib/systemd/system` in its search path,
a writable `/usr/local` and `/var/cache`, and kernel support for overlayfs,
bridge netfilter, eBPF and VXLAN. Persist IPv4 forwarding and disable swap
including any zram or systemd swap units. Check the
[Cilium requirements](https://docs.cilium.io/en/stable/operations/system_requirements/)
for the installed kernel. Preflight rejects other distributions, Ubuntu
versions and hosts requiring SELinux enforcement support.

Next: [configure the controller](rke2.md#configure-the-controller).
