# Deploy with Argo CD

Argo CD is the default **delivery engine**, not a mandatory installation. `minimal` and `enterprise` reuse a compatible local instance. `self-hosted` can bootstrap one. The public release is not the reconciliation repository. A private Git service inside the site's trust boundary holds only the rendered workload manifests. No Application manages Argo CD itself.

## Prerequisites and authority

- Verify the release, chart cache, architecture coverage and, for a disconnected site, the signed offline pack. Mirror the exact selected images and configure node pull trust **before** bootstrap. Keep the original references resolvable without public fallback. An existing instance does not need managed control-plane images. The controller and repo-server still need the local Kubernetes API and private Git respectively; the operator needs the Argo CD HTTPS/gRPC endpoint, the pinned CLI and the system `diff` utility.
- Use an absolute private site directory with `site.yaml` and `kubeconfig`. Verify the server, context, identity namespace UID and approved Kubernetes version against an independent record. Pre-create all planned workload namespaces, including secondary RBAC targets. Workloads may not target the control-plane namespace. Only bootstrap can create its own namespace.
- Separate the bootstrap administrator, Kubernetes registration identity, Git reviewer and Argo CD sync account. Restrict changes to the site file, approved revision, AppProjects and Applications as production write access. A sync-only token is **not** a boundary against an administrator who can change an Application's source or RBAC. Serialize promotions to a site and keep the sync credential restricted to the approved runner.

The `delivery` portion of a private site looks like this before the first export:

```yaml
delivery:
  engine: argocd
  argocd:
    provider: existing
    namespace: argocd
    project: platform
    repository: https://git.example.internal/platform/site.git
    server: https://argocd.example.internal
    ha: false
```

Replace example endpoints with real HTTPS origins and a credential-free repository URL. `project` is an exclusive name prefix, not the built-in `default` project. Use a different prefix for each ownership domain. Do not put a branch name, tag, token, kubeconfig or registry password in these fields.

## Choose one control-plane owner

**Existing:** do not run bootstrap. Coordinate the following requirements with the instance owner. An incompatible or missing instance fails preflight; it never triggers installation or a fallback to Helmfile.

**Managed:** set `provider: managed` and, for a suitably sized site, `ha: true`. After approving the target and the independent recovery path, run:

```sh
just bootstrap-argocd "$SITE"
```

