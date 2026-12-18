# Reviewing Renovate proposals

Renovate proposes dependency changes for **public testing only**. Keep automatic merges off. Exclude private mirrors, deployment repositories and infrastructure configuration from discovery. A version proposal is not a signed artifact, a deployment approval or a request to reconcile a site.

1. Review the source, provenance and release notes. `.github/renovate.json5` and `.renovate/custom.json5` define discovery, including OCI chart references in `kubernetes/charts.lock.yaml` and `kubernetes/locks/`. Review direct HTTP archives, embedded image references, schemas and dashboard sources separately; do not assume bot coverage.
2. Authenticate the upstream release and recompute the SHA-256 of the exact chart **archive**. An OCI manifest digest is not a tarball checksum. Check bundled dependencies, CRDs, conversion hooks, changed defaults, resource ownership and supported Kubernetes versions.
3. Match tool pins to `scripts/offline/assets.json`, including both Linux controller architectures and Python wheels. Check Argo CD CLI/server compatibility, workload image platforms, controller-created images and custom plugins. Refresh affected locks and compatibility data together.
4. Run the affected [release checks](releases.md). Compare site plans and renders for managed, existing and external providers. Rehearse the affected installation and upgrade paths, including a clean [disconnected run](../deployment/air-gapped.md) with the selected inventory.

Promote only an approved release and private commit. Keep the previous signed bundle, site declaration and independent data recovery points. A reverted version pin does not roll back persistent data or CRDs.
