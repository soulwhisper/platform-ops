#!/usr/bin/env bash
# Only invoked by isolated.sh after creating a private, disposable Kind cluster.
set -euo pipefail
umask 077
work=${1:?Expected the disposable test directory}
[[ $KUBECONFIG == "$work/kubeconfig" && $(kubectl config current-context) == "kind-$2" && $2 == platform-ops-* ]]
[[ $(kubectl get namespace platform-system -o jsonpath='{.metadata.uid}') == "$3" ]]
ns=argocd
kubectl create namespace "$ns"
api() { kubectl --namespace "$ns" "$@"; }
openssl req -x509 -nodes -newkey rsa:2048 -days 1 -subj /CN=smoke-git.argocd.svc \
  -addext 'subjectAltName=DNS:smoke-git.argocd.svc,IP:127.0.0.1' -keyout "$work/key" -out "$work/argocd-ca.crt" 2>/dev/null
for name in argocd-server-tls fixture-tls; do
  api create secret tls "$name" --cert="$work/argocd-ca.crt" --key="$work/key"
done
yq -i '.delivery = {"engine":"argocd","argocd":{"provider":"managed","repository":"https://smoke-git.argocd.svc/site.git","server":"https://127.0.0.1"}} |
  .profiles.policy.provider = "existing" | .enable = ["application-network"]' "$work/site.yaml"
just export "$work" "$work/export" application-network
api create configmap test-repository --from-file=.github/scripts/fixture-git.py \
  --from-file="$work/export/releases/application-network/resources.yaml"
api create -f - <<'YAML'
apiVersion: v1
kind: Pod
metadata: {name: smoke-git, labels: {app: smoke-git}}
spec:
  automountServiceAccountToken: false
  securityContext: {runAsNonRoot: true, runAsUser: 65532, seccompProfile: {type: RuntimeDefault}}
  containers:
    - name: repository
      image: docker.io/library/python:3.14.10-bookworm@sha256:13a57226943464d23f343a209504f1c2771d497f23b3306c3eda85ec214ac9ca
      command: [python, /input/fixture-git.py]
      readinessProbe: {tcpSocket: {port: 8443}}
      securityContext: {allowPrivilegeEscalation: false, capabilities: {drop: [ALL]}}
      volumeMounts:
        - {name: tls, mountPath: /tls, readOnly: true}
        - {name: input, mountPath: /input, readOnly: true}
  volumes:
    - {name: tls, secret: {secretName: fixture-tls}}
    - {name: input, configMap: {name: test-repository}}
YAML
api expose pod smoke-git --port 443 --target-port 8443
sha=$(yq -r .argocd.sha256 kubernetes/locks/argocd.yaml)
mkdir -p .cache/charts
curl -fsSL "$(yq -r .argocd.chart kubernetes/locks/argocd.yaml)" -o "$work/argocd.tgz"
echo "$sha  $work/argocd.tgz" | sha256sum -c -
install -m 600 "$work/argocd.tgz" ".cache/charts/$sha.tgz"
just bootstrap-argocd "$work"
api wait --for=condition=Ready pod/smoke-git --timeout=3m
revision=$(api exec smoke-git -- git -C /tmp/site.git rev-parse HEAD)
api exec smoke-git -- git -C /tmp/site.git bundle create - --all > "$work/review.bundle"
git clone --bare "$work/review.bundle" "$work/approved.git"
git --git-dir="$work/approved.git" remote remove origin
chmod -R a-w "$work/approved.git"
api patch configmap argocd-tls-certs-cm --type merge -p "$(jq -n --rawfile ca "$work/argocd-ca.crt" '{data:{"smoke-git.argocd.svc":$ca}}')"
api rollout restart deployment/argocd-repo-server
api rollout status deployment/argocd-repo-server --timeout=2m
kubectl -n servitor-apps create role entry --resource=networkpolicies.networking.k8s.io --verb=get,list,watch,create,update,patch
kubectl -n servitor-apps create rolebinding entry --role=entry --serviceaccount=argocd:argocd-application-controller
api create secret generic limited-local --from-literal=server=https://kubernetes.default.svc --from-literal=name=in-cluster \
  --from-literal=namespaces=servitor-apps --from-literal=config='{}'
api label secret limited-local argocd.argoproj.io/secret-type=cluster
# Use an ephemeral loopback port and a scoped API token, never an ambient CLI login.
mkfifo "$work/forward"
kubectl -n argocd port-forward --address=127.0.0.1 svc/argocd-server :443 > "$work/forward" 2> "$work/forward.log" &
forward=$!
trap 'kill "$forward" 2>/dev/null || true' EXIT
exec 8< "$work/forward"
read -r -t 30 line <&8
[[ $line =~ 127\.0\.0\.1:([0-9]+) ]]
origin=https://127.0.0.1:${BASH_REMATCH[1]}
ORIGIN=$origin REVISION=$revision yq -i '.delivery.argocd.server = strenv(ORIGIN) | .delivery.argocd.revision = strenv(REVISION)' "$work/site.yaml"
api get secret argocd-initial-admin-secret -o json | jq -c '{username:"admin", password:(.data.password | @base64d)}' |
  curl -fsS --cacert "$work/argocd-ca.crt" -H 'Content-Type: application/json' --data-binary @- "$origin/api/v1/session" |
  jq -er '"Authorization: Bearer " + .token' > "$work/session"
curl -fsS --cacert "$work/argocd-ca.crt" -H @"$work/session" -H 'Content-Type: application/json' \
  --data '{"expiresIn":600}' "$origin/api/v1/account/platform-delivery/token" | jq -er .token > "$work/argocd.token"
# A mismatch on first install must not create either the grant or its consumer.
cp "$work/site.yaml" "$work/approved.yaml"
yq -i '.values.application-network.ingress = []' "$work/site.yaml"
if just install "$work" application-network > "$work/mismatch" 2>&1; then exit 1; fi
grep -F 'not registering' "$work/mismatch" || { cat "$work/mismatch" >&2; exit 1; }
api get applications.argoproj.io,appprojects.argoproj.io -o json |
  jq -e 'all(.items[]; .metadata.name | startswith("platform-") | not)'
mv "$work/approved.yaml" "$work/site.yaml"
if ! just install "$work" application-network; then
  api logs smoke-git --tail=15
  api get application platform-application-network -o json | jq '.status.conditions, .status.operationState.message'
  exit 1
fi
kubectl get networkpolicy application-boundary -n servitor-apps -o json |
  jq -e '.metadata.annotations["argocd.argoproj.io/tracking-id"] | startswith("platform-application-network:")'
just status "$work" application-network
# A local plan different from the approved commit must never be synced.
yq -i '.delivery.argocd.provider = "existing" | .values.application-network.ingress = []' "$work/site.yaml"
if just install "$work" application-network > "$work/mismatch" 2>&1; then exit 1; fi
grep -F 'differ from the reviewed export' "$work/mismatch" || { cat "$work/mismatch" >&2; exit 1; }
