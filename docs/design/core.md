# Core infrastructure design

## Stage one: RKE2 baseline

Three schedulable servers share the Kubernetes control plane and embedded
etcd. Two members must be available for quorum. A single hypervisor remains
a shared failure domain. Ansible prepares the hosts and joins one server
at a time. RKE2 owns the cluster services; [bootstrap](../deployment/rke2.md)
stops after the API, node roles, readiness and Cilium rollout are verified.

## Stage two: component selection

The following is a proposed **Core** installation order, not a list of
services installed by `just bootstrap`. Start with `just verify`. After
exporting the kubeconfig, inspect the cluster before assigning ownership:

```sh
kubectl -n kube-system get helmcharts.helm.cattle.io
kubectl -n kube-system get deployments,daemonsets
kubectl get crd,storageclass
```

Keep embedded etcd, the control plane, Cilium and kube-proxy under RKE2.
Check for packaged CoreDNS, metrics-server, snapshot controllers and
Gateway API CRDs before adding charts. Do not give two controllers ownership
of the same release or CRDs. Ingress is disabled; the API registration
endpoint is not an application load balancer.

| Order | Proposed component | Installation decision | Acceptance check |
| --- | --- | --- | --- |
| 1 | Flux Operator and FluxInstance | Choose a reachable, read-only source: a site Git repository or a versioned OCI artifact. Supply trust and credentials outside the pack. | Flux reports the intended revision Ready and restores a deliberately changed test object. |
| 2 | Local Path Provisioner **or** NFS CSI | Use local storage for disposable, node-bound data. Choose NFS CSI for shared volumes only with an existing export. Reuse a suitable site CSI driver instead when available. | A test PVC binds, a pod writes data and a replacement pod reads it. Test cross-node access only for shared storage. |
| 3 | Gateway API CRDs, kgateway CRDs and kgateway | Reuse compatible Gateway API CRDs. Choose a site load balancer or a lab NodePort and a test DNS name before exposing applications. | A Gateway is Programmed, an HTTPRoute is Accepted and a request from outside the cluster reaches the test service. |
| 4 | cert-manager and an issuer | Start with a lab CA or an approved site issuer. Choose a trust distribution method before enabling HTTPS. | A Certificate becomes Ready and a client verifies the HTTPS hostname and chain without disabling TLS checks. |
| 5 | VictoriaMetrics, node-exporter and kube-state-metrics | Reuse an existing monitoring backend if available. Otherwise start with a single instance, a bound PVC and limited retention. | Fresh samples cover all three nodes and a query for unavailable replicas identifies a failing test workload. |

The field pack supplies RKE2, not a Flux source or a chart registry. Without
a reachable source, stop before step 1. Decide where to mirror charts and
images and which versions to promote before enabling reconciliation.

**Optional integrations:** add ExternalDNS only with a delegated zone and
scoped credentials. Add External Secrets Operator only when an approved
secret store is available; do not make Flux depend on secrets it must
first reconcile. Evaluate a registry mirror or Spegel if image pulls are a
constraint. A peer cache does not supply the first copy of an image.

**Later stages:** reserve Harbor, Keycloak, CloudNativePG, S3, OpenBao and
centralized logging for the shared platform. Evaluate LiteLLM, MLflow,
Multica, Langfuse, model jobs and accelerator scheduling after those
dependencies are available. None is required to accept Core.
