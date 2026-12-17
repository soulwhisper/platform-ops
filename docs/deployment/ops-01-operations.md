# Operate ops-01

Complete [bootstrap](ops-01.md) first. Run commands from `examples/ops-01`
in a private root shell with the same environment, including `COMPOSE_FILE`
for an imported Compose bundle.

## Publish the release and backups

- Create a private `platform/platform-ops` repository in Forgejo. Push the
  reviewed branch and tags from a trusted clone. Attach the **unchanged** ZIP
  and signed checksums to the matching release. Forgejo's `[attachment]`
  limit here is **65,536 MiB (64 GiB) per file**, including ZIP64. Allow
  space for temporary uploads and the final copy on the Forgejo disk.
  Check client and upstream proxy limits and test a full download and
  checksum before shipping. For larger archives use the package host with
  a verified digest or deliberately raise and re-test the site limit.
  Use separate scoped package tokens for OCI pushes and pulls at
  `git.example.internal/platform/`. Git mirroring does not copy release
  attachments or container packages. Do not automate cluster updates from
  the internal mirror.
- Copy approved public-to-the-LAN files under `/opt/apps/packages/public/`.
  For `https://packages.example.internal/rke2` preserve the `/rke2/` tree and
  filenames expected by the inventory. Directories must be traversable and
  files readable by nginx workers. Check a download against its approved
  digest. nginx does not create or sign an APT repository.
- Import the full workload inventory before relying on disconnected pulls.
  Only the Zot `publisher` account can write; pipe its generated password
  from `/opt/apps/zot/publisher-password` to `docker login` using
  `--password-stdin` and use a protected temporary Docker config. For a
  connected deployment switching to offline, set `export ZOT_MODE=offline`
  and run `docker compose up -d --pull never --force-recreate zot`. Block
  public egress and confirm both a known image pull and a missing-image
  failure. A warm cache is not an inventory.
- Use the bootstrap S3 identity only for provisioning. With AWS CLI installed
  and the site CA trusted, create and check a dedicated bucket:

  ```bash
  (
    config=/opt/apps/seaweedfs/s3.json
    export AWS_ACCESS_KEY_ID=$(jq -r '.identities[0].credentials[0].accessKey' "$config")
    export AWS_SECRET_ACCESS_KEY=$(jq -r '.identities[0].credentials[0].secretKey' "$config")
    export AWS_DEFAULT_REGION=us-east-1
    aws --endpoint-url https://s3.example.internal s3 mb s3://rke2-etcd
    aws --endpoint-url https://s3.example.internal s3 ls
  )
  ```

  Generate distinct bucket-scoped identities in the private S3 config for
  etcd, database and volume backups. Preserve owner `10002:10002` and mode
  `0600`; recreate `seaweedfs` after changing the bind-mounted file. Test
  write, read and restore with each actual client, and reject unsigned access.

## Hangar: OCI transfers only

[Hangar](https://github.com/cnrancher/hangar) is a run-once archive utility,
not a daemon, registry or model host. On the connected staging host, pull
its pinned image with `docker compose pull hangar`. Save one source namespace
per archive when rewriting the destination project:

```bash
install -d -m 700 /opt/apps/hangar/work
printf '%s\n' docker.io/library/nginx:1.30.9-alpine > /opt/apps/hangar/work/images.txt
docker compose run --rm --pull never hangar save --file images.txt \
  --arch amd64 --destination library.zip --auto-yes
(cd /opt/apps/hangar/work && sha256sum library.zip > library.zip.sha256)
```

Adjust the architecture for the nodes. Transfer only the archive and its
authenticated checksum to `/opt/apps/hangar/work/` on initialized ops-01.
The login below lives only inside the disposable container. The registry
certificate is checked against the local CA.

```bash
(cd /opt/apps/hangar/work && sha256sum -c library.zip.sha256)
docker compose run --rm -T --pull never --entrypoint /usr/bin/bash \
  -v /opt/apps/step-ca/data/certs/root_ca.crt:/etc/containers/certs.d/registry.example.internal/ca.crt:ro \
  hangar -ec '
    hangar login --username publisher --password-stdin registry.example.internal
    hangar load --source library.zip --destination registry.example.internal \
      --arch amd64 --project docker.io/library
  ' < /opt/apps/zot/publisher-password
docker pull registry.example.internal/docker.io/library/nginx:1.30.9-alpine
```

Verify the platform manifest against the transfer inventory. Selecting a
subset of architectures may change the index digest; do not substitute a
filtered archive for an image pinned by its original multi-platform digest.

## Recovery boundary

Back up PostgreSQL with database-native tools together with a consistent
Forgejo data copy. Protect OpenBao Raft snapshots, CA keys and database,
Caddy state, Zot content, package sources and both SeaweedFS metadata and
volumes. Test restoring onto an isolated replacement host with the matching
images, bind owners, DNS, time and trust. Stop the affected module on failure;
restore matched data and credentials rather than reinitializing, downgrading
migrated databases or treating a second bucket on this host as another copy.
