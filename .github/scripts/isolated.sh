#!/usr/bin/env bash
# Create a new disposable API only. Never use a runner's default kubeconfig or container credentials.
set -euo pipefail
umask 077
work=$(mktemp -d)
name="platform-ops-$(basename "$work" | sha256sum | cut -c1-12)"
export KUBECONFIG=$work/kubeconfig
export PATH=$work/bin:$PATH
mkdir "$work/bin"
cleanup() {
  if [[ -s $KUBECONFIG ]]; then kind delete cluster --name "$name"; fi
  if [[ -d $work/approved.git ]]; then chmod -R u+w "$work/approved.git"; fi
  rm -rf -- "$work"
}
trap cleanup EXIT
curl -fsSL https://github.com/kubernetes-sigs/kind/releases/download/v0.33.0/kind-linux-amd64 -o "$work/bin/kind"
echo "aee6151561422756b764a4ae28e7f44cda5af5a9eead3cc9985112b1de8d8e0d  $work/bin/kind" | sha256sum -c -
chmod 700 "$work/bin/kind"
kind create cluster --name "$name" --kubeconfig "$KUBECONFIG" --wait 2m \
  --image kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5
[[ $(kubectl config current-context) == "kind-$name" ]]
chmod 600 "$KUBECONFIG"
kubectl create namespace platform-system
kubectl label namespace platform-system platform-ops/allow-active-tests=true
kubectl create namespace servitor-apps
kubectl label namespace servitor-apps platform-ops/policy=audit
kubectl create namespace policy-system
uid=$(kubectl get namespace platform-system -o jsonpath='{.metadata.uid}')
server=$(kubectl config view -o jsonpath='{.clusters[0].cluster.server}')
UID_PIN="$uid" SERVER="$server" CONTEXT="kind-$name" yq '
  .target.server = strenv(SERVER) | .target.context = strenv(CONTEXT) | .target.namespaceUID = strenv(UID_PIN) |
  .target.kubeVersion = "1.37.0" | .profiles.policy.provider = "managed" | .profiles.test.provider = "managed" |
  .enable = ["application-quota"] | .useExampleLab = true' examples/manual/site.example.yaml > "$work/site.yaml"
if [[ ${1:-admission} == gitops ]]; then
  version=$(awk -F '"' '/^argocd = / {print $2}' .mise.toml)
  url=$(jq -r '."tools/argocd".url' scripts/offline/assets.json)
  url=${url//\{argocd\}/$version}
  curl -fsSL "${url//\{arch\}/amd64}" -o "$work/bin/argocd"
  echo "$(jq -r '."tools/argocd".amd64' scripts/offline/assets.json)  $work/bin/argocd" | sha256sum -c -
  chmod 700 "$work/bin/argocd"
  bash .github/scripts/argocd-smoke.sh "$work" "$name" "$uid"
  exit
fi
# Exercise kubectl's dotted ConfigMap key lookup without installing the monitoring stack.
kubectl create namespace monitoring-system
kubectl -n monitoring-system create configmap platform-db-ca --from-literal=unrelated=present
read -r -a runner <<<"$(just --evaluate python)"
PYTHONPATH=kubernetes "${runner[@]}" - <<'PY'
import json
from unittest import TestCase
from releases import example, plan, target

site = example('full')
selected, _ = plan(site, ['alerts'])
root = target.get('configmap', 'kube-root-ca.crt', 'default', r'jsonpath={.data.ca\.crt}')
for value in (None, '', '   ', root):
    target.kubectl('-n', 'monitoring-system', 'patch', 'configmap', 'platform-db-ca', '--type=merge',
                   '-p', json.dumps({'data': {'ca.crt': value}}))
    if value == root:
        target.prerequisites(site, selected)
    else:
        with TestCase().assertRaisesRegex(ValueError, r'platform-db-ca.*ca\.crt'):
            target.prerequisites(site, selected)
PY
just preflight "$work" application-quota
just manual "$work" application-quota
kubectl get resourcequota application-resources -n servitor-apps -o json | jq -e '.spec.hard.pods == "40"'
yq -i '.values.application-quota.hard.pods = "30"' "$work/site.yaml"
just manual "$work" application-quota
kubectl get resourcequota application-resources -n servitor-apps -o json | jq -e '.spec.hard.pods == "30"'
just status "$work" application-quota
# Only the selected chart is needed. Checksum verification happens again in the deployment runner.
mkdir -p .cache/charts
url=$(yq -r '.kyverno.chart' kubernetes/charts.lock.yaml)
sha=$(yq -r '.kyverno.sha256' kubernetes/charts.lock.yaml)
curl -fsSL "$url" -o "$work/chart.tgz"
echo "$sha  $work/chart.tgz" | sha256sum -c -
install -m 600 "$work/chart.tgz" ".cache/charts/$sha.tgz"
just manual "$work" kyverno
kubectl wait --for=condition=Established crd/namespacedvalidatingpolicies.policies.kyverno.io --timeout=1m
just manual "$work" application-audit
just test-tools "$work/bin"
# A separate short-lived credential for the disposable admission suite.
kubectl -n platform-system create serviceaccount suite
kubectl create clusterrole suite --verb=get,list,watch,create,delete --resource=namespaces,pods,namespacedvalidatingpolicies.policies.kyverno.io
kubectl create clusterrolebinding suite --clusterrole=suite --serviceaccount=platform-system:suite
kubectl -n platform-system create token suite --duration=10m > "$work/test.token"
TOKEN_PATH=$work/test.token yq '.users[0].user = {"token": load_str(strenv(TOKEN_PATH)) | trim}' "$KUBECONFIG" > "$work/test.kubeconfig"
just accept "$work" --suite admission --authorize-uid "$uid"
