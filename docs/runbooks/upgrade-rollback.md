# Upgrade and rollback

Treat the release, private site declaration, approved deployment revision and data recovery point as a matched set. Upgrade one dependency group at a time. Changing a provider or moving a release between Helm and Argo CD is a [migration](provider-migration.md), not a routine upgrade.

## Before the window

1. Record the last accepted public version, signed ZIP digest, site revision, target pins, plan, rendered objects, image digests, Helm history or Argo CD revisions and live health. Keep the matching tools, credentials and private Git objects available without public access.
2. Read upstream upgrade notes. Check Kubernetes skew, CRD stored versions and conversions, webhook and controller compatibility, immutable fields, database migrations, PVC changes and lifecycle hooks. Identify irreversible steps. Require a tested restore or forward-repair plan and explicit approval before crossing them.
3. Build the candidate in a fresh directory. Compare validation, plans, renders and image inventories using the [normal workflow](../deployment/platform.md). Review removals independently. Rehearse with representative data and the intended network restrictions. Verify independent recovery points and the time required to restore them.
4. Set measurable stop conditions: failed admission, unexpected ownership, unavailable dependencies, stale backup, service error or latency outside the approved limits. Establish an observation window and name the rollback decision maker.

## Roll out

Freeze unrelated changes. Repeat target preflight. Upgrade the delivery control plane separately if required. Follow the supported controller/CRD order, then bindings, services and consumers. Use the [approved Git commit](../deployment/argocd.md) or [same Helm owner](../deployment/manual.md) for each stage. Check readiness and the original consumer signal before proceeding. On timeout inspect actual state and operations; never start another writer to retry.

## If a stage fails

- Halt downstream changes; retain diagnostics, the last successful stage and exact current revisions. Confirm the old client and data formats are still compatible before reverting.
- **Argo CD:** restore the last accepted private inputs, artifacts, export and approved commit together. For a changed tree, [re-export and review a new private commit](argocd-recovery.md#3-resume-or-roll-back-one-stage-at-a-time). Verify the final manifests, pin the approved full lowercase 40-hex SHA in `delivery.argocd.revision` and [stage the matching snapshot](../deployment/argocd.md#publish-and-promote) at `$SITE/approved.git`. Review live changes before authorizing promotion. Inspect newly created objects separately; no implicit prune.
- **Manual:** identify the exact Helm release, namespace and prior successful revision. Review its values, hooks and API compatibility. Reapply the matched prior inputs through the same manual path only if downgrade is supported. Do not assume a Helm rollback restores CRDs, PVC contents or external state.
- **State changed:** fence writers. Use an approved forward fix or restore to an isolated destination and reconcile later writes before redirecting clients. Never blindly downgrade a migrated database. Report possible data loss before reopening writes.

Repeat [acceptance](../design/core.md#acceptance) for the affected path and dependents. Record actual recovered revision, data timestamp, elapsed time, unresolved drift and unverified checks. Release the change freeze only when the designated owner accepts the outcome.
