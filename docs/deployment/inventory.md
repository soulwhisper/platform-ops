# Configure the RKE2 inventory

Edit the ignored `infrastructure/rke2/inventory.yaml`. The
[example](../../infrastructure/rke2/inventory.example.yaml) uses documentation
addresses. Replace all three with the VMs' own reachable IPv4 addresses.
`ansible_host` doubles as the Kubernetes node IP. The inventory aliases are
Kubernetes node names, not necessarily the OS hostnames. Use lowercase DNS
labels. **The first entry is the seed.** Preserve the order, names and
addresses after initialization.

## Distribute the RKE2 package

By default the **Ansible controller** downloads the pinned tarball from
GitHub once per version and CPU architecture. Ansible verifies SHA-256,
reuses the ignored `.cache/rke2/` directory and copies the archive over
SSH to `/var/cache` on each server needing installation. Only the controller
needs GitHub release access. To pre-stage the download, put the upstream
tarball in `.cache/rke2/` as `rke2-<version>-<arch>.tar.gz`, using the
[exact tag and architecture](../../infrastructure/rke2/version.yaml)
(`amd64` or `arm64`). A matching cached file needs no network request.

To distribute from **another host**, set the following under
`rke2_servers.vars` in your private inventory:

```yaml
rke2_package_mirror: https://packages.example.org/rke2
```

Each VM then downloads directly from the mirror, bypassing the controller
cache. Serve the unmodified release at
`<mirror>/<version>/rke2.linux-<arch>.tar.gz` with the literal `+` in the
version directory (requested as `%2B`). Use a base URL without credentials
or a trailing slash. Prefer HTTPS; HTTP is supported for isolated lab
networks. Both paths enforce the same pinned SHA-256. A mirror failure
does not fall back to GitHub. This distributes the RKE2 binary bundle only:
OS packages and container images still need their own sources.

## Registration and API access

Choose the endpoint **before bootstrap**:

- For a disposable lab, leave `rke2_endpoint` unset. Peers register through
  the seed IP and the exported kubeconfig uses it. Losing that VM removes
  this access path even if the other two etcd members retain quorum.
- For a stable endpoint, set `rke2_endpoint` under `rke2_servers.vars` to a
  bare DNS name or IPv4 address, without scheme or port. Provision a VIP or
  TCP load balancer separately. Forward 9345 and 6443 without TLS termination
  to healthy servers, including the seed **while it is the only backend**.
  All VMs must be able to reach the frontend. The endpoint is included in
  every server certificate. See [RKE2 high availability](https://docs.rke2.io/install/ha).

Next: [run preflight and bootstrap](rke2.md#bootstrap-and-verify).
