# One plan, one writer

Argo CD is the default **delivery engine**, not a mandatory installation. [Manual Helmfile](../deployment/manual.md) is an alternative for a new scope or an existing Helm-owned release. Both start with the same private site declaration, release catalog, chart pins and values. They have different tracking, hook and rollback semantics. A GitOps export is not a Helm release record.

## Bootstrap separately

With `delivery.argocd.provider: existing`, confirm the instance, version, project boundaries, repository trust, destination and access. If it is missing, stop. Do not bootstrap or switch engines automatically. With `managed`, use the separate [bootstrap procedure](../deployment/argocd.md) only after approval. Keep its recovery credentials and chart independent of normal Application sync. HA also requires spare capacity and real failure domains.

## Promote an immutable revision

1. Export reviewed, namespaced manifests to a fresh directory. Review CRD ownership, hooks, generated values, images and deletions. Reject plaintext credentials or unreviewed generated state. A catalog dependency is not evidence that the corresponding API is already served.
2. Commit the export into the private deployment repository. Review the exact tree. Record its full approved commit SHA in the **private site input** for promotion, not in its own exported contents. A release tag, public source commit or moving branch is not this revision.
3. Use scoped AppProjects and independently tracked Applications. Separate operator privileges from service, configuration and application privileges. Restrict repository and destination, disallow arbitrary revision overrides and inspect the actual Argo CD diff. Stop on shared resources or mismatched content.
4. Sync in dependency order, checking API and controller readiness before bindings, then services before consumers. Keep automatic sync, self-heal and prune off. Do not infer cross-Application readiness from file order or a sync wave on an unrelated Application.
5. Compare the running revision, sync and health with [consumer acceptance](core.md#acceptance). Record drift explicitly. A missing release in a later plan does not authorize pruning, deleting an Application with cascading finalizers or retiring a CRD.

Losing Git access prevents reliable promotion; it need not stop running workloads. Preserve the last accepted revision. For an outage use [Argo CD recovery](../runbooks/argocd-recovery.md) or, only under separate authorization, [temporary takeover](../runbooks/manual-takeover.md).
