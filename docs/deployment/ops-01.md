# Optional standalone site services: ops-01

Skip this example if the site already provides the [required interfaces](../design/contracts.md).
Nothing in the platform requires this host, its addresses or its products.
[This Compose example](../../examples/ops-01/compose.yaml) runs on a dedicated
Ubuntu Server 22.04 host, not in Kubernetes. Start with **8 CPUs, 16 GiB RAM
and 100 GiB OS storage**. Size data disks separately for repositories, image
layers, retained backups, temporary imports and growth. One machine is a
single failure domain. Maintain a second encrypted recovery copy elsewhere,
including the material needed to recover without this machine or OpenBao.
Use independent production S3 outside the workload cluster and ops-01 failure domains.
The Compose S3 endpoint is an example, not that independent copy. Prefer
existing site DNS and NTP; only run this complete example on a network
where the site has delegated both addresses and the example zone.

| Address or HTTPS name | Service |
| --- | --- |
| `172.19.162.100` | CoreDNS on TCP/UDP 53 and chrony on UDP 123, secondary address on ops-01 |
| `172.19.162.11:443` | Caddy, the only published web listener |
| `git.example.internal` | Forgejo with private PostgreSQL: Git over HTTPS, release attachments and internal OCI packages |
| `registry.example.internal` | Zot: authenticated publisher, anonymous reads on the trusted LAN |
| `packages.example.internal` | nginx: approved, non-secret packages, signed APT trees and checksums |
| `s3.example.internal` | SeaweedFS S3, path-style requests; no direct access to filer or master |
| `vault.example.internal` | OpenBao with single-node Raft storage for the Vault role |
| No listener | Hangar runs on demand for OCI archive transfers |
| `ca.example.internal/root_ca.crt` | Public certificate only; step-ca issues Caddy certificates over a private ACME bridge |

## Prepare the host

1. Reserve `.11` and `.100` outside DHCP. Persist **both** addresses on the
   existing LAN interface in Netplan, for example
   `addresses: [172.19.162.11/24, 172.19.162.100/24]`. Preserve the actual
   routes and management access; use `netplan try` with console access.
   Check `ip -br addr` and `ss -lntup` for conflicts before binding ports.
   Filter published Docker ports at the network boundary or in the Docker
   forwarding path. Allow only site clients; never expose these services to
   the Internet. Keep outbound Internet traffic denied at disconnected sites.
2. Reserve Docker bridge ranges outside the LAN, VPN, Pod address pools
   and Service networks. Confirm [actual site reservations](../design/networking.md)
   with the network owner before choosing a pool. In particular avoid Docker allocating
   `172.19.0.0/16` over this LAN. On a new host, one possible Docker daemon
   `default-address-pools` value is `[{"base":"10.240.0.0/16","size":24}]`.
   Check for site conflicts first. Disable swap or use encrypted swap: this
   Raft example disables memory locking.
3. Provision rootful Docker Engine and Compose v2.24+ with `include` support,
   Bash, OpenSSL, `whois` (for `mkpasswd`), `jq`, `diffutils`, `curl`,
   `dnsutils` and `ntpdate`. Stage these and their dependencies before
   disconnecting. Keep the extracted release in a stable, root-controlled
   path. Use a private root shell in `examples/ops-01` for the commands below;
   **never** trace shell commands containing credentials.

```bash
umask 077
mkdir -p /opt/apps
export DNS_UPSTREAM=172.19.162.1 NTP_SERVERS=172.19.162.1
export ZOT_MODE=offline
docker compose --profile '*' config --quiet
```

The example assumes `.1` provides independent site DNS and accurate time.
Replace these variables before rendering, or persist them in the operator's
private environment. Use comma-separated NTP source IPs without spaces.
Do not point either upstream back at `.100`. Provide a local time source even
offline. Chrony serves clients without changing the host clock; synchronize
ops-01 itself separately before generating certificates. CoreDNS serves the
[zone](../../examples/ops-01/dns/example.internal.db). Replace example records
with approved site records before use; never infer the Kubernetes API from this
zone. Increment the SOA serial on changes. Keep the zone, Caddy names,
Compose aliases, Forgejo URL and private configuration consistent.

## Bring in the Compose images

Choose **one** path. These images run the operations host, not Kubernetes workloads.
Import application images separately.

- With approved connectivity, run `docker compose --profile '*' pull`.
  To enable Zot pull-through, set `export ZOT_MODE=online` and persist it in
  the private operator environment for **every subsequent Compose command**,
  including in new shells. Otherwise Compose defaults to offline and may
  recreate Zot without sync. The [online allowlist](../../examples/ops-01/zot/online.json)
  fetches misses only for selected repositories on Docker Hub, GHCR, Quay
  and registry.k8s.io under separate prefixes. For
  example `docker.io/library/nginx:1.30.9-alpine` maps to
  `registry.example.internal/docker.io/library/nginx:1.30.9-alpine`.
  Docker Hub limits and upstream access policies still apply.
  Review new repository names before enabling them; import other images
  explicitly. Keep `http` authentication and access rules identical in both
  modes. Anonymous LAN readers can still cache multiple tags. Limit access,
  set a filesystem quota on `/opt/apps/zot/data` and alert before it fills.
  Preserve all digests required by approved disconnected releases.
