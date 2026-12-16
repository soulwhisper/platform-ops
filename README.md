# platform-ops

Ansible bootstraps three Linux VMs as a schedulable RKE2 control plane
with embedded etcd and Cilium. The current release prepares Kubernetes for
shared AI infrastructure; it does not install platform or AI services.

## Field deployment

Download `platform-ops-vX.Y.Z.tar.gz` and its `.sha256` file from
[Releases](https://github.com/soulwhisper/platform-ops/releases), not the
source archives. The pack includes the AMD64 and ARM64 RKE2 tarballs.
[Start here](docs/deployment/rke2.md#field-installation) to deploy without
a Git checkout. OS packages and container images are separate.

## Guides

| Area | Guide |
| --- | --- |
| Design | [RKE2 baseline and stage-two component decisions](docs/design/core.md) |
| Deployment | [VM sizing, disks and networking](docs/deployment/hosts.md) |
| Deployment | [Private inventory, package mirror and API endpoint](docs/deployment/inventory.md) |
| Deployment | [Field installation, bootstrap, verification and recovery](docs/deployment/rke2.md) |
| DevOps | [Required CI check, Renovate and release publishing](docs/devops/releases.md) |

[MIT license](LICENSE)
