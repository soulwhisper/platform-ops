# platform-ops

Deploy shared services and applications to an **existing Kubernetes cluster**, online or offline. Argo CD is the default delivery engine. Manual Helmfile deployment uses the same release plan and pinned charts without requiring Git or Argo CD.

Choose what the platform owns. Policy, secrets, identity, observability and testing can be managed here, supplied by the site or integrated through compatible bindings. Add application routing, data services, recovery, Multica or AI tracing as needed. Applications consume an independent model API; this project does not install Kubernetes, CNI, CSI, accelerator drivers or inference infrastructure.

| Start here | Use when |
| --- | --- |
| [Minimal](docs/deployment/minimal.md) | Existing services supply every role. With no applications selected, the plan makes no changes. |
| [Self-hosted](docs/deployment/self-hosted.md) | You operate the platform services on a supplied cluster. |
| [Enterprise](docs/deployment/enterprise.md) | You combine existing controllers, external services and selected managed components. |

[Prepare a site](docs/deployment/preparation.md) → [review the plan](docs/deployment/platform.md) → [Argo CD](docs/deployment/argocd.md) or [manual delivery](docs/deployment/manual.md). For disconnected environments, [build a private site bundle](docs/devops/bundle.md) before transferring artifacts. The public ZIP alone is not an offline installation.

[Documentation](docs/README.md) · [Enterprise alternatives](docs/design/enterprise-alternatives.md) · [Releases](https://github.com/soulwhisper/platform-ops/releases) · [MIT license](LICENSE)
