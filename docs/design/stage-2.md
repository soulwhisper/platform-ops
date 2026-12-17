# Ownership and decision catalog

A full SmartX purchase establishes options, not proof that a particular build,
license, hardware combination or site topology is ready. Record effective
versions, entitlements, limits, support owner, dated evidence and acceptance
for each capability. Keep unverified options disabled.

| Decision | Primary owner and path | Conditional alternative |
| --- | --- | --- |
| Workload lifecycle | Infrastructure team: CloudTower, SMTX OS/ELF and SKS 1.6 VM workload cluster. Confirm replacement capacity and recovery policy. | Vendor-managed autoscaling or multi-site HA after capacity and failure-domain review; separate physical compute only for approved needs. |
| Networking | Network team: EIC/IPAM, DFW segmentation and Everoute 3.6 LB with Adapter 3.0. | Calico on a replacement cluster; MetalLB and Contour for an alternative entry. |
| Storage | Storage team: ELF CSI RWO, supported snapshots and independent S3 recovery. | ZBS CSI for qualified block storage, enterprise file service for shared writes. |
| Distribution | Site team: private Forgejo and Zot. | Vendor registry after offline digest and pull verification. |
| Model service | Vendor: standalone Sunmao AI 1.3 management stack, serving, scheduling, accelerator support and governance. Applications receive only the authorized HTTPS API. | Vendor-managed bundled Kubernetes recovery or separate compute behind the same API boundary. No public cloud failover. |
| Application engineering | Application team: model clients, service identity, quotas, collaboration, application telemetry and quality tests. | Optional [shared services](shared-services.md); model engineering remains with `model-factory`. |

Use the [fallback runbook](../runbooks/fallback.md) for cold paths. None are
an instruction to deploy another Kubernetes distribution, scheduler, device
plugin, inference engine or model gateway.

## Accelerator acceptance

This optional service qualification is separate from SKS installation.
Qualify **standalone Ascend on Ubuntu 22.04** and **Hygon K100AI** separately.
Neither is guaranteed. Do not infer support for another server topology, card
revision, operating system or model from one passing combination.

1. Require dated vendor evidence for the exact server, card, OS, supported
   software combination, model revision, license and support period. Require
   evidence tying each test window and model endpoint to that hardware,
   including actual accelerator use and absence of unintended fallback.
2. With explicit authorization, send non-sensitive fixtures through the HTTPS
   model API from the intended application path. Verify TLS, authentication,
   tenant isolation, quota handling, model identity, output quality and required
   streaming behavior. Compare latency, throughput and errors at agreed load
   with pre-approved limits. Retain sanitized request IDs and results only.
3. Require both vendor evidence and passing API results per combination. A
   successful response alone cannot prove hardware placement. Missing evidence
   means unverified; a mismatch blocks adoption. Keep the last accepted model
   endpoint and repeat qualification after material changes.

No AI kubeconfig, SSH, host checks, driver changes or internal monitoring are
part of acceptance. Escalate discrepancies to the vendor with request IDs.