- For an isolated host, on a **connected machine of the same architecture**
  with the same example revision and Docker tools, run:

  ```bash
  mkdir -p /opt/apps
  bash images.sh export /opt/apps/transfer
  ```

  Transfer that fresh directory over approved media. Authenticate `SHA256SUMS`
  independently before loading anything. On ops-01, use the same directory
  name and run:

  ```bash
  bash images.sh import /opt/apps/transfer
  export COMPOSE_FILE=/opt/apps/transfer/compose.json
  docker compose --profile '*' config --quiet
  ```

  The script checks archive hashes and the Docker server OS/architecture
  before loading, then compares the loaded image IDs and renders a local-tag,
  `pull_policy: never` Compose file using the current site's absolute paths.
  This avoids depending on Docker retaining repository digests across
  `save`/`load`. Keep `COMPOSE_FILE` set for **every** subsequent command,
  including `prepare.sh`, in each new shell. Re-import to re-render after
  moving files or changing upstream variables. This path always selects the
  [offline config](../../examples/ops-01/zot/offline.json), with no sync.

## Initialize once

```bash
bash prepare.sh
docker compose up -d --pull never coredns chrony step-ca openbao
dig @172.19.162.100 ops-01.example.internal A +short
dig @172.19.162.100 git.example.internal A +tcp +short
docker compose exec chrony chronyc sources -n
ntpdate -q 172.19.162.100
docker compose exec step-ca step ca health
```

Expect `ops-01` to return `.11`, `git` to alias `ops-01`, a selected `^*` time source and
CA health `ok`. Use `.100` for example site DNS and NTP.
Before HTTPS checks, configure **ops-01 itself** to resolve `example.internal`
through `.100`. With systemd-resolved, set `LAN` to the active LAN interface
and run `resolvectl dns "$LAN" 172.19.162.100` and
`resolvectl domain "$LAN" '~example.internal'`. Persist the equivalent
per-link DNS and routing domain in the host network configuration. Verify
`getent ahostsv4 git.example.internal` returns `.11` before continuing.
Keep CoreDNS forwarding to an independent upstream, not the host resolver.
The CA challenge uses private Docker aliases; it does not need public DNS,
port 80 or an exposed signing API. Authenticate the printed SHA-256 fingerprint
out of band. Distribute `/opt/apps/step-ca/data/certs/root_ca.crt` over a
trusted channel to operators and clients before using HTTPS. On site-owned
Ubuntu hosts install it as `/usr/local/share/ca-certificates/ops-01.crt` and run
`update-ca-certificates`. Have node operators establish registry trust. Never
bootstrap trust by accepting an unverified download.

`prepare.sh` refuses existing service directories. It creates private inputs
and state **only under `/opt/apps/<service>/`**, including all image-declared
volume paths; the stack uses host binds, not Docker-managed volumes. No
secret belongs in Compose, Git, the transfer directory or the application ZIP.
Move `/opt/apps/step-ca/recovery/` (encrypted root key and provisioner password)
to offline custody, separately protecting a copy of the CA key password in
`/opt/apps/step-ca/data/secrets/password`. Keep the intermediate online. If
initialization is interrupted, inspect and preserve partial state before
recovering; do not overwrite credentials by rerunning setup.

**Before starting the remaining services**, mount independent empty storage
at `/opt/apps/postgres/data`, `/opt/apps/zot/data` and
`/opt/apps/seaweedfs/data`. Bind subdirectories of the filesystems if needed
to exclude `lost+found`. Persist mounts in `fstab` and order Docker after
those mounts (`RequiresMountsFor=` in a systemd drop-in). Verify each mount
with `findmnt --mountpoint` before setting ownership. Never start on empty
fallback directories after a disk failure.

```bash
chown 70:70 /opt/apps/postgres/data
chown 10003:10003 /opt/apps/zot/data
chown 10002:10002 /opt/apps/seaweedfs/data
chmod 700 /opt/apps/{postgres,zot,seaweedfs}/data
```

Initialize OpenBao **before publishing Caddy**. Use a private, unrecorded
terminal with the designated custodians. Check `bao status` first (sealed
returns status 2). Initialize only if `Initialized` is false. Distribute the
five shares individually, escrow the initial root token separately and
enter three different shares at the hidden prompts. Never pass them as
arguments. Repeat unseal, not initialization, after each restart.

```bash
docker compose exec openbao bao status
docker compose exec openbao bao operator init -key-shares=5 -key-threshold=3
for n in 1 2 3; do docker compose exec openbao bao operator unseal; done
docker compose exec openbao bao status
docker compose up -d --pull never
docker compose ps
```

Wait for Forgejo's database migration and Caddy issuance. Create the first
administrator in the same private terminal; store the printed random password
securely and change it at first sign-in. Registration and SSH are disabled.

```bash
docker compose exec --user git forgejo forgejo admin user create \
  --username ops-admin --email ops-admin@example.internal --admin \
  --random-password --random-password-length 32 --must-change-password
curl -fsS https://git.example.internal/api/healthz
curl -fsS https://registry.example.internal/v2/
curl -fsS https://vault.example.internal/v1/sys/health
curl -fsS https://ca.example.internal/root_ca.crt | openssl x509 -noout -fingerprint -sha256
```

Use the initial OpenBao token over trusted HTTPS to configure operator
authentication, file auditing under `/openbao/logs` (bind-mounted at
`/opt/apps/openbao/logs`) and scoped KV policies. Verify replacement access,
then revoke the initial token. Never store the only unseal or CA
recovery material in OpenBao itself.

Continue with [publishing the release, importing OCI images and protecting
backups](ops-01-operations.md).
