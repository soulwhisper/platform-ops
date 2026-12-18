# Choose a recovery path

No fallback is automatic. A supported substitute is not necessarily installed, synchronized or authorized. Identify the affected transaction and its owner, confirm the target and last accepted revision, then compare actual health, dependencies and data age with the agreed service limits. Keep the first failure and timestamp. A timeout is an unknown outcome: inspect the live state before retrying.

For Git-backed recovery, keep promotions frozen until the private Git reviewer verifies the approved **full lowercase 40-hex commit SHA** and its release manifests against the archived export and matching private site inputs. If the desired state changed, [re-export and review a new commit](argocd-recovery.md#3-resume-or-roll-back-one-stage-at-a-time). Pin the approved SHA in `delivery.argocd.revision` and [stage its private snapshot](../deployment/argocd.md#publish-and-promote) at `$SITE/approved.git` before installation. A branch, tag or abbreviated SHA is not a recovery point.

| Symptom | First read-only checks | Authorized path |
| --- | --- | --- |
| Wrong target, unexpected owner or failed signature | Compare independent identity pins, resource tracking, signer and archive digest | Stop. Obtain a new handoff or verified artifact. Do not disable validation or try another cluster. |
| Private Git, registry or distribution unavailable | Distinguish DNS, trust, authentication, missing Git revision, missing image platform and damaged archive | Hold promotions. Restore the exact revision and OCI graph from retained copies. Verify fresh pulls in isolation before reopening rollouts. |
| Argo CD unavailable or drift unexplained | Check controller and repo access, last operation, revision, health and active writers | Prefer [control-plane recovery](argocd-recovery.md). Consider [temporary takeover](manual-takeover.md) only if the service cannot wait. |
| Failure follows a rollout | Compare old and new manifests, events, migration status, readiness and consumer results | Pause dependent stages; use [upgrade and rollback](upgrade-rollback.md). |
| Certificate, secret or sign-in failure | Check chain, expiry, issuer, callback, binding status and client reload without printing credentials | Use independent recovery access and [rotation guidance](secret-rotation.md); never disable TLS or authorization. |
| Storage, database or backup failure | Check writer location, mounts, latest recoverable point and restore evidence | Preserve volumes and archives. Escalate to the data owner; do not initialize empty storage or promote another writer. |
| Model API unavailable | Check client DNS, trust, alias, authorization, quota and provider status | Suspend affected features. Qualify a replacement through the [same API checks](../design/ai-services.md). No public failover or backend access. |
| Existing capability no longer fits | Compare ownership, capacity, APIs, isolation and recovery guarantees | Qualify [alternatives](../design/enterprise-alternatives.md) and schedule a [provider migration](provider-migration.md). |

For an entry outage, test a separately approved VIP with the real hostname and certificate before changing DNS. Preserve the old route until caches and connections drain. Network, CSI or cluster changes belong to infrastructure operators; do not swap a CNI in place or relabel a PVC to move data.

Before any switch, record impact, loss and downtime limits, rollback criteria and approvers. Obtain specific authorization for disruptive action. Abort on lost isolation, uncertain writers, failed integrity or authentication, or exceeded limits. Repeat the affected [acceptance checks](../design/core.md#acceptance), record what remains unverified and identify the single active owner before closing.
