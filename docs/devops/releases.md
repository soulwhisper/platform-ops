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
| Lint and render | `just lint` and `just check-mirrors` | YAML, Ansible syntax, example inventory, rendered seed and peer configuration, and P2P join policy |
| Release digests | `just check-release` | Both architectures' binary, core and Cilium archive hashes against GitHub release metadata |
| Field pack | `bash .github/scripts/field-pack.sh v0.0.0` | Verify RKE2 and chart archives, assemble dashboards, test the extracted ZIP, compare image inventory and exercise route and backup validation. |
| Public inputs | `python3 .github/scripts/check-public.py` | Render both Compose modes and check bind mounts, packaging paths and documentation links. |

Run these from a checkout with the [controller tools](../deployment/rke2.md).
The packaging script also uses GNU coreutils, Python 3, curl and Mike Farah's
`yq` v4. Add each new CI job directly to `success.needs` so the summary
includes it. Keep the final check name stable.

## GitHub App access

Install the GitHub App on this repository with **Contents: read and write**
and configure the Actions secrets `APP_CLIENT_ID` and `APP_PRIVATE_KEY`.
Digest checks request a read-only installation token. Fork and Dependabot
PRs use the read-only workflow token instead. Locally, `just check-release`
uses `GH_TOKEN` if supplied and otherwise queries GitHub anonymously.

Only a manual dispatch on `main` can publish. It requests a separate
write token after the field pack passes validation. Merges, pushes and
tags never start a release.

## Review a release update

[Public testing only](renovate.md): Renovate tracks each architecture's version and SHA-256 as a pair in
[version.yaml](../../infrastructure/rke2/version.yaml). Both pairs belong
in one PR. Patch and RKE2 revision updates can open automatically; minor
and major updates require dashboard approval. Do not automerge releases.

Run `just lint` to check that both tags match, then `just check-release`
to compare both hashes with the official GitHub release assets. Neither
command connects to the VMs. Refresh any private mirror before deploying.
New pins affect fresh installs only; bootstrap refuses an installed version
mismatch rather than performing an upgrade.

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
