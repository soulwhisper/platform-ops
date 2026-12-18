"""Argo CD bootstrap, private Git export and manual promotion of a verified plan."""

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from manifests import parse


BOOTSTRAP = Path(__file__).resolve().parents[1] / 'bootstrap' / 'argocd'
LOCAL = 'https://kubernetes.default.svc'
OWNER = 'platform-ops.io/argocd-owner'
ARGO = 'argocd.argoproj.io/'
TRACKING = ARGO + 'tracking-id'
OPTIONS = ARGO + 'sync-options'
REVISION = re.compile('[0-9a-f]{40}')


def _settings(site):
    delivery = site['delivery']
    if delivery['engine'] != 'argocd':
        sys.exit('Argo CD delivery requires delivery.engine: argocd')
    return delivery['argocd']


def _kubectl(namespace, *args, data=None):
    return subprocess.run(['kubectl', '--kubeconfig', os.environ['KUBECONFIG'], '--namespace', namespace,
                           '--request-timeout=30s', *args], check=True, input=data, text=True,
                          stdout=subprocess.PIPE).stdout


def _get(namespace, kind, name):
    result = _kubectl(namespace, 'get', kind, name, '--ignore-not-found', '-o', 'json')
    return json.loads(result) if result else None


def _policy(prefix):
    # A dedicated API account, not an admin or credential for writing specifications.
    role = 'role:platform-delivery'
    lines = [f'g, platform-delivery, {role}']
    for category in ('operators', 'configuration', 'services', 'applications'):
        project = f'{prefix}-{category}-*'
        lines.append(f'p, {role}, projects, get, {project}, allow')
        for action in ('get', 'sync', 'override', 'rollback', 'update', 'delete'):
            effect = 'allow' if action in ('get', 'sync') else 'deny'
            lines.append(f'p, {role}, applications, {action}, {project}/{prefix}-*, {effect}')
    return '\n'.join(lines)


def bootstrap(site, directory, chart, action):
    """Use only the caller-verified local archive, including its packaged dependencies."""
    cfg = _settings(site)
    if cfg['provider'] != 'managed':
        if action == 'images':
            return ''
        sys.exit('Refusing to bootstrap an existing Argo CD instance')
    ns = cfg['namespace']
    args = ['argocd', chart, '--namespace', ns, '-f', BOOTSTRAP / 'values.yaml']
    if cfg.get('ha'):
        args.extend(['-f', BOOTSTRAP / 'values-ha.yaml'])
    if action == 'images':
        return subprocess.run(['helm', 'template', *args, '--include-crds', '--skip-tests',
                               '--kube-version', site['target']['kubeVersion']], check=True, text=True,
                              stdout=subprocess.PIPE).stdout
    if action != 'install':
        raise ValueError(action)
    previous = _get(ns, 'configmap', 'argocd-cm')
    cm = {}
    if previous:
        annotations = previous['metadata'].get('annotations', {})
        if (annotations.get('platform-ops.io/bootstrap') != 'argocd'
                or annotations.get('meta.helm.sh/release-name') != 'argocd'
                or annotations.get('meta.helm.sh/release-namespace') != ns):
            sys.exit('Refusing to replace a different Argo CD installation')
        if previous['data'].get('admin.enabled') == 'false':
            cm['admin.enabled'] = False
    overrides = {'global': {'domain': urlsplit(cfg['server']).netloc},
                 'configs': {'cm': cm, 'rbac': {'policy.csv': _policy(cfg['project'])}}}
    subprocess.run(['helm', 'upgrade', '--install', *args, '-f', '-', '--create-namespace',
                    '--kubeconfig', os.environ['KUBECONFIG'], '--reset-values', '--hide-notes',
                    '--wait', '--timeout', '10m'], input=json.dumps(overrides), text=True, check=True)
    print(f'Argo CD bootstrapped in {ns}; configure trust, repository access and workload grants before promotion')


def _group(obj):
    return obj['apiVersion'].rpartition('/')[0]


