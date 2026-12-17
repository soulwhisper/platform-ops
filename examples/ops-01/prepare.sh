#!/usr/bin/env bash
# One-time, fresh-host initialization. Run from examples/ops-01 as root.
set -euo pipefail
umask 077

[[ $EUID == 0 ]] || { echo 'Run as root' >&2; exit 1; }
for tool in openssl mkpasswd docker; do
  command -v "$tool" >/dev/null || { echo "Missing required tool: $tool" >&2; exit 1; }
done
docker compose config --quiet
base=/opt/apps
services=(caddy chrony forgejo hangar openbao packages postgres seaweedfs step-ca zot)
for service in "${services[@]}"; do
  if [[ -e $base/$service || -L $base/$service ]]; then
    echo "Refusing to initialize over $base/$service" >&2
    exit 1
  fi
done
mkdir -p "$base"
for service in "${services[@]}"; do mkdir "$base/$service"; done

mkdir "$base"/{caddy/{config,data},chrony/data,hangar/work,postgres/data,step-ca/recovery}
install -d -m 0755 "$base/packages/public"
install -d -m 0700 -o 10001 -g 10001 "$base/openbao/"{data,logs}
install -d -m 0700 -o 10002 -g 10002 "$base/seaweedfs/data"
install -d -m 0700 -o 10003 -g 10003 "$base/zot/data"

password() { openssl rand -hex 32; }
password > "$base/postgres/password"
role_password=$(password)
cat > "$base/postgres/forgejo.sql" <<SQL
CREATE ROLE forgejo LOGIN PASSWORD '$role_password';
CREATE DATABASE forgejo OWNER forgejo;
SQL
# postgres:17-alpine runs init scripts as postgres (UID 70).
chown 70:70 "$base/postgres/"{password,forgejo.sql}

mkdir -p "$base/forgejo/data/gitea/conf"
secret_key=$(password)
cat > "$base/forgejo/data/gitea/conf/app.ini" <<INI
RUN_MODE = prod
RUN_USER = git
[server]
DOMAIN = git.example.internal
ROOT_URL = https://git.example.internal/
APP_DATA_PATH = /data/gitea
DISABLE_SSH = true
OFFLINE_MODE = true
[repository]
ROOT = /data/git/repositories
[database]
DB_TYPE = postgres
HOST = postgres:5432
NAME = forgejo
USER = forgejo
PASSWD = $role_password
[security]
INSTALL_LOCK = true
SECRET_KEY = $secret_key
[service]
DISABLE_REGISTRATION = true
REQUIRE_SIGNIN_VIEW = true
[packages]
ENABLED = true
[attachment]
MAX_SIZE = 65536
ALLOWED_TYPES = .zip,.sha256,.sha256sum,.asc,.sig,.txt,.json
INI
chown -R 1000:1000 "$base/forgejo/data"

password > "$base/zot/publisher-password"
hash=$(mkpasswd --method=bcrypt --rounds=12 --stdin < "$base/zot/publisher-password")
printf 'publisher:%s\n' "$hash" > "$base/zot/htpasswd"
chown 10003:10003 "$base/zot/htpasswd"

access_key=$(openssl rand -hex 10)
secret_key=$(password)
cat > "$base/seaweedfs/s3.json" <<JSON
{
  "identities": [{
    "name": "bootstrap",
    "credentials": [{"accessKey": "$access_key", "secretKey": "$secret_key"}],
    "actions": ["Admin", "Read", "Write", "List", "Tagging"]
  }]
}
JSON
chown 10002:10002 "$base/seaweedfs/s3.json"

# Run the CLI directly: the image's automatic initialization logs a password.
ca=$base/step-ca
mkdir "$ca/data"
password > "$ca/data/password"
password > "$ca/data/provisioner-password"
chown -R 1000:1000 "$ca/data"
docker compose run --rm --no-deps --pull never --entrypoint step step-ca ca init \
  --deployment-type standalone --name 'Example Internal' --provisioner ops \
  --dns step-ca --dns localhost --dns ca.example.internal --address :9000 \
  --with-ca-url https://step-ca:9000 --acme \
  --password-file /home/step/password \
  --provisioner-password-file /home/step/provisioner-password
mv "$ca/data/password" "$ca/data/secrets/password"
mv "$ca/data/secrets/root_ca_key" "$ca/data/provisioner-password" "$ca/recovery/"
openssl x509 -in "$ca/data/certs/root_ca.crt" -noout -fingerprint -sha256
