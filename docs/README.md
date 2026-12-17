# platform-ops documentation

## Deployment

1. Review the [field checklist](deployment/preparation.md), [network plan](design/networking.md) and optional [ops-01 Compose environment](deployment/ops-01.md).
2. Choose the [connected public release](deployment/rke2.md) or a [complete internal ZIP](deployment/air-gapped.md). The public ZIP alone is **not** an air-gap kit.
3. Prepare [Ubuntu hosts](deployment/hosts.md), configure the [private inventory](deployment/inventory.md) and [bootstrap RKE2](deployment/rke2.md).
4. [Render, inspect and install profiles](deployment/platform.md) against the intended cluster. Keep credentials outside the release tree.

## Design

- [Single cluster and production split](design/architecture.md)
- [Core components and acceptance](design/core.md)
- [Shared service examples](design/shared-services.md)
- [Image, package and model distribution](design/artifacts.md)
- [Stage 2 application plan](design/stage-2.md) — candidates, not shipped releases

## DevOps

- [PR checks and manual GitHub publishing](devops/releases.md)
- [Testing updates with Renovate](devops/renovate.md)
- [Building the internal ZIP](devops/bundle.md)
