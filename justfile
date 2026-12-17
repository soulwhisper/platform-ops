set quiet
set shell := ['bash', '-euo', 'pipefail', '-c']

offline := env('PLATFORM_OFFLINE', '0')
python := if offline == '1' { 'python3' } else { 'uv run --no-project --python 3.14 --with pyyaml==6.0.3 python' }
platform := python + ' kubernetes/releases.py'
rke2 := 'infrastructure/rke2'
play := if offline == '1' { 'ansible-playbook' } else { 'uvx --python 3.14 --from ansible-core==2.22.1 ansible-playbook' }

[private]
default:
  just --list

# Lint YAML, check playbooks and validate the example inventory without SSH
lint:
  shopt -s nullglob; uvx --python 3.14 yamllint@1.38.0 .yamllint.yaml .github/workflows/*.yaml {{rke2}}
  {{play}} -i {{rke2}}/inventory.example.yaml --syntax-check {{rke2}}/bootstrap.yaml {{rke2}}/export-kubeconfig.yaml
  {{play}} -i {{rke2}}/inventory.example.yaml {{rke2}}/preflight.yaml --tags inventory
  inventory=$(mktemp --suffix=.yaml); trap 'rm -f "$inventory"' EXIT; \
    yq '.all.vars.rke2_offline = true | .all.children.rke2_agents.hosts.worker-01.ansible_host = "172.19.162.31"' {{rke2}}/inventory.example.yaml > "$inventory"; \
    {{play}} -i "$inventory" {{rke2}}/preflight.yaml --tags inventory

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
