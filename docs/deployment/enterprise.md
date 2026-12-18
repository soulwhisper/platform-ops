# Enterprise: delegate individual roles

Use [the enterprise example](../../examples/enterprise/site.example.yaml) for mixed ownership. Begin with existing Argo CD and external providers, then explicitly name the exceptions. No vendor product or network layout is implied. If all roles are supplied, [minimal](minimal.md) is sufficient.

For example, the following **fragment** delegates policy and identity to enterprise services, binds to compatible secret and monitoring controllers, and uses the packaged test tools:

```yaml
preset: enterprise
profiles:
  policy: {provider: external}
  identity: {provider: external}
  secret: {provider: existing}
  observe: {provider: existing, mode: light}
  test: {provider: managed}
```

1. Map each [candidate product](../design/enterprise-alternatives.md) to an actual [consumer contract](../design/contracts.md). Record who installs controllers, writes bindings, rotates credentials, pages on failures and restores data. Confirm the API versions, watched namespaces and selectors of existing operators.
2. Fill in the [private site](platform.md), selecting only the authorized bindings and their required values. If the site also owns the bindings, set the role to `external`. An enterprise vault is not necessarily an External Secrets controller; an enterprise dashboard service is not necessarily a Grafana Operator.
3. Compare `just plan "$SITE"` and `just render --site "$SITE"` with that handoff. Reject duplicate collectors, admission hooks, service accounts, databases or certificate owners. Review the image and tool inventory for the selected roles before [offline assembly](../devops/bundle.md).
4. Run target preflight, review the private export and promote the approved revision through [Argo CD](argocd.md). If the site delegates no GitOps scope, agree on a separate [manual](manual.md) owner instead.
5. Check data, access control, fresh telemetry and user outcomes with each provider. Retain their evidence alongside [platform acceptance](../design/core.md#acceptance). Use [provider migration](../runbooks/provider-migration.md) for an existing deployment, not an in-place switch of flags.
