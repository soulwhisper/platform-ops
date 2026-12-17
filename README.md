# platform-ops

A reproducible RKE2 platform for AI infrastructure, shared services, agent
workflows and heterogeneous compute. Bootstrap Ubuntu servers with Ansible,
then install selected profiles from pinned Helm charts.

Start with one cluster. Use the shared service examples for evaluation or
connect to an independent infrastructure cluster. For disconnected sites,
build a single internal ZIP from a reviewed public release and staged assets.

**Fresh clusters only:** no in-place migration of existing clusters or CIDRs.
Prepare a stable API endpoint, independent recovery storage and an enterprise
CSI driver for persistent workloads before rollout.

[Documentation](docs/README.md) · [Releases](https://github.com/soulwhisper/platform-ops/releases) · [MIT license](LICENSE)
