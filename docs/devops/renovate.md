# Renovate is for upstream testing only

**Do not enable Renovate on internal infrastructure repositories.** Exclude
Forgejo mirrors and production configuration repositories from bot discovery.
Copying a GitHub checkout does not make its automation suitable for deployment.

The public `.github/renovate.json5` configuration proposes changes for lab
validation. No automated merge, promotion or deployment is intended. Review
RKE2 version and checksum pairs together. Recompute chart archive hashes from
trusted release assets: an OCI manifest digest is not a tarball checksum.
Refresh corresponding offline tool, image and package locks and test a fresh
install before approving a release. HTTP chart sources and local dashboard
sources require explicit review.

Promote a reviewed revision, not a moving branch. Build and verify the
[site ZIP](bundle.md), rehearse with egress blocked, then publish the approved
artifact to Forgejo Releases. Keep the previous bundle, matching credentials,
snapshots and site revision. Rolling back data or Kubernetes itself requires a
tested recovery plan; changing a tag is not a database rollback.
