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
| Release digests | `just check-release` | Both archive hashes against GitHub release metadata |
| Field pack | `bash .github/scripts/field-pack.sh v0.0.0` | Download and verify RKE2 and Helm archives, assemble boards, extract, lint and generate Talos config. Render both catalogs and compare image lists offline. |

Run these from a checkout with the [controller tools](../deployment/rke2.md#configure-the-controller).
The packaging script also uses GNU coreutils, tar, curl and Mike Farah's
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

Renovate tracks each architecture's version and SHA-256 as a pair in
[version.yaml](../../infrastructure/rke2/version.yaml). Both pairs belong
in one PR. Patch and RKE2 revision updates can open automatically; minor
and major updates require dashboard approval. Do not automerge releases.

Run `just lint` to check that both tags match, then `just check-release`
to compare both hashes with the official GitHub release assets. Neither
command connects to the VMs. Refresh any private mirror before deploying.
New pins affect fresh installs only; bootstrap refuses an installed version
mismatch rather than performing an upgrade.

## Chart and dashboard changes

Review [chart pins](../../platform/charts.lock.yaml) independently of
`home-ops`. Hash the exact chart archive, not the OCI manifest. Review
changed chart defaults, CRD schemas and images, then run `just charts`,
`just images infra` and `just images gpu`. Check resource names and ports
against dependent URLs. Use release packages, not Flux source references.
Do not import home-specific network devices, address pools or credentials.

Edit the original JSON in `platform/dashboards/source`. Vendir stages this
local directory and Kustomize builds stable ConfigMaps. The release Git
revision pins the local sources. When adding a board update the generator,
dashboard references and archive allowlist together. Keep private boards
in site configuration.

## Publish a field pack

After merging, select **Actions → Release field pack → Run
workflow** on `main` and enter a new `vMAJOR.MINOR.PATCH` tag. The workflow
publishes the verified archive, checksum and GitHub-generated release notes
for that commit. A release does not deploy or upgrade servers.

The packaging script copies an explicit list of files. When adding a public
guide or runtime dependency, include it in that list and verify its links
from the extracted archive. Never include an operator inventory, kubeconfig
or unpublished drafts. Field operators start with [installation](../deployment/rke2.md#field-installation).
