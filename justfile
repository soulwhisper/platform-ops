set quiet
set shell := ['bash', '-euo', 'pipefail', '-c']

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
