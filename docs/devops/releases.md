# CI and releases

## Required pull request check

Select **`Infra Checks - Success`** in the branch protection rule for `main`.
The `Infra-checks` workflow runs only when pull requests are opened,
updated with commits or reopened. There is no push or merge queue trigger.
Its final job lists every dependency and fails only if at least
one reports `failure`. Jobs skipped by path filters do not block the check,
even if all jobs are skipped. Cancelling the workflow stops the final job.

| Check | Local command | Coverage |
| --- | --- | --- |
| Lint | `just lint` | YAML syntax and style, Python compilation |
| Field pack | `bash .github/scripts/field-pack.sh v0.0.0` | Verify chart digests, assemble dashboards, test target rejection, routes, backups and image inventory from the extracted ZIP. |
| Public inputs | `python3 .github/scripts/check-public.py` | Render both Compose modes and check bind mounts, packaging paths and documentation links. |

Run these from a checkout with the [controller tools](../deployment/platform.md).
The packaging script also uses GNU coreutils, Python 3, curl and Mike Farah's
`yq` v4. Add each new CI job directly to `success.needs` so the summary
includes it. Keep the final check name stable.

## GitHub App access

Install the GitHub App on this repository with **Contents: read and write**
and configure the Actions secrets `APP_CLIENT_ID` and `APP_PRIVATE_KEY`.
Only manual dispatch from `main` mints the release token, after package checks.
PR jobs require no App credentials. Push, merge and tag events do not publish.
Review [Renovate proposals](renovate.md) in public testing only.

## Chart and dashboard changes

Review [chart pins](../../kubernetes/charts.lock.yaml) independently of
`home-ops`. Hash the exact chart archive, not the OCI manifest. Review
changed chart defaults, CRD schemas and images, then run `just charts`,
`just render` and `just images`. Check resource names and ports
against dependent URLs. Use release packages, not Flux source references.
Do not import home-specific network devices, address pools or credentials.

Edit the original JSON in `kubernetes/dashboards/source`. Vendir stages this
local directory and Kustomize builds stable ConfigMaps. The release Git
revision pins the local sources. When adding a board update the generator,
dashboard references and archive allowlist together. Keep private boards
in site configuration.

## Publish a field pack

After merging, select **Actions → Release field pack → Run
workflow** on `main` and enter a new `vMAJOR.MINOR.PATCH` tag. The workflow
publishes the verified archive, checksum and GitHub-generated release notes
for that commit. A release does not deploy or upgrade servers.

Update `.github/field-pack.files` when adding public inputs. Never include a
site inventory, kubeconfig, CA keys or unpublished designs. The GitHub ZIP
is the input to the [internal offline build](bundle.md), not its output.