def _map_hook(annotations, kind, name):
    # Only dual install/upgrade checks are repeatable at every Argo sync. Never
    # reinterpret a one-time migration or a delete/rollback job as an ordinary Job.
    events = {event.strip() for event in annotations.pop('helm.sh/hook').split(',')}
    events.discard('pre-rollback')
    phases = {frozenset(['pre-install', 'pre-upgrade']): 'PreSync',
              frozenset(['post-install', 'post-upgrade']): 'PostSync'}
    phase = phases.get(frozenset(events))
    if not phase or kind not in ('Job', 'ServiceAccount', 'Role', 'RoleBinding', 'ClusterRole', 'ClusterRoleBinding', 'ConfigMap'):
        sys.exit(f'{name}: unsupported Helm lifecycle hook; review before GitOps promotion')
    policies = {'before-hook-creation': 'BeforeHookCreation', 'hook-succeeded': 'HookSucceeded',
                'hook-failed': 'HookFailed'}
    delete = [item.strip() for item in annotations.pop('helm.sh/hook-delete-policy', 'before-hook-creation').split(',')]
    if not set(delete) <= policies.keys():
        sys.exit(f'{name}: unsupported Helm hook deletion policy')
    annotations[ARGO + 'hook'] = phase
    annotations[ARGO + 'hook-delete-policy'] = ','.join(policies[key] for key in delete)
    annotations[ARGO + 'sync-wave'] = str(int(annotations.pop('helm.sh/hook-weight', '0')))


def _resources(release, objects, app, installation=None):
    if not objects:
        sys.exit(f'{app}: refusing an empty Application')
    for obj in objects:
        kind, meta = obj['kind'], obj['metadata']
        annotations = dict(meta.get('annotations') or {})
        name = meta['name']
        if any(key.startswith(ARGO) and key not in (OPTIONS, ARGO + 'sync-wave') for key in annotations):
            sys.exit(f'{name}: chart cannot set Argo ownership or lifecycle annotations')
        existing = annotations.pop(OPTIONS, '')
        if existing not in ('', 'ServerSideApply=true'):
            sys.exit(f'{name}: unexpected Argo sync options: {existing}')
        if 'helm.sh/hook' in annotations:
            _map_hook(annotations, kind, name)
        else:
            options = ['Prune=false', 'Delete=false']
            if existing or kind == 'CustomResourceDefinition' or len(json.dumps(obj)) >= 240000:
                options.append('ServerSideApply=true')
            annotations[OPTIONS] = ','.join(options)
        # Repo-server injects this on ordinary objects but deliberately skips CRDs.
        ns = meta.get('namespace') or release['namespace']
        annotations[TRACKING] = f'{app}:{_group(obj)}/{kind}:{ns}/{name}'
        if installation and kind != 'CustomResourceDefinition':
            annotations[ARGO + 'installation-id'] = installation
        yield {**obj, 'metadata': {**meta, 'annotations': annotations}}


def _project(cfg, release, objects):
    namespaces = {release['namespace']}
    namespaced, cluster = set(), set()
    for obj in objects:
        meta, kind, group = obj['metadata'], obj['kind'], _group(obj)
        if (group == 'argoproj.io' or kind == 'Namespace' or
                any(c in meta['name'] for c in '*?[]\\')):
            sys.exit(f"{release['name']}: forbidden delivery resource {kind}/{meta['name']}")
        if meta.get('namespace'):
            namespaces.add(meta['namespace'])
            namespaced.add((group, kind))
        else:
            cluster.add((group, kind, meta['name']))
    if cfg['namespace'] in namespaces:
        sys.exit('Workload Applications must not target the Argo CD namespace')
    if release['profile'] in ('collaboration', 'model-access'):
        if cluster:
            sys.exit('Application projects cannot own cluster-scoped resources')
        category = 'applications'
    elif cluster:
        category = 'operators'
    elif release['binding']:
        category = 'configuration'
    else:
        category = 'services'
    # One boundary per release: selecting a subset never changes another app's grants.
    name = f"{cfg['project']}-{category}-{release['name']}"
    spec = {'destinations': [{'server': LOCAL, 'namespace': ns} for ns in sorted(namespaces)]}
    if cluster:
        spec['clusterResourceWhitelist'] = [dict(group=g, kind=k, name=n) for g, k, n in sorted(cluster)]
    if namespaced:
        spec['namespaceResourceWhitelist'] = [dict(group=g, kind=k) for g, k in sorted(namespaced)]
    else:
        # An omitted namespace whitelist grants all namespaced kinds.
        spec['namespaceResourceBlacklist'] = [dict(group='*', kind='*')]
    return name, spec


def _location(cfg, release):
    return f"{cfg['project']}-{release['name']}", f"releases/{release['name']}"


def _definitions(cfg, release, objects):
    app, path = _location(cfg, release)
    project, grants = _project(cfg, release, objects)
    grants['sourceRepos'] = [cfg['repository']]
    spec = {'project': project, 'destination': {'server': LOCAL, 'namespace': release['namespace']},
            'source': {'repoURL': cfg['repository'], 'targetRevision': cfg.get('revision'),
                       'path': path,
                       'directory': {'recurse': True, 'include': 'resources.yaml'}},
            'syncPolicy': {'syncOptions': ['FailOnSharedResource=true', 'Prune=false', 'Delete=false',
                                           'ClientSideApplyMigration=false']}}
    return [{'apiVersion': 'argoproj.io/v1alpha1', 'kind': kind,
             'metadata': {'namespace': cfg['namespace'], 'name': name, 'annotations': {OWNER: app}},
             'spec': body} for kind, name, body in [('AppProject', project, grants), ('Application', app, spec)]]


