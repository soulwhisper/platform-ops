# platform-ops documentation

## Deployment

1. [Site handoff](deployment/preparation.md) and [network requirements](design/networking.md).
2. Optional external [ops-01 services](deployment/ops-01.md) and [operations](deployment/ops-01-operations.md).
3. [Disconnected installation](deployment/air-gapped.md) or [application profiles and API acceptance](deployment/platform.md).
4. [Observability](deployment/observability.md), [acceptance](design/core.md#acceptance) and [fallback decisions](runbooks/fallback.md).

## Design

- [Boundaries](design/architecture.md) and [core](design/core.md)
- [Shared services](design/shared-services.md) and [AI integration options](design/stage-2.md) (candidates, not shipped releases)
- [Artifact ownership](design/artifacts.md) and [reference versions](../compatibility.yaml)

## DevOps

- [CI and manual releases](devops/releases.md)
- [Private ZIP assembly](devops/bundle.md)
- [Public update testing](devops/renovate.md)

For the retired RKE2 bootstrap use [the previous baseline](https://github.com/soulwhisper/platform-ops/tree/278e827) separately. This package neither migrates nor uninstalls clusters.