This is an explicit Helm install/upgrade of the `argocd` release. The [chart lock](../../kubernetes/locks/argocd.yaml) covers the entire community [argo-cd chart](https://github.com/argoproj/argo-helm/releases/tag/argo-cd-10.20.12), including the Argo CD CRDs and bundled Redis HA dependency. It does not fetch chart dependencies at the site. The same Helm owner upgrades the CRDs; they are retained on chart uninstall. Do not bootstrap over another instance or separately import these CRDs into Git.

[Standard values](../../bootstrap/argocd/values.yaml) run the API/UI as ClusterIP, the application controller with metrics, repo-server and standalone Redis. Dex and notifications are disabled; the ApplicationSet Deployment has zero replicas. [HA values](../../bootstrap/argocd/values-ha.yaml) add replicated API and repo servers, disruption budgets, Redis/Sentinel and HAProxy with hard anti-affinity. Provide at least three schedulable hosts, spare capacity during drains and tested failure domains. A single controller reconciles this cluster; increasing controller replicas shards *clusters*, not this cluster's Applications. Rehearse loss and rescheduling of a controller, API replica and Redis member before accepting HA. Replication is not a backup.

### Kubernetes access

Bootstrap needs authority to install the chart, its namespace, CRDs and namespace RBAC. It deliberately does **not** bind the chart's default unrestricted controller ClusterRole. Installing the chart is not a grant to deploy workloads. Before promotion the site administrator must:

1. Review the plan and exported kinds, names and namespaces. Grant the `argocd-application-controller` ServiceAccount in the control-plane namespace read/watch access to the approved kinds and their health dependencies, and create/patch/update rights only for the selected workload resources. Grant delete only where an approved hook's lifecycle needs it. The API server does not need blanket patch/delete access to application workloads.
2. For namespace-scoped access configure the [local cluster registration](https://argo-cd.readthedocs.io/en/stable/operator-manual/declarative-setup/#clusters) in the Argo CD namespace: `server: https://kubernetes.default.svc`, `name: in-cluster`, `namespaces` set to the comma-separated approved namespace list, `config: '{}'` for the in-cluster service account. Set `clusterResources: 'true'` only for approved cluster resources. Bind Roles in each listed namespace. Do not register a second endpoint, proxy, global bearer token or a remote cluster under this identity. Without a namespace list, cluster-wide list/watch may be required; a RoleBinding alone cannot authorize a cluster-wide list.
3. Review CRDs, webhook configurations, ClusterRoles and bindings by name separately. The controller must be able to grant any permissions in a Role it creates; never work around an escalation denial by binding `cluster-admin`. Use a separately approved installation and select `existing` or `external` for a role when this delegation is unacceptable. Keep Secret access local; do not grant cross-namespace Secret reads for convenience. `resource.respectRBAC: strict` requires the controller to perform self-access reviews. A restricted cache cannot replace the deployment ownership check.
4. Give the site registration identity the planner's read access, `get` on `argocd-cm`, and `get`, `create`, `patch` on Applications and AppProjects in the Argo namespace. Use site admission policy to limit its writes to the reserved names and local destination. No delete, ownership transfer or override is part of promotion.

For example, an identity blueprint supplied solely as a ConfigMap needs this workload grant, not an all-resources ClusterRole. An administrator reviews and installs grants separately from the workloads they authorize. Adapt the namespace and subject to the actual site:

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata: {name: platform-blueprints, namespace: security-system}
rules:
  - apiGroups: ['']
    resources: [configmaps]
    verbs: [get, list, watch, create, patch, update]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata: {name: platform-blueprints, namespace: security-system}
roleRef: {apiGroup: rbac.authorization.k8s.io, kind: Role, name: platform-blueprints}
subjects:
  - {kind: ServiceAccount, name: argocd-application-controller, namespace: argocd}
```

## Configure trust and promotion rights

Use the qualified 3.6 CLI/server line (managed pin `v3.6.6`) and matching Argo CRDs, including support for cluster allowlist entries by name. The instance must run in the verified workload cluster. Expose the service through a site-approved private TLS endpoint supporting gRPC; provide `argocd-server-tls` or validated TLS termination. Install the CA for the CLI at `SITE/argocd-ca.crt` if not trusted by the host. Do not disable TLS validation.

Configure the private Git host's CA in `argocd-tls-certs-cm` and a read-only [repository credential](https://argo-cd.readthedocs.io/en/stable/operator-manual/declarative-setup/#repositories) scoped to the exact site repository. Provision these in the Argo namespace out of band. Git write access belongs only to the private publication/review workflow, never to the controller or deployment runner. Avoid repository credential templates that authorize unrelated paths. Do not place credential Secrets in the exported tree.

Set these explicit string values in `argocd-cm` (managed defaults already do this):

```yaml
data:
  application.resourceTrackingMethod: annotation
  application.sync.requireOverridePrivilegeForRevisionSync: 'true'
  server.rbac.rollback.enforce.enable: 'true'
```

The managed `platform-delivery` account is API-key only. For an existing installation, grant `projects, get` and `applications, get` plus `applications, sync` only for the reserved projects and applications. Deny `override` and `rollback`; do not grant create, update, delete, action, logs, exec or admin rights. Do not use a permissive default role. For example, the complete allow set for a single collaboration release, plus explicit revision denials, is:

```text
p, role:platform-delivery, projects, get, platform-applications-multica, allow
p, role:platform-delivery, applications, get, platform-applications-multica/platform-multica, allow
p, role:platform-delivery, applications, sync, platform-applications-multica/platform-multica, allow
p, role:platform-delivery, applications, override, platform-applications-multica/platform-multica, deny
p, role:platform-delivery, applications, rollback, platform-applications-multica/platform-multica, deny
g, platform-delivery, role:platform-delivery
```

Issue a short-lived token using the approved administrator session, not the install runner's ambient CLI configuration. For example, in the authenticated operator shell on the verified instance:

```sh
umask 077
argocd account generate-token --account platform-delivery --expires-in 1h > "$SITE/argocd.token"
chmod 600 "$SITE/argocd.token"
```

Protect this regular file and rotate/revoke it after the change. For first managed access use the chart's local admin through the independent Kubernetes recovery channel, rotate the initial password and retire the initial password Secret. Configure [direct OIDC](https://argo-cd.readthedocs.io/en/stable/operator-manual/user-management/#existing-oidc-provider) with a Secret reference after the issuer and callback are verified. Map human groups separately, test emergency access and then disable local admin. Keep the emergency channel independent of managed identity, DNS and Git. Recheck site-managed trust, OIDC, backup and access settings after each bootstrap upgrade.

## Publish and promote

```sh
just validate "$SITE"
just plan "$SITE"
just export "$SITE" "$EXPORT"
```

`EXPORT` must be a new directory outside the public checkout. Review `releases/NAME/resources.yaml` for each release, including hooks, generated permissions, images and explicit namespaces. Copy the selected release directories into the **root** of the private worktree, preserving unselected directories. Commit via a protected private review process. Review the final merge commit, not just a branch tip. Record its full lowercase 40-hex SHA in the private `delivery.argocd.revision`, outside that commit. No Application containing its own commit ID is committed. Protect both the approved SHA and matching site inputs. A SHA pins content; it is not evidence of who approved it.

Before `install`, supply a private, read-only bare **Git snapshot** at `SITE/approved.git`. The deployment host needs the system `git` executable but no repository credentials or network access to Git. A reviewer can create the snapshot from the trusted private checkout on the review host:

```sh
set -eu
umask 077
git clone --bare --no-local "$REVIEWED_CHECKOUT" "$HANDOFF/approved.git"
git --git-dir="$HANDOFF/approved.git" remote remove origin
git --git-dir="$HANDOFF/approved.git" fsck --strict
test "$(git --git-dir="$HANDOFF/approved.git" cat-file -t "$APPROVED_SHA")" = commit
chmod -R a-w "$HANDOFF/approved.git"
```

Transfer the credential-free snapshot as protected **private** review evidence, outside the public and site ZIPs. Preserve permissions and verify integrity and origin independently. `install` rejects write bits on any file or directory, symbolic or hard links, special files, shared Git directories and object alternates. Keep the parent directory protected against replacement throughout promotion. Do not use untrusted Git configurations, partial clones or replacement objects. Preserve the old snapshot separately for rollback.

The selected `releases/NAME/` trees must each contain exactly the exported `resources.yaml` as a regular non-executable file. Keep LF line endings, use the same packaged renderer and disable clean filters or other transformations. Other releases may coexist in the repository.

```sh
just preflight "$SITE"
just install "$SITE"
just status "$SITE"
just accept "$SITE"
```

Use the same optional profile or release names after `SITE` on `preflight` and `install`, and after `EXPORT` on `export`, to stage a subset. Review the plan again after any change. Invoking `install` authorizes the complete selected sequence; it does not pause for a second interactive approval. Retain the diff output privately. Empty plans create no projects or applications and never clean up existing ones.

- Each release gets its own `PREFIX-RELEASE` Application and `PREFIX-CATEGORY-RELEASE` AppProject. Categories are `operators` for cluster-scoped grants, `configuration` for namespaced bindings, `services` for remaining services, and `applications` for workloads such as collaboration. Application projects reject cluster resources. Projects allow only the approved Git URL, local API, explicit destination namespaces and rendered group/kinds; cluster grants also pin each resource name. No subset widens another project's permissions.
- Before any registration, `install` compares **every** selected export's file mode, path and Git blob ID with the pinned commit in the local snapshot. Any mismatch stops the whole selection without creating or updating projects or applications. Registration then uses the verified Kubernetes API. The runner compares the Argo API's Application UID and spec with registration and independently compares repo-server's rendered objects at that same SHA with the reviewed export, including duplicates and hooks. It shows `app diff`, verifies the project and Application again, calls `app sync` for that SHA and waits for `Synced`, `Healthy` and a successful operation at that revision. Each dependency must complete before the next release. Failures after registration stop the sequence; inspect the registered objects and previous healthy releases rather than assuming rollback.
- Automated sync, self-heal, pruning and cascading finalizers are not enabled. `FailOnSharedResource=true`, annotation tracking, `Prune=false` and `Delete=false` protect workload ownership and retirement. CRDs and oversized resources use server-side apply; review field ownership first. Repeated install/upgrade hook pairs become PreSync or PostSync hooks with their weight and cleanup policy. Ephemeral hook resources can be deleted by that policy. Helm tests, delete and rollback operations are not deployment instructions. One-shot migrations require a separate reviewed upgrade procedure.

`status` reports observed state; it is not acceptance. Git removal, disabling a profile and changing providers are not deletion approvals. See [Argo CD recovery](../runbooks/argocd-recovery.md) for interrupted promotions, rollback and takeover.