def _owned(desired, live, *, exact, inspecting=False):
    meta, current = desired['metadata'], live['metadata']
    name = meta['name']
    annotations = current.get('annotations', {})
    if (current['name'] != name or current['namespace'] != meta['namespace']
            or annotations.get(OWNER) != meta['annotations'][OWNER] or TRACKING in annotations
            or 'meta.helm.sh/release-name' in annotations or current.get('ownerReferences')
            or current.get('deletionTimestamp') or current.get('finalizers')
            or (not inspecting and live.get('operation'))):
        sys.exit(f'{name}: refusing foreign, cascading, deleting or busy Argo CD object')
    spec = live['spec']
    if not exact and desired['kind'] == 'Application':
        # The only routine Application change is promotion to another approved SHA.
        source = spec.get('source') or {}
        if not REVISION.fullmatch(source.get('targetRevision', '')):
            sys.exit(f'{name}: unpinned live source; explicit migration required')
        spec = {**spec, 'source': {**source, 'targetRevision': desired['spec']['source']['targetRevision']}}
    if not exact and desired['kind'] == 'AppProject':
        if spec.get('sourceRepos') != desired['spec']['sourceRepos'] or spec.get('destinations') != desired['spec']['destinations']:
            sys.exit(f'{name}: project source or target changed; explicit migration required')
    elif spec != desired['spec']:
        sys.exit(f'{name}: unexpected Argo CD specification; check project, source, revision and target')
    return current['uid']


def _register(obj):
    meta = obj['metadata']
    ns, name = meta['namespace'], meta['name']
    kind = obj['kind'].lower() + 's.argoproj.io'
    previous = _get(ns, kind, name)
    if not previous:
        result = _kubectl(ns, 'create', '-f', '-', '-o', 'json', data=json.dumps(obj))
    else:
        uid = _owned(obj, previous, exact=False)
        if previous['spec'] == obj['spec']:
            return uid
        # Do not race another promoter, adopt a replacement object, or write status.
        patch = [{'op': 'test', 'path': '/metadata/resourceVersion', 'value': previous['metadata']['resourceVersion']},
                 {'op': 'replace', 'path': '/spec', 'value': obj['spec']}]
        result = _kubectl(ns, 'patch', kind, name, '--type=json', '--patch-file=/dev/stdin',
                          '-o', 'json', data=json.dumps(patch))
    return _owned(obj, json.loads(result), exact=True)


@contextmanager
def _client(cfg, directory):
    token = directory / 'argocd.token'
    info = token.lstat()
    if info.st_mode != (stat.S_IFREG | 0o600) or info.st_uid != os.getuid() or info.st_nlink != 1:
        sys.exit('argocd.token must be a private regular file owned by the operator with mode 0600')
    server = urlsplit(cfg['server'])
    if server.scheme != 'https' or not server.hostname or server.username is not None or server.path not in ('', '/') or server.query or server.fragment:
        sys.exit('Argo CD server must be a credential-free HTTPS origin')
    with tempfile.TemporaryDirectory() as home:
        # Do not consume login contexts, global flags, injected headers or external diff commands.
        env = {'PATH': os.environ['PATH'], 'HOME': home, 'ARGOCD_AUTH_TOKEN': token.read_text().strip()}
        if not env['ARGOCD_AUTH_TOKEN']:
            sys.exit('Empty argocd.token')
        cli = ['argocd', '--config', Path(home) / 'config', '--server', server.netloc]
        ca = directory / 'argocd-ca.crt'
        if ca.exists():
            cli.extend(['--server-crt', ca])

        def call(*args, show=False):
            return subprocess.run([*cli, *args], check=True, env=env, text=True, timeout=660,
                                  stdout=None if show else subprocess.PIPE).stdout

        yield call


