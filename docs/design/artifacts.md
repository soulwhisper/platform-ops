# Artifact ownership

| Source | Consumer and contract |
| --- | --- |
| GitHub release | Connected staging verifies the approved version and provenance before building the [site bundle](../devops/bundle.md). Public inputs are not a complete offline installation. |
| Private Forgejo Releases | Field operators retrieve the unchanged site ZIP, checksums and detached signature. Verify against an independently provisioned signer before extraction. |
| Forgejo Container Registry | Internal application images by repository and approved digest. Replicate separately from Git and release attachments. |
| Zot | Imported upstream OCI images for SKS. Pull-through is a connected staging convenience only. |
| `packages.example.internal` | External host operators verify signed APT metadata and compare standalone package hashes against independently approved checksums. |
| Hangar | One-shot OCI transfer, not a registry or catalog. Test model media types, large layers and end-to-end digest preservation before transferring models. |
| Site and vendor custodians | Model artifacts, licenses and restricted vendor software stay outside the public pack. Model preparation belongs to `model-factory`; applications consume the model API. |

Record the site revision, selected profiles, image paths, architectures and
digests for each release. Preserve complete manifest indexes and layers,
including hook and init images; exclude retained releases from garbage
collection. Have SKS operators establish registry trust and verify uncached
pulls with public egress blocked. Do not ship private keys, kubeconfigs or
access tokens in either ZIP.

Protect Forgejo data and database together. Keep independent recovery copies
of release archives, registry content, CA and Vault state outside both SKS
and [ops-01](../deployment/ops-01-operations.md). Test recovery without
in-cluster authentication or public network access.
