# Manual Helmfile delivery

Choose this for new resources without GitOps or releases already owned by the same Helm installation. No Git server or Argo CD is required. **Do not use this path on Argo CD resources**, even during an outage. Use [temporary takeover](../runbooks/manual-takeover.md) or a planned [ownership migration](../runbooks/provider-migration.md).

Start with [the manual example](../../examples/manual/site.example.yaml) or set `delivery.engine: manual` in a [private site](platform.md). Keep provider selection explicit. The engine alone does not enable profiles. Verify the matching local chart cache and image inventory; use the [offline launcher](air-gapped.md) on a disconnected host.

## Stage a profile

For a site that explicitly selects managed policy, review the same scope throughout:

```bash
just validate "$SITE"
just plan "$SITE" policy
just render --site "$SITE" policy > "$SITE/policy.yaml"
just images --site "$SITE" policy
just preflight "$SITE" policy
```

Check the target, release namespaces, previous Helm history, chart and values changes, controller and binding dependencies, hooks and cluster-scoped resources. Verify that no other Helm release, reconciler or external owner already controls them. Review audit scope before deployment. If preflight fails, resolve the conflict or missing dependency; do not force adoption.

Only after deployment approval:

```bash
just manual "$SITE" policy
```

A positional name can also select an individual release, for example `just plan "$SITE" kyverno` on a managed policy site. Repeat the same scoped checks before changing a single release. Confirm API discovery and controller readiness before any dependent stage. Without names, `just manual "$SITE"` targets the whole selected plan; it is not a dry run.

Inspect each changed release and consumer. For this stage use `just status "$SITE" policy` for live Helm status and `just accept "$SITE" policy` for static checks. For a single release substitute its name in both commands. Omit selectors only after deploying the whole plan. An external test provider must supply equivalent evidence; [active tests](../profiles/test.md) require separate authorization.

Obtain [acceptance evidence](../design/core.md#acceptance) rather than relying on Helm exit status. Save the exact plan, values references, chart versions and release history for [rollback](../runbooks/upgrade-rollback.md). Manual changes are not continuously reconciled.