def preflight(site, directory, plan, manifests):
    """Read-only; the caller verifies the workload API and local plan first."""
    if not plan['releases']:
        return
    if not shutil.which('diff'):
        sys.exit('Argo CD requires the system diff utility to show live changes')
    cfg = _settings(site)
    ns = cfg['namespace']
    config = _get(ns, 'configmap', 'argocd-cm')
    if not config:
        sys.exit('Argo CD is not installed; bootstrap managed instances separately')
    if cfg['provider'] == 'managed' and config['metadata'].get('annotations', {}).get('platform-ops.io/bootstrap') != 'argocd':
        sys.exit('Argo CD is not owned by managed bootstrap; select existing to reuse it')
    data = config['data']
    for key, value in (('application.resourceTrackingMethod', 'annotation'),
                       ('application.sync.requireOverridePrivilegeForRevisionSync', 'true'),
                       ('server.rbac.rollback.enforce.enable', 'true')):
        if data.get(key) != value:
            sys.exit(f'argocd-cm must explicitly set {key}: {value}')
    with _client(cfg, directory) as call:
        versions = json.loads(call('version', '--short', '-o', 'json'))
        if not all(value.startswith('v3.6.') for value in (versions['client']['argocd'], versions['server']['argocd-server'])):
            sys.exit('Use the qualified Argo CD 3.6 CLI/server pair')
        checked_namespaces = set()
        for release in plan['releases']:
            objects = manifests[release['name']]
            project, app = _definitions(cfg, release, objects)
            for destination in project['spec']['destinations']:
                namespace = destination['namespace']
                if namespace not in checked_namespaces:
                    _kubectl(ns, 'get', 'namespace', namespace, '-o', 'name')
                    checked_namespaces.add(namespace)
            for desired in (project, app):
                live = _get(ns, desired['kind'].lower() + 's.argoproj.io', desired['metadata']['name'])
                if live:
                    _owned(desired, live, exact=False)
            name = project['metadata']['name']
            target = name + '/' + app['metadata']['name']
            for resource, obj, actions in [('projects', name, ['get', 'update', 'delete', 'create']),
                                           ('applications', target, ['get', 'sync', 'override', 'rollback', 'update', 'delete', 'create'])]:
                for action in actions:
                    expected = 'yes' if action in ('get', 'sync') else 'no'
                    if call('account', 'can-i', action, resource, obj).strip() != expected:
                        sys.exit(f'Argo CD delivery account: expected {action} {resource} {obj}: {expected}')


def _fingerprints(objects):
    # Ignore YAML presentation and document order, not scalar types or duplicates.
    return Counter(hashlib.sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).digest()
                   for obj in objects)


def _export_bytes(release, objects, app):
    return yaml.dump_all(_resources(release, objects, app), explicit_start=True, encoding='utf-8',
                         Dumper=getattr(yaml, 'CSafeDumper', yaml.SafeDumper), allow_unicode=True)


def _check_snapshot(path):
    # Check mode bits even for privileged runners. Do not follow links or skip
    # unreadable subtrees: the objects must belong to this handoff alone.
    info = path.lstat()
    directory = stat.S_ISDIR(info.st_mode)
    if not directory and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
        sys.exit(f'Git snapshot must not contain links or special files: {path}')
    if info.st_mode & 0o222:
        sys.exit(f'Git snapshot must be read-only: {path}')
    if directory:
        for child in path.iterdir():
            _check_snapshot(child)


def _verify_export(directory, cfg, releases, manifests):
    """Check every selected tree before granting access or registering even the first app."""
    revision = cfg['revision']
    snapshot = directory / 'approved.git'
    if snapshot.is_symlink() or not snapshot.is_dir():
        sys.exit('Supply the reviewed bare Git snapshot at SITE/approved.git before promotion')
    _check_snapshot(snapshot)
    if any((snapshot / name).exists() for name in ('commondir', 'objects/info/alternates', 'objects/info/http-alternates')):
        sys.exit('Git snapshot must be self-contained: no shared common directory or alternates')

    def git(*args):
        # Only local Git objects. Do not follow replace refs, fetch missing
        # objects from a partial clone or inherit an operator's repository.
        env = {'PATH': os.environ['PATH'], 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': os.devnull,
               'GIT_ALLOW_PROTOCOL': '', 'GIT_NO_REPLACE_OBJECTS': '1', 'GIT_NO_LAZY_FETCH': '1'}
        return subprocess.check_output(['git', '--git-dir', snapshot, *args], env=env, timeout=60)

    if git('rev-parse', '--is-bare-repository').strip() != b'true':
        sys.exit('Supply a bare Git snapshot at SITE/approved.git')
    if git('cat-file', '-t', revision).strip() != b'commit':
        sys.exit('The approved Git object must be a commit')
    paths = [_location(cfg, release)[1] for release in releases]
    entries = git('ls-tree', '-rz', '--full-tree', revision, '--', *paths).split(b'\0')
    files = set(entries[:-1])
    for release, path in zip(releases, paths):
        name = release['name']
        app, _ = _location(cfg, release)
        content = _export_bytes(release, manifests[name], app)
        # Match Git's blob ID, including the byte count. Require an ordinary
        # file, not a symlink, submodule, or nested substitute.
        blob = hashlib.sha1(f'blob {len(content)}\0'.encode())
        blob.update(content)
        entry = f'100644 blob {blob.hexdigest()}\t{path}/resources.yaml'.encode()
        if entry not in files:
            sys.exit(f'{name}: Git manifests at {revision} differ from the reviewed export; not registering')
        files.remove(entry)
    if files:
        sys.exit('Unexpected entries in the approved release directories; not registering')


