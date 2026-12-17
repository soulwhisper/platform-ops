# Workload network and HTTPS entry

SKS 1.6 uses Everoute EIC only on VM clusters. The CNI is immutable after
creation. EIC IPAM needs a **real routed VLAN address pool**: obtain the
VLAN ID, subnet, gateway, allocated ranges, exclusions, return routes and MTU
from the network owner. Size for peak Pods plus rollout and failure headroom.
Do not substitute an arbitrary overlay CIDR. No BGP is required or configured.
Multus is an option only on Calico VM clusters, not EIC or physical clusters.

| Example reservation | Contract |
| --- | --- |
| `172.19.162.11` | [ops-01](../deployment/ops-01.md) HTTPS services on TCP 443 |
| `172.19.162.100` | Site DNS TCP/UDP 53 and NTP UDP 123 |
| SKS API and Service range | Use the existing endpoint, port, CA and addresses supplied by SKS. Cluster DNS is distinct from upstream site DNS. |
| EIC addresses and Everoute LB VIP | Obtain separate, exclusive allocations from site IPAM. Point application DNS to the VIP, not the API or a node. |

Check DHCP exclusions and overlap with LAN, VPN, storage, Docker and Service
ranges. Agree DFW rules by source, destination and port: operator to SKS API,
clients to VIP, LB health checks and traffic to approved backends, SKS to
registry and site dependencies, and authorized applications to the model API
on HTTPS. Verify both return traffic and denial from an unrelated workload.
No access to AI management networks is needed.

## Select one entry per hostname

For Everoute 3.6 with LB Adapter 3.0, verify licensed features and the actual
served API versions. The site owns the LB, adapter, CRDs, classes and VIP.

- **Gateway API:** reference the existing Gateway and HTTPS listener by
  namespace and name from an HTTPRoute. Confirm its GatewayClass, hostname,
  allowed route namespaces and listener TLS Secret with the owner.
- **Ingress:** set `spec.ingressClassName` to the supplied class and reference
  a matching TLS Secret in the Ingress namespace. Do not rely on a default class.

Keep backend Services in the route namespace. Match the application path as
served. Do not depend on URL Rewrite, weighted canary routing or backend mTLS;
these are not supported by this baseline. Require a separate design if mandatory.
Test certificate name, chain, redirects, long-lived streams and protocol support
from the actual client network before moving DNS.
