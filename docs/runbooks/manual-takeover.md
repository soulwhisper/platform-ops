# Temporary takeover of Argo CD resources

Use this only for an urgent, approved repair when [Argo CD recovery](argocd-recovery.md) cannot meet the service deadline. This is a **manifest-level incident procedure**, not `just manual`, Helm adoption or a permanent engine switch. If Git alone is unavailable and workloads are healthy, hold changes instead.

## Establish exclusive control

1. Record incident owner, target pins, exact objects, allowed fields, expiry, abort conditions and approvers. Confirm the site kubeconfig against the independent handoff. Save the signed release, last approved export and SHA, plan, Application spec/status, operation history and a protected live snapshot including managed fields, tracking metadata and independent recovery points.
2. Have the controller owner stop new syncs and fence reconciliation for the affected scope, including automated jobs and other operators that write those fields. Confirm no pending operation or in-flight write. **API or UI downtime is not evidence the controller stopped.** If exclusive control or current state cannot be established, stop and escalate.
3. Recover the exact approved object from the archived export, not a render of today's branch. Compare its namespace, name, UID in the incident snapshot, owner and live spec. Exclude generated status and unrelated controller-owned fields. Do not remove tracking, finalizers or owner references. Never include a Secret in a shared diff.

## Repair only the approved fields

Have a second operator review the smallest corrective change and its inverse. In an authorized maintenance window, use the site's audited Kubernetes change process with an explicit context, resource-version precondition and server-side dry-run where supported. Review conflicts, admission changes and the resulting diff. Stop on a concurrent edit; do not force field ownership, replace whole objects, prune, delete Applications or run a parallel Helm release. Stateful recovery and schema changes need separate data-owner approval.

Apply only the reviewed change. Check the resulting generation, rollout and affected client path. On failure, keep writers fenced and use the approved inverse **only** if state is still compatible. Otherwise escalate with preserved evidence.

## Return control

Restore read access while sync remains blocked. Choose one outcome for each affected release:

- **Keep the repair:** reproduce it in the private site inputs and verify the resulting manifests. Set `RELEASE` to the reviewed release name from the plan and `EXPORT` to a fresh path outside the pack. Run `just export "$SITE" "$EXPORT" "$RELEASE"`. Have the private Git reviewers publish the corrected release directory in a new commit and verify the final tree against the export. Put that approved commit's full lowercase 40-hex SHA in `delivery.argocd.revision` in the private site file. Editing inputs or annotating the old commit alone leaves Argo CD pointing at the unrepaired manifests.
- **Revert the repair:** if it cannot be retained in Git, use the approved inverse only if still safe. Restore the last accepted inputs, export and matching full SHA. If neither outcome is safe or the revision cannot be verified, keep sync fenced and escalate.

[Stage the matching read-only snapshot](../deployment/argocd.md#publish-and-promote) at `$SITE/approved.git`. Compare live state with the chosen export and resolve unexpected differences. End the temporary writer's access before authorizing [one staged promotion](argocd-recovery.md#3-resume-or-roll-back-one-stage-at-a-time) at that SHA. Confirm tracking, health and [consumer acceptance](../design/core.md#acceptance) before resuming normal delivery. Record times and outstanding risks. Permanent ownership transfer requires a separate [migration](provider-migration.md).
