"""Prepare locked inputs and render the same releases and value layers consumed by Helmfile."""

import hashlib
import json
import shutil
import subprocess
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

import yaml

from planner import CATALOG, ROOT, UniqueMappings, load

CACHE = ROOT.parent / '.cache'
LOCK = load(ROOT / 'charts.lock.yaml')
for source in sorted((ROOT / 'locks').glob('*.yaml')):
    pins = load(source)
    if LOCK.keys() & pins.keys():
        raise ValueError(f'Duplicate chart pins in {source}')
    LOCK.update(pins)
GATEWAY = load(ROOT / 'gateway-api.lock.yaml')
STANDARD = CACHE / 'gateway-api/standard.yaml'
DUMPER = getattr(yaml, 'CSafeDumper', yaml.SafeDumper)


class KubernetesLoader(UniqueMappings, getattr(yaml, 'CSafeLoader', yaml.SafeLoader)):
    """Kubernetes treats an unquoted '=' in a CRD matcher enum as a string."""


KubernetesLoader.add_constructor('tag:yaml.org,2002:value', KubernetesLoader.construct_scalar)

CLUSTER_KINDS = {
    'APIService', 'Bundle', 'CertificateSigningRequest', 'ClusterIssuer', 'ClusterRole', 'ClusterRoleBinding',
    'CustomResourceDefinition', 'GatewayClass', 'IngressClass', 'MutatingWebhookConfiguration', 'Namespace',
    'PersistentVolume', 'PriorityClass', 'StorageClass', 'ValidatingAdmissionPolicy',
    'ValidatingAdmissionPolicyBinding', 'ValidatingWebhookConfiguration', 'VolumeSnapshotClass',
}


def verify(path, digest):
    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
            raise ValueError(f'Digest mismatch: {path}')
    return path


def archive(pin):
    url = pin['chart']
    if url.startswith('https://') and not url.endswith(f"-{pin['version']}.tgz"):
        raise ValueError(f'Chart URL and locked version disagree: {url}')
    return CACHE / 'charts' / (pin['sha256'] + '.tgz')


def chart(name):
    pin = LOCK[name]
    return verify(archive(pin), pin['sha256'])


def fetch(pin):
    path = STANDARD if pin is GATEWAY else archive(pin)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        verify(path, pin['sha256'])
        return
    with tempfile.TemporaryDirectory(dir=path.parent) as staging:
        if pin is GATEWAY:
            downloaded = Path(staging) / 'standard.yaml'
            with urlopen(pin['url'], timeout=90) as source, downloaded.open('wb') as out:
                shutil.copyfileobj(source, out)
        else:
            subprocess.run(['helm', 'pull', pin['chart'], '--version', pin['version'], '--destination', staging], check=True)
            downloaded, = Path(staging).glob('*.tgz')
        verify(downloaded, pin['sha256']).replace(path)


def prepare():
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(fetch, [GATEWAY, *LOCK.values()]))
    dashboards = ROOT / 'dashboards'
    subprocess.run(['vendir', 'sync', '--locked'], cwd=dashboards, check=True)
    boards = subprocess.check_output(['kubectl', 'kustomize', dashboards])
    (ROOT / 'resources/boards.yaml').write_bytes(boards)


def chart_path(name, work):
    if name == 'resources':
        return ROOT / name
    if name == 'gateway-api':
        # Keep the upstream release byte-for-byte: never evaluate CRD descriptions as Go templates.
        directory = work / name
        (directory / 'templates').mkdir(parents=True)
        (directory / 'Chart.yaml').write_text('apiVersion: v2\nname: gateway-api\nversion: 1.7.0\n')
        shutil.copyfile(verify(STANDARD, GATEWAY['sha256']), directory / 'standard.yaml')
        (directory / 'templates/standard.yaml').write_text('{{ .Files.Get "standard.yaml" }}\n')
        return directory
    source = chart(name)
    # Never let live discovery add an unverified monitor or copy credentials
    # from a previous installation into Helm release history via lookup.
    excluded = {'volsync': 'servicemonitor-volsync.yaml', 'langfuse': 'langfuse-app-secret.yaml'}
    if name not in excluded:
        return source
    with tarfile.open(source) as package:
        template = package.getmember(f'{name}/templates/{excluded[name]}')
        package.extractall(work, members=(item for item in package if item.name != template.name), filter='data')
    return work / name


def state(plan, inputs, work):
    releases = []
    for release in plan['releases']:
        name = release['name']
        paths = []
        for index, layer in enumerate(inputs[name]):
            # Raw JSON avoids Helmfile interpreting chart values (including Chaski templates).
            path = work / f'{name}-{index}.yaml'
            path.write_text(json.dumps(layer, allow_nan=False))
            paths.append(str(path))
        releases.append(dict(name=name, namespace=release['namespace'], values=paths,
                             chart=str(chart_path(release['chart'], work))))
    return releases