def _promote(call, cfg, project, app, expected):
    ns, name, revision = cfg['namespace'], app['metadata']['name'], cfg['revision']
    project_uid = _register(project)
    uid = _register(app)

    def check_application():
        live = json.loads(call('app', 'get', name, '-N', ns, '-o', 'json'))
        if _owned(app, live, exact=True) != uid:
            sys.exit(f'{name}: Argo CD API does not identify the Application on the verified target')
        return live.get('status', {})

    check_application()
    rendered = call('app', 'manifests', name, '-N', ns, '--source', 'git', '--revision', revision)
    actual = parse(rendered)
    if _fingerprints(actual) != expected:
        sys.exit(f'{name}: Git manifests at {revision} differ from the reviewed export; not syncing')
    call('app', 'diff', name, '-N', ns, '--revision', revision, '--refresh', '--exit-code=false', show=True)
    check_application()
    live = _get(ns, 'appprojects.argoproj.io', project['metadata']['name'])
    if not live or _owned(project, live, exact=True) != project_uid:
        sys.exit(f'{name}: project changed before sync')
    call('app', 'sync', name, '-N', ns, '--revision', revision, '--timeout', '600', show=True)
    call('app', 'wait', name, '-N', ns, '--sync', '--health', '--operation', '--timeout', '600', show=True)
    status = check_application()
    state = status.get('operationState', {})
    if (status.get('sync', {}).get('revision') != revision or status['sync'].get('status') != 'Synced'
            or status.get('health', {}).get('status') != 'Healthy' or state.get('phase') != 'Succeeded'
            or state.get('syncResult', {}).get('revision') != revision):
        sys.exit(f'{name}: no successful, healthy sync at the approved revision')
    print(f'{name} Synced Healthy {revision}')


def deliver(action, site, directory, plan, manifests, output):
    """Export is local; install follows preflight and advances one dependency at a time."""
    if not plan['releases']:
        print('NO_CHANGES')
        return
    cfg = _settings(site)
    ns = cfg['namespace']
    if action == 'export':
        output.mkdir(mode=0o700)
        for release in plan['releases']:
            objects = manifests[release['name']]
            _project(cfg, release, objects)
            app, source = _location(cfg, release)
            path = output / source
            path.mkdir(parents=True)
            (path / 'resources.yaml').write_bytes(_export_bytes(release, objects, app))
        print(f'Exported to {output}; review and commit to the private repository before setting revision')
        return
    if action == 'status':
        for release in plan['releases']:
            _, app = _definitions(cfg, release, manifests[release['name']])
            name = app['metadata']['name']
            live = _get(ns, 'applications.argoproj.io', name)
            if not live:
                print(name, 'Missing')
                continue
            _owned(app, live, exact=False, inspecting=True)
            status = live.get('status', {})
            print(name, status.get('sync', {}).get('status', 'Unknown'), status.get('health', {}).get('status', 'Unknown'),
                  'observed:', status.get('sync', {}).get('revision', '-'), 'target:', live['spec']['source']['targetRevision'],
                  'operation:', status.get('operationState', {}).get('phase', '-'))
        return
    if action != 'install':
        raise ValueError(action)
    if not REVISION.fullmatch(cfg.get('revision') or ''):
        sys.exit('Argo CD promotion requires the full approved Git commit SHA')
    _verify_export(directory, cfg, plan['releases'], manifests)
    installation = _get(ns, 'configmap', 'argocd-cm')['data'].get('installationID')
    pending = {release['name'] for release in plan['releases']}
    with _client(cfg, directory) as call:
        for release in plan['releases']:
            name = release['name']
            if pending.intersection(release['needs']):
                sys.exit(f'{name}: unsatisfied release order')
            objects = manifests[name]
            project, app = _definitions(cfg, release, objects)
            expected = _fingerprints(_resources(release, objects, app['metadata']['name'], installation))
            _promote(call, cfg, project, app, expected)
            pending.remove(name)
