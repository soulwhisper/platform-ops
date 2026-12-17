#!/usr/bin/env bash
# Docker save/load does not reliably retain registry digests. Transport pinned
# images under local tags, then check their platform-specific configuration IDs.
set -euo pipefail
umask 077
if [[ $# != 2 || ! $1 =~ ^(export|import)$ || -z $2 ]]; then
  echo "Usage: bash images.sh export|import DIRECTORY" >&2
  exit 2
fi
transfer=$(realpath -m -- "$2")
cd -- "$(dirname -- "$0")"
export ZOT_MODE=offline
model=$(docker compose -f compose.yaml --profile '*' config --format json)
refs=$(jq -r '.services | to_entries | sort_by(.key)[] | [.key,.value.image] | @tsv' <<< "$model")

# Normalize daemon architecture names to the OCI names in image inspect.
platform=$(docker info --format '{{json .}}' | jq -er '
  (.OSType // .host.os) as $os | (.Architecture // .host.arch) as $arch |
  select($os and $arch) |
  $os + "/" + ({"x86_64":"amd64", "aarch64":"arm64"}[$arch] // $arch)')
inspect='{{.Os}}/{{.Architecture}} {{.Id}}'
tags=()
if [[ $1 == export ]]; then
  mkdir -- "$transfer"
fi
while read -r service image; do
  tag="ops-01/$service:${image##*@sha256:}"
  tags+=("$tag")
  if [[ $1 == export ]]; then
    docker pull --platform "$platform" "$image"
    docker image tag "$image" "$tag"
  fi
done <<< "$refs"

check_platform() {
  awk -v expected="$platform" '
    $1 != expected { print "Expected " expected ", got " $1 > "/dev/stderr"; exit 1 }
    END { if (!NR) exit 1 }
  ' "$transfer/ids"
}

if [[ $1 == export ]]; then
  docker image inspect --format "$inspect" "${tags[@]}" > "$transfer/ids"
  check_platform
  docker image save -o "$transfer/images.tar" "${tags[@]}"
  (cd -- "$transfer" && sha256sum ids images.tar > SHA256SUMS)
else
  (cd -- "$transfer" && sha256sum ids images.tar | cmp - SHA256SUMS)
  check_platform
  docker image load -i "$transfer/images.tar"
  docker image inspect --format "$inspect" "${tags[@]}" | diff -u "$transfer/ids" -
  jq '.services |= with_entries(.value.image = ("ops-01/" + .key + ":" + (.value.image | split("@sha256:")[1])) | .value.pull_policy = "never")' \
    <<< "$model" > "$transfer/compose.json"
  docker compose -f "$transfer/compose.json" --profile '*' config --quiet
fi
