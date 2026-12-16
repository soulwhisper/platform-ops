# Provision the infrastructure cluster

Use three fresh machines booted from **Talos v1.14.8** installation media.
This is a first install, not an upgrade or recovery command. Configure unique
hostnames, DHCP reservations, DNS, NTP and a reachable TCP load balancer on
6443 with the three servers as backends. Permit controller access to TCP
50000 and 6443. Follow [Talos 1.14 network requirements](https://docs.siderolabs.com/talos/v1.14/learn-more/talos-network-connectivity)
for internode traffic. Reserve the Talos default pod and service CIDRs
`10.244.0.0/16` and `10.96.0.0/12` separately from the GPU cluster.

Use the [field pack and controller tools](rke2.md#field-installation). The
controller needs Bash, GNU coreutils and the pinned mise tools. On disconnected
networks prepare Talos boot media, installer and system images, Kubernetes
1.37.4 images and Cilium first. The script assumes a common installation disk
path and network connectivity in maintenance mode. Do not use it for hosts
that require individual machine patches.

```sh
export SITE=/secure/platform-site
mkdir -m 700 -p "$SITE/infra" "$SITE/gpu"
cp infrastructure/talos/inventory.example.yaml "$SITE/infra/talos.yaml"
cp platform/site.example.yaml "$SITE/site.yaml"
```

Edit both private files. Set the same infra API URL in each. Enter the three
maintenance IPs and their TLS fingerprints verified from a trusted console.
Check the target disk on **each** machine and replace `disk: null` with the
verified common device path. Render once, review the generated
configuration locally and back up `$SITE/infra/talos` as a secret. Do not
regenerate identities to recover a partial installation.

```sh
just talos render "$SITE"
```

**The next command installs Talos and can erase the selected disks.** Only
run on verified empty machines. `apply` records successfully submitted nodes;
if a call fails, inspect the machines before retrying. Wait for the three
nodes to reboot and accept authenticated Talos connections.

```sh
just talos apply "$SITE" INSTALL-FRESH-NODES
just talos bootstrap "$SITE"
```

Bootstrap initializes etcd on the first node once. If its outcome is unclear,
check etcd membership and the Talos console; the local attempt marker blocks
blind retries. When the API is responding, export the isolated kubeconfig,
install Cilium **before** waiting for node readiness, then check health:

```sh
just talos kubeconfig "$SITE"
just install infra "$SITE" cilium
just talos health "$SITE"
```

KubePrism on `localhost:7445` provides local API access without kube-proxy.
Talos supplies CoreDNS. The three control planes accept workloads. Continue
with [site prerequisites and add-ons](platform.md). Keep an independent
Talos etcd snapshot and machine configuration backup before storing data.