def manual(releases, work, site, config):
    path = work / 'plan.yaml'
    path.write_text(json.dumps({'plan': releases}))
    subprocess.run(['helmfile', '--file', ROOT / 'helmfile.yaml.gotmpl', '--state-values-file', path,
                    '--skip-deps', '--kubeconfig', config, '--kube-context', site['target']['context'],
                    'sync', '--reset-values', '--hide-notes'], check=True)


def parse(stream):
    for obj in yaml.load_all(stream, Loader=KubernetesLoader):
        if obj is not None:
            yield obj


def identity(obj):
    meta = obj['metadata']
    return (obj['apiVersion'].rpartition('/')[0], obj['kind'], meta.get('namespace', ''), meta['name'])


def omit_null_fields(data):
    # A nullable Helm value emitted as an empty key means omit that optional
    # Kubernetes field. Do not rewrite CRD schemas, list entries or CR payloads.
    if isinstance(data, dict):
        for key in [k for k, value in data.items() if value is None]:
            del data[key]
        for value in data.values():
            omit_null_fields(value)
    elif isinstance(data, list):
        for value in data:
            omit_null_fields(value)


def delegated_rbac(release, obj):
    # Only the locked controller catalog can delegate namespaced RBAC. Never
    # infer approval from a chart output or from a private site overlay.
    if obj['apiVersion'] != 'rbac.authorization.k8s.io/v1' or obj['kind'] not in ('Role', 'RoleBinding'):
        return False
    values = CATALOG[release['name']].get('values', {})
    namespace = obj['metadata']['namespace']
    return (values.get('scopedRBAC') and namespace == values.get('scopedNamespace') or
            namespace in values.get('app', {}).get('targetNamespaces', []))


def normalize_objects(release, objects, engine):
    for obj in objects:
        kind = obj['kind']
        meta = obj['metadata']
        if obj['apiVersion'] in ('apps/v1', 'batch/v1', 'v1'):
            omit_null_fields(obj)
        if kind == 'Secret' and (obj.get('data') or obj.get('stringData')):
            raise ValueError(f"{release['name']}: do not render Secret values; supply external Secret references")
        hooks = (meta.get('annotations') or {}).get('helm.sh/hook')
        if hooks and engine == 'argocd':
            events = {event.strip() for event in hooks.split(',')}
            if events <= {'pre-delete', 'post-delete', 'pre-rollback', 'post-rollback', 'test', 'test-success'}:
                continue
        if kind not in CLUSTER_KINDS:
            if not meta.get('namespace'):
                meta['namespace'] = release['namespace']
            elif meta['namespace'] != release['namespace'] and not delegated_rbac(release, obj):
                raise ValueError(f"{release['name']}: unapproved namespace for {kind}/{meta['name']}")
        elif meta.get('namespace'):
            raise ValueError(f"{release['name']}: unexpected namespace on cluster resource {kind}/{meta['name']}")
        yield obj


def render(site, releases):
    def template(release):
        cmd = ['helm', 'template', release['name'], release['chart'], '--namespace', release['namespace'],
               '--kube-version', site['target']['kubeVersion'], '--include-crds', '--skip-tests']
        for path in release['values']:
            cmd.extend(['--values', path])
        return subprocess.check_output(cmd)

    owners, manifests = {}, {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for release, stream in zip(releases, pool.map(template, releases, buffersize=4)):
            name = release['name']
            objects = list(normalize_objects(release, parse(stream), site['delivery']['engine']))
            if not objects:
                raise ValueError(f'Refusing empty release: {name}')
            for obj in objects:
                key = identity(obj)
                if key in owners:
                    raise ValueError(f'Conflicting resource owners {owners[key]} and {name}: {key}')
                owners[key] = name
            manifests[name] = objects
    return manifests


def dump(manifests, stream):
    objects = (obj for release in manifests.values() for obj in release)
    yaml.dump_all(objects, stream=stream, Dumper=DUMPER, explicit_start=True, allow_unicode=True)


def images(data):
    if isinstance(data, list):
        for item in data:
            yield from images(item)
    elif isinstance(data, dict):
        for key, value in data.items():
            if key in ('image', 'imageName') and isinstance(value, str) and value:
                yield value
            elif key != 'openAPIV3Schema':
                yield from images(value)


def inventory(manifests):
    groups = {}
    for name, objects in manifests.items():
        entry = CATALOG[name]
        group = groups.setdefault(entry['profile'], set())
        group.update(images(objects))
        group.update(entry.get('images', []))
    return groups
