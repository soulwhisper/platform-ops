# platform-ops documentation

## Deployment

The [two-cluster design](design/core.md) separates Talos infrastructure from
RKE2 GPU compute. Provision each control plane independently.

Start with the [field preparation checklist](deployment/preparation.md)
for site resources, network access, backup destinations and offline artifacts.

For field deployment without a Git checkout, download `platform-ops-vX.Y.Z.tar.gz`
and its `.sha256` file from [Releases](https://github.com/soulwhisper/platform-ops/releases),
not the source archives. The pack includes RKE2 for AMD64 and ARM64. OS
packages and container images require separate access or pre-staging.

1. [Verify and extract the field pack](deployment/rke2.md#field-installation), or start from the repository root.
2. [Set up the controller](deployment/rke2.md#configure-the-controller) and [bootstrap Talos](deployment/talos.md) for shared infrastructure.
3. For GPU compute, [prepare the hosts](deployment/hosts.md), [configure the private inventory](deployment/inventory.md) and [bootstrap RKE2](deployment/rke2.md#bootstrap-and-verify).
4. [Render and install the platform releases](deployment/platform.md) using separate kubeconfigs and site values.

## Design

[Stage-one Core infrastructure](design/core.md) maps the release
components to namespaces, site prerequisites and acceptance checks.

## DevOps

[CI and releases](devops/releases.md) covers the required PR check, GitHub App
permissions, Renovate updates and manual field-pack publishing.
