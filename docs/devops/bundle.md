# Build a signed offline bundle

Promote one [public release](releases.md) into a private ZIP64 for an existing
Kubernetes cluster. Keep the public ZIP intact. All modes carry its complete
chart cache, configuration, schemas and documentation; the mode selects
**workload images and optional controller tools**, not what to install.
Deployment remains a separate site approval.

Use a connected, unprivileged Linux staging host matching the controller CPU,
the matching reviewed checkout, Python 3.10+, GNU coreutils, OpenSSH, CA trust
and the [connected deployment tools](../deployment/platform.md). Reserve space
for a complete OCI layout, ZIP and test extraction. Keep private site files,
login material, signing keys, licensed media and model weights out of both
release inputs. The site provides Kubernetes, Git when using Argo CD, registry
routing and trust; this process does not deploy or modify them.

## Authenticate the public base

Use the named release ZIP, not a source export. Check the tag and commit against
the release approval. A checksum downloaded alongside a ZIP cannot establish
authenticity. In a single Bash session from the matching checkout:

```bash
set -euo pipefail
umask 077
read -rp 'Approved public release tag: ' tag
[[ $tag =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]
name=platform-ops-$tag
case $(uname -m) in x86_64) arch=amd64 ;; aarch64) arch=arm64 ;; *) exit 1 ;; esac
public=$name.zip
bundle=scripts/offline/bundle.py
sha256sum -- "$public" | cmp - "$public.sha256"
read -rp 'Independently approved public ZIP SHA-256: ' approved
[[ $approved =~ ^[0-9a-f]{64}$ ]]
printf '%s  %s\n' "$approved" "$public" | sha256sum --check -
python3 -I "$bundle" verify-public "$public"
```

Verification checks the versioned root, public allowlist, matching pins, chart
archives from all locks, Gateway API bundle, dashboard checksums and the
normalized union of `profiles.json` against `images.txt`. These generated
catalogs describe the whole public release, not a site's required images.

## Select the payload

| `collect --mode` | What is staged in addition to common tools |
| --- | --- |
| `standard` (default) | Argo CD CLI and bootstrap images, plus the full catalog of each `--profile` and any supplied site inventory. |
| `full` | All catalog profiles and tools, plus the supplied site inventory. No `--profile`. |
| `minimal` | Only roles, tools and images in the supplied inventory, plus any explicit extra images. No `--profile`. An empty plan may have no images or OCI layout. |
| `selected` | One or more explicit `--profile` catalogs and their tools. Any inventory must be scoped to those roles. No implicit Argo CD. |

In every mode `--inventory` adds the exact rendered references and the tools
for the listed roles. Its presence does **not** pull in the role's entire
catalog. For example, `argocd: []` in a minimal inventory stages the CLI for
an existing Argo CD, not its server images. The `test` role adds the optional
[validation tools](../profiles/test.md). Helm, Helmfile, just, kubectl, regctl,
jq, yq, Python and the pinned runtime wheels are common. `--extra-images` adds
one reviewed reference per line outside the profile indexes. It does not
activate roles or replace the site inventory check.

Generate the inventory from the approved private site using the same checkout.
Review hooks, injected sidecars, operator-created workloads and custom builds
on an authorized representative environment. List any additional images in a
separate file, never in site credentials or rendered Secrets. Use versioned
tags or `@sha256:` pins. Authenticate to source registries outside staging.

```bash
work=$(mktemp -d -p "$HOME" platform-staging.XXXXXXXX)
output=$work/$name-linux-$arch.zip
payload=$work/payload
read -rp 'Absolute directory containing reviewed site.yaml: ' site
just charts
just validate "$site"
just inventory "$site" > "$work/site.json"
jq . "$work/site.json"
arch_flags=()
while IFS= read -r cpu; do
  arch_flags+=(--workload-arch "$cpu")
done < <(yq -r '.target.architectures[]' "$site/site.yaml")
python3 -I "$bundle" collect "$public" "$payload" "${arch_flags[@]}" \
  --mode standard --inventory "$work/site.json"
```

