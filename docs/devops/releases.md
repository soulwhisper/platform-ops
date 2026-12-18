# CI and public releases

The public release is an input to site delivery. Publishing a field pack does not select a site, write a registry, approve a private Git revision or change a cluster.

## Review a change

Keep **`Infra Checks - Success`** as the required pull request check on `main`. In the `Infra-checks` workflow, include each required job directly in the summary job's `needs`. Inspect the results for the exact head revision; a skipped or cancelled check is not evidence of coverage.

From a connected checkout with the pinned `.mise.toml` tools, Python 3, Docker Compose, GNU coreutils, curl and Mike Farah's `yq` v4:

| Command | Purpose |
| --- | --- |
| `just lint` | Check repository configuration and Python sources. |
| `just check` | Exercise site contracts, provider migration, ownership and offline integrity failures. |
| `bash .github/scripts/isolated.sh admission` | On an authorized Linux amd64 CI runner with Docker, create a disposable Kubernetes 1.37 cluster, exercise Helmfile and admission, then remove it. Never supply site access. |
| `bash .github/scripts/isolated.sh gitops` | Exercise the managed Argo CD bootstrap and scoped sync against a disposable HTTPS Git fixture, including rejection of an unapproved change. |
| `python3 .github/scripts/check-public.py` | Check public inputs, documentation links and both standalone Compose modes. |
| `just charts` | Prepare pinned chart archives and dashboard assets. |
| `just render` and `just images` | Inspect catalog examples and rendered image references, not a particular site's deployment. |
| `bash .github/scripts/field-pack.sh v0.0.0` | Exercise public packaging and the extracted release. Use a disposable version for local checks. |
| `bash .github/scripts/site-pack.sh dist/platform-ops-v0.0.0.zip` | Use the verified public ZIP's manual example and chart cache to build a minimal signed bundle. Exercise disposable trust, both architecture declarations and the offline launcher without registry writes. The ZIP may be renamed. |

Review the [compatibility record](../../compatibility.yaml), schemas, role definitions, dependencies, defaults, hooks, CRDs, images and [offline inputs](bundle.md) together. Update `.github/field-pack.files` for added or removed public inputs. Keep real site files, generated private exports, credentials and licensed materials out of the archive.

For dashboard changes, edit the JSON sources under `kubernetes/dashboards/source`. Keep stable UIDs, generator entries, profile references and the archive list aligned. Package required plugins before disconnection. Keep site-specific dashboards private.

## Publish after approval

1. Configure the release GitHub App with **Contents: read and write** on this repository. Store `APP_CLIENT_ID` and `APP_PRIVATE_KEY` in Actions secrets. Pull requests must not need these credentials.
2. After the approved change lands, confirm the intended `main` revision. Choose **Actions → Release field pack → Run workflow** on `main` and supply a new `vMAJOR.MINOR.PATCH` tag. Do not reuse an existing release tag.
3. Verify that the published tag identifies the intended commit and that the ZIP and checksum match the reviewed release. Retain the provenance and digest. A checksum from the same download location is not independent authentication.
4. On trusted staging, select the required roles and build the [private site bundle](bundle.md). Rehearse [offline installation](../deployment/air-gapped.md) and [rollback](../runbooks/upgrade-rollback.md) before site promotion. The public release and the approved private deployment commit are different revisions.
