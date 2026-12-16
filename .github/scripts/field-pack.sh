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
  docs/design/core.md docs/deployment/{hosts,inventory,rke2}.md docs/devops/releases.md \
  "$RKE2"/{bootstrap,check-release,export-kubeconfig,inventory-check,inventory.example,preflight,verify,version}.yaml \
  "$RKE2"/group_vars/rke2_servers.yaml "$RKE2"/tasks/{install,package,ubuntu}.yaml \
  "$RKE2"/templates/config.yaml.j2 "$PACK"

for arch in amd64 arm64; do
  version=$(yq -er ".rke2_releases.$arch.version" "$RKE2/version.yaml")
  digest=$(yq -er ".rke2_releases.$arch.sha256" "$RKE2/version.yaml")
  file="$PACK/.cache/rke2/rke2-$version-$arch.tar.gz"
  curl -fsSL --retry 3 "https://github.com/rancher/rke2/releases/download/${version/+/%2B}/rke2.linux-$arch.tar.gz" -o "$file"
  printf '%s  %s\n' "$digest" "$file" | sha256sum -c -
done

tar -C "$WORK" -czf "dist/$NAME.tar.gz" "$NAME"
(cd dist && sha256sum "$NAME.tar.gz" > "$NAME.tar.gz.sha256")
mkdir "$WORK/test"
tar -C "$WORK/test" -xzf "dist/$NAME.tar.gz"
cd "$WORK/test/$NAME"
MISE_TRUSTED_CONFIG_PATHS="$PWD" just lint
