# Field preparation checklist

Keep the completed checklist in private site records. For each item record the
owner, version or resource ID, date, result and evidence. Record secret
references only. A missing requirement blocks the affected capability; it does
not select an alternative automatically.

## Confirm the workload target

- [ ] Obtain the existing user-facing SKS VM cluster handoff. Independently
  match the private site `server`, context, `networking-system` namespace UID
  and `kubeVersion` to the authorized target. Confirm CA trust, least-privilege
  access, namespace ownership, quotas and available CPU, memory and storage.
  Stop on mismatch. Never discover targets by probing other clusters.
- [ ] Check the [decision catalog](../design/stage-2.md) against installed
  builds, active licenses, compatibility matrices, capacity limits, support
  contacts and renewal dates. Confirm the SKS lifecycle and recovery owner.
  Review existing operators, CRDs and webhooks for ownership conflicts.
- [ ] Confirm [network reservations](../design/networking.md): routed EIC
  VLAN pool and spare IPs, return paths, MTU, DFW rules, DNS and synchronized
  time. Obtain the Everoute VIP and either an existing Gateway with an
  authorized HTTPS listener or a named IngressClass and TLS Secret. Record
  certificate renewal ownership. No BGP or new network controller is needed.
- [ ] Obtain matching ELF RWO StorageClass and snapshot details, quotas,
  attachment limits, expansion and reclaim behavior. Identify an external
  file service if shared writes are required.

Sunmao is a standalone service. Its backend is not visible by default from the
workload cluster. Installation requires neither Sunmao credentials nor any
Sunmao connection. For applications that need inference, arrange a separate,
authorized [model API qualification](../design/stage-2.md#accelerator-acceptance).

## Stage the field release

- [ ] Prepare [ops-01](ops-01.md) or equivalent external services. The example
  uses `172.19.162.11` for HTTPS and `172.19.162.100` for DNS and NTP. Establish
  trust, scoped registry access, Vault policies and independent emergency access.
- [ ] Select the approved GitHub revision. Verify the [offline bundle](air-gapped.md)
  and publish the signed site release through [private Forgejo](ops-01-operations.md).
  Retain the prior ZIP, signer trust, checksums, private site revision, profile
  selection and restore points. Name the change and rollback approvers.
- [ ] Rehearse on a clean operator host without public egress. Verify all tools,
  charts, dependencies, dashboard assets and image digests, including hooks,
  init containers and every required platform. Confirm uncached pulls through
  the approved SKS registry path. Review rendered resources before application.
- [ ] For selected [shared services](../design/shared-services.md), confirm
  database and identity dependencies, private secrets, isolated runtime access,
  telemetry destinations, retention, notification contacts and maintenance windows.

## Prove recovery before accepting state

Agree data loss and restore time limits, retention, encryption, immutability,
backup schedules and stale-backup escalation. Use independent S3 outside both
SKS and ops-01 failure domains. Preserve access when cluster identity is down.

| Dataset | Required evidence |
| --- | --- |
| SKS infrastructure | Operator-provided recovery record for the deployed version and topology. |
| Application volumes | Restore an independent backup to a fresh PVC and compare contents. Same-array snapshots alone do not qualify. |
| PostgreSQL and identity | Restore native backup and WAL to an isolated target at the chosen time; verify a client login. |
| Releases and operations | Recover signed artifacts, private inputs and service-consistent `/opt/apps/` backups, including Forgejo, Vault and CA recovery material, without public access. |

Record recovered timestamps and elapsed time. Obtain explicit approval for
active drills. Complete [core acceptance](../design/core.md#acceptance) after
[deployment](platform.md); use the [fallback runbook](../runbooks/fallback.md)
only under a separate change decision.
