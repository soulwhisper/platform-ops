# Configure the RKE2 inventory

Copy the [example](../../infrastructure/rke2/inventory.example.yaml) to the
ignored `infrastructure/rke2/inventory.yaml`. Put shared settings in
`all.vars` and nodes under `all.children`. Keep `ops-01` (`172.19.162.11`)
and the DNS/NTP service (`172.19.162.100`) out of this inventory.

- `rke2_servers`: exactly three schedulable control-plane and etcd nodes.
  **The first server is the seed.** The example uses `cp-01` through `cp-03`
  at `172.19.162.21`–`172.19.162.23`. Preserve their order, names and IPs
  after initialization.
- `rke2_agents`: optional independent workers. Uncomment just the entries
  you need or omit this group. To add workers later, prepare the machines,
  add them here, and rerun `just preflight` and `just bootstrap` with the
  **whole inventory**. This is not a removal or role conversion workflow.

Each alias must be a lowercase DNS label; it becomes the Kubernetes node
name. Each `ansible_host` must be a distinct, locally assigned IPv4 address:
it is both the SSH target and the Kubernetes node IP. Never list the same
machine under both groups. Check the [network plan](../design/networking.md)
for overlaps before first boot.

## Distribute the RKE2 package

By default the **Ansible controller** downloads the pinned tarball from
GitHub once per version and CPU architecture. Ansible verifies SHA-256,
reuses the ignored `.cache/rke2/` directory and copies the archive over
SSH to `/var/cache` on each node needing installation. Only the controller
needs GitHub release access. To pre-stage the download, put the upstream
tarball in `.cache/rke2/` as `rke2-<version>-<arch>.tar.gz`, using the
[exact tag and architecture](../../infrastructure/rke2/version.yaml)
(`amd64` or `arm64`). A matching cached file needs no network request.

For a **connected installation** you can distribute from another host.
Set the following in `all.vars`:

```yaml
rke2_package_mirror: https://packages.example.internal/rke2
```

Each node then downloads directly from the mirror, bypassing the controller
cache. Serve the unmodified release at
`<mirror>/<version>/rke2.linux-<arch>.tar.gz` with the literal `+` in the
version directory (requested as `%2B`). Use a base URL without credentials
or a trailing slash. Prefer HTTPS; HTTP is supported for isolated lab
networks. Both paths enforce the same pinned SHA-256. A mirror failure
does not fall back to GitHub. This distributes the RKE2 binary bundle only:
OS packages and container images still need their own sources.

## Offline packages and registry trust

Use the [verified internal ZIP and offline launcher](air-gapped.md).
In the **private** inventory set `all.vars.rke2_offline: true` and omit
`rke2_package_mirror`. The launcher selects the local toolchain; the inventory
selects disconnected node preparation. A missing or corrupt binary is an
error, not a reason to contact GitHub.

For every target architecture (`amd64` or `arm64`), the controller needs:

- The cached RKE2 binary above.
- `offline/rke2/<arch>/rke2-images-core.linux-<arch>.tar.zst` and
  `rke2-images-cilium.linux-<arch>.tar.zst` from the pinned release.
  Preflight verifies both SHA-256 digests. Bootstrap stages only these two
  archives on each matching node, not other files in the directory.
- `offline/debs/<arch>/*.deb` for the [Ubuntu packages](../../infrastructure/rke2/group_vars/all.yaml)
  and all dependencies missing from the target Jammy image. APT uses only
  these local files and already installed packages; it cannot fetch missing
  dependencies. `rke2_prepare_os: false` skips this step on preconfigured
  nodes, not the RKE2 archives or host checks.

The following `all.vars` example uses the `ops-01` registry endpoints.
Specify the public CA file only if the nodes do not already trust the issuer.
Keep it outside the release and never supply a private key.

```yaml
rke2_offline: true
rke2_registry: registry.example.internal
rke2_internal_registry: git.example.internal
rke2_registry_ca: /opt/apps/deployment/site/registry-ca.crt
```

Offline mode defaults to these two hostnames. Setting `rke2_registry`
explicitly in connected mode also selects the internal-only image policy.
Connected mode adds no Forgejo endpoint unless you also specify
`rke2_internal_registry` alongside `rke2_registry`.
Use bare hosts, optionally with ports. The generated
[registry configuration](../../infrastructure/rke2/templates/registries.yaml.j2)
routes public images through Zot with their source host as the first path
segment, for example `registry.example.internal/docker.io/library/redis`.
Add other source registries to `rke2_extra_upstreams` as a list of hostnames
before bootstrap. Internal Forgejo images retain their own paths.

RKE2 disables default registry endpoint fallback on **servers and agents**.
A wildcard mirror covers unknown registries for peer sharing only. This also
means every node can share private images; enroll only mutually trusted
machines. Block public egress at the network boundary and prepopulate Zot:
a pull-through cache cannot supply a missing layer while disconnected.
Use immutable digests. See [RKE2 registry behavior](https://docs.rke2.io/install/private_registry).

The registry CA is scoped to RKE2 containerd, not APT, the controller or
the binary mirror. For site credentials, pre-stage a root-only
`/etc/rancher/rke2/registries.yaml` on each node with the same mirror map,
TLS settings and endpoint-specific `configs` for Zot and Forgejo. Ansible
does not overwrite it. In managed mode public endpoint overrides, disabled
TLS verification and divergent mirror policies fail preflight.

## Registration and API access

Choose the endpoint **before bootstrap**:

- For a disposable lab, leave `rke2_endpoint` unset. Peers register through
  the seed IP and the exported kubeconfig uses it. Losing that VM removes
  this access path even if the other two etcd members retain quorum.
- The example sets `all.vars.rke2_endpoint: 172.19.162.20`. Use a
  bare DNS name or IPv4 address, without scheme or port. Provision a VIP or
  TCP load balancer separately. Forward 9345 and 6443 without TLS termination
  to healthy servers, including the seed **while it is the only backend**.
  All nodes must be able to reach the frontend. The endpoint is included in
  every server certificate. See [RKE2 high availability](https://docs.rke2.io/install/ha).

Next: [run preflight and bootstrap](rke2.md#bootstrap-and-verify).
