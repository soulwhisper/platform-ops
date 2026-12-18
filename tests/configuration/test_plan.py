"""Consumer contracts must not implicitly select an implementation or another collector."""

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'kubernetes'))
import manifests
import planner
import releases


def example(name):
    return planner.load(planner.ROOT.parent / 'examples' / name / 'site.example.yaml')


def resolve(raw, *names):
    return planner.plan(planner.normalize(raw), names)


class Selection(unittest.TestCase):
    def test_minimal_never_bootstraps_or_prunes(self):
        raw = example('minimal')
        for engine in ('argocd', 'manual'):
            raw['delivery'] = {'engine': engine}
            site = planner.normalize(raw)
            plan, inputs = planner.plan(site)
            self.assertEqual(plan['result'], 'NO_CHANGES')
            self.assertFalse(inputs)
            self.assertEqual(releases.index(site, {}), {'argocd': set()} if engine == 'argocd' else {})

    def test_application_consumes_only_its_contracts(self):
        raw = example('enterprise')
        raw['contracts'].pop('identity')
        plan, inputs = resolve(raw)
        self.assertEqual([r['name'] for r in plan['releases']], ['multica', 'multica-route'])
        self.assertEqual(inputs['multica'][-1]['existingSecret'], 'multica-secrets')
        self.assertEqual(inputs['multica-route'][-1]['namespace'], 'enterprise-network')
        for key in ('routing', 'storage', 'database'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                resolve({**raw, 'contracts': {k: v for k, v in raw['contracts'].items() if k != key}})

    def test_route_must_match_a_single_wildcard_label(self):
        raw = example('enterprise')
        for url in ('http://multica.apps.example.internal', 'https://a.b.apps.example.internal',
                    'https://apps.example.internal', 'https://a.apps.example.internal:8443',
                    'https://user@a.apps.example.internal', 'https://a.apps.example.internal:invalid',
                    'https://a.example.org', 'https://a.apps.example.internal?token=1'):
            raw['values']['multica']['backend']['config']['appUrl'] = url
            with self.subTest(url=url), self.assertRaises(ValueError):
                resolve(raw, 'multica-route')

    def test_explicit_scope_lists_but_does_not_install_external_prerequisites(self):
        plan, inputs = resolve(example('self-hosted'), 'application-audit')
        self.assertEqual(set(inputs), {'application-audit'})
        self.assertEqual(plan['releases'][0]['requires'], ['kyverno'])
        plan, inputs = resolve(example('manual'), 'policy')
        self.assertEqual(set(inputs), {'application-audit'})
        self.assertEqual(plan['releases'][0]['requires'], ['kyverno'])
        with self.assertRaisesRegex(ValueError, 'disabled'):
            resolve(example('manual'), 'kyverno')

    def test_existing_database_reuses_plugin_and_managed_requires_it(self):
        raw = planner.load(planner.ROOT / 'site.example.yaml')
        raw['enable'] = ['cert-manager', 'postgres']
        with self.assertRaisesRegex(ValueError, 'plugin-barman-cloud'):
            resolve(raw, 'database')
        raw['profiles']['database'] = {'provider': 'existing'}
        plan, inputs = resolve(raw, 'database')
        self.assertEqual(set(inputs), {'postgres'})
        self.assertEqual(set(plan['releases'][0]['requires']), {'plugin-barman-cloud', 'cloudnative-pg'})

    def test_all_modes_and_no_duplicate_agents(self):
        for mode in ('full', 'light', 'forward'):
            site = releases.example(mode)
            plan, inputs = planner.plan(site)
            order = [r['name'] for r in plan['releases']]
            for release in plan['releases']:
                for dependency in release['needs']:
                    self.assertLess(order.index(dependency), order.index(release['name']))
            self.assertEqual('victoria-metrics-agent' in inputs, mode == 'forward')
            self.assertEqual('victoria-metrics-k8s-stack' in inputs, mode == 'full')
            self.assertEqual('opentelemetry-collector' in inputs, mode != 'forward')
            if mode == 'forward':
                write = inputs['victoria-metrics-agent'][-1]['remoteWrite'][0]
                self.assertEqual(write['url'], 'https://ingest.example.internal/api/v1/write')
                self.assertEqual(write['bearerTokenFile'], '/telemetry/token')

    def test_forwarding_does_not_allow_an_unapproved_collector_or_destination(self):
        site = releases.example('forward')
        for key, value in [('remoteWrite', [{}]), ('extraArgs', {'tlsInsecureSkipVerify': True})]:
            site['values']['victoria-metrics-agent'][key] = value
            with self.assertRaises(ValueError):
                planner.plan(site)
            del site['values']['victoria-metrics-agent'][key]
        site['contracts']['telemetry']['logs'] = 'http://ingest.example.internal'
        with self.assertRaises(ValueError):
            planner.plan(site)

    def test_secret_and_certificate_may_not_race(self):
        site = releases.example('full')
        site['values']['secret-bindings']['target'] = site['values']['application-certificate']['secretName']
        with self.assertRaisesRegex(ValueError, 'same application Secret'):
            planner.plan(site, ['application-certificate'])

    def test_no_cleartext_or_template_overlays(self):
        raw = example('manual')
        for key, value in [('password', 'unsafe'), ('foo', '{{ env "HOME" }}'), ('url', 'https://user:pass@host')]:
            raw['values']['application-audit'][key] = value
            with self.assertRaises(ValueError):
                resolve(raw)
            del raw['values']['application-audit'][key]
        for key in ('stringData', 'data'):
            obj = {'apiVersion': 'v1', 'kind': 'Secret', 'metadata': {'name': 'generated'}, key: {'foo': 'bar'}}
            with self.assertRaisesRegex(ValueError, 'Secret values'):
                list(manifests.normalize_objects({'name': 'app'}, [obj], 'argocd'))

    def test_reject_credentials_in_langfuse_and_nested_services(self):
        for key, item in [('redis', {'host': 'user@node'}), ('postgresql', {'host': 'host:5432'}),
                          ('clickhouse', {'host': 'https://db:443'}), ('redis', {'host': 'db', 'deploy': True})]:
            site = releases.example('full')
            site['values']['langfuse'][key] = item
            with self.assertRaises(ValueError):
                planner.plan(site, ['langfuse'])

    def test_observe_scopes_require_their_consumers_and_explicit_postgres(self):
        site = releases.example('full')
        for name, needs in [('alerts', {'postgres', 'victoria-metrics-k8s-stack'}),
                            ('dashboards', {'observability', 'grafana-operator'})]:
            plan, inputs = planner.plan(site, [name])
            self.assertEqual(set(inputs), {name})
            self.assertTrue(needs <= set(plan['releases'][0]['requires']))
        site['enable'].remove('postgres')
        for override in ({}, {'database': True}):
            site['values']['alerts'].update(override)
            with self.assertRaisesRegex(ValueError, 'enabled postgres'):
                planner.plan(site, ['alerts'])
        site['values']['alerts']['collect']['postgres'] = False
        with self.assertRaisesRegex(ValueError, 'Unsupported alerts'):
            planner.plan(site, ['alerts'])
        existing = example('minimal')
        existing['profiles'] = {'observe': {'provider': 'existing'}}
        self.assertEqual(set(resolve(existing, 'observe')[1]), {'alerts', 'dashboards'})

    def test_managed_observability_requires_probes_and_mode_endpoints(self):
        for mode, key in [('full', 'probe'), ('full', 'grafanaImage'), ('light', 'metricsQuery'), ('light', 'metricsWrite')]:
            site = releases.example(mode)
            del site['values']['observability'][key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                planner.plan(site, ['observability'])

    def test_callback_dns_and_normalized_https_origin(self):
        site = releases.example('full')
        for bad in ('bad..host', 'bad.-label', 'app.site:0', 'app.site:65536',
                    'a' * 64 + '.site', '.'.join(['x' * 63] * 4), 'app.site/'):
            site['values']['identity-config']['grafana'] = bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                planner.plan(site, ['identity-config'])
        site['values']['identity-config']['grafana'] = 'grafana.example.internal:65535'
        site['values']['secret-bindings']['server'] = 'https://vault.example.internal/'
        _, layers = planner.plan(site, ['identity-config', 'secret-bindings'])
        self.assertEqual(layers['secret-bindings'][-1]['server'], 'https://vault.example.internal')

    def test_reject_duplicate_rendered_keys_and_unauthorized_namespaces(self):
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            list(manifests.parse('kind: ConfigMap\nmetadata: {name: a, name: b}'))
        release = {'name': 'external-secrets', 'namespace': 'security-system'}
        obj = {'apiVersion': 'rbac.authorization.k8s.io/v1', 'kind': 'Role',
               'metadata': {'name': 'controller', 'namespace': 'servitor-apps'}}
        for engine in ('argocd', 'manual'):
            self.assertEqual(list(manifests.normalize_objects(release, [obj], engine)), [obj])
            for other in ({**obj, 'kind': 'Secret', 'apiVersion': 'v1'},
                          {**obj, 'metadata': {'name': 'admin', 'namespace': 'kube-system'}}):
                with self.subTest(engine=engine, kind=other['kind']), self.assertRaisesRegex(ValueError, 'namespace'):
                    list(manifests.normalize_objects(release, [other], engine))

    def test_no_unpinned_or_duplicate_bindings(self):
        self.assertEqual(set(manifests.LOCK), {'argocd'} | {name for name, entry in planner.CATALOG.items() if 'chart' not in entry})
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / 'site.yaml'
            path.write_text('delivery: {engine: manual}\ndelivery: {engine: argocd}\n')
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                planner.load(path)
            with self.assertRaisesRegex(ValueError, 'Digest mismatch'):
                manifests.verify(path, '0' * 64)
