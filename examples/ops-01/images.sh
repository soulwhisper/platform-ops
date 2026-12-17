#!/usr/bin/env bash
# Docker save/load does not reliably retain registry digests. Transport pinned
# images under local tags, then check their platform-specific configuration IDs.
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")"
export ZOT_MODE=offline
model=$(docker compose -f compose.yaml --profile '*' config --format json)
refs=$(jq -r '.services | to_entries | sort_by(.key)[] | [.key,.value.image] | @tsv' <<< "$model")

case ${1:-} in
  export)
    mkdir -- "$2"
    tags=()
    while read -r service image; do
      docker pull "$image"
      tag="ops-01/$service:${image##*@sha256:}"
      docker image tag "$image" "$tag"
      tags+=("$tag")
      docker image inspect --format '{{.Id}}' "$tag" >> "$2/ids"
    done <<< "$refs"
    docker image save -o "$2/images.tar" "${tags[@]}"
    (cd -- "$2" && sha256sum ids images.tar > SHA256SUMS)
    ;;
  import)
    (cd -- "$2" && sha256sum -c SHA256SUMS)
    docker image load -i "$2/images.tar"
    tags=()
    while read -r service image; do
      tags+=("ops-01/$service:${image##*@sha256:}")
    done <<< "$refs"
    docker image inspect --format '{{.Id}}' "${tags[@]}" | diff -u "$2/ids" -
    jq '.services |= with_entries(.value.image = ("ops-01/" + .key + ":" + (.value.image | split("@sha256:")[1])) | .value.pull_policy = "never")' \
      <<< "$model" > "$2/compose.json"
    docker compose -f "$2/compose.json" --profile '*' config --quiet
    ;;
  *) echo "Usage: bash images.sh export|import DIRECTORY" >&2; exit 2 ;;
esac
