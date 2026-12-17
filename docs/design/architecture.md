# Single RKE2 cluster

Bootstrap three Ubuntu Server 22.04 LTS VMs as schedulable RKE2 servers with
embedded etcd. Two members must remain available. One hypervisor is one
failure domain. Add worker nodes separately; accelerators are not a prerequisite.

| Layer | Responsibility | Owner |
| --- | --- | --- |
| External | DNS, NTP, CA, Vault, registry, releases, S3 and recovery | Site or [ops-01](../deployment/ops-01.md) |
| Bootstrap | OS preparation, cluster join, Cilium and embedded mirror | Ansible and RKE2 |
| Cluster core | Traffic, trust, storage integration and local collection | [Pinned charts](core.md) |
| Shared services | Databases, identity, monitoring backends and collaboration | [Optional examples](shared-services.md) or external endpoints |
| Compute | Accelerator discovery, quotas, scheduling and inference | [Stage 2 plan](stage-2.md) |

No Git reader, Flux or automatic upgrades run in the cluster. The deployment
controller applies approved releases explicitly. Record the archive hash, private
configuration revision, selected profiles and restore points together.

## When to split

Use a standalone infrastructure cluster or managed services in production when
compute maintenance must not interrupt authentication, telemetry or databases.
Keep node-local agents, service exposure, device plugins and storage integration
on the compute side. Publish authenticated endpoints with site DNS and CA trust;
do not share administrator kubeconfigs or depend on remote cluster-local DNS.

Removing a profile is not a data migration. Back up state, restore on the target,
verify access, cut over clients, and keep the old endpoint available for rollback
until the new service passes its recovery checks. Never apply the fresh-install
playbooks to convert an existing cluster or change its CIDRs in place.