Use a **new** payload directory each time. For a minimal site replace
`--mode standard` with `--mode minimal`. For a portable standard kit add, for
example, `--profile observe --profile test`. Include `--extra-images FILE`
when needed. Workload architectures are independent of the staging controller;
every image must support every selected Linux architecture. An unsupported
architecture is a release blocker, not a reason to omit a site's node pool.

### Independent extensions

For a standalone extension use the **same byte-for-byte public ZIP**:

```bash
python3 -I "$bundle" collect "$public" "$work/test-extension" "${arch_flags[@]}" \
  --mode selected --profile test
```

Build and sign this payload separately using the procedure below and a distinct
output name. A selected bundle is self-contained. Its lock and each profile
index pin the public release name and SHA-256. Never merge payload directories,
chart caches or OCI indexes, or extract one bundle over another. For a combined
site, collect a fresh approved inventory and rebuild the combined selection
from the exact public base. Resolve and review tags again. A new release or a
repacked ZIP requires a new base approval even if the version label matches.

## Review, assemble and sign

Inspect [the lock format](../../schemas/offline-manifest.schema.json) and
`$payload/offline/manifest.json` before promotion:

- `public_sha256` binds the original ZIP bytes. `public_files_sha256` hashes
  the checksum lines for files in that public ZIP, sorted by path. It excludes
  the private payload, which is covered by the manifest's pins and the built
  bundle's `checksums.sha256`.
- `controller_arch`, `workload_arches`, `mode`, `requested`, `profiles`,
  `inventory` and `extra_images` record the selection. A null inventory means
  none was supplied. An empty object records an explicitly empty site.
- `images` resolves each normalized reference to its registry digest. Review
  all resolutions. The shared `offline/images/` OCI layout keeps entire indexes
  and content-addressed blobs, including other platforms needed to preserve
  upstream digests. `oci` pins its metadata. Check redistribution rights and
  scan the actual layers for secrets; path checks cannot do this.
- `tools` covers [pinned downloads](../../scripts/offline/assets.json), including
  wheels. `indexes` pins `offline/profiles/<role>.json` files containing the
  corresponding image digests and role-specific tools. Common tools and extra
  images appear only in the global lock. No separate copy of an image is made
  for each role or tag.

```bash
python3 -I "$bundle" build "$public" "$payload" "$output"
python3 -I "$bundle" verify "$output" --public-sha256 "$approved"
(cd "$work" && sha256sum --check "$(basename "$output").sha256")
```

The builder streams members under `platform-ops-vX.Y.Z/`, rejects unsafe
paths, symlinks, unlisted files and missing inputs, re-derives profile indexes,
checks the OCI descriptor graph, blob hashes and architectures, and lists every
other member in `checksums.sha256`. The external checksum covers the whole ZIP.
Neither a lock nor an unsigned checksum authenticates a package.

Rehearse the [disconnected deployment](../deployment/air-gapped.md) with the
exact artifact and isolated test trust. On the trusted signing host, compare
the ZIP digest independently with the accepted rehearsal record. Provision the
public key to field teams independently, scoped to `platform-release` and the
`platform-ops` namespace. Then sign the verified checksum:

```bash
(cd "$(dirname "$output")" && sha256sum -- "$(basename "$output")") | cmp - "$output.sha256"
read -rp 'Release signing key path: ' signing_key
ssh-keygen -Y sign -f "$signing_key" -n platform-ops "$output.sha256"
```

Publish the immutable ZIP, `.zip.sha256` and `.zip.sha256.sig` manually to the
private release store. Confirm attachment limits and downloaded bytes. Record
both approved hashes, the site inventory, tag resolutions and rehearsal
results. Retain the previous signed package and matched backups. A Git mirror
update must not trigger promotion, registry writes or installation.
