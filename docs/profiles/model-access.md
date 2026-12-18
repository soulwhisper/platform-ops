# Model API access

`applications.model-access.enabled` records a consumer decision in the plan. It has no controller, operator, container image, database or inference workload. It does not enroll callers, authorize a prompt or turn on tracing. Endpoint lifecycle, accelerators, weights, access limits, data residency and support remain with the external provider. See [AI service boundaries](../design/ai-services.md).

Use a protected model-client directory (`MODEL_SITE`, for example `/srv/private/model-client`) **separate from the deployment site**. Put only an HTTPS `baseURL` ending in `/v1` and the approved `model` ID in `MODEL_SITE/inference.yaml`. Supply the application's single bearer credential as `MODEL_SITE/inference.token` (mode `0600`) and a private `MODEL_SITE/inference-ca.crt` if needed. Keep these files out of Kubernetes values, bundles, Git and CI. The check uses this application credential, not Kubernetes or infrastructure credentials.

`just check-inference MODEL_SITE` checks only whether the authorized model list includes the selected ID. Use an immutable revision ID or independently [verify the alias mapping](../design/ai-services.md#qualify-a-provider) before qualification. Only on separate approval, `just test-inference MODEL_SITE` sends one synthetic generation request and consumes quota. Neither command is part of installation, telemetry or ordinary acceptance.

If the provider is replaced, obtain the new client scope and CA, compare the authorized model revision and response contract, test privately, change the application endpoint, then revoke the old token after the rollback window. Never silently fall back to a public service.
