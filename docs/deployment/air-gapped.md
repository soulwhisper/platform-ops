# Deploy to a disconnected Kubernetes cluster

Use the [signed private ZIP](../devops/bundle.md) for the approved site and
existing workload cluster. Obtain scoped credentials, DNS, CA trust, registry
routing and external service contracts from the site owner. The default Argo CD
path also requires approved private Git access from the cluster, system Git
on the deployment host and a private [review snapshot](argocd.md#publish-and-promote). The explicit
manual path requires neither Git nor Argo CD. Neither path provisions nodes,
networking, storage or inference infrastructure.

Use an unprivileged Linux controller matching the package architecture with
glibc, Bash, tar, gzip, GNU coreutils, grep, diffutils, flock, an OpenSSH client,
CA trust and system Python 3.10+ at `/usr/bin/python3`. Confirm the workload
architectures separately. Deny public egress, including registry cache misses,
and keep working directories private.

## Authenticate before extracting

In a fresh deployment directory place the named ZIP and both sidecars. Obtain
`/etc/platform-ops/allowed_signers` independently. Check the version, controller
CPU and **both** SHA-256 values against the approved record to prevent rollback,
site substitution or mixing public bases. In one Bash session:

```bash
set -euo pipefail
umask 077
cd /opt/apps/deployment
read -rp 'Approved release tag: ' tag
[[ $tag =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]
name=platform-ops-$tag
case $(uname -m) in x86_64) arch=amd64 ;; aarch64) arch=arm64 ;; *) exit 1 ;; esac
zip=$name-linux-$arch.zip
ssh-keygen -Y verify -f /etc/platform-ops/allowed_signers -I platform-release \
  -n platform-ops -s "$zip.sha256.sig" < "$zip.sha256"
sha256sum -- "$zip" | cmp - "$zip.sha256"
read -rp 'Approved site ZIP SHA-256: ' approved
[[ $approved =~ ^[0-9a-f]{64}$ && $(cut -d' ' -f1 "$zip.sha256") == "$approved" ]]
read -rp 'Approved public base ZIP SHA-256: ' base
[[ $base =~ ^[0-9a-f]{64}$ ]]
[[ ! -e $name && ! -L $name ]]
/usr/bin/python3 -I -m zipfile -e "$zip" .
cd "$name"
/usr/bin/python3 -I scripts/offline/bundle.py verify "../$zip" --public-sha256 "$base"
sha256sum --check --quiet checksums.sha256
run() { bash scripts/offline/run.sh "$@"; }
run just --list
run jq '{public_release, public_sha256, mode, profiles, controller_arch, workload_arches}' offline/manifest.json
```

Stop on any failure. Never overlay or move a prepared release. A `selected`
extension is a separate signed package: use its own approved filename in a
fresh directory and require the same public base hash. Do not copy its files
into the first package. A combined deployment requires a freshly built,
reviewed and signed bundle.

The launcher checks controller inputs on first use, prepares the pinned tools
and offline Python environment under `.cache/controller/`, and sets
`PLATFORM_OFFLINE=1`. Use `run` for every command. Do not run `just charts`,
network-based installers or connected CI tasks in the field. If setup is
interrupted, start from a fresh authenticated extraction.

## Verify the site without writing to the cluster

Use the approved [site directory](platform.md) outside the release. Protect
`site.yaml`, `kubeconfig`, `argocd.token` and other private inputs. Check
`target.architectures` against the actual scheduling scope and the lock. Confirm
the expected server, context and namespace UID independently before any live
request.

```bash
read -rp 'Absolute approved site directory: ' site
run kubectl --kubeconfig "$site/kubeconfig" config view --minify \
  -o jsonpath='{.current-context}{" "}{.clusters[0].cluster.server}{"\n"}'
run just validate "$site"
run just plan "$site"
run just inventory "$site" > "$site/inventory.json"
run check-inventory --exact < "$site/inventory.json"
run just render --site "$site" > "$site/rendered.yaml"
```

`check-inventory --exact` compares the whole normalized role-to-image map with
the site inventory bound at collection. For an unbound portable kit it checks
per-role coverage. `check-inventory` without `--exact` permits approved
subsets, for example a manual release within one role. `check-images` accepts
a **nonempty** newline-delimited image list and checks global coverage only.
Review the rendered resources, destinations, operator-created and injected
images separately. Packaging a profile is not permission to deploy it.

A minimal inventory can contain roles with no images, or be empty. If the plan
reports `NO_CHANGES`, do not install, create empty Applications or prune
resources. An empty image map needs no registry import. A missing role, CLI,
architecture, digest or other dependency requires a new approved bundle, not
temporary Internet access.

## Import images when required

Review `offline/manifest.json` and `offline/profiles/<role>.json`. Import
publishes **the entire locked image map**, not just the site's active roles.
Obtain publishing approval for every target repository, compare existing tags
against the lock and stop on conflicts. Require immutable tags. Do not publish
to vendor-managed or unauthorized registries. Example using a temporary login
for a site-owned HTTPS registry:

```bash
(
  HOME=$(mktemp -d)
  export HOME
  trap 'rm -rf -- "$HOME"' EXIT
  run regctl registry login registry.example.internal
  run import registry.example.internal
)
```

`docker.io/library/redis` maps to
`registry.example.internal/docker.io/library/redis`. Images already naming the
destination are published directly. For a second site-owned direct destination,
log in there too and add `--internal git.example.internal` to `run import`.
Hosts with explicit ports must be direct destinations, not repository prefixes.
The importer copies complete OCI graphs, checks registry digests, preserves
tags and assigns retention tags for digest-only references. After interruption,
reconcile tags before retrying the same approved import.

Import does **not** rewrite manifests. Confirm that the site resolves upstream
names through the approved mirror with this prefix convention or use reviewed
direct internal references in both the site render and collection. Verify pull
credentials and CA trust separately. If neither route works, stop and coordinate
with the cluster owner; do not change node configuration here.

## Promote with one owner

Prepare approved namespaces, referenced Secrets and external dependencies.
Review the site plan, identity checks, grants and backup points with the owner.
Use only the selected delivery engine:

- **[Argo CD](argocd.md)** (default): reuse the approved instance. Only for an
  explicitly authorized `managed` instance, follow the separate bootstrap
  procedure using `run just bootstrap-argocd "$site"`. Provision private Git
  trust and credentials independently. Run `run just export "$site" "$site/export"`
  into a new directory, review and commit the exported files to the approved
  private Git root, then pin `delivery.argocd.revision` to that full commit SHA.
  Transfer the [read-only bare snapshot](argocd.md#publish-and-promote) for that
  commit into `$site/approved.git`, preserving permissions and verifying its origin.
  The runner checks all selected release trees locally before registration.
  Run `run just preflight "$site"` and review the result before
  `run just install "$site"`. Review and promote in dependency order; do not
  enable automatic pruning or accept an unreviewed revision override.
- **[Manual](manual.md)**: require `delivery.engine: manual` and confirmed
  Helm ownership. Preflight the exact selection, for example
  `run just preflight "$site" policy`, then, if approved,
  `run just manual "$site" policy`. Do not use this to take over Argo CD
  resources during an outage. Follow the [takeover procedure](../runbooks/manual-takeover.md).

Use `run just status "$site"` and `run just accept "$site"` to collect evidence.
Check readiness, image digests, namespace events, service contracts and expected
access with empty caches and public egress denied. Obtain the equivalent results
from external test owners; skipped or unauthorized checks are not passes. Do not
initiate active tests, model requests or recovery drills without their own
approval. On failure stop, preserve diagnostics and use the approved
[recovery plan](../runbooks/upgrade-rollback.md) with matched backups. Changing
ZIPs does not undo ownership changes, CRDs or data migrations.
