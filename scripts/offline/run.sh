#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.."
root=$(pwd -P)
cd "$root"
export PLATFORM_OFFLINE=1 PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONNOUSERSITE=1
unset PYTHONHOME PYTHONPATH VIRTUAL_ENV
runtime=$root/.cache/controller
tools=$root/offline/tools
export PATH="$runtime/bin:$runtime/python/bin:$tools:/usr/bin:/bin"
case $(uname -m) in
  x86_64) arch=amd64 ;;
  aarch64) arch=arm64 ;;
  *) echo 'Expected Linux amd64 or arm64' >&2; exit 1 ;;
esac
[[ -d offline/rke2/$arch ]] || { echo "Expected a $arch bundle" >&2; exit 1; }
(
  flock 9
  if [[ ! -f $runtime/ready ]]; then
    grep -E '  offline/(tools|wheels)/' checksums.sha256 | sha256sum --check --quiet -
    mkdir -p "$runtime/bin"
    tar -xzf "$tools/python.tar.gz" -C "$runtime"
    tar -xzf "$tools/just.tar.gz" -C "$runtime/bin" just
    tar -xzf "$tools/helmfile.tar.gz" -C "$runtime/bin" helmfile
    tar -xzf "$tools/helm.tar.gz" -C "$runtime/bin" --strip-components=1 "linux-$arch/helm"
    chmod +x "$tools"/{jq,kubectl,regctl,vendir,yq}
    "$runtime/python/bin/python3" -I -m pip --isolated --disable-pip-version-check install \
      --no-index --no-cache-dir --no-deps offline/wheels/*.whl >&2
    "$runtime/python/bin/python3" -I -m pip --isolated check >&2
    printf '%s\n' "$root" > "$runtime/ready"
  fi
) 9> .cache/controller.lock
[[ $(<"$runtime/ready") == "$root" ]] || { echo 'Extract into the final directory before setup' >&2; exit 1; }
case ${1:-} in
  import|check-images) exec python3 scripts/offline/bundle.py "$@" ;;
  '') exec just --list ;;
  *) exec "$@" ;;
esac
