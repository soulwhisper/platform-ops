# Self-hosted services on an existing cluster

Use [the self-hosted example](../../examples/self-hosted/site.example.yaml) when the site authorizes platform-owned controllers and services. This preset manages Argo CD, the five foundation roles, gateway, database and recovery. It does not provision nodes, CNI, CSI, a load-balancer pool, root PKI, a secret backend or independent backup storage. Optional releases, applications and AI tracing need separate selection.

## Prepare the plan

1. Follow [site preparation](preparation.md) and create a [private site](platform.md). Inventory existing controllers first. Override any role already supplied by the site; do not install duplicate CRDs or webhooks.
2. Prepare independent Git and registry trust, bootstrap access and recovery credentials. For an isolated site build a [bundle](../devops/bundle.md) that covers the selected plan, including managed Argo CD and test tools. Check all eligible worker architectures.
3. Replace example overlays. Identify every required Secret, database, object prefix, storage and snapshot class, issuer, DNS record and telemetry destination. Confirm the source PVC exists before enabling its backup. Check the actual releases in `just plan "$SITE"`; managing a controller does not create every service instance.

## Roll out by dependency

Use the plan's actual dependencies and the [Argo CD procedure](argocd.md), or choose [manual delivery](manual.md) explicitly. These are readiness gates, not a second release ordering system:

1. Bootstrap managed Argo CD separately when using GitOps. Confirm repository access and independent recovery login before deploying identity.
2. Establish controller APIs, certificates, scoped secret access and audit-first policy. Validate readiness before applying dependent bindings. Review any tenant exceptions before enforcement.
3. Prepare [data services](../design/data-services.md), test the recovery path and verify database access before starting dependent identity or application services. Keep emergency login available when enabling SSO.
4. Verify [entry](../design/networking.md), [observability](observability.md) and notification delivery. Enable only the selected applications after their dependencies pass. Revisit backup bindings for newly provisioned claims.
5. Run status and [acceptance](../design/core.md#acceptance). Record recovery evidence and stop on an unverified required dependency. Use [upgrade and rollback](../runbooks/upgrade-rollback.md) for later changes.
