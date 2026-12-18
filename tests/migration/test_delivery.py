"""Prevent silent adoption on provider, target, or delivery-engine changes."""

from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'kubernetes'))
import gitops
import planner
import target


def site():
    return planner.load(planner.ROOT.parent / 'examples/enterprise/site.example.yaml')


class Migration(unittest.TestCase):
    def test_legacy_target_or_floating_revision_cannot_be_promoted(self):
        for fields in ({'target': 'legacy'}, {'skip': ['kyverno']}, {'profiles': ['core']},
                       {'delivery': {'argocd': {'revision': 'main'}}},
                       {'delivery': {'engine': 'manual', 'argocd': {'provider': 'managed'}}},
                       {'profiles': {'observe': {'provider': 'existing', 'mode': 'forward'}}}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                planner.normalize({**site(), **fields})

    def test_no_implicit_adoption_between_helm_and_argocd(self):
        argo = planner.normalize(site())
        manual = planner.normalize({**site(), 'delivery': {'engine': 'manual'}})
        release = planner.plan(argo)[0]['releases'][0]
        tracking = {'argocd.argoproj.io/tracking-id': 'platform-multica:apps/Deployment:servitor-apps/multica'}
        helm = {'meta.helm.sh/release-name': 'multica', 'meta.helm.sh/release-namespace': 'servitor-apps'}
        meta = {'name': 'multica', 'labels': {'app.kubernetes.io/managed-by': 'Helm'}}
        for engine, foreign in ((argo, helm), (manual, tracking)):
            for annotations in (foreign, {**helm, **tracking}, {}, {'meta.helm.sh/release-name': 'unknown'}):
                with self.assertRaisesRegex(ValueError, 'ownership'):
                    target.check_owner(engine, release, {**meta, 'annotations': annotations})

    def test_reject_different_cluster_context_or_tls_before_api_access(self):
        raw = site()
        pins = raw['target']
        config = {'kind': 'Config', 'current-context': pins['context'],
                  'clusters': [{'name': 'site', 'cluster': {'server': pins['server']}}],
                  'contexts': [{'name': pins['context'], 'context': {'cluster': 'site', 'user': 'operator'}}],
                  'users': [{'name': 'operator', 'user': {'exec': {'command': 'not-permitted'}}}]}
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            path = directory / 'kubeconfig'
            path.touch(mode=0o600)
            for patch, reason in [({'server': 'https://127.0.0.1'}, 'does not match'),
                                  ({'insecure-skip-tls-verify': True}, 'TLS'), ({'proxy-url': 'https://other'}, 'TLS'),
                                  ({}, 'embedded site credential')]:
                edited = deepcopy(config)
                edited['clusters'][0]['cluster'].update(patch)
                path.write_text(yaml.safe_dump(edited))
                with self.assertRaisesRegex(ValueError, reason):
                    target.config_file(raw, directory, directory)
            edited['current-context'] = 'another'
            path.write_text(yaml.safe_dump(edited))
            with self.assertRaisesRegex(ValueError, 'pinned context'):
                target.config_file(raw, directory, directory)

    def test_project_does_not_expand_with_partial_delivery(self):
        normalized = planner.normalize(site())
        cfg = {**normalized['delivery']['argocd'], 'revision': 'a' * 40}
        release = planner.plan(normalized)[0]['releases'][0]
        objects = [{'kind': 'Service', 'apiVersion': 'v1', 'metadata': {'name': 'frontend', 'namespace': 'servitor-apps'}}]
        project, app = gitops._definitions(cfg, release, objects)
        self.assertEqual(project['spec']['sourceRepos'], [cfg['repository']])
        self.assertEqual(project['spec']['namespaceResourceWhitelist'], [{'group': '', 'kind': 'Service'}])
        self.assertNotIn('clusterResourceWhitelist', project['spec'])
        self.assertNotIn('automated', app['spec']['syncPolicy'])
        self.assertIn('FailOnSharedResource=true', app['spec']['syncPolicy']['syncOptions'])
        self.assertEqual(app['spec']['source']['targetRevision'], cfg['revision'])
        for edit in ('operation', 'finalizers', 'revision', 'destination', 'automated'):
            live = deepcopy(app)
            live['metadata']['uid'] = 'original'
            if edit == 'operation':
                live['operation'] = {'sync': {}}
            elif edit == 'finalizers':
                live['metadata']['finalizers'] = ['resources-finalizer.argocd.argoproj.io']
            elif edit == 'revision':
                live['spec']['source']['targetRevision'] = 'main'
            elif edit == 'destination':
                live['spec']['destination']['namespace'] = 'kube-system'
            else:
                live['spec']['syncPolicy']['automated'] = {'prune': True}
            with self.subTest(edit=edit), self.assertRaises(SystemExit):
                gitops._owned(app, live, exact=False)

    def test_crd_retained_and_nonrepeatable_hook_rejected(self):
        release = {'namespace': 'operators'}
        crd = {'kind': 'CustomResourceDefinition', 'apiVersion': 'apiextensions.k8s.io/v1', 'metadata': {'name': 'samples.example.org'}}
        obj, = gitops._resources(release, [crd], 'platform-operator')
        options = obj['metadata']['annotations']['argocd.argoproj.io/sync-options']
        for option in ('Delete=false', 'Prune=false', 'ServerSideApply=true'):
            self.assertIn(option, options)
        job = {'kind': 'Job', 'apiVersion': 'batch/v1', 'metadata': {'name': 'migration', 'annotations': {'helm.sh/hook': 'pre-upgrade'}}}
        with self.assertRaises(SystemExit):
            list(gitops._resources(release, [job], 'platform-operator'))

    def review_snapshot(self):
        cfg = planner.normalize(site())['delivery']['argocd']
        releases = [{'name': name, 'namespace': 'servitor-apps'} for name in ('first', 'last')]
        objects = {release['name']: [{'kind': 'ConfigMap', 'apiVersion': 'v1',
                    'metadata': {'namespace': 'servitor-apps', 'name': release['name']}}] for release in releases}
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        directory = Path(tmp.name)
        repo = directory / 'approved.git'
        subprocess.run(['git', 'init', '--bare', '--quiet', '--object-format=sha1', '--initial-branch=demo', repo], check=True)
        stream = bytearray(b'commit refs/heads/demo\ncommitter Fixture <review@example.invalid> 1700000000 +0000\ndata 3\napp\n')
        for release in releases:
            app, path = gitops._location(cfg, release)
            content = gitops._export_bytes(release, objects[release['name']], app)
            stream.extend(f'M 100644 inline {path}/resources.yaml\ndata {len(content)}\n'.encode() + content + b'\n')
        subprocess.run(['git', '-C', repo, 'fast-import', '--quiet'], input=stream + b'\ndone\n', check=True)
        cfg['revision'] = subprocess.check_output(['git', '-C', repo, 'rev-parse', 'demo'], text=True).strip()
        subprocess.run(['chmod', '-R', 'a-w', repo], check=True)
        return directory, cfg, releases, objects

    def test_review_snapshot_binds_every_selected_release_before_registration(self):
        directory, cfg, releases, objects = self.review_snapshot()
        gitops._verify_export(directory, cfg, releases, objects)
        objects['last'][0]['data'] = {'unexpected': 'edit'}
        gitops._verify_export(directory, cfg, releases[:1], objects)
        with self.assertRaisesRegex(SystemExit, 'last: .*not registering'):
            gitops._verify_export(directory, cfg, releases, objects)

    def test_writable_snapshot_entries_prevent_promotion(self):
        directory, cfg, releases, objects = self.review_snapshot()
        repo = directory / 'approved.git'
        for path, bit in [(repo, 0o200), (repo / 'objects', 0o020), (repo / 'config', 0o002)]:
            mode = path.stat().st_mode
            path.chmod(mode | bit)
            with self.subTest(path=path), self.assertRaisesRegex(SystemExit, 'read-only'):
                gitops._verify_export(directory, cfg, releases, objects)
            path.chmod(mode)

    def test_read_only_snapshot_cannot_borrow_another_object_store(self):
        directory, cfg, releases, objects = self.review_snapshot()
        repo = directory / 'approved.git'
        shared = directory / 'shared' / 'approved.git'
        subprocess.run(['git', 'clone', '--quiet', '--bare', '--shared', repo, shared], check=True)
        subprocess.run(['chmod', '-R', 'a-w', shared], check=True)
        with self.assertRaisesRegex(SystemExit, 'alternates'):
            gitops._verify_export(shared.parent, cfg, releases, objects)

        repo.chmod(0o700)
        store = repo / 'objects'
        store.chmod(0o700)  # Moving a directory across parents updates its ".." entry.
        outside = store.rename(directory / 'outside')
        outside.chmod(0o500)
        store.symlink_to(outside)
        repo.chmod(0o500)
        with self.assertRaisesRegex(SystemExit, 'links'):
            gitops._verify_export(directory, cfg, releases, objects)

    def test_git_comparison_detects_omission_duplicate_and_type_change(self):
        desired = [{'data': {'enabled': 'true'}}, {'data': {'other': 1}}]
        for live in (desired[1:], desired + desired, [desired[1], {'data': {'enabled': True}}]):
            self.assertNotEqual(gitops._fingerprints(desired), gitops._fingerprints(live))
