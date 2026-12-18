# Identity profile

[Identity](../../kubernetes/profiles/identity.yaml) registers application OIDC clients. It does **not** make Authentik a prerequisite for Kubernetes access, private Git, Argo CD bootstrap or recovery. Keep an independently authenticated operator and test the emergency path before enabling SSO.

## Providers and permissions

- **Managed:** deploy `identity-config` and the pinned Authentik server and worker in `security-system`. The chart does not install PostgreSQL or managed outposts. Grant only the deployment operator (or the designated Argo CD controller) the scoped permissions needed to manage the rendered workloads, Services and ConfigMaps. Neither Authentik server nor worker needs Kubernetes RBAC or an API token. Keep token automount disabled and do not grant their service account workload permissions. Restrict namespace administration and workload execution as tightly as the credentials those Pods can read.
- **Existing:** deliver only the `platform-oidc` ConfigMap in `security-system`. The Authentik owner must mount it on a compatible worker (`blueprints.configMaps: [platform-oidc]`), supply the three environment references from the [managed values](../../kubernetes/profiles/identity.yaml) and enable file discovery. A ConfigMap alone does not register clients. Verify compatibility with Authentik 2026.11 blueprint and redirect URI semantics.
- **External:** no ConfigMap or Authentik release. Register the clients with enterprise OIDC, Keycloak, Entra ID or another approved issuer. Broker LDAP/AD if necessary. Supply `contracts.identity.issuer` when consumed, the actual per-client discovery URL, audience, claims and secret references. Do not infer OIDC support from an application name or issuer setting.

Treat blueprint write access as identity administration: expressions run in the provider and can access user information. Require review of each change and reserve the application slugs, provider names, client IDs and group names before import. Do not reuse a pre-existing privileged group.

## Inputs and delivery

Supply a supported, backed-up PostgreSQL database and independently managed HTTPS access to the Authentik server. Terminate TLS on the approved route, preserve the public host and scheme, and trust only the approved proxy. Establish private DNS, CA trust and time synchronization for all clients. Protect the first-install setup endpoint until a designated operator has secured the local administrator and enrolled recovery factors.

Provision these Secrets privately in `security-system` **before managed deployment**:

- `authentik-config`: `AUTHENTIK_SECRET_KEY` (stable, high entropy), `AUTHENTIK_POSTGRESQL__HOST`, `AUTHENTIK_POSTGRESQL__NAME`, `AUTHENTIK_POSTGRESQL__USER`, `AUTHENTIK_POSTGRESQL__PASSWORD` and site-specific port, TLS and CA settings. Back up the key with the database recovery material. The existing Secret supplies the complete runtime environment, not inline `authentik.*` values.
- `platform-oidc-clients`: separate high-entropy values under `argocd`, `grafana`, `langfuse`. The worker reads these as `PLATFORM_ARGOCD_CLIENT_SECRET`, `PLATFORM_GRAFANA_CLIENT_SECRET` and `PLATFORM_LANGFUSE_CLIENT_SECRET`. The [blueprint](../../kubernetes/blueprints/applications.yaml) resolves `!Env` in the worker, not Helm or Argo CD. Give each consuming application only its own credential in its own namespace.

```yaml
profiles:
  identity: {provider: managed}
values:
  identity-config:
    argocd: argocd.example.internal
    grafana: grafana.example.internal
    langfuse: langfuse.example.internal
```

Use approved hostnames with optional ports, no scheme, path or wildcard. This bundle registers **all three** clients; reserve even unused hostnames and keep unused groups empty. It does not deploy these applications or switch their login method. For [offline use](../deployment/air-gapped.md), include the pinned chart and Authentik image plus the blueprint; provision the database, certificates, route and any upstream directory independently. No hosted login or public downloads are required by the blueprint.

For `managed` or `existing`, run `just plan "$SITE" identity`, `just render --site "$SITE" identity` and `just preflight "$SITE" identity`. Follow [deployment](../deployment/platform.md). Mount the ConfigMap before starting the worker. Confirm blueprint discovery and successful reconciliation in Authentik's administration interface before changing any client. For `external`, verify registrations with the issuer owner instead.

## Registration and acceptance

The per-provider issuer is `https://<authentik-host>/application/o/<slug>/`; append `.well-known/openid-configuration` to that URL. Preserve trailing slash semantics and validate the exact discovery `issuer` and JWKS. Providers are confidential authorization-code clients with strict HTTPS redirects, explicit consent, the default authentication and provider invalidation flows, and an asymmetric signing key resolved inside Authentik. Review the instance's `authentik Self-signed Certificate` and expiry or commission a dedicated signing key and update the approved blueprint. This key is not the HTTPS endpoint certificate.

| Client ID and slug | Exact callback path | Required group | Role claim |
| --- | --- | --- | --- |
| `platform-argocd` | `/auth/callback` | `platform-argocd-readers` | `reader` |
| `platform-grafana` | `/login/generic_oauth` | `platform-grafana-viewers` | `viewer` |
| `platform-langfuse` | `/api/auth/callback/authentik` | `platform-langfuse-users` | `user` |

Request `openid profile email`. The custom profile scope emits `groups` and `roles` for the three recognized groups. Direct group bindings restrict login; they neither create users nor grant application permissions. Use reviewed membership, require MFA in the authentication flow, and map only the matching group to read-only Argo project access, Grafana Viewer or approved Langfuse membership. Do not trust email as an immutable subject or assume it is verified. Never map all authenticated users to administrators.

After bootstrap, configure each client separately through its owner: Argo CD native OIDC with a Secret reference and group RBAC, Grafana Generic OAuth, or Langfuse's Authentik provider. Verify issuer, signature, audience, stable subject, group membership, least privilege and logout using one permitted and one denied account. Test that a wrong redirect is rejected. Do not store tokens in evidence. A working login is not proof that authorization or emergency access works.

## Emergency access, migration and rollback

Retain independently escrowed, audited Kubernetes and Argo CD recovery credentials and a local Authentik administrator outside upstream federation. When SSO fails, use the [Argo CD recovery procedure](../runbooks/argocd-recovery.md) or the established local account, not a fresh platform install. Freeze client changes, verify database and worker health, discovery, signing key and clock drift; revoke temporary access after recovery. Never disable TLS verification or globally relax group checks to restore access.

For a [provider migration](../runbooks/provider-migration.md), back up Authentik state and keys, map `(issuer, sub)` identities to prevent duplicate or misassigned accounts and stage new registrations alongside the old ones. Check each callback and role before switching a client. Keep old credentials valid only through the approved rollback window. Revert the client to its prior issuer and matching secret if necessary, revoke stale sessions and reconcile any new accounts. Removing a mounted blueprint does not undo database objects; retire registrations explicitly only after dependencies and [rotation](../runbooks/secret-rotation.md) are confirmed.
