#!/usr/bin/env bash
set -euo pipefail
export PATH=/usr/bin:/bin
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.."
root=$(pwd -P)
cd "$root"
export PLATFORM_OFFLINE=1 PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONNOUSERSITE=1
unset PYTHONHOME PYTHONPATH VIRTUAL_ENV
runtime=$root/.cache/controller
[[ $root != *:* ]] || { echo 'Controller path cannot contain a colon' >&2; exit 1; }
identity="$root $(uname -sm) $(sha256sum offline/manifest.json)"
(
  flock 9
  if [[ ! -f $runtime/ready ]]; then
    grep -E '  (offline/(manifest\.json|profiles/)|scripts/offline/|\.mise\.toml$)' checksums.sha256 |
      sha256sum --check --quiet -
    /usr/bin/python3 -I scripts/offline/bundle.py prepare >&2
    printf '%s\n' "$identity" > "$runtime/ready"
  fi
) 9> .cache/controller.lock
[[ $(<"$runtime/ready") == "$identity" ]] || { echo 'Extract into a fresh final directory before setup' >&2; exit 1; }
export PATH="$runtime/bin:$runtime/python/bin:$PATH"
case ${1:-} in
  import|check-images|check-inventory) exec python3 -I scripts/offline/bundle.py "$@" ;;
  '') exec "$runtime/bin/just" --list ;;
  *)
    [[ $1 =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*$ && -x $runtime/bin/$1 ]] ||
      { echo "Tool not included in this bundle: $1" >&2; exit 2; }
    exec "$runtime/bin/$1" "${@:2}" ;;
esac
