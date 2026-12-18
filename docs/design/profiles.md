# Profiles, providers and presets

A **profile** groups a capability. A **release** is an individually selectable unit in its catalog. A **provider** says who implements that capability. The delivery engine chooses how approved releases reach Kubernetes, not which services you need.

| Provider | Project responsibility | Site responsibility |
| --- | --- | --- |
| `managed` | Install the selected implementation and its applicable bindings | Authorize lifecycle, privileges, capacity, credentials and recovery |
| `existing` | Supply only supported binding releases for compatible controllers | Operate those controllers, serve their APIs and accept the bindings |
| `external` | No releases for the role; consume the agreed interface | Provide the complete capability, including consumer-ready configuration |

Not every role has bindings. An existing controller does not give this project permission to upgrade it. `test` represents tools and cases, not a resident testing controller. Argo CD ownership is configured separately under `delivery.argocd.provider` (`existing` or `managed`).

## Select a baseline

- [Minimal](../deployment/minimal.md) starts with external roles and existing Argo CD. No applications means no application deployment. An empty plan is `NO_CHANGES`, never a cleanup request.
- [Self-hosted](../deployment/self-hosted.md) starts with managed Argo CD, `policy`, `secret`, `identity`, `observe`, `test`, `gateway`, `database` and `recovery`. Applications and AI tracing remain opt-in.
- [Enterprise](../deployment/enterprise.md) starts with external roles and existing Argo CD; explicitly override the roles the site delegates. There is no automatic vendor detection.

## Pick only what is needed

| Layer | Roles and responsibility |
| --- | --- |
| Foundation | [Policy](../profiles/policy.md) admission and tenant controls; [secret](../profiles/secret.md) injection, certificates and trust; [identity](../profiles/identity.md) application sign-in; [observe](../profiles/observe.md) service signals; [test](../profiles/test.md) portable validation |
| Shared services | [Gateway](networking.md) application entry; [database](../profiles/database.md) selected data services; [recovery](../profiles/recovery.md) backup bindings; [ai-observe](../profiles/ai-observe.md) optional Langfuse |
| Applications | [Collaboration](../deployment/platform.md#collaboration) deploys Multica when selected. [Model access](ai-services.md) consumes an API, not a local inference stack. |

The release catalog lives in `kubernetes/profiles/`. A site's `profiles` map overrides providers; each entry needs a `provider`. `enable` opts into optional releases within the applicable scope. A controller, its configuration and the application using it may be separate releases. For example, deploying an application route does not imply installing a Gateway controller.

Review `just plan "$SITE"` before narrowing to profile or release names. A selector is not a way to bypass dependencies, add an external implementation or adopt an existing object. Supply missing interfaces or stage the required owners first. Replacing an implementation requires [controlled migration](../runbooks/provider-migration.md), not just changing YAML.
