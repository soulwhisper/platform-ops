# Deploy disconnected applications to SKS

Use the [signed internal ZIP](../devops/bundle.md) from private Forgejo.
Target **only the existing user-facing SKS workload cluster**. Obtain a
scoped kubeconfig, site-approved registry, pull routing, CA trust, DNS and
required application dependencies from the site owner. No node access or
cluster installation is involved. Do not access Sunmao infrastructure or
request its credentials. Only an authorized HTTPS model API may be consumed;
installation does not require a live inference request. Leave cold fallback
features inactive.

Use an unprivileged Linux controller with the ZIP's CPU architecture, glibc,
Bash, tar, gzip, coreutils, grep, cmp, flock, OpenSSH client, CA trust and
system Python 3.10+ at `/usr/bin/python3`. Confirm the workload architectures
separately with the SKS owner. Block public egress, including registry cache
misses. Keep all working directories private.

## Authenticate before extracting

In a fresh deployment directory place the named ZIP and two sidecars. Obtain
`/etc/platform-ops/allowed_signers` independently and check the version and
expected package hash against the approved change record to prevent rollback
or substitution with another signed site's package. In one Bash session:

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
[[ ! -e $name && ! -L $name ]]
python3 -I -m zipfile -e "$zip" .
cd "$name"
python3 -I scripts/offline/bundle.py verify "../$zip"
sha256sum --check --quiet checksums.sha256
run() { bash scripts/offline/run.sh "$@"; }
run just --list
run jq '{public_sha256, controller_arch, workload_arches}' offline/manifest.json
```

Stop on any failure. Never overlay or move a prepared release. `run` verifies
controller inputs on first use, prepares `.cache/controller/` with bundled
Python and the offline wheel, and sets `PLATFORM_OFFLINE=1`. Use it for each
command. Do not run `just charts` or connected CI tasks in the field.

## Check the site and image inventory

Use the approved private [application site](platform.md) outside the release.
Keep `site.yaml`, its scoped `kubeconfig` and any credentials protected.
Match `workloadArchitectures` to both the SKS scheduling scope and the signed
lock, even if the controller uses another architecture. Compare the expected
API endpoint and context independently before contacting the cluster.

```bash
read -rp 'Absolute approved site directory: ' site
run kubectl --kubeconfig "$site/kubeconfig" config view --minify \
  -o jsonpath='{.current-context}{" "}{.clusters[0].cluster.server}{"\n"}'
run just render --site "$site" > "$site/rendered.yaml"
run just images "$site" > "$site/images.txt"
run check-images < "$site/images.txt"
```

Review the rendered resources and image destinations. An empty list fails
`check-images`; for a resources-only change confirm the render contains no
workloads. Check operator-created and injected images separately. Missing
artifacts require a new approved package, not temporary Internet access.

## Import to a site-owned registry

Obtain explicit publishing approval for the target repositories and compare
existing tags with `offline/manifest.json` before writing. Use immutable tags;
stop on conflicts. Do not publish to vendor-managed registries. The example
uses a temporary login and one HTTPS destination under site control:

```bash
(
  HOME=$(mktemp -d)
  export HOME
  trap 'rm -rf -- "$HOME"' EXIT
  run regctl registry login registry.example.internal
  run import registry.example.internal
)
```

Upstream `docker.io/library/redis` maps to
`registry.example.internal/docker.io/library/redis`. Images already naming
the destination are published directly. To publish images naming a second
site-owned host directly, log in there too and add `--internal git.example.internal`
to `run import`. Hosts with explicit ports must be direct destinations, not
repository prefixes. The importer copies complete OCI graphs, checks registry
digests, preserves tags and assigns retention tags for digest-only references.
After an interruption, reconcile tags and rerun the same approved import.

Import does **not** rewrite manifests. Confirm SKS resolves original image
names through the approved site mirror with the same prefix convention, or
use reviewed direct internal references in the site render and collection.
Verify pull credentials and CA trust separately. If neither route works, stop
and coordinate with the SKS owner. Never change node configuration here.

## Preflight and install

Prepare approved namespaces, application Secrets and dependencies. Confirm
the private site selects only approved profiles. Run preflight and review its
result before applying; use the same site and release throughout.

```bash
run just preflight "$site"
run just install "$site"
```

Check each affected namespace with the scoped account:

```bash
read -rp 'Application namespace: ' namespace
run kubectl --kubeconfig "$site/kubeconfig" -n "$namespace" get pods -o wide
run kubectl --kubeconfig "$site/kubeconfig" -n "$namespace" get events --field-selector type=Warning
```

Accept only after a rehearsal with empty caches and public egress denied:
expected workloads ready on the approved architectures, correct image digests,
no unresolved pulls, application endpoints reachable and no public fetches.
On failure stop, preserve diagnostics and use the approved application recovery
plan and matched backups. Switching ZIPs does not undo CRD or data migrations.
