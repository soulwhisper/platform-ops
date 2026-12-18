set quiet
set shell := ['bash', '-euo', 'pipefail', '-c']

offline := env('PLATFORM_OFFLINE', '0')
python := if offline == '1' { 'python3' } else { 'uv run --no-project --python 3.14 --with pyyaml==6.0.3 --with fastjsonschema==2.21.2 python' }
platform := python + ' kubernetes/releases.py'

[private]
default:
  just --list

lint:
  shopt -s nullglob; uvx --python 3.14 yamllint@1.38.0 .yamllint.yaml .github/workflows/*.yaml compatibility.yaml kubernetes/*.yaml kubernetes/{profiles,locks,policies,blueprints}/*.yaml bootstrap/argocd/*.yaml examples/*/site.example.yaml tests/{policies,alerts,integration}/*.yaml
  shopt -s nullglob; {{python}} -m compileall -q kubernetes scripts tests .github/scripts/*.py

# Connected staging: fetch and verify chart archives, CRDs and dashboards
charts:
  {{platform}} prepare

# Public image catalog by profile including Argo CD in standard and HA modes
catalog:
  {{platform}} catalog

# Resolve names and prerequisites without a cluster or a chart download
[positional-arguments]
plan site *names:
  {{platform}} plan "$@"

# Check site contracts and render the selected plan locally
[positional-arguments]
validate site *names:
  {{platform}} validate "$@"

# Verify live target, capabilities and exclusive ownership; never sync
[positional-arguments]
preflight site *names:
  {{platform}} preflight "$@"

# Render selected releases from verified local archives; use --site DIRECTORY for a private site
[positional-arguments]
render *args:
  {{platform}} render "$@"

# List public or --site image references
[positional-arguments]
images *args:
  {{platform}} images "$@"

# Emit the site profile and image map, or just the selected workload groups
[positional-arguments]
inventory site *names:
  {{platform}} inventory "$@"

# Only for a site which has delegated installation of Argo CD
bootstrap-argocd site:
  {{platform}} bootstrap-argocd {{quote(site)}}

# Export selected resources to a new directory outside this checkout for private Git review
[positional-arguments]
export site output *names:
  {{platform}} export "$@"

# Promote only the approved Git SHA, one Application at a time
[positional-arguments]
install site *names:
  {{platform}} install "$@"

# Explicit Helmfile sync for manual-owned resources only
[positional-arguments]
manual site *names:
  {{platform}} manual "$@"

# Inspect deployed revisions and status on the pinned target
[positional-arguments]
status site *names:
  {{platform}} status "$@"

# Run local checks or authorize an isolated test via --suite admission --authorize-uid UID
[positional-arguments]
accept site *args:
  {{platform}} accept "$@"

# Optional, separate model API credential; never uses a kubeconfig
check-inference site:
  {{python}} scripts/inference.py {{quote(site)}}

# Explicit opt-in: one synthetic prompt consumes quota
test-inference site:
  {{python}} scripts/inference.py {{quote(site)}} --generate

# Stage profile-aware OCI images and tools on a connected controller
[positional-arguments]
collect public_zip payload *args:
  python3 scripts/offline/bundle.py collect "$@"

# Combine a verified public ZIP with the reviewed offline payload
bundle public_zip payload output:
  python3 scripts/offline/bundle.py build {{quote(public_zip)}} {{quote(payload)}} {{quote(output)}}

# Check site ZIP integrity and optionally bind the approved public ZIP hash
[positional-arguments]
verify-bundle archive *args:
  python3 scripts/offline/bundle.py verify "$@"

# Run the controller-side contract and migration tests
check:
  {{python}} -m unittest discover -s tests/configuration
  {{python}} -m unittest discover -s tests/migration
  {{python}} -m unittest discover -s tests/offline

# Install the pinned optional test tools in a connected environment
test-tools directory:
  {{python}} scripts/acceptance.py tools --bin {{quote(directory)}}

# Validate the all-profile CI render against pinned local schemas, policies and alerts
fixtures file:
  {{python}} scripts/acceptance.py static --kube-version 1.37.4 --fixtures --file {{quote(file)}}
