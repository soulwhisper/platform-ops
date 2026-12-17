# Stage 2: application plan

These are candidates for evaluation, **not** shipped charts or supported hardware
claims. Keep the single-cluster baseline usable without accelerator hardware.

| Namespace | Proposed additions | Decision gate |
| --- | --- | --- |
| `kube-system` | Node Feature Discovery | Confirm stable labels on each node type. Keep Reloader from core. |
| `networking-system` | agentgateway and its CRDs | Optional protocol gateway; avoid overlapping kgateway routes. |
| `security-system` | External Secrets, Kyverno | Connect to external Vault without making cluster bootstrap depend on it. Test admission in audit mode first. |
| `database-system` | pgvector, Dragonfly operator and service, ClickHouse operator and database | Prefer external services. Test queue compatibility and database restore before enabling Langfuse. |
| `monitoring-system` | Langfuse, OpenTelemetry Collector, VictoriaTraces, AI dashboards and alerts, accelerator and inference scrape configurations | Use approved S3, PostgreSQL, ClickHouse and a compatible Redis endpoint. Disable prompt capture unless retention is approved. |
| `accelerator-system` | Ascend device plugin and NPU exporter; K100AI device plugin and exporter; optional NVIDIA device plugin and DCGM exporter | Validate vendor release, resource names, allocation and metric accuracy on real hardware. |
| `scheduling-system` | Kueue first; Volcano as an alternative | Test queue admission, fair sharing and preemption. Do not enable competing schedulers by default. |
| `inference-system` | vLLM Ascend or MindIE, vLLM, optional SGLang, embedding and reranker examples, endpoint resources | Verify authenticated requests, latency, resource limits and upgrade rollback. |

PriorityClasses are cluster-scoped. Apply ResourceQuotas and LimitRanges to actual
workload namespaces. Keep drivers, firmware and container runtimes site-owned;
initial Ascend scope is standalone Ubuntu 22.04 servers, not Fusion or SuperNode.

Do not add in-cluster model or artifact buckets, model engineering jobs, MLflow,
LiteLLM, Qdrant, KRR, MCP infrastructure or further collaboration apps. Existing
Multica remains an optional Stage 1 example.
