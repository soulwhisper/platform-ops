# Example network

These are reservations for an isolated example, not a claim that the addresses
are free. Exclude static and advertised addresses from DHCP. Check routes, VPNs,
storage networks and future clusters before creating etcd.

| Address | Use |
| --- | --- |
| `172.19.162.0/24` | Example node LAN |
| `172.19.162.11` | ops-01: Forgejo, Zot, packages, S3, Vault and CA |
| `172.19.162.20` | Optional pre-provisioned API VIP, `api.example.internal` |
| `172.19.162.21–23` | cp-01, cp-02, cp-03 |
| `172.19.162.31–39` | General workers |
| `172.19.162.41–49`, `172.19.162.51–59` | Reserved Ascend and K100AI workers |
| `172.19.162.100` | Upstream DNS (TCP/UDP 53) and NTP (UDP 123) |
| `172.19.162.110–139` | MetalLB L2 pool, including the Gateway address |
| `10.10.0.0/16` | Pods |
| `10.110.0.0/16` | Services: Kubernetes API `.1`, CoreDNS `.10` |

Set host resolvers and time sources before provisioning. Cluster DNS is
`10.110.0.10` in `cluster.local`, not the upstream `.100` address. Direct
`*.apps.example.internal` to the reserved Gateway IP and issue a matching
certificate. Keep the internal service zone separate from ExternalDNS ownership.

Provide TCP 6443 and 9345 on the API endpoint before bootstrap. It must route to
the seed alone while other members are joining. A MetalLB Service created after
bootstrap cannot provide this dependency. Test failover independently from
Gateway failover. See [host connectivity](../deployment/hosts.md).
