# Gateway

Use [the routing contract](../design/networking.md) to attach workloads, not to configure the underlying network. The [catalog](../../kubernetes/profiles/gateway.yaml) separates the public entry from application-owned routes.

- `external`: the parent Gateway or IngressClass, VIP, certificates and DNS are site-owned. No gateway release. Supply application routing inputs only when a consumer is enabled.
- `existing`: `gateway-entry` creates a Gateway using `contracts.routing.gatewayClass` on an existing controller. Provide the Gateway API v1 resources, class, delegated `namespace`, Gateway name, HTTPS listener, domain and wildcard `tlsSecret` in that namespace. Do not select this if the site already owns the Gateway object itself.
- `managed`: `kgateway-crds`, `kgateway` and `gateway-entry`. Delegate the standard Gateway API CRDs separately with `enable: [gateway-api]` only when they are absent and the platform is the approved owner. This is not an install of a LoadBalancer implementation. The listener serves port 443 and allows routes from `servitor-apps`. Authorize the controller's cluster-scoped discovery and reviews of its own CRDs and roles separately from entry changes.

ExternalDNS is a separate managed opt-in (`external-dns`). Use the delegated domain filter and unique TXT owner with upsert-only changes. Provide RFC 2136 credentials via a Kubernetes Secret, not inline arguments. Disable competing writers for that zone before enabling it. The example staging inventory includes the operator-created Envoy data plane; validate architecture and trust for it and the controller before disconnection.

Confirm certificate SAN, Gateway `Programmed`, route `Accepted` and `ResolvedRefs`, the assigned address, TLS and backend response. For migration build a second entry with a different name and address, test with the intended SNI before switching DNS, and keep the old owner through the rollback window. Removing the profile is not a deletion request.
