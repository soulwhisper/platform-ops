#!/usr/bin/env bash
set -euo pipefail

TAG=${1:?Supply a release tag}
[[ $TAG =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo 'Expected vMAJOR.MINOR.PATCH' >&2; exit 1; }
NAME=platform-ops-${TAG}
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
PACK=$WORK/$NAME
RKE2=infrastructure/rke2
mkdir -p "$PACK/.cache/rke2" dist
cp --parents LICENSE README.md .mise.toml .yamllint.yaml ansible.cfg justfile \
  docs/README.md docs/design/core.md docs/deployment/{hosts,inventory,preparation,rke2,talos,platform}.md docs/devops/releases.md \
  infrastructure/talos/{bootstrap.sh,inventory.example.yaml} \
  platform/{charts.lock,gpu,infra,site.example}.yaml platform/releases.py \
  platform/resources/Chart.yaml platform/resources/templates/{edge,observability,postgres}.yaml \
  platform/dashboards/{Dockerfile,kustomization.yaml,vendir.yml,vendir.lock.yml} \
  platform/dashboards/source/{nodes,kubernetes,network,storage,postgres}.json \
  "$RKE2"/{bootstrap,check-release,export-kubeconfig,inventory-check,inventory.example,preflight,verify,version}.yaml \
  "$RKE2"/group_vars/rke2_servers.yaml "$RKE2"/tasks/{install,package,registry-policy,ubuntu}.yaml \
  "$RKE2"/files/rke2-cilium-config.yaml "$RKE2"/templates/config.yaml.j2 "$PACK"

for arch in amd64 arm64; do
  version=$(yq -er ".rke2_releases.$arch.version" "$RKE2/version.yaml")
  digest=$(yq -er ".rke2_releases.$arch.sha256" "$RKE2/version.yaml")
  file="$PACK/.cache/rke2/rke2-$version-$arch.tar.gz"
  curl -fsSL --retry 3 "https://github.com/rancher/rke2/releases/download/${version/+/%2B}/rke2.linux-$arch.tar.gz" -o "$file"
  printf '%s  %s\n' "$digest" "$file" | sha256sum -c -
done

# Build from reviewed inputs in the staging tree, never from the operator's cache.
(
  cd "$PACK"
  export MISE_TRUSTED_CONFIG_PATHS="$PACK"
  just charts
  sha256sum platform/dashboards/source/*.json > platform/dashboards/SHA256SUMS
  for role in infra gpu; do
    UV_OFFLINE=1 just images "$role" > "platform/$role.images.txt"
    test -s "platform/$role.images.txt"
  done
)
rm -r "$PACK/platform/dashboards/boards"

tar -C "$WORK" -czf "dist/$NAME.tar.gz" "$NAME"
(cd dist && sha256sum "$NAME.tar.gz" > "$NAME.tar.gz.sha256")
mkdir "$WORK/test"
tar -C "$WORK/test" -xzf "dist/$NAME.tar.gz"
cd "$WORK/test/$NAME"
export MISE_TRUSTED_CONFIG_PATHS="$PWD"
just lint
mkdir -p "$WORK/site/infra"
sha256sum -c platform/dashboards/SHA256SUMS
cp infrastructure/talos/inventory.example.yaml "$WORK/site/infra/talos.yaml"
if just talos render "$WORK/site" 2>"$WORK/disk-error"; then
  echo 'Refusing a field pack with an implicit Talos disk' >&2
  exit 1
fi
grep -q 'Set disk' "$WORK/disk-error"
yq '.disk = "/dev/disk/by-id/ci-render-only"' infrastructure/talos/inventory.example.yaml > "$WORK/site/infra/talos.yaml"
just talos render "$WORK/site"
export UV_OFFLINE=1
just render infra edge > "$WORK/edge.yaml"
if grep -q '^kind: HTTPRoute$' "$WORK/edge.yaml"; then
  echo 'The edge release must not depend on application namespaces' >&2
  exit 1
fi
yq '.infra.values.postgres.schedule = "0 30 3 * * *" | .infra.values.postgres.retentionPolicy = "14d"' \
  platform/site.example.yaml > "$WORK/site/site.yaml"
just render infra --site "$WORK/site" postgres edge multica multica-route > "$WORK/site-resources.yaml"
yq -e 'select(.kind == "ObjectStore") | .spec.retentionPolicy == "14d"' "$WORK/site-resources.yaml"
yq -e 'select(.kind == "ScheduledBackup") | .spec.immediate and .spec.schedule == "0 30 3 * * *"' "$WORK/site-resources.yaml"
yq -e 'select(.kind == "HTTPRoute") | .spec.hostnames[0] == "multica.apps.example.org"' "$WORK/site-resources.yaml"

reject_route() {
  local expected=$1
  shift
  if just render infra --site "$WORK/site" "$@" multica-route > /dev/null 2>"$WORK/route-error"; then
    echo 'An invalid Multica route passed release planning' >&2
    exit 1
  fi
  grep -Fq "$expected" "$WORK/route-error" || { cat "$WORK/route-error" >&2; exit 1; }
}
reject_route 'Select edge and multica' edge
reject_route 'Select edge and multica' multica
yq 'del(.infra.values.multica.backend.config)' platform/site.example.yaml > "$WORK/site/site.yaml"
reject_route 'multica.backend.config.appUrl' edge multica
yq 'del(.infra.values.edge.domain)' platform/site.example.yaml > "$WORK/site/site.yaml"
reject_route 'infra.values.edge.domain' edge multica

reject_url() {
  APP_URL="$1" yq '.infra.values.multica.backend.config.appUrl = strenv(APP_URL)' \
    platform/site.example.yaml > "$WORK/site/site.yaml"
  reject_route "$2" edge multica
}
for host in other.example.org apps.example.org a.b.apps.example.org; do
  reject_url "https://$host" 'Gateway certificate'
done
for url in http://multica.apps.example.org https://multica.apps.example.org:8443 https://user@multica.apps.example.org; do
  reject_url "$url" 'HTTPS on port 443 without credentials'
done
reject_url 'https://multica.apps.example.org:invalid' 'Invalid Multica appUrl'
for role in infra gpu; do
  just images "$role" | cmp - "platform/$role.images.txt"
done
