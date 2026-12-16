# platform-ops

A reproducible AI infrastructure stack for shared services, model engineering,
agent workflows, and heterogeneous compute.

Deploy from a pinned release and add site-specific configuration and
applications privately. The design separates shared services on Talos from
GPU workloads on RKE2 with Ubuntu Server 22.04 LTS. Field packs include
cluster bootstrap tools, pinned Helm charts and Grafana dashboards.

Bootstrap is for new clusters only, not migrations. Before rollout, provision
site credentials, external or preloaded images and an enterprise CSI driver.

[Documentation](docs/README.md) · [Releases](https://github.com/soulwhisper/platform-ops/releases) · [MIT license](LICENSE)
