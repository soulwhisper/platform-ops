# Build the internal cluster ZIP

The [public release](releases.md) is the input, **not** a disconnected
installer. Promote one authenticated public ZIP to one signed, site-reviewed
ZIP64 for a specific Ubuntu Server 22.04 baseline and CPU architecture.
The target already has [ops-01](../deployment/ops-01.md) or equivalent
services. Their first boot, OS installation media, licensed accelerator
software and model weights have separate supply chains.

## Choose and authenticate inputs

Use a fresh connected Jammy VM matching the nodes' package state and
architecture (`amd64` or `arm64`), with Python 3.10+, APT, CA trust, SSH
client and sufficient storage for the payload, ZIP and a test extraction.
Use the **matching reviewed release checkout** for the commands below. Do
not work inside a live controller tree. Run as a regular user. Keep SSH
keys, registry authentication, private site files and signing material
outside both the checkout and staging area.

```bash
set -euo pipefail
umask 077
read -rp 'Approved public release tag: ' tag
[[ $tag =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]
name=platform-ops-$tag
arch=$(dpkg --print-architecture)
public=$name.zip
bundle=scripts/offline/bundle.py
sha256sum --check "$public.sha256"
python3 "$bundle" verify-public "$public"
```

Compare the public ZIP's hash with the approved release record, independently
of the download channel. ZIP checksums alone cannot establish provenance.
The verifier checks the versioned root and published file list, the RKE2
binary and chart hashes, dashboard sources and release inputs. Use an
approved signed Jammy APT snapshot matching the target baseline; refresh
its indexes with `sudo apt-get update` **on the staging twin only**.

## Resolve the payload once

```bash
# Use a private filesystem outside the checkout with space for all layers.
work=$(mktemp -d -p "$HOME" platform-staging.XXXXXXXX)
output=$work/$name-linux-$arch.zip
payload=$work/payload
python3 "$bundle" collect "$public" "$payload"
```

Do not stage under the release checkout. If your home directory is not suitable,
replace `$HOME` with an absolute, protected staging directory on another disk.
The final ZIP, checksum and site image list also stay in `$work`.

`collect` requires a **new** payload directory. It writes only `offline/`
inside it. Run again in another directory after changing inputs. Review:

- [assets.json](../../scripts/offline/assets.json) pins SHA-256 for both
  architectures' RKE2 core and Cilium image archives, CLI downloads,
  relocatable CPython 3.14 and all binary wheels including
  `ansible-core==2.22.1` and `pyyaml==6.0.3`. Update hashes from verified
  upstream releases alongside `.mise.toml`, RKE2 and Python changes. Verify
  both architectures. PyPI supplies file locations, not the trusted hashes.
- `offline/debs/$arch/` holds the requested host packages plus dependencies
  APT needs on that twin. Collection uses download-only with reinstall;
  installed dependencies already in the baseline are not a portable OS
  repository. Use the same image and patch level on every target. Test the
  exact set on an isolated clean clone before signing.
- `offline/manifest.json` binds the public ZIP hash, architecture, exact
  `.deb` names and hashes, and resolved workload image digests. Review tag
  resolutions against approved artifacts. Keep the reviewed payload for
  rebuilds; resolving tags or changing the APT snapshot is a new review.
- `offline/images/` is a shared OCI image layout. The collector copies
  entire indexes, including other platforms, so a chart's digest continues
  to work. Expect large archives. Build checks the complete descriptor
  graph, blob hashes and target Linux architecture. Missing access, images
  or platform support must be resolved before promotion.

The public `images.txt` covers rendered examples. It cannot discover every
operator-created workload, hook, vendor plugin, sidecar, site override or
custom build. Inventory these on a representative connected test cluster.
For a site, **replace the collect command above** with the following, using
[the deployment tools](../deployment/platform.md) on the connected side:

```bash
read -rp 'Absolute directory containing reviewed site.yaml: ' site
just charts
just images "$site" > "$work/site-images.txt"
# Add reviewed runtime-only references, one per line, before collection.
python3 "$bundle" collect "$public" "$payload" --extra-images "$work/site-images.txt"
```

Only pass image references, never configuration or credentials. Use
versioned tags or `@sha256:` references, not `latest`. For local observability,
first build and publish the site's `values.observability.grafanaImage` from
`kubernetes/dashboards` to a registry reachable from staging. The private
image is excluded from the public list; the site render adds it. Authenticate
to source registries outside the payload. Plan access to the same internal
registry name on both sides, or prepublish internal builds separately at
the approved site digest. Check image licenses and scan the actual layers;
file allowlists cannot detect secrets baked into an application image.

## Assemble, verify and sign

```bash
python3 "$bundle" build "$public" "$payload" "$output"
python3 "$bundle" verify "$output"
(cd "$work" && sha256sum --check "$(basename "$output").sha256")
```

`just bundle` and `just verify-bundle` accept the same arguments after the
subcommand. The root stays `platform-ops-vX.Y.Z/`. The builder streams
members without recompressing archives, rejects unlisted files, symlinks,
unsafe paths, exposed private keys and missing artifacts, and adds
`checksums.sha256` for every other member. Do not add a site directory,
registry login, kubeconfig, token or arbitrary vendor archive. The external
checksum covers the entire ZIP including the internal checksum list.

After a clean [disconnected rehearsal](../deployment/air-gapped.md), sign
the checksum on the trusted signing host. Independently provision the field
team's SSH allowed-signers file with the approved **public key**, scoped
to the principal `platform-release` and namespace `platform-ops`. For
example, on the signing host:

```bash
read -rp 'Release signing key path: ' signing_key
ssh-keygen -Y sign -f "$signing_key" -n platform-ops "$output.sha256"
```

Promote the immutable ZIP, `.zip.sha256` and `.zip.sha256.sig` together to
Forgejo Releases or controlled media. Check attachment limits, storage,
proxy timeouts and download integrity. Do not accept a replacement trust
key from the same channel. Retain the previous approved package, test
record and backups; do not automatically promote changes from a Git mirror.
