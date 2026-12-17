# Build the internal SKS application ZIP

Promote one [public GitHub release](releases.md) manually to a signed ZIP64
for private Forgejo. It contains application inputs, locked chart archives,
controller tools and workload images for an **existing customer SKS cluster**.
The site provides the cluster, registry, pull routing, trust and credentials.
Do not package the Sunmao service, its infrastructure, model weights or API
credentials. Only the authorized HTTPS model API is in scope at runtime.
Optional SmartX features remain cold unless separately approved.

## Authenticate the public input

Use the matching reviewed release checkout on a connected Linux staging
host with the **controller's** CPU architecture, Python 3.10+, CA trust,
GNU coreutils, OpenSSH signing tools and the [connected application
tools](../deployment/platform.md). Work unprivileged, outside live controller
and site trees. Keep registry credentials and signing keys outside staging.
Allow space for a complete OCI layout, ZIP and test extraction.

Download the named ZIP and checksum, not a source export. Check the release
commit, tag and SHA-256 against the independently approved release record.
A checksum obtained alongside the ZIP is not proof of authenticity.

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
read -rp 'Independently approved SHA-256: ' approved
[[ $approved =~ ^[0-9a-f]{64}$ ]]
printf '%s  %s\n' "$approved" "$public" | sha256sum --check -
python3 "$bundle" verify-public "$public"
```

The verifier checks the versioned root, matching public file list, tool and
compatibility inputs, chart archive digests and dashboard checksums.

## Collect the reviewed site payload

Start in a private directory outside the checkout. Render the approved site
with the same release. Inventory operator-created workloads, hooks, injected
sidecars and site builds on a representative test cluster. Add references
missing from the render, one per line. Never append credentials or site YAML.
Authenticate to source registries outside the payload. Publish site-built
images at reviewed versions accessible from staging before collecting.

```bash
work=$(mktemp -d -p "$HOME" platform-staging.XXXXXXXX)
output=$work/$name-linux-$arch.zip
payload=$work/payload
read -rp 'Absolute directory containing reviewed site.yaml: ' site
just charts
just images "$site" > "$work/site-images.txt"
# Review and supplement site-images.txt before continuing.
```

Select the site's actual `workloadArchitectures` independently of the
controller. For a single workload architecture pass just one flag; for mixed
Linux pools pass both. The command below derives flags from the approved
site. Every included image must support every
selected architecture. Do not drop an architecture to work around missing
platforms. Correct the images or scheduling scope and repeat the review.

```bash
arch_flags=()
while IFS= read -r cpu; do
  arch_flags+=(--workload-arch "$cpu")
done < <(yq -r '.workloadArchitectures[]' "$site/site.yaml")
python3 "$bundle" collect "$public" "$payload" "${arch_flags[@]}" \
  --extra-images "$work/site-images.txt"
```

`collect` requires a new payload directory and combines `images.txt` from
the public ZIP with the extra references. Packaging an image does not enable
its profile. Use versioned tags or `@sha256:` pins. Inspect:

- [assets.json](../../scripts/offline/assets.json) pins downloads for both
  controller architectures: Helm, Helmfile, just, kubectl, regctl, jq, yq,
  relocatable Python and PyYAML. Review hashes against upstream artifacts
  alongside tool version changes. PyPI only supplies wheel locations.
- `offline/manifest.json` binds `public_sha256`, `controller_arch`,
  `workload_arches` and the `images` reference-to-digest map. Review every tag
  resolution. Keep the approved payload; resolving tags again is a new review.
- `offline/images/` contains entire OCI indexes, including other platforms,
  to preserve upstream digests. Build checks the descriptor graph, blob hashes
  and required Linux architectures. Scan actual layers for secrets and review
  redistribution rights; path checks cannot inspect image contents.

## Assemble, rehearse and sign

```bash
python3 "$bundle" build "$public" "$payload" "$output"
python3 "$bundle" verify "$output"
(cd "$work" && sha256sum --check "$(basename "$output").sha256")
```

`just bundle` and `just verify-bundle` take the same arguments after the
subcommand. The builder streams members under `platform-ops-vX.Y.Z/`, rejects
unsafe paths, symlinks, unlisted files and missing inputs, and records every
other member in `checksums.sha256`. The external checksum covers the whole
ZIP. Keep private site files, login material and kubeconfigs separate.

Rehearse the [disconnected deployment](../deployment/air-gapped.md) against
the exact artifact using an isolated test trust policy. On the trusted signing
host independently compare the ZIP digest with the accepted rehearsal record,
then sign the verified checksum. Provision the public key independently to
field teams, scoped to `platform-release` and namespace `platform-ops`.

```bash
(cd "$(dirname "$output")" && sha256sum -- "$(basename "$output")") | cmp - "$output.sha256"
read -rp 'Release signing key path: ' signing_key
ssh-keygen -Y sign -f "$signing_key" -n platform-ops "$output.sha256"
```

Manually publish the immutable ZIP, `.zip.sha256` and `.zip.sha256.sig` to
private Forgejo Releases. Check attachment limits, proxy timeouts and download
integrity. Retain the release record, previous signed package and backups.
A Git mirror update must not trigger promotion or application installation.
