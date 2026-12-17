# Artifact ownership

| Source | Consumer | Contract |
| --- | --- | --- |
| Zot | RKE2 containerd | Public image mirror during connected staging; explicitly imported local registry when isolated |
| Forgejo Container Registry | Internal workloads | Site-built images by repository and approved digest |
| Forgejo Releases | Operators | Versioned, approved site ZIP; not a container image endpoint |
| HTTP package mirror | Deployment controller or nodes | Binary archives verified against the pinned SHA-256 |
| Hangar | Transfer operators | Move or archive compatible OCI images between registries |
| Site model store | Inference workers | Approved weights and datasets outside cluster and release ownership |

A pull-through cache miss still needs its upstream. Populate every manifest,
architecture and layer before disconnection, protect required artifacts from
retention jobs, then test from empty node caches with public egress denied.
Registry rewrites must match the destination paths used during import. Trust
private CAs on the controller and hosts *before* requesting any images.

Hangar is a transfer tool, not a model catalog. Test the exact model media types,
large layers and digest preservation before using it for OCI-packaged models.
Use the site's native distribution path for raw weights. The public release does
not grant redistribution rights for vendor drivers, datasets or models.

Keep a separate recovery copy of the registry, release archives, Forgejo database,
CA and Vault state. An S3 endpoint on the same host is not independent protection.
