# Site handoff checklist

Prepare this private handoff before [deployment](platform.md) and complete the GitOps revision check after export, before promotion. For each selected capability record the owner, version or resource identifier, date, acceptance limits and evidence. Store credential references only. A missing prerequisite blocks its consumer; it does not select a substitute.

## Target and permissions

- [ ] Obtain a scoped, single-context kubeconfig for the existing **workload** cluster. Independently confirm the HTTPS API origin, context, pre-existing identity namespace and UID, numeric Kubernetes patch version and eligible worker architectures. Check CA trust and kubectl client/server skew. A rebuilt cluster or identity namespace requires new approval.
- [ ] Confirm namespaces, resource quotas, scheduling capacity, failure domains, supported APIs, existing controllers and ownership of CRDs, classes, webhooks and Helm or Argo CD objects. Approve reads separately from writes. Do not assume cluster-admin privileges.
- [ ] Choose [providers](../design/profiles.md) and a delivery engine. For GitOps, agree the Argo CD owner, scope, private repository, CA chain, credentials, recovery access and approval process. For manual deployment, establish that no reconciler owns the same resources.

## Required interfaces only

- [ ] Verify [network flows](../design/networking.md), DNS, time, TLS, internal registry trust and uncached pulls. Confirm each published hostname, listener or Ingress class and certificate owner. [ops-01](ops-01.md) is one optional standalone example, not a required host.
- [ ] Confirm [service contracts](../design/contracts.md): account and Secret keys, issuer and redirect compatibility, database extensions, storage class, topology, quotas, snapshot support, independent object storage and telemetry ownership as applicable.
- [ ] Confirm application access controls, isolated task runtime, approved egress and backup scope. Qualify [model access](../design/ai-services.md) separately only for consumers that need it. No model credential is required to bootstrap Kubernetes services.

## Release and recovery

- [ ] Record the approved public release, private site revision, operator tools, controller CPU architecture and workload image platforms. For [disconnected delivery](air-gapped.md), authenticate the signed site ZIP and rehearse without external network access or preloaded images.
- [ ] **GitOps only, before each promotion:** have the private repository reviewer verify the final commit's selected release manifests against the [reviewed export](argocd.md#publish-and-promote). Record its approved full lowercase 40-hex commit SHA with the matching site inputs and set `delivery.argocd.revision` in the private site file, outside the export. Do not use a branch, tag or public release SHA.
- [ ] For a nonempty Argo CD install, [stage the trusted snapshot](argocd.md#publish-and-promote) at `$SITE/approved.git`: a private, read-only bare clone containing the approved commit and its objects, with no credentials or on-demand fetches. Preflight, status and manual delivery do not need it.
- [ ] Retain previous artifacts, approved manifests, repository history, trust roots and recovery credentials outside the workload failure domain. Confirm independent access when normal SSO is unavailable.
- [ ] Agree on data loss, restore deadlines, retention and escalation. Obtain infrastructure recovery evidence; restore representative files, database transactions and credentials into isolation under separate authorization. See [data services](../design/data-services.md).
- [ ] Name change and rollback approvers, the maintenance window and stop conditions. Review [acceptance](../design/core.md#acceptance) before any write. A successful preflight is not deployment approval.
