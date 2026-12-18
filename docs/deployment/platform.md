# Plan and deploy a site

Complete [preparation](preparation.md) first. Use the approved release directory for commands. On a connected checkout install the tools pinned in `.mise.toml` and run `just charts` to prepare the chart cache and dashboards. With a verified [disconnected ZIP](air-gapped.md), skip downloads and prefix every `just` command with `bash scripts/offline/run.sh`.

## Prepare a private site

Choose [minimal](minimal.md), [self-hosted](self-hosted.md), [enterprise](enterprise.md) or the [manual example](manual.md). The following creates a **new** protected directory under an existing private parent. Substitute the chosen example and approved access file. Never overwrite a working site's inputs.

```bash
set -euo pipefail
umask 077
export SITE=/srv/private/platform-site
mkdir -m 700 "$SITE"
install -m 600 examples/minimal/site.example.yaml "$SITE/site.yaml"
read -rp 'Approved workload kubeconfig path: ' kubeconfig
install -m 600 "$kubeconfig" "$SITE/kubeconfig"
```

Edit `site.yaml` outside the release. Replace all example values using the [site contract](../design/contracts.md). Use a trusted, single-context kubeconfig and independently supplied target pins. Never infer pins from whichever cluster happens to answer. Reserve `useExampleLab: true` for explicitly isolated examples, not production. Keep `argocd.token` (mode `0600`) and any verified `argocd-ca.crt` in the private site directory for [Argo CD](argocd.md). Do not include these files or site YAML in the Git export.

## Inspect without deploying

```bash
just validate "$SITE"
just plan "$SITE"
just render --site "$SITE" > "$SITE/rendered.yaml"
just images --site "$SITE"
just inventory "$SITE" > "$SITE/inventory.json"
```

Check providers, release names and order, namespaces, versions, images, dependencies, ownership and changes to persistent resources. With no site, `just render` and `just images` exercise catalog examples, **not** the minimal plan. A `NO_CHANGES` plan is a stop point, not an uninstall. For a subset, append the same profile or release names to plan, render, images, preflight and the selected delivery command. A filtered plan must still satisfy its dependencies.

## Preflight and promotion

After credentials and prerequisites for the intended stage are ready, run `just preflight "$SITE"`. This contacts the target. Authorize discovery, version and identity namespace reads, checks of the planned resources and their owners, and relevant route, storage, snapshot and service reads. Review Secret and Helm release access carefully: a read can reveal credentials. Do not broaden permissions or change pins to bypass a failure.

- **[Argo CD](argocd.md), default:** reuse an existing instance or separately authorize `just bootstrap-argocd "$SITE"` for a managed one. Export with `just export "$SITE" "$SITE/export"` to a fresh directory. Review and commit **only the export contents** to the designated private repository. Put the approved full commit SHA in `delivery.argocd.revision`, repeat preflight and authorize `just install "$SITE"` for the same scope. Never sync a branch tip or the public source repository.
- **[Manual](manual.md):** set `delivery.engine: manual` and use `just manual` for the reviewed scope. This is not a recovery shortcut for GitOps-owned resources.

Check `just status "$SITE"` and `just accept "$SITE"`. Review results against the [acceptance gates](../design/core.md#acceptance) and obtain provider evidence for anything not exercised. Active integration tests require [separate authorization](../profiles/test.md). On failure pause the next stage and use the [fallback guide](../runbooks/fallback.md).

## Collaboration

Set `applications.collaboration.enabled: true` to select Multica. Review the application and its route together. Supply:

- `contracts.database.secretRef` and the corresponding Secret in `servitor-apps`. The chart uses `multica-secrets` by default; provide `JWT_SECRET`, a scoped `DATABASE_URL` for dedicated PostgreSQL with pgvector, and credentials for the selected login flow. Test migrations and [consistent recovery](../design/data-services.md) before production.
- `contracts.routing` and the matching HTTPS `values.multica.backend.config.appUrl`, `frontendOrigin`, upload URL and any callback URI. Keep the hostname one label below the routing domain. Verify DNS, TLS and WebSocket forwarding through the [entry point](../design/networking.md).
- An approved upload storage class and backup path. Avoid scheduling concurrent writers on a single-node volume. Restrict sign-in and workspace creation to approved users; review `accessAllowedEmails` and `workspaceCreationAllowedEmails` under `values.multica.backend.config`. An identity issuer alone does not enable a login mechanism in this chart.

Isolate the task runtime from the deployment host and platform credentials. Check sign-in, denied access, an authorized task and attachment retrieval in a test scope. A disconnected site must verify the chosen authentication and integrations actually work without public egress. Model API probes are [separate operations](../design/ai-services.md).
