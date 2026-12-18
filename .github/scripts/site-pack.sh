#!/usr/bin/env bash
# A real tool-only site bundle, with a disposable signing identity. No registry or cluster writes.
set -euo pipefail
umask 077
public=$(realpath "${1:?Supply the verified public ZIP}")
base=$(sha256sum < "$public" | cut -d' ' -f1)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/site"
python3 -I scripts/offline/bundle.py verify-public "$public"
python3 -I -m zipfile -e "$public" "$work/public"
root=$(basename "$work"/public/platform-ops-v*)
cp "$work/public/$root/examples/manual/site.example.yaml" "$work/site/site.yaml"
(cd "$work/public/$root" && MISE_TRUSTED_CONFIG_PATHS="$PWD" just inventory "$work/site") > "$work/inventory.json"
jq -e '. == {policy: []}' "$work/inventory.json"
just collect "$public" "$work/payload" --mode minimal --inventory "$work/inventory.json" --workload-arch amd64 --workload-arch arm64
just bundle "$public" "$work/payload" "$work/site.zip"
just verify-bundle "$work/site.zip" --public-sha256 "$base"
if just verify-bundle "$work/site.zip" --public-sha256 "$(printf '%064d' 0)"; then exit 1; fi
cd "$work"
ssh-keygen -q -t ed25519 -N '' -f signing
printf 'platform-release %s\n' "$(<signing.pub)" > allowed_signers
ssh-keygen -Y sign -f signing -n platform-ops site.zip.sha256
verify() { ssh-keygen -Y verify -f allowed_signers -I platform-release -n platform-ops -s site.zip.sha256.sig; }
verify < site.zip.sha256
if printf 'altered\n' | verify; then exit 1; fi
sha256sum site.zip | cmp - site.zip.sha256
python3 -I -m zipfile -e site.zip extracted
cd "extracted/$root"
sha256sum --quiet -c checksums.sha256
run() { bash scripts/offline/run.sh "$@"; }
run just validate "$work/site"
run just inventory "$work/site" | cmp - "$work/inventory.json"
run check-inventory --exact < "$work/inventory.json"
printf '{}\n' | run check-inventory
if printf '{}\n' | run check-inventory --exact; then exit 1; fi
if printf '{"argocd": []}\n' | run check-inventory; then exit 1; fi
run just render --site "$work/site" > "$work/manual.yaml"
run yq -o=json "$work/manual.yaml" | run jq -e '.kind == "NamespacedValidatingPolicy" and .spec.validationActions == ["Audit"]'
# A partial offline delivery needs only its workload inventory, not the site's other tool groups.
run yq -i '.delivery = {"engine":"argocd"} | .profiles.test.provider = "managed"' "$work/site/site.yaml"
run just inventory "$work/site" policy | cmp - "$work/inventory.json"
run just validate "$work/site" policy
run just export "$work/site" "$work/export" policy
run yq -er '.metadata.annotations."argocd.argoproj.io/tracking-id"' "$work/export/releases/application-audit/resources.yaml" |
  grep -F 'platform-application-audit:policies.kyverno.io/NamespacedValidatingPolicy:servitor-apps/application-security'
if run just accept "$work/site" policy > "$work/no-tools" 2>&1; then exit 1; fi
grep -F 'Unstaged profile: test' "$work/no-tools"
