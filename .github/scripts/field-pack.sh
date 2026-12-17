#!/usr/bin/env bash
set -euo pipefail

TAG=${1:?Supply a release tag}
[[ $TAG =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo 'Expected vMAJOR.MINOR.PATCH' >&2; exit 1; }
NAME=platform-ops-${TAG}
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
PACK=$WORK/$NAME
mkdir -p "$PACK" dist
# No recursive copies: a checkout can also contain credentials and site inputs.
mapfile -t files < .github/field-pack.files
cp --parents -- "${files[@]}" "$PACK"

# Build from reviewed inputs in the staging tree, never from the operator's cache.
(
  cd "$PACK"
  export MISE_TRUSTED_CONFIG_PATHS="$PACK"
  just charts
  sha256sum kubernetes/dashboards/source/*.json > kubernetes/dashboards/SHA256SUMS
  UV_OFFLINE=1 just images > images.txt
  test -s images.txt
)
rm -rf "$PACK/kubernetes/dashboards/boards"

dist="$PWD/dist"
archive="$WORK/$NAME.zip"
(cd "$WORK" && python3 -m zipfile -c "$archive" "$NAME")
python3 scripts/offline/bundle.py verify-public "$archive"
python3 -m zipfile -e "$archive" "$WORK/test"
cd "$WORK/test/$NAME"
export MISE_TRUSTED_CONFIG_PATHS="$PWD"
just lint
mkdir -p "$WORK/site"
sha256sum -c kubernetes/dashboards/SHA256SUMS
export UV_OFFLINE=1
# Never contact a cluster. Even an explicit lab opt-in must check the API first.
kubectl --kubeconfig "$WORK/site/kubeconfig" config set-cluster unrelated --server=https://127.0.0.1:1
kubectl --kubeconfig "$WORK/site/kubeconfig" config set-context unrelated --cluster=unrelated
kubectl --kubeconfig "$WORK/site/kubeconfig" config use-context unrelated
reject_install() {
  if just install "$WORK/site" reloader 2>"$WORK/target-error"; then
    echo 'Unsafe site accepted' >&2
    exit 1
  fi
  grep -Fq "$1" "$WORK/target-error" || { cat "$WORK/target-error" >&2; exit 1; }
}
cp kubernetes/site.example.yaml "$WORK/site/site.yaml"
reject_install 'replace example endpoints'
yq '.useExampleLab = true' kubernetes/site.example.yaml > "$WORK/site/site.yaml"
reject_install 'Kubeconfig does not match'
yq -i '.target = "sunmao"' "$WORK/site/site.yaml"
reject_install 'Only a customer-sks workload site'
yq -i '.target = "customer-sks" | .server = "https://127.0.0.1:1"' "$WORK/site/site.yaml"
reject_install 'pinned customer SKS context'
yq -i '.context = "unrelated"' "$WORK/site/site.yaml"
reject_install 'Pin namespaceUID'
# A normal SKS render needs no service key, AI backend or ambient kubeconfig.
KUBECONFIG="$WORK/site/kubeconfig" just render --site "$WORK/site" > "$WORK/core.yaml"
if grep -Eq '^kind: (IPAddressPool|L2Advertisement|Gateway|StorageClass|VolumeSnapshotClass)$' "$WORK/core.yaml"; then
  echo 'Core must not claim managed network or storage resources' >&2
  exit 1
fi
yq '.profiles = ["observability"]' kubernetes/site.example.yaml > "$WORK/site/site.yaml"
just render --site "$WORK/site" > "$WORK/light.yaml"
grep -Fq 'target_label: instance' "$WORK/light.yaml"
printf 'baseURL: https://example.internal/v1\nmodel: sample\n' > "$WORK/site/inference.yaml"
touch "$WORK/site/inference.token"
chmod 644 "$WORK/site/inference.token"
if just check-inference "$WORK/site" 2>"$WORK/token-error"; then exit 1; fi
grep -Fq 'chmod 600' "$WORK/token-error"
chmod 600 "$WORK/site/inference.token"
if just check-inference "$WORK/site" 2>"$WORK/token-error"; then exit 1; fi
grep -Fq 'Expected a single application token' "$WORK/token-error"
just render edge > "$WORK/edge.yaml"
if grep -q '^kind: HTTPRoute$' "$WORK/edge.yaml"; then
  echo 'The edge release must not depend on application namespaces' >&2
  exit 1
fi
yq '.profiles = ["core", "collaboration", "database"] |
    .enable = ["postgres", "plugin-barman-cloud"] |
    .values.postgres.schedule = "0 30 3 * * *" | .values.postgres.retentionPolicy = "14d"' \
  kubernetes/site.example.yaml > "$WORK/valid.yaml"
cp "$WORK/valid.yaml" "$WORK/site/site.yaml"
just render --site "$WORK/site" postgres edge multica multica-route > "$WORK/site-resources.yaml"
# CNPG pulls its database image separately from the operator and backup plugin.
postgres=$(yq -er 'select(.kind == "Cluster" and .metadata.name == "platform-db") | .spec.imageName' "$WORK/site-resources.yaml")
grep -Fxq "$postgres" images.txt
repo=${postgres#ghcr.io/}
jq -e --arg repo "${repo%%[:@]*}" '
  any(.extensions.sync.registries[] | select(.urls[] == "https://ghcr.io") | .content[];
      .prefix == $repo and .destination == "/ghcr.io")
' examples/ops-01/zot/online.json
yq -e 'select(.kind == "ObjectStore") | .spec.retentionPolicy == "14d"' "$WORK/site-resources.yaml"
yq -e 'select(.kind == "ScheduledBackup") | .spec.immediate and .spec.schedule == "0 30 3 * * *"' "$WORK/site-resources.yaml"
yq -e 'select(.kind == "HTTPRoute") | .spec.hostnames[0] == "multica.apps.example.internal"' "$WORK/site-resources.yaml"
yq -e 'select(.kind == "HTTPRoute") | .spec.parentRefs[0].namespace == "networking-system"' "$WORK/site-resources.yaml"
yq '.values.edge += {"mode":"ingress","ingressClass":"customer","tlsSecret":"app-tls","annotations":{"example.org/owner":"apps"}}' \
  "$WORK/valid.yaml" > "$WORK/site/site.yaml"
just render --site "$WORK/site" edge multica multica-route > "$WORK/ingress.yaml"
yq -e 'select(.kind == "Ingress") | .spec.tls[0].secretName == "app-tls" and .spec.ingressClassName == "customer"' "$WORK/ingress.yaml"
cp "$WORK/valid.yaml" "$WORK/site/site.yaml"

reject_route() {
  local expected=$1
  shift
  if just render --site "$WORK/site" "$@" multica-route > /dev/null 2>"$WORK/route-error"; then
    echo 'An invalid Multica route passed release planning' >&2
    exit 1
  fi
  grep -Fq "$expected" "$WORK/route-error" || { cat "$WORK/route-error" >&2; exit 1; }
}
reject_route 'Select edge and multica' edge
reject_route 'Select edge and multica' multica
yq 'del(.values.multica.backend.config)' "$WORK/valid.yaml" > "$WORK/site/site.yaml"
reject_route 'multica.backend.config.appUrl' edge multica
yq 'del(.values.edge.domain)' "$WORK/valid.yaml" > "$WORK/site/site.yaml"
reject_route 'values.edge.domain' edge multica

reject_url() {
  APP_URL="$1" yq '.values.multica.backend.config.appUrl = strenv(APP_URL)' \
    "$WORK/valid.yaml" > "$WORK/site/site.yaml"
  reject_route "$2" edge multica
}
for host in other.example.internal apps.example.internal a.b.apps.example.internal; do
  reject_url "https://$host" 'Gateway certificate'
done
for url in http://multica.apps.example.internal https://multica.apps.example.internal:8443 https://user@multica.apps.example.internal; do
  reject_url "$url" 'HTTPS on port 443 without credentials'
done
reject_url 'https://multica.apps.example.internal:invalid' 'Invalid Multica appUrl'
# A site must not install competing local and remote collectors.
yq '.profiles = ["core", "observability-full", "external-telemetry"]' kubernetes/site.example.yaml > "$WORK/site/site.yaml"
if just render --site "$WORK/site" > /dev/null 2>"$WORK/profile-error"; then
  echo 'Conflicting telemetry profiles were accepted' >&2
  exit 1
fi
grep -Eq 'observability|external-telemetry' "$WORK/profile-error" || { cat "$WORK/profile-error" >&2; exit 1; }
just images | cmp - images.txt
# Publish only the archive that passed verification and the extracted-pack checks.
mv "$archive" "$dist/"
(cd "$dist" && sha256sum "$NAME.zip" > "$NAME.zip.sha256")
