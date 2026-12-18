# Minimal: bring existing capabilities

Use [the minimal example](../../examples/minimal/site.example.yaml) when the site provides every replaceable role. The default delivery engine is Argo CD with an **existing** instance. It does not bootstrap a controller. To use no GitOps service, explicitly choose [manual](manual.md).

1. Prepare a private `SITE` using the [common steps](platform.md). Replace target pins and remove illustration-only inputs. Leave applications disabled and set no managed or existing role overrides.
2. Run `just validate "$SITE"` and `just plan "$SITE"`. Expect `NO_CHANGES`. Do not create an empty Application or attempt a cleanup. An empty plan says nothing about the availability of external services.
3. To deliver only [Multica](platform.md#collaboration), enable `applications.collaboration`, add its `values.multica` and supply the required database Secret, upload storage, route and login arrangements. Do not enable a second database, identity service, policy engine or collector to satisfy an existing endpoint.
4. Review `just plan "$SITE" collaboration` and `just render --site "$SITE" collaboration`. Expect only approved application resources and bindings, not foundation controllers. If only [model access](../design/ai-services.md) is needed, use the authorized client checks rather than installing an inference engine.
5. For a nonempty plan, verify the [site inventory](../design/artifacts.md), preflight the same scope and follow the selected delivery procedure. If an expected controller is absent, stop and resolve ownership with the site team.

With external testing, obtain evidence from the site's pipeline. Integrity, cluster identity, dependency and ownership checks still apply. See [acceptance](../design/core.md#acceptance).
