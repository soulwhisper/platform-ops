# Core integration

[Deploy](../deployment/platform.md) application resources on the existing SKS
workload cluster. Reuse SKS DNS, metrics, CNI, CSI, snapshot services and
Everoute LB. Core installs no CNI, CSI, MetalLB or kgateway. Do not take over
vendor resources. Check ownership of each cluster-scoped CRD, webhook, class
and controller before selecting application operators.

- Scope secret access, certificate issuance, trust distribution and reloads
  to approved applications. Distribute public CA certificates, not signing keys.
  Initial host and registry trust must exist before the first image pull.
- Reference the [site entry point](networking.md) and existing StorageClass by
  name. ELF CSI is for VM nodes on the same ELF cluster with ReadWriteOnce
  (RWO) volumes. Request an approved file service for shared filesystem writes;
  neither ELF RWO nor ZBS iSCSI provides filesystem RWX.
- Confirm quotas, volume attachment limits, reclaim policy and snapshot class
  compatibility. A same-array snapshot is not an independent backup.

## Acceptance

Use existing evidence for production checks. Obtain separate authorization for
active probes, test writes, restores and fault exercises in an isolated scope.

1. Match cluster identity and permissions to the approved target. Verify DNS,
   uncached image pulls, cross-node Service access and DFW isolation.
2. Check that only opted-in applications consume the intended secrets and
   trust chain, and that rotation reaches clients without affecting SKS.
3. Check Gateway `Programmed` and HTTPRoute `Accepted` and `ResolvedRefs` for
   the intended parent, or the named Ingress class and assigned address.
   Verify HTTPS, hostname and backend response through the VIP.
4. Provision, write and remount an RWO volume. Test expansion and snapshot
   restore where claimed. Restore an independent copy to a new volume and
   compare contents, data age and elapsed time against recovery objectives.
5. Test selected [shared services](shared-services.md) with public egress
   blocked. Record failures separately from skipped or unverified capabilities.

## Grafana and dashboard sources

Keep versioned dashboard JSON and stable UIDs. Stage plugins and dashboard
assets before disconnection. Store production boards and permissions in
private site configuration; UI edits to managed boards can be overwritten.
See [observability deployment](../deployment/observability.md).
