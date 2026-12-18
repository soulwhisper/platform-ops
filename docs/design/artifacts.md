# Artifact boundaries

| Artifact | Owner and purpose |
| --- | --- |
| [Public field pack](../devops/releases.md) | Release maintainers publish versioned code, examples, schemas, pinned chart archives, dashboards, delivery definitions and image catalogs. Not a complete disconnected runtime. |
| [Private site ZIP](../devops/bundle.md) | Trusted staging assembles the approved public base, operator tools, wheels, selected profiles and required OCI content. Sign and retain the exact archive and checksums separately from the signing key. |
| Private deployment Git | Reviewed export for Argo CD, bound to a full approved commit. Distinct from a mirror of the public source, private input files and ZIP attachments. Manual Helm delivery does not need this repository. |
| Internal registry | Site operators publish verified image graphs, grant scoped pulls and establish node trust. A registry mirror is not a backup. |
| Private recovery records | Preserve manifests, site inputs, approvals, image inventory and recovery evidence under restricted access. Escrow necessary secrets independently. |

Neither ZIP should carry a real site declaration, kubeconfig, tokens, private keys, commercial media or model weights. `model-factory` and the model provider handle model artifacts independently. The optional [ops-01 host](../deployment/ops-01.md) has its own Compose image transfer, not the workload inventory.

## Build for the selected site

`images.txt` and `profiles.json` describe the public catalog. Use `just inventory "$SITE"` for the complete site mapping and review `just images --site "$SITE"` alongside the render. `just inventory "$SITE" policy` lists only that workload scope, not delivery or test tools. Include the `argocd` group for GitOps promotion and the `test` group for local acceptance; use the full inventory to stage a managed bootstrap. Account separately for controller-created workloads, injected images, initialization, hooks, plugins and custom site builds. Validate required worker architectures independently of the Linux operator architecture.

Choose `standard`, `minimal`, `full` or `selected` using the [bundle procedure](../devops/bundle.md). An extension must match its approved public base digest; never overlay unrelated versions. Preserve complete image indexes and referenced manifests and layers. Registry import alone does not change workload image names. Verify mirror routing or approved direct references and protect retained digests from garbage collection.

Authenticate the signer and expected release independently before extraction. Rehearse [disconnected operation](../deployment/air-gapped.md) without public egress or warm caches. A connected pull-through cache is not proof of offline coverage. Keep the prior release, deployment commit, artifacts and independent data recovery points available together for [rollback](../runbooks/upgrade-rollback.md).
