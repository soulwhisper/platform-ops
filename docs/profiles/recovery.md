# Recovery profile

The [recovery catalog](../../kubernetes/profiles/recovery.yaml) protects a selected `servitor-apps` PVC using VolSync, CSI snapshots and an independent restic repository. Database-native WAL archiving and scheduled PostgreSQL backups belong to the [database profile](database.md), not the file mover. Neither path backs up the control plane, client Secrets, registry, Git service, Langfuse event bucket or other PVCs automatically.

## Ownership and prerequisites

- `managed` installs VolSync in `storage-system` and a namespaced `ReplicationSource/application-files` in `servitor-apps`. The controller requires approved CRD/RBAC installation and permission to create movers, snapshots and working PVCs. Review mover security and temporary storage requirements with the storage owner.
- `existing` installs only the ReplicationSource using compatible existing VolSync controllers and movers. Check the served API and permissions before creating it.
- `external` creates nothing. An enterprise backup service must supply evidence of the protected datasets, success timestamps, retention, recovery points and tested restoration times. Do not infer protection from a snapshot schedule alone.

For `managed` or `existing` VolSync, use a bound source PVC, a `VolumeSnapshotClass` compatible with its CSI driver, and a storage class that can provision a temporary volume from that snapshot. A crash-consistent filesystem snapshot may not be application-consistent. Arrange quiescing or an application-native backup when needed.

```yaml
profiles:
  recovery: {provider: managed}
values:
  application-backup:
    sourcePVC: application-uploads
    storageClass: enterprise-csi
    snapshotClass: enterprise-snapshots
    repository: application-restic
    schedule: '30 1 * * *'
```

`repository` names a Secret in `servitor-apps`, not a URL. For S3 supply `RESTIC_REPOSITORY` (`s3:https://…/bucket/dedicated-prefix`), a separate `RESTIC_PASSWORD` and scoped `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`. Escrow the repository password independently of the protected cluster. Use verified HTTPS with a trusted CA, independent credentials and a recovery failure domain separate from the source volumes. Grant only repository operations including locks and authorized pruning. Keep write-protected recovery copies independent of the mover account. Never reuse the Barman or application event prefix. The five-field schedule omits seconds. Retention keeps seven daily and four weekly points; align bucket lifecycle and any object locks with this policy.

## Offline installation and acceptance

**External:** no VolSync chart, binding or promotion is required. Obtain the service owner's dataset inventory, recent backup and retention records, and an isolated restore report. Compare the last recoverable point, restored application contents and measured restore time with the agreed RPO and RTO. Missing evidence blocks acceptance; an empty plan is not a backup.

**Managed or existing VolSync:**

1. For `managed`, stage the pinned VolSync chart and controller/mover image for each target architecture; the locked chart uses the same image for the restic mover. For `existing`, have the controller owner confirm API compatibility and offline mover availability. In both cases confirm CSI snapshot controllers and CRDs are available. Keep restore tools, data images and credentials accessible independently of production Git and identity.
2. Run `just plan "$SITE" recovery`, `just validate "$SITE"`, `just render --site "$SITE" recovery` and `just preflight "$SITE" recovery`. Verify the owner, source namespace, classes and repository reference. After approval, [publish and pin the reviewed export](../deployment/argocd.md#publish-and-promote) and run `just install "$SITE" recovery`, or use `just manual "$SITE" recovery` only on a manual site.
3. Inspect `just status "$SITE" recovery` and static `just accept "$SITE" recovery` or equivalent external test evidence. Check the source's `status.lastSyncTime`, conditions, mover result, repository snapshot time and retention. Compare the last restorable point with the agreed RPO and verify restore time against the RTO. A healthy controller and a scheduled trigger are insufficient.

## File restore drill

Restoration is a separate **active operation**. Require written scope, an isolated destination and a disposable copy of the repository with separate credentials. Never target a production PVC or point a drill writer at the live repository.

1. Record the selected recovery time, source identifier, expected file hashes, ownership and application consistency markers. In the isolated environment prepare an empty `rehearsal-files` PVC with adequate capacity and a `rehearsal-restic` Secret pointing at the copy.
2. Review this example against the installed VolSync API. Choose a unique manual token and a `restoreAsOf` time covered by the copied snapshots. The restore writes directly to the named destination PVC.

   ```yaml
   apiVersion: volsync.backube/v1alpha1
   kind: ReplicationDestination
   metadata: {name: files-drill}
   spec:
     trigger: {manual: drill-001}
     restic:
       repository: rehearsal-restic
       destinationPVC: rehearsal-files
       copyMethod: Direct
       restoreAsOf: '2026-01-01T02:00:00Z'
   ```

3. Under the separate drill authorization, commission only the isolated destination. Require `status.lastManualSync` matching the token, successful conditions and an independently inspected restored snapshot. Mount the result read-only for verification. Compare content, permissions and application markers; record the actual restore point, elapsed time and discrepancies.

## PostgreSQL drill

This separately authorized drill applies to [CloudNativePG with Barman](database.md#postgresql), independent of the file backup provider. For an external database, obtain equivalent evidence from its owner. Verify a successful `Backup`, `ScheduledBackup` status, current WAL archiving and the [Barman last available backup timestamp](https://cloudnative-pg.io/plugin-barman-cloud/docs/observability/). Select a time within the recoverable WAL interval, not merely the most recent job finish time.

1. Provision isolated CloudNativePG and Barman controllers, matching PostgreSQL major and extensions, enough new storage and scoped **read-only** credentials for a protected backup copy. Create an `ObjectStore` named `drill-source` for that copy, with verified endpoint CA. Do not grant it retention deletion rights.
2. Create a second `ObjectStore`, `drill-destination`, with distinct credentials scoped to a fresh, empty, writable archive prefix outside the source bucket. Verify endpoint trust for both stores. Use a new cluster name and new PVCs. Replace `bootstrap.initdb` with `bootstrap.recovery`. Read the source via `externalClusters` and direct the restored cluster's WAL archiver only to `drill-destination`. Do not copy the production backup schedule. This is a fragment of the isolated Cluster spec, not an overlay on the production release:

   ```yaml
   bootstrap:
     recovery:
       source: original
       recoveryTarget: {targetTime: '2026-01-01 02:00:00+00'}
   externalClusters:
     - name: original
       plugin:
         name: barman-cloud.cloudnative-pg.io
         parameters: {barmanObjectName: drill-source, serverName: platform-db}
   plugins:
     - name: barman-cloud.cloudnative-pg.io
       isWALArchiver: true
       parameters: {barmanObjectName: drill-destination}
   ```

3. Confirm the recovered timeline and last transaction markers, expected row counts, extensions and a TLS application read using isolated credentials. Verify that new WAL reaches only the destination archive. Record the achieved RPO and RTO. A failed or unperformed drill means recovery is unverified, not production-ready.

## Migration and rollback

Keep the original restore points, credential escrow and evidence during provider changes. Rehearse the replacement against a copy, reconcile retained points and switch scheduling only after approval. Never run competing repository writers or retention policies. To reverse a migration, stop the replacement writer, check repository compatibility and resume the known-good schedule. Profile removal is not deletion approval. Dispose of drill data and credentials only under the approved retention process.
