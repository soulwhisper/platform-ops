# Migrate one provider at a time

Changing `provider`, removing a release or switching delivery engines changes desired ownership; it **does not** migrate state, stop the old controller or authorize deletion. Keep the prior site declaration, approved export, chart locks and running resources intact until the handoff is complete.

## Prepare and compare

1. Name source and destination owners, selected capability, affected consumers, maintenance window, maximum data loss (RPO), recovery time (RTO), rollback deadline and approval authority. Agree on the point after which simple rollback is no longer safe.
2. Save the source plan and live inventory: API group/kind, namespace, name, UID, Helm release, Argo CD tracking, owner references, finalizers, CRDs, webhooks, retained storage and dependent namespaces. Include resources created by operators, not just rendered YAML.
3. Build a separate candidate site directory. Change only the intended role and consumer references. Compare `just plan "$SOURCE_SITE"` with `just plan "$CANDIDATE_SITE"` and `just render --site "$SOURCE_SITE"` with `just render --site "$CANDIDATE_SITE"`, including unchanged releases. Investigate every resource that disappears, changes owner or gains cluster privileges. `existing` retains only supported bindings; `external` supplies no releases for that role. Identify who maintains each remaining binding.
4. Validate the replacement independently under a distinct name or isolated scope. Restore a copy first. Check APIs, credentials, trust, quotas, retention, service limits and user behavior. Do not run competing controllers on the same objects as a test.

## Protect the affected state

| Scope | Required before cutover |
| --- | --- |
| Policy and network | Compare audit decisions and exceptions; verify both allowed and denied paths. Avoid an enforcement gap or two blocking admission paths. |
| Secret and PKI | Inspect ExternalSecret `creationPolicy`, `deletionPolicy`, target owner references and garbage collection. `Retain` alone does not protect a target when its owner is deleted. Stage a separately owned target, overlapping trust and tested reload before detaching the old producer. |
| Identity | Preserve subject mappings, client secrets, callbacks, group authorization, emergency login and a session revocation plan. Test a permitted and a denied account. |
| Data and recovery | Protect PVC/PV reclaim policy, snapshots, WAL, independent archives, encryption keys and retention. Restore to fresh storage; verify a client read and consistency across database and attachments. |
| Telemetry | Preserve historical query access, labels, dashboards and alert routing. Mark a cutover timestamp; verify fresh data without duplicate ingestion or notifications. |
| Delivery engine | Trace Helm records and Applications, including hooks, cluster resources and tracking annotations. Preflight rejects foreign ownership; neither engine performs in-place adoption. Require a separately named, non-overlapping installation and a traffic switch. If fixed names or cluster-wide resources conflict, use a separate approved cluster or stop. A new namespace alone may not isolate the owners. |

## Cut over and close

Obtain explicit approval. Freeze changes, fence the old writer, finish and verify the final copy, then transfer the approved references and sole reconciliation authority. Confirm the old owner cannot prune or reclaim the destination objects. Do not uninstall the old chart, delete an Application, strip tracking or finalizers, or remove shared CRDs to make a conflict disappear. For destination releases, repeat scoped target and ownership preflight before [promotion](../deployment/platform.md#preflight-and-promotion). For an external service, require the owner's acceptance evidence before switching consumers.

Verify [acceptance](../design/core.md#acceptance) and compare unaffected roles with the baseline. Before new writes, a failed cutover can return to the retained endpoint after fencing the replacement. **After new writes**, reconcile changes or perform a tested reverse migration first; otherwise stop for a data-loss decision. Keep the source recoverable but inactive. Decommission only after the rollback window, dependency review and separate deletion approval.
