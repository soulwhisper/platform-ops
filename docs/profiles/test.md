# Test profile

The [catalog](../../kubernetes/profiles/test.yaml) describes controller-side tests, not Helm releases or a resident testing service. The same checks consume manifests intended for Argo CD or manual deployment. The profile does not grant cluster access.

- **External:** use the site's assurance system. No optional test tools or workloads are required. Artifact integrity, site schema validation, target identity, dependency and ownership checks still apply.
- **Existing:** supply compatible tools on the controller's `PATH` and run the supplied cases.
- **Managed:** include the `test` tool profile in the offline collection. The Linux controller gets Kubeconform, Kyverno CLI, vmalert-tool and Chainsaw. It does not install a cluster test runner.

## Static checks

Use a prepared controller with Python, PyYAML and the selected tools. On a connected Linux amd64 or arm64 workstation, `mise run test-tools` installs the optional executables in `.cache/test-tools`. For CI with Python and PyYAML already installed, the direct equivalent is `python3 scripts/acceptance.py tools --bin .cache/test-tools`. Prepend `"$PWD/.cache/test-tools"` to `PATH`. Downloads use public release URLs and the same [SHA-256 pins](../../scripts/offline/assets.json) as offline collection. No GitHub credential is needed. Do **not** run the installer offline; use the unpacked controller environment.

`just accept SITE` is the site entry point. Use `just accept "$SITE" policy` or another explicit selector for a staged static check. With `external`, the command reports delegation, not a local pass. Active suites have their own authorization and do not accept release selectors. For a single rendered stream, use the target's exact `kubeVersion`:

```sh
python3 scripts/acceptance.py static --kube-version 1.37.4 --file rendered.yaml
```

Omit `--file` to read stdin. With the full example render, add `--fixtures`:

```sh
set -o pipefail
just render | python3 scripts/acceptance.py static --kube-version 1.37.0 --fixtures
```

Kubeconform uses strict mode and **only local schemas**. Empty input, an unpinned Kubernetes version, an unknown resource schema or a checksum mismatch fails the check. The optional fixture pass additionally runs `kyverno test tests/policies` on the shared admission policy and `vmalert-tool unittest` on the rendered `PrometheusRule/platform-health` spec. Use exactly one such rule with all example signals enabled (Argo, certificate, telemetry, recovery and model); do not use the fixture switch for a partial site render. A schema pass is not an admission or runtime result.

The compressed [schema registry](../../tests/integration/schemas.json.gz) is pinned in the catalog. Its `definitions` are from `v1.37.0-standalone-strict/_definitions.json` and `v1.37.4-standalone-strict/_definitions.json` at the catalog's Kubernetes source revision. These inputs are identical (SHA-256 `4755c5231489317fe4be800f1d0b2427c06b24da8328dfc4b0c565946683700e`). Each key under `custom` is the relative path of the corresponding JSON file at the pinned CRDs-catalog revision. When updating, review the API changes against the chart locks; fetch both sources at immutable commits, retain the full definitions and selected custom schemas, serialize the object as compact sorted JSON, gzip with zero mtime and update the catalog checksum. Do not alias incompatible Kubernetes releases or bypass missing schemas. The registry covers structural validation, not CEL, webhook evaluation or controller reconciliation.

When refreshing the compressed registry, omit description strings containing the literal `<private-key>` example from the upstream SecretStore schemas. Do not change validation fields or relax the release's private-key scan.

## Read-only checks

Run `just preflight SITE` before deployment and `just status SITE` to inspect the deployed target. These use the site's normal restricted credentials. Check the selected API versions, resource owners, permissions and reported readiness before authorizing changes. Neither a successful render nor passing static tests establishes those facts. Do not run an active test to diagnose production.

## Authorized admission test

Use a **separate non-production site and isolated cluster** with Kyverno 1.20 and its namespaced validating policy API ready. The site must explicitly set `profiles.test.provider` to `managed` or `existing`. The cluster administrator must have labeled the pinned `target.identityNamespace` with `platform-ops/allow-active-tests: "true"`. The operator must independently approve its UID. The runner never writes the label or accepts a different target.

Provide `SITE/test.kubeconfig`, owned by the operator, mode `0600`, not a symlink or hardlink. Use one current context matching `target.context`, one HTTPS cluster matching `target.server` and one dedicated test user. Use embedded CA data or system trust and a short-lived token or embedded client certificate and key; plugins, file references and TLS bypasses are not supported. Limit access to reading the identity namespace, managing disposable namespaces and namespaced test policies, Pod admission dry runs and the discovery/read permissions Chainsaw requires. Never reuse production credentials.

```sh
python3 scripts/acceptance.py active "$TEST_SITE" --suite admission --authorize-uid "$APPROVED_TEST_NAMESPACE_UID"
```

The runner checks the live identity and authorization label before staging the [Chainsaw test](../../tests/integration/admission.yaml) in a private directory. Chainsaw creates a random namespace, installs a **Deny** copy of the audit policy there, waits for readiness and submits two server-side dry runs. A compliant Pod must pass and its host-PID variant must fail with the expected policy message. An unrelated denial is not a pass. Chainsaw removes the test resources and namespace; no test Pod should be scheduled. If interrupted, confirm cleanup with the test administrator using the namespace in the run output. Record unresolved cleanup or missing evidence as incomplete, not success. Revoke the test credential and have the administrator remove authorization when the window ends.

This suite does not authorize model generation, restore operations, failure injection or tests against another cluster. Those require separate scopes and approvals.
