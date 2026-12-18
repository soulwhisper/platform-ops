# platform-ops documentation

## Deploy

1. [Prepare the site](deployment/preparation.md) and agree on [ownership](design/architecture.md) and [interfaces](design/contracts.md).
2. Choose [minimal](deployment/minimal.md), [self-hosted](deployment/self-hosted.md) or [enterprise](deployment/enterprise.md). Review the [profile rules](design/profiles.md) and [enterprise alternatives](design/enterprise-alternatives.md).
3. [Plan and render](deployment/platform.md). For disconnected sites, [assemble the private ZIP](devops/bundle.md) and follow [air-gapped deployment](deployment/air-gapped.md).
4. Use [Argo CD](deployment/argocd.md) by default or [manual Helmfile](deployment/manual.md) for separately owned releases. Complete [acceptance](design/core.md#acceptance).

## Configure services

| Area | Guides |
| --- | --- |
| Delivery and trust | [GitOps design](design/gitops.md) · [Security](design/security.md) · [Artifact boundaries](design/artifacts.md) |
| Foundation profiles | [Policy](profiles/policy.md) · [Secret](profiles/secret.md) · [Identity](profiles/identity.md) · [Observe](profiles/observe.md) · [Test](profiles/test.md) |
| Routing and applications | [Network](design/networking.md) · [Gateway](profiles/gateway.md) · [Multica](profiles/collaboration.md) · [Model API checks](profiles/model-access.md) |
| State | [Data services](design/data-services.md) · [Database](profiles/database.md) · [Recovery](profiles/recovery.md) |
| Telemetry | [Collection design](design/observability.md) · [Observability deployment](deployment/observability.md) · [AI tracing](profiles/ai-observe.md) |
| Optional external host | [Standalone ops-01 example](deployment/ops-01.md) · [Publication and recovery](deployment/ops-01-operations.md) |

## Operate and maintain

- [Choose a fallback](runbooks/fallback.md) · [Recover Argo CD](runbooks/argocd-recovery.md) · [Temporary manual takeover](runbooks/manual-takeover.md)
- [Migrate a provider](runbooks/provider-migration.md) · [Upgrade and roll back](runbooks/upgrade-rollback.md) · [Rotate credentials](runbooks/secret-rotation.md) · [Back up and restore](runbooks/backup-restore.md)
- [Compatibility](../compatibility.yaml) · [CI and public releases](devops/releases.md) · [Dependency proposals](devops/renovate.md)
