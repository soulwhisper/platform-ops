# platform-ops

A reproducible AI infrastructure stack for shared services, model engineering,
agent workflows and heterogeneous compute.

## Field deployment

Download `platform-ops-vX.Y.Z.tar.gz` and its `.sha256` file from
[Releases](https://github.com/soulwhisper/platform-ops/releases), not the
automatic source archives. [Verify and extract the pack](docs/deployment/rke2.md#field-installation)
on the Ansible controller. No Git checkout or sync is required.

## RKE2 bootstrap

Ansible turns three existing Ubuntu Server LTS VMs into one Kubernetes
cluster. Each server runs the control plane and embedded etcd and can also
schedule workloads. RKE2 provides Cilium and kube-proxy. No separate worker,
external datastore or hypervisor API is required.

Start with the [deployment guide](docs/deployment/rke2.md) for VM sizes,
disk layouts, networking and SSH. The controller caches the pinned RKE2
package and distributes it over SSH by default. A separate HTTP(S) mirror
can serve it directly to the VMs instead. From the repository root:

```sh
mise trust
mise install
just lint
cp -n infrastructure/rke2/inventory.example.yaml infrastructure/rke2/inventory.yaml
# Edit inventory.yaml with your SSH user, three VM addresses and optional VIP.
just preflight
```

`just bootstrap` **changes all three machines**. It prepares Ubuntu, installs
the pinned release, initializes the first server, joins the other two in
order and verifies the cluster. Use `just verify` for a read-only recheck.
`just kubeconfig` explicitly exports local admin credentials.

## Scope

This repository targets disposable validation environments. Three VMs on
one physical host share a failure domain. Neither host-level availability
nor production capacity can be inferred from this setup.

Bootstrap stops at a Ready Kubernetes cluster. The
[stage-two checklist](docs/deployment/rke2.md#stage-two-component-selection)
lists candidate core services and how to evaluate them before installation.
Keep private inventories, credentials, production overlays and model-processing
code outside the public deployment sources.

## Pull request checks

Use **`Infra Checks - Success`** as the single required status check for
`main`. It summarizes lint and rendering, release digests and the extracted
field pack. All three must pass, including on documentation-only PRs.

[MIT license](LICENSE)
