# Recover Argo CD delivery

Use this runbook when Git, Argo CD or a promotion fails. A failed control plane does not by itself require reinstalling a workload. **Do not run Helmfile against Argo-managed objects, force an apply, remove ownership annotations, prune, delete Applications or uninstall the chart to clear an error.**

## Prepare an independent recovery path

Keep a private, tested record of the verified Kubernetes endpoint, context and identity namespace UID, control-plane namespace and owner, the signed release and offline image inventory, bootstrap settings and Helm history, and the last accepted site inputs, plan, exported tree and approved commit per release. Keep an independent mirror of those Git objects. Protect the credentials, CA material, signing keys, Git registration, RBAC, Argo configuration, Application and AppProject snapshots and stateful restore points separately from Git. Retain a Kubernetes administrator path that does not require the affected Argo CD, identity service or application gateway. Exercise restore against an isolated target before relying on these materials.

## 1. Stop writers and classify the failure

1. Freeze private Git promotions, scheduled delivery jobs and manual sync access. Record the incident, approver, UTC time, affected releases and the first failing command. A timeout, lost SSH connection or unavailable API means **unknown**, not a failed or completed sync. Do not submit another operation until the previous one is accounted for.
2. Reconfirm the private kubeconfig, endpoint, context and identity UID using the independent record. On mismatch, stop; do not repair the site file using values learned from an unexpected cluster. Use `just status "$SITE"` for a read-only report if available. If the Argo API is unavailable, inspect the Kubernetes records directly **only after** independently authenticating the target. In the examples, `ARGO_NS` is the control-plane namespace and `APP` the full Application name:

   ```sh
   kubectl --kubeconfig "$SITE/kubeconfig" -n "$ARGO_NS" get pods,deployments,statefulsets
   kubectl --kubeconfig "$SITE/kubeconfig" -n "$ARGO_NS" get applications.argoproj.io "$APP" -o yaml
   kubectl --kubeconfig "$SITE/kubeconfig" -n "$ARGO_NS" get appprojects.argoproj.io
   kubectl --kubeconfig "$SITE/kubeconfig" -n "$ARGO_NS" get events --sort-by=.metadata.creationTimestamp
   ```

3. Save evidence privately: registration UID, owner, project, source URL/path/SHA, destination, conditions, pending `operation`, `status.operationState`, actual revision, sync and health, hook results, workload UIDs and field owners. Compare each stage with the last accepted record. Check running resources and service health independently. Do not publish raw manifests, logs, diffs or credentials.

## 2. Restore the failed dependency

| Signal | Decision |
| --- | --- |
| Git unreachable, missing commit, CA or authentication error | Restore DNS, private connectivity, the trust chain and the exact repository with its approved objects. Reissue read-only credentials if necessary. Verify the commit is reachable from the private mirror; never substitute a moving ref. |
| API certificate or token failure | Reconfirm the endpoint, certificate hostname, chain and clock. Renew the site CA or scoped token out of band. Revoke any exposed token. Do not use an insecure CLI switch or an admin token for sync. |
| Permission denied or stale cache | Check controller namespace registration, resource discovery, read/watch and write grants, target namespaces, hook permissions and Argo project restrictions. Restore only approved rights. Do not switch to the default project or grant blanket access. |
| Shared object, foreign registration, UID or manifest mismatch | Halt. Compare the reviewed export, actual pinned Git tree and live ownership, including CRDs and any former Helm release. Correct the private inputs and re-review, or conduct an explicit ownership migration. Do not adopt, override or auto-delete. |
| Comparison or hook failure | Review controller and repo-server events, image availability, admission, required CRDs and the failing Job while its logs remain. Fix the cause first. A failed pre-sync check must not be bypassed. Check for partial writes and migration side effects before authorizing another sync. |
| HA degraded | Check scheduling, anti-affinity, disruption budgets, Redis/Sentinel quorum, HAProxy endpoints, API and repo-server readiness. Restore capacity before disrupting another member. Allow the single cluster shard to recover; additional shards are not replicas of that shard. |

For `provider: existing`, the enterprise owner restores the instance and its compatible CRDs. Never bootstrap a parallel controller. For `provider: managed`, first inspect the Helm release and history on the verified cluster. Preserve any surviving Applications, AppProjects, CRDs and credentials. Restore the approved archive, configuration and independent recovery access. If repair needs a control-plane write, obtain approval and run `just bootstrap-argocd "$SITE"` with the matching release and HA setting. It does not reinstall workloads. A managed chart upgrade resets chart values; recover the separately managed TLS, repository, OIDC, restricted workload grants and registration settings from the approved backup. If Helm reports an interrupted operation or ownership conflict, resolve the release state under the Kubernetes owner's recovery procedure before attempting another upgrade. Never erase release history or force a chart downgrade across incompatible CRD/storage versions.

Restore missing registrations from the last approved plan through the [normal promotion flow](../deployment/argocd.md#publish-and-promote). Do not replay snapshots containing `operation`, `status`, server-generated metadata or cascading finalizers. If stateful data or schemas changed, agree the recovery point with the data owner and prove restore compatibility before starting any workload rollback.

## 3. Resume or roll back one stage at a time

- If the pinned Git tree differs from local resources, registration may already point to that commit even though no sync was issued. Keep the sync account fenced until the discrepancy is explained. Correct the export and publish a reviewed commit, or restore the previous site/pack and its approved SHA. Do not sync via the UI to bypass the comparison.
- Re-run `just plan "$SITE"` and `just preflight "$SITE"` with the intended scope. For rollback select the previously approved **matching inputs and immutable revision** or a reviewed revert commit, not an Argo history override. Approval must cover any schema changes, data recovery and hook reruns. Removing a manifest will not roll back a created resource: deletion is separately authorized and protected.
- Re-enable only the approved runner. Invoke `just install "$SITE" RELEASE` for the reviewed stage, respecting its dependencies. Verify the server saw the same Application UID and revision, the operation succeeded, and the resources are `Synced` and `Healthy`. Investigate any `OutOfSync`, unknown result or pending deletion rather than enabling prune. A completed earlier stage is not automatically undone by a later failure.
- Confirm `just status "$SITE"` and `just accept "$SITE"`, plus application-specific read/write and recovery evidence where authorized. Record per-release revisions, remaining exceptions, recovery times and the sole active owner. Revoke temporary access and resume regular promotions only after acceptance.

## Emergency manifest-level intervention

If waiting for restoration is unsafe, obtain explicit incident approval for a bounded repair and rollback point. Fence **all** reconciliation writers for the affected resources, including in-flight operations and other automation. A missing UI or disabled automated sync is not fencing. Have the control-plane owner verify the fence and account for other tenants before suspending any shared controller.

Snapshot live resources and data, compare them with the last accepted signed export, and authorize only the necessary object-level changes. Use the verified target, preserve Argo tracking and field ownership, and stop on any conflict. Do not replay hook Jobs, force conflicts or establish a second Helm owner. Record every changed object and inverse operation. Reproduce accepted emergency changes in private site inputs, re-export and review the new commit. Restore Argo, compare live drift while still fenced, then authorize normal staged promotion and verification. A permanent switch to manual delivery requires a separate migration plan and explicit transfer of ownership.
