# Network and application entry

The site provides Pod and Service connectivity, address allocation, DNS, synchronized time, policy enforcement and any load balancer or public entry. Obtain the actual ranges, MTU, return routes, rollout headroom and health-check sources. Check overlap with LAN, VPN, storage and host bridges. Do not assume a particular CNI, VLAN, BGP configuration or controller namespace.

## Approve flows by source

| Source | Destinations and purpose |
| --- | --- |
| Operator host | Approved Kubernetes API and, for GitOps, Argo CD API and private Git. Connected staging alone needs upstream artifact access. |
| Argo CD | Repo server to private Git; application controller to the authorized Kubernetes API. Establish DNS, trust and repository access before sync. |
| Worker runtimes | Internal registry, including authentication and redirected blob hosts; verify pulls without a warm cache. |
| Clients and load balancer | Clients to application HTTPS, health checks and forwarding to approved Services/backends. Do not publish the Kubernetes API as an application VIP. |
| Selected workloads | Cluster DNS, authorized identity, secret, database, object, telemetry and model endpoints on their negotiated ports. No inference management access. |

Use named sources and destinations, not blanket egress. Include webhook reachability from the API server and return traffic. Obtain both positive connectivity evidence and evidence that unrelated tenants cannot use the path.

## Decide who owns the Gateway

The [gateway catalog](../../kubernetes/profiles/gateway.yaml) separates the kgateway controller and its CRDs from the `gateway-entry` binding. Review the actual rendered Gateway, class, listener and certificate reference before letting a managed or existing controller reconcile it. Select the optional `gateway-api` release only if the site delegates the upstream APIs too. Include the data-plane image in disconnected inventory. If a site owner already supplies the Gateway or Ingress, use `gateway.provider: external` under `profiles` and keep only the application route. Do not create another parent with the same address.

## One entry per hostname

`contracts.routing` describes what the application can attach to. It is distinct from choosing a `gateway` provider. Reusing a site's entry does not mean installing its controller. Conversely, installing a controller alone does not allocate a working VIP, certificate or listener.

- **Gateway API** (`mode: gateway`): set the parent `namespace`, `gateway`, `listener` and `domain`. Confirm the served API, GatewayClass, allowed route namespaces, hostname coverage and listener certificate with its owner. Verify Gateway `Programmed` and HTTPRoute `Accepted` and `ResolvedRefs` on the intended parent.
- **Ingress** (`mode: ingress`): use the approved `ingressClass`, application-namespace `tlsSecret` and provider-required annotations. If the adapter needs a named entry Service, confirm its namespace, type and annotation with the owner. Verify the assigned address and TLS Secret before cutover.

Keep backends in the route namespace. Align the external application URL, callback origins, certificate SANs, DNS record and route hostname. Verify the host header and SNI against the new address **before** changing DNS. Test redirects, paths, streaming, timeouts and any required rewrite, weighting or backend TLS behavior; support differs by controller. Delegate a DNS zone and unique ownership identifier before enabling DNS automation. Static records require none.

Retain the old entry, certificate and DNS values through TTL expiry and connection drain. See [fallback decisions](../runbooks/fallback.md) for failed cutovers.
