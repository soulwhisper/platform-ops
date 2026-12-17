# Cold fallback decisions

No fallback runs automatically. A purchased option is not a running replica
or a recovery guarantee. The vendor or authorized infrastructure owner performs
all infrastructure changes. This release targets only the approved user-facing
SKS workload cluster. A replacement requires a new handoff and explicit target
approval; this runbook never authorizes a second deployment target.

## Before a switch

1. Record the failure, affected clients, owner, recovery deadline and acceptable
   data loss. Obtain explicit change and rollback authorization. Confirm the
   exact version, license, support, capacity, network paths, offline assets and
   last successful drill for the chosen path. If evidence is missing, escalate
   rather than activating it.
2. Save the signed field release, private configuration, current endpoints,
   DNS TTLs, certificate references and independent recovery points. Rehearse
   with isolated traffic. Agree a rollback deadline and measurable acceptance
   limits before directing clients to a replacement.
3. For stateful moves, fence writers, complete the final copy and verify it
   before reopening writes. Never operate two writers. After new writes,
   rollback requires reconciliation or a tested reverse migration. If neither
   is possible, stop and escalate the data-loss decision; do not simply repoint.

## Vendor-managed infrastructure paths

| Trigger and alternative | Prerequisites and switch | Rollback |
| --- | --- | --- |
| EIC unsuitable for required topology → Calico | SKS 1.6 EIC is VM-only and CNI is immutable. Vendor provisions a separate supported replacement with non-overlapping ranges and equivalent isolation. Multus requires Calico on VMs. Validate Service traffic, DFW or equivalent policy, data and entry before approved migration. | Retain the original cluster and routes. Reconcile data, return clients to the old VIP and verify isolation. Never swap CNI in place. |
| Everoute LB unavailable → MetalLB and Contour | Vendor reserves a distinct L2 pool outside DHCP, confirms ARP reachability, dedicated IngressClass, TLS and DFW policy. No BGP. Test the new VIP with the actual hostname, health checks, streams and failover; switch DNS after acceptance. | Restore the original entry and DNS, verify HTTPS through Everoute and wait for TTL and connections to drain before withdrawing the alternative. |
| ELF VM RWO unsuitable → ZBS CSI | Vendor confirms supported nodes, iSCSI initiators, storage network, access controls and attachment limits. No filesystem RWX. Provision new volumes, restore data, compare contents and move consumers; never relabel existing PVCs. | Fence new writes, reconcile changes and remount retained ELF volumes with the previous configuration. |
| Zot or Forgejo image distribution unavailable → vendor registry | Vendor provides a licensed private project, CA trust and scoped access. Import all platforms from the independent archive, verify digests and uncached pulls, then approve new image paths in a signed site release. This does not replace Forgejo Releases. | Restore previous registry access and signed image references. Verify fresh pulls before revoking temporary access. |

## Standalone Sunmao service paths

The default access boundary hides the backend from user-facing SKS. The
underlying Kubernetes distribution and topology are not assumed. These are
vendor service decisions, never installation steps or infrastructure probes.
No backend kubeconfig, SSH, driver work, internal diagnostics or component
changes by application operators, even during an outage.

| Trigger and alternative | Prerequisites and switch | Rollback |
| --- | --- | --- |
| AI management service recovery → vendor-managed bundled Kubernetes option | Require vendor confirmation of a supported recovery arrangement, continuity of tenant policy and model versions, and recovery evidence. Vendor restores service behind the approved API. Resume clients only after authorized HTTPS acceptance. | Vendor restores the previous service path. Retest the last accepted API; suspend inference if unavailable. |
| Accelerator unsupported or capacity exhausted → separate vendor compute | Require documented hardware qualification, isolation, entitlement and spare capacity. Vendor selects the supported standalone or separate compute environment. Repeat [hardware and API acceptance](../design/stage-2.md#accelerator-acceptance) before approving traffic. | Vendor returns service to the last qualified capacity. Verify model identity, quality and latency or hold requests. |
| Model unavailable → approved private model endpoint | Require equivalent data policy, model contract, quota and trust. Vendor changes routing behind the authorized API; test with non-sensitive fixtures. No automatic public route. | Restore the previous approved model mapping and repeat the same API checks. |

## Application alternatives and closure

If enterprise identity is unavailable, use tested emergency access. Switch to
an approved Authentik deployment only after verifying account mapping, roles,
redirects and recovery; restore the original issuer and revoke temporary
sessions on return. If external telemetry cannot meet retention requirements,
size and validate [local observability](../deployment/observability.md) before
redirecting collection. Restore the original destination and verify freshness
without duplicate collection on return.

Abort on failed isolation, integrity, authentication or agreed service limits.
Repeat the affected [acceptance checks](../design/core.md#acceptance), preserve
sanitized results and record timestamps, data age and the active configuration.
Retire old resources only after the rollback window and explicit approval.
