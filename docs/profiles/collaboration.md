# Collaboration

`applications.collaboration.enabled: true` selects the `multica` workload and `multica-route`. With the application off, no controller, routing, database or storage is needed for it. Start with the [enterprise example](../../examples/enterprise/site.example.yaml) and the [consumer checklist](../deployment/platform.md#collaboration).

This release uses an existing Secret in `servitor-apps` named by `contracts.database.secretRef`. The chart consumes the application keys and the external database URL from that **same** Secret. Supply a separate database account, pgvector support, trusted TLS, JWT key and the chosen sign-in credentials before rollout. The integrated PostgreSQL subchart, upstream Ingress, public sign-up and VCS integration are disabled. `contracts.storage.storageClass` selects the upload PVC class. The platform does not create a class or enable backups for you.

The route exposes the frontend only. Configure the HTTPS public origin one label below `contracts.routing.domain`. A separate Ingress or HTTPRoute is rendered from the [gateway contract](gateway.md); a site-provided parent does not need another controller. Restrict database access, upload storage, application keys and callbacks independently. Use `just plan SITE collaboration` and `just inventory SITE` to review the exact releases and images, then follow the selected engine's promotion procedure.

Test access denial, login, API and WebSocket traffic, a non-sensitive task and an upload/download round trip. Before a database or image upgrade, record a consistent [recovery point](../runbooks/backup-restore.md) and rehearse restoration with the matching application version. Never assume that reverting Git reverses a schema migration.
