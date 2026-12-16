set quiet
set shell := ['bash', '-euo', 'pipefail', '-c']

platform := 'uv run --no-project --python 3.14 --with pyyaml==6.0.3 platform/releases.py'
rke2 := 'infrastructure/rke2'
play := 'uvx --python 3.14 --from ansible-core==2.22.1 ansible-playbook'

[private]
default:
  just --list

# Lint YAML, check playbooks and validate the example inventory without SSH
lint:
  shopt -s nullglob; uvx --python 3.14 yamllint@1.38.0 .yamllint.yaml .github/workflows/*.yaml {{rke2}}
  {{play}} -i {{rke2}}/inventory.example.yaml --syntax-check {{rke2}}/bootstrap.yaml {{rke2}}/export-kubeconfig.yaml
  {{play}} -i {{rke2}}/inventory.example.yaml {{rke2}}/preflight.yaml --tags inventory

# Checkout only: check default and site-managed mirror joins without SSH
check-mirrors:
  {{play}} -i {{rke2}}/inventory.example.yaml .github/scripts/mirror-check.yaml

# Compare both pinned tarball digests with the upstream GitHub release
check-release:
  {{play}} -i {{rke2}}/inventory.example.yaml {{rke2}}/check-release.yaml

# Check inventory, SSH, sudo and server prerequisites without changing hosts
preflight:
  {{play}} {{rke2}}/preflight.yaml

# Prepare the VMs, bootstrap one server, join two peers and verify the cluster
bootstrap:
  {{play}} {{rke2}}/bootstrap.yaml

# Check the local APIs, cluster membership, node readiness and Cilium
verify:
  {{play}} {{rke2}}/inventory-check.yaml {{rke2}}/verify.yaml

# Export the verified cluster's admin kubeconfig to the ignored local path
kubeconfig:
  {{play}} {{rke2}}/export-kubeconfig.yaml

# Generate private Talos inputs or operate one explicit installation phase
talos phase site confirmation='':
  bash infrastructure/talos/bootstrap.sh {{quote(phase)}} {{quote(site)}} {{quote(confirmation)}}

# Connected host: fetch digest-locked Helm archives and assemble dashboards
charts:
  {{platform}} prepare

# Render from the offline cache (omit site for the example, all optional releases enabled)
[positional-arguments]
render role *args:
  {{platform}} render "$@"

# List image references visible in rendered manifests
[positional-arguments]
images role *args:
  {{platform}} images "$@"

# Validate the site and apply releases to its explicit kubeconfig
[positional-arguments]
install role site *names:
  {{platform}} install "$@"
