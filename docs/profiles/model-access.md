# Model API access

`applications.model-access.enabled` records a consumer decision in the plan. It has no controller, operator, container image, database or inference workload. It does not enroll callers, authorize a prompt or turn on tracing. Endpoint lifecycle, accelerators, weights, access limits, data residency and support remain with the external provider. See [AI service boundaries](../design/ai-services.md).

Use a private `SITE/inference.yaml` with only an HTTPS `baseURL` ending in `/v1` and `model`. Supply the application's single bearer credential as `SITE/inference.token` (mode `0600`) and a private `SITE/inference-ca.crt` if needed. Keep these files out of Kubernetes values, bundles, Git and CI. The check uses this application credential, not Kubernetes or infrastructure credentials.

`just check-inference SITE` checks the selected model through the authorized model list. Only on separate approval, `just test-inference SITE` sends one synthetic generation request and consumes quota. Neither command is part of installation, telemetry or ordinary acceptance. If the provider is replaced, obtain the new client scope and CA, compare the authorized model ID and response contract, test privately, change the application endpoint, then revoke the old token after the rollback window. Never silently fall back to a public service.
