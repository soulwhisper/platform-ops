set quiet
set shell := ['bash', '-euo', 'pipefail', '-c']

offline := env('PLATFORM_OFFLINE', '0')
python := if offline == '1' { 'python3' } else { 'uv run --no-project --python 3.14 --with pyyaml==6.0.3 python' }
platform := python + ' kubernetes/releases.py'

[private]
default:
  just --list

lint:
  shopt -s nullglob; uvx --python 3.14 yamllint@1.38.0 .yamllint.yaml .github/workflows/*.yaml compatibility.yaml kubernetes/*.yaml
  {{python}} -m compileall -q kubernetes scripts

# Check only the approved customer SKS target; no sync or inference
[positional-arguments]
preflight site *names:
  {{platform}} preflight "$@"

# Optional, separate API credential; never uses a kubeconfig
check-inference site:
  {{python}} scripts/inference.py {{quote(site)}}

# Explicit opt-in: one synthetic prompt consumes quota
test-inference site:
  {{python}} scripts/inference.py {{quote(site)}} --generate

# Connected staging: combine a verified public ZIP with the reviewed offline payload
bundle public_zip payload output:
  python3 scripts/offline/bundle.py build {{quote(public_zip)}} {{quote(payload)}} {{quote(output)}}

# Verify the site ZIP before transferring it
verify-bundle archive:
  python3 scripts/offline/bundle.py verify {{quote(archive)}}

# Connected host: fetch digest-locked Helm archives and assemble dashboards
charts:
  {{platform}} prepare

# Render from the offline cache (omit site for the example, all optional releases enabled)
[positional-arguments]
render *args:
  {{platform}} render "$@"

# List image references visible in rendered manifests
[positional-arguments]
images *args:
  {{platform}} images "$@"

# Validate the site and apply releases to its explicit kubeconfig
[positional-arguments]
install site *names:
  {{platform}} install "$@"
