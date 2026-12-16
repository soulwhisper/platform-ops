# Prepare the RKE2 hosts

Use Ubuntu Server 22.04 LTS for the RKE2 GPU cluster. These sizes cover
the Kubernetes baseline, not accelerator workloads. Choose a starting size
for **each of the three VMs**. These are planning estimates, not measured
capacity or profiles that Ansible provisions.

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
  `rke2-server.service` depend on the mount with
  `RequiresMountsFor=/var/lib/rancher/rke2` in a systemd `[Unit]` drop-in.
  Verify with `findmnt --mountpoint /var/lib/rancher/rke2` after a reboot.
- Request persistent application volumes through the site's enterprise CSI
  driver. Confirm capacity, access modes and snapshot support with the
  storage team. Bootstrap does not format disks or create a StorageClass.

Separate virtual disks on one datastore isolate capacity, not physical
failures or necessarily I/O contention. Never mount an empty disk over an
initialized server's data directory.

## Host prerequisites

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

## Network paths

| Source | Destination | Required traffic |
| --- | --- | --- |
| Controller | Each VM | TCP 22 for SSH |
| Controller running kubectl | API endpoint | TCP 6443 |
| Servers | Registration endpoint and servers | TCP 9345 (supervisor), 6443 (API) |
| Server peers | Each other | TCP 2379–2381 (etcd), 10250 (kubelet) |
| Server peers | Each other | UDP 8472 (Cilium VXLAN), TCP 4240 and ICMP echo (health) |
| Server peers | Each other | TCP 5001 and 9345 (embedded image distribution) |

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

The inventory describes exactly three schedulable **servers**. Only include
an Ascend machine there if it should also run etcd and the control plane.
Dedicated accelerator workers require separate enrollment.

## Other Linux images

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

Next: [configure the controller](rke2.md#configure-the-controller).
