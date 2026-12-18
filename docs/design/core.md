# Common acceptance criteria

There is no mandatory `core` installation. These checks apply to both delivery engines and to external providers. Scope them to what the site actually consumes. Record target, revision, capability, owner, timestamp, expected result, observed result and a protected evidence reference. Do not attach raw secrets, unredacted manifests or user data.

## Acceptance

| Gate | Evidence to collect |
| --- | --- |
| Identity and ownership | The approved workload API, context, namespace UID and version match. Each selected object has one writer. Compare with the pre-change inventory and reject unapproved additions, changes or removals affecting controllers, CRDs, admission webhooks (`MutatingWebhookConfiguration` and `ValidatingWebhookConfiguration`), privileged grants or ownership. Unrelated site-owned resources stay under their existing owners. An empty plan creates and deletes nothing. |
| Delivery | The deployed revision and images match the approved plan. Check sync and health or Helm release status, rollout readiness and unresolved events. For disconnected operation prove fresh pulls and startup without public egress on each eligible architecture. |
| Entry and isolation | Correct DNS, certificate chain, route conditions, HTTPS response and expected denial from an unrelated tenant. Check [network details](networking.md). |
| Access | A permitted identity can use the intended function, an unauthorized one cannot, scoped credentials rotate successfully and independent emergency access works. |
| Application | Validate a real user path, not just a ready Pod. For collaboration include sign-in, an isolated task and permitted attachment retrieval. For model use, qualify the [API separately](ai-services.md). |
| Data | Check storage attachment, remount, expansion and snapshots where promised. Restore an independent copy to a fresh destination and compare application contents, data age and elapsed time with the agreed limits. |
| Telemetry | Check a fresh signal at the destination, correct labels, no duplicate delivery and evidence of notification and resolution. |

Use [deployment status and acceptance](../deployment/platform.md) as inputs, not a substitute for these outcomes. In production prefer existing read-only evidence. Test writes, new pulls, synthetic requests, restores and failure injection require separate authorization and isolation. An external test pipeline must supply equivalent results. Mark missing evidence **unverified** and distinguish failed, skipped and inapplicable checks. Stop on an unmet required gate; use the [fallback decision guide](../runbooks/fallback.md).
