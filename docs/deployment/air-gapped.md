# Deploy a disconnected RKE2 release

Use the [signed internal bundle](../devops/bundle.md), not a source ZIP or
the public chart cache. Start with clean Ubuntu Server 22.04 nodes matching
the tested APT baseline and architecture. The controller is the same
architecture and needs the normal Ubuntu userland (Bash, tar, gzip,
coreutils, util-linux, CA trust, OpenSSH client and system Python 3.10+
for ZIP extraction). Neither Git, Docker, mise, uv nor PyPI is needed for
the cluster installer. Do not run the installer as root.

Prepare [ops-01](ops-01.md) or equivalent services first. In the example,
`172.19.162.11` hosts the internal release, Zot and Forgejo registries;
`.100` provides DNS and NTP. Provision the `.20` API and supervisor VIP
separately for `.21`–`.23`. Install the independently verified site CA on
the controller, provide any required private services and credentials, and
verify SSH host keys and sudo per [host preparation](hosts.md). Block
public egress for controller, nodes and registry; use Zot **offline** mode.

## Authenticate before extracting

Use a private, writable controller directory under `/opt/apps/deployment/`.
Put the ZIP and two sidecars there. Provision `/etc/platform-ops/allowed_signers`
over an independent trusted channel before the transfer. Confirm the
approved version with the change owner to avoid accepting a signed but
obsolete release. Run the following in one Bash session:

```bash
set -euo pipefail
umask 077
cd /opt/apps/deployment
read -rp 'Approved release tag: ' tag
[[ $tag =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]
name=platform-ops-$tag
zip=$name-linux-$(dpkg --print-architecture).zip
ssh-keygen -Y verify -f /etc/platform-ops/allowed_signers -I platform-release \
  -n platform-ops -s "$zip.sha256.sig" < "$zip.sha256"
sha256sum -- "$zip" | cmp - "$zip.sha256"
test ! -e "$name"
python3 -m zipfile -e "$zip" .
cd "$name"
python3 scripts/offline/bundle.py verify "../$zip"
sha256sum --check --quiet checksums.sha256
run() { bash scripts/offline/run.sh "$@"; }
run just --list
run ansible-playbook --version
```

Stop on any error. Never overlay an existing installation. `run` prepares
`.cache/controller/` on first use, verifies tools and wheels, installs
only bundled wheels, sets `PLATFORM_OFFLINE=1` and uses bundled tools from
the release root. Keep that directory in place. Use `run` for each command;
`just charts`, lint and upstream release checks belong on connected hosts.

## Import workloads before bootstrap

The import requires HTTPS and write access. Use a protected temporary login
outside the release. The example password belongs to the `publisher`
account created on ops-01. Obtain equivalent access from the site custodian
when running elsewhere. If the image lock includes Forgejo images, log in
to `git.example.internal` with a scoped package token as well.

```bash
(
  HOME=$(mktemp -d)
  export HOME
  trap 'rm -rf -- "$HOME"' EXIT
  sudo cat /opt/apps/zot/publisher-password | \
    run regctl registry login registry.example.internal -u publisher --pass-stdin
  if run jq -e '.images | keys | any(startswith("git.example.internal/"))' offline/manifest.json >/dev/null; then
    run regctl registry login git.example.internal
  fi
  run import registry.example.internal --internal git.example.internal
)
```

The importer pushes the complete local OCI graph, verifies destination
digests, and retains tags. Digest-only references get a retention tag.
`docker.io/library/redis` maps to `registry.example.internal/docker.io/library/redis`;
`git.example.internal` images go directly to Forgejo. Preserve the original
image references in charts and configure node pull access separately for
private packages. For additional upstream hosts, set `rke2_extra_upstreams`
in inventory so the same prefix rewrite applies. Do not enable public
fallback or rely on a pull-through cache miss. Re-run import after correcting
an interrupted transfer; check tags against the approved lock first.

## Prepare private inputs and install

Start with a fresh private site directory. Copy only the examples and the
verified **public** CA certificate. Keep private keys, service tokens and
registry authentication outside the release. Edit the inventory for the
actual [topology](inventory.md). The important setting is
`all.vars.rke2_offline: true`; leave `rke2_package_mirror` unset.

```bash
site=/opt/apps/deployment/site
mkdir -m 700 "$site"
cp kubernetes/site.example.yaml "$site/site.yaml"
cp /usr/local/share/ca-certificates/ops-01.crt "$site/registry-ca.crt"
run yq '.all.vars.rke2_offline = true |
        .all.vars.rke2_registry_ca = "/opt/apps/deployment/site/registry-ca.crt"' \
  infrastructure/rke2/inventory.example.yaml > "$site/inventory.yaml"
export ANSIBLE_INVENTORY="$site/inventory.yaml"
```

Customize `site.yaml` and select only approved [application profiles](platform.md).
Use `useExampleLab: true` only in the example lab. Check rendered images
against `offline/manifest.json`, including operator-created images and any
site-built Grafana image. Missing artifacts require a new approved bundle,
not temporary Internet access. Ansible transfers the verified RKE2 binary,
`offline/rke2/ARCH/*.tar.zst` (core and Cilium) and `offline/debs/ARCH/*.deb`
directly; no online package repository is required.

```bash
run just images "$site" | run check-images
run just preflight
run just bootstrap
run just verify
run just kubeconfig
install -m 600 infrastructure/rke2/kubeconfig "$site/kubeconfig"
run just render "$site" > "$site/rendered.yaml"
```

Review rendered namespaces and resources, prepare required Kubernetes
Secrets and site dependencies, then install:

```bash
run just install "$site"
run kubectl --kubeconfig "$site/kubeconfig" get nodes -o wide
run kubectl --kubeconfig "$site/kubeconfig" get pods -A
run kubectl --kubeconfig "$site/kubeconfig" get events -A --field-selector type=Warning
```

Accept only after a rehearsal from empty caches with public egress denied:
all intended nodes Ready, Cilium healthy, expected workloads ready, no
unresolved image pulls, DNS and application endpoints reachable, and no
public fetches in firewall or registry records. Exercise a fresh worker or
replacement node and a workload restart. Protect both admin kubeconfig
copies. On failure stop before the next phase, preserve diagnostics, and
use the approved recovery plan and matched backups; switching ZIPs does
not undo etcd, package, CRD or data migrations.
