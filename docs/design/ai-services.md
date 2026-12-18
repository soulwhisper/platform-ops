# Model access and AI telemetry

Applications use an authorized HTTPS API. The provider runs model serving, compute, drivers, scheduling and its management plane. `model-factory` independently prepares model artifacts; neither its repository nor model weights belong in a platform release. There is no need to discover the provider's cluster, obtain its kubeconfig, inspect hosts or connect to internal databases.

`applications.model-access.enabled` identifies an application requirement, **not** an inference installation. An unavailable model endpoint blocks acceptance of that consumer, not unrelated platform work. [AI observability](../profiles/ai-observe.md) is separate and optional. It is not a gateway, a prerequisite for model calls or permission to record content.

## Qualify a provider

Agree on the exact model revision, tenant and authorization scope, quotas, API dialect, context and streaming limits, retention policy, error behavior and availability objectives. Verify DNS, TLS and access from the intended client path. Do not silently forward requests to another provider or public endpoint.

Use the provider's immutable revision ID as `model`. If only a mutable alias is available, require dated provider evidence mapping that alias to the approved revision for this endpoint and tenant at qualification time. Neither probe verifies the mapping. Withhold acceptance if the mapping is unknown or differs, and requalify after any remapping.

For the supplied OpenAI-compatible checks, use a protected directory **separate from the deployment site**. Put only the following fields in `inference.yaml`, substituting the approved values:

```yaml
baseURL: https://models.example.internal/v1
model: approved-model-revision-2026-01-15
```

Provide one scoped token in `inference.token` (mode `0600`) and, if needed, verified public CA certificates in `inference-ca.crt`. No kubeconfig is required.

- `just check-inference /srv/private/model-client` makes an authenticated `GET /models` and checks that the configured ID is visible.
- **Only with explicit authorization**, `just test-inference /srv/private/model-client` sends one synthetic, non-streaming `POST /chat/completions`. It consumes quota and checks for a nonempty assistant response. Neither probe retries nor follows redirects.

These checks do not certify output quality, isolation, throughput, streaming or hardware placement. Qualify those separately with approved nonsensitive fixtures and agreed limits. If hardware matters, require provider evidence linking the endpoint and test period to the exact supported server, accelerator, software and model combination. Retain sanitized results and request references, not prompts, replies or credentials. Requalify after material changes; revert to the last accepted mapping or suspend the affected feature on failure.
