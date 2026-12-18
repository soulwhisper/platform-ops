#!/usr/bin/env bash
set -euo pipefail
umask 077
TAG=${1:?Supply a release tag}
[[ $TAG =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo 'Expected vMAJOR.MINOR.PATCH' >&2; exit 1; }
NAME=platform-ops-${TAG}
WORK=$(mktemp -d)
trap 'rm -rf -- "$WORK"' EXIT
PACK=$WORK/$NAME
mkdir -p "$PACK" dist
# No recursive copies: a checkout can also contain credentials and site inputs.
mapfile -t files < .github/field-pack.files
cp --parents -- "${files[@]}" "$PACK"
(
  cd "$PACK"
  export MISE_TRUSTED_CONFIG_PATHS="$PACK" PYTHONDONTWRITEBYTECODE=1
  just charts
  sha256sum kubernetes/dashboards/source/*.json > kubernetes/dashboards/SHA256SUMS
  UV_OFFLINE=1 just catalog > profiles.json
  jq -r '.[][]' profiles.json | LC_ALL=C sort -u > images.txt
  jq -e '(.argocd | length > 0) and (.test == []) and (.observe | length > 0)' profiles.json
)
rm -rf -- "$PACK/kubernetes/dashboards/boards"
dist="$PWD/dist"
archive="$WORK/$NAME.zip"
(cd "$WORK" && python3 -m zipfile -c "$archive" "$NAME")
python3 scripts/offline/bundle.py verify-public "$archive"
python3 -m zipfile -e "$archive" "$WORK/test"
cd "$WORK/test/$NAME"
export MISE_TRUSTED_CONFIG_PATHS="$PWD"
just lint
just test-tools "$WORK/bin"
export PATH="$WORK/bin:$PATH" UV_OFFLINE=1
sha256sum -c kubernetes/dashboards/SHA256SUMS
just check
site=$WORK/site
mkdir "$site"
assert_refused() {
  local expected=$1
  shift
  if "$@" > "$WORK/stdout" 2> "$WORK/stderr"; then
    echo "Expected failure: $*" >&2
    exit 1
  fi
  grep -Fq "$expected" "$WORK/stderr" || { cat "$WORK/stderr" >&2; exit 1; }
}
# Never use an inherited cluster. Exercise the no-change case without even an API credential.
cp examples/minimal/site.example.yaml "$site/site.yaml"
just plan "$site" | jq -e '.result == "NO_CHANGES" and .releases == []'
just inventory "$site" | jq -e '. == {argocd: []}'
[[ $(just install "$site") == NO_CHANGES ]]
just export "$site" "$WORK/empty"
[[ ! -e $WORK/empty ]]
assert_refused 'Bootstrap requires' just bootstrap-argocd "$site"
assert_refused 'Wrong delivery engine' just manual "$site"
assert_refused 'Active tests require' just accept "$site" --suite admission --authorize-uid unauthorized
# Validate both engine paths, opt-in lab restrictions, credentials and wrong-target failure before any API call.
kubectl --kubeconfig "$site/kubeconfig" config set-cluster unrelated --server=https://127.0.0.1:1
kubectl --kubeconfig "$site/kubeconfig" config set-context unrelated --cluster=unrelated
kubectl --kubeconfig "$site/kubeconfig" config use-context unrelated
chmod 600 "$site/kubeconfig"
cp examples/manual/site.example.yaml "$site/site.yaml"
assert_refused 'Wrong delivery engine' just install "$site"
assert_refused 'replace example endpoints' just manual "$site"
yq -i '.useExampleLab = true' "$site/site.yaml"
assert_refused 'Kubeconfig does not match' just manual "$site"
yq -i '.target.server = "https://127.0.0.1:1"' "$site/site.yaml"
assert_refused 'pinned context' just preflight "$site"
printf 'baseURL: https://example.internal/v1\nmodel: sample\n' > "$site/inference.yaml"
touch "$site/inference.token"
chmod 644 "$site/inference.token"
assert_refused 'chmod 600' just check-inference "$site"
chmod 600 "$site/inference.token"
assert_refused 'Expected a single application token' just check-inference "$site"
# Validate all four site templates and the full catalog against the extracted cache.
for preset in minimal manual enterprise self-hosted; do
  cp "examples/$preset/site.example.yaml" "$site/site.yaml"
  just validate "$site"
done
just render > "$WORK/all.yaml"
just fixtures "$WORK/all.yaml"
yq -o=json 'select(.kind == "Job")' "$WORK/all.yaml" | jq -se --slurpfile catalog profiles.json '
  any(.[] | .spec.template.spec.containers[];
      .args[0] == "check-legacy-policies" and (.image | contains("kyverno-cli")) and
      (.image as $image | $catalog[0].policy | index($image) != null))'
yq -o=json 'select(.kind == "VMSingle" or .kind == "StatefulSet" or .kind == "PersistentVolumeClaim")' "$WORK/all.yaml" |
  jq -se 'any(.[]; .kind == "VMSingle" and .spec.storage.storageClassName == "enterprise-rwo")
    and any(.[]; (.metadata.name | startswith("victoria-logs")) and
      ((.spec.storageClassName // .spec.volumeClaimTemplates[0].spec.storageClassName) == "enterprise-rwo"))'
just images | cmp - images.txt
cp kubernetes/site.example.yaml "$site/site.yaml"
just inventory "$site" | jq -e '(.argocd | length > 0) and (.observe | any(contains("grafana-with-logs")))'
just export "$site" "$WORK/export"
just export "$site" "$WORK/repeat"
diff -qr "$WORK/export" "$WORK/repeat"
assert_refused 'full approved Git commit SHA' just install "$site"
# A site using only enterprise contracts must not create a controller or database.
cp examples/enterprise/site.example.yaml "$site/site.yaml"
just plan "$site" | jq -e '[.releases[].name] == ["multica", "multica-route"]'
just accept "$site" multica-route | grep -F 'no local acceptance checks ran'
just render --site "$site" > "$WORK/apps.yaml"
yq -e 'select(.kind == "HTTPRoute") | .spec.hostnames[0] == "multica.apps.example.internal" and .spec.parentRefs[0].namespace == "enterprise-network"' "$WORK/apps.yaml"
yq -i '.contracts.routing = {"mode":"ingress","domain":"apps.example.internal","ingressClass":"site","tlsSecret":"app-tls"}' "$site/site.yaml"
just render --site "$site" multica-route > "$WORK/ingress.yaml"
yq -e 'select(.kind == "Ingress") | .spec.tls[0].secretName == "app-tls" and .spec.ingressClassName == "site"' "$WORK/ingress.yaml"
yq '.values.postgres.schedule = "0 30 3 * * *" | .values.postgres.retentionPolicy = "14d"' kubernetes/site.example.yaml > "$site/site.yaml"
just render --site "$site" postgres > "$WORK/postgres.yaml"
yq -e 'select(.kind == "ObjectStore") | .spec.retentionPolicy == "14d"' "$WORK/postgres.yaml"
yq -e 'select(.kind == "ScheduledBackup") | .spec.immediate and .spec.schedule == "0 30 3 * * *"' "$WORK/postgres.yaml"
postgres=$(yq -er 'select(.kind == "Cluster" and .metadata.name == "platform-db") | .spec.imageName' "$WORK/postgres.yaml")
grep -Fxq "$postgres" images.txt
repo=${postgres#ghcr.io/}
jq -e --arg repo "${repo%%[:@]*}" 'any(.extensions.sync.registries[] | select(.urls[] == "https://ghcr.io") | .content[]; .prefix == $repo and .destination == "/ghcr.io")' examples/ops-01/zot/online.json
# Publish only the tested archive, not the temporary private site, test binaries or export.
mv "$archive" "$dist/"
(cd "$dist" && sha256sum "$NAME.zip" > "$NAME.zip.sha256")
