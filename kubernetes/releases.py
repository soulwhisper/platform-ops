"""Render customer extensions or operate on a single approved SKS workload API."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import yaml

ROOT = Path(__file__).resolve().parent
CACHE = ROOT.parent / '.cache' / 'charts'
LOCK = yaml.safe_load((ROOT / 'charts.lock.yaml').read_text())
CATALOG = yaml.safe_load((ROOT / 'profiles.yaml').read_text())
CATALOG.update(yaml.safe_load((ROOT / 'telemetry.yaml').read_text()))
CONTRACT = yaml.safe_load((ROOT.parent / 'compatibility.yaml').read_text())
PROFILES = {profile for release in CATALOG.values() for profile in release.get('profiles', ['core'])}


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def verify(file, digest):
    checksum = hashlib.sha256()
    with file.open('rb') as stream:
        while chunk := stream.read(256 * 1024):
            checksum.update(chunk)
    if checksum.hexdigest() != digest:
        sys.exit(f'Digest mismatch: {file}')


def archive(pin):
    url = pin['chart']
    if url.startswith('https://') and not url.endswith(f"-{pin['version']}.tgz"):
        sys.exit(f'Chart URL and locked version disagree: {url}')
    return CACHE / (pin['sha256'] + '.tgz')


def fetch(pin):
    target = archive(pin)
    if target.exists():
        verify(target, pin['sha256'])
        return
    with tempfile.TemporaryDirectory(dir=CACHE) as staging:
        run('helm', 'pull', pin['chart'], '--version', pin['version'], '--destination', staging)
        file, = Path(staging).glob('*.tgz')
        verify(file, pin['sha256'])
        file.replace(target)


def prepare():
    CACHE.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(fetch, LOCK.values()))
    dashboards = ROOT / 'dashboards'
    run('vendir', 'sync', '--locked', cwd=dashboards)
    boards = run('kubectl', 'kustomize', dashboards, stdout=subprocess.PIPE).stdout
    (ROOT / 'resources/boards.yaml').write_bytes(boards)


def multica_hostname(values):
    url = values.get('multica')
    for key in ('backend', 'config', 'appUrl'):
        url = url.get(key) if isinstance(url, dict) else None
    if not isinstance(url, str) or not url:
        sys.exit('Set values.multica.backend.config.appUrl for multica-route')
    domain = values.get('edge', {}).get('domain')
    if not isinstance(domain, str) or not domain:
        sys.exit('Set values.edge.domain for multica-route')
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError:
        sys.exit('Invalid Multica appUrl')
    if parsed.scheme != 'https' or parsed.username is not None or port not in (None, 443):
        sys.exit('Multica appUrl must use HTTPS on port 443 without credentials')
    hostname = parsed.hostname or ''
    label, _, parent = hostname.partition('.')
    # The gateway certificate covers exactly one DNS label above the site domain.
    if parent != domain or not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label):
        sys.exit(f'Multica appUrl must match the Gateway certificate *.{domain} with exactly one label')
    return hostname


def remote_write(endpoint, path):
    if not isinstance(endpoint, str) or not re.fullmatch(r'https://[a-zA-Z0-9.-]+(?::[0-9]+)?/?', endpoint):
        sys.exit('Set externalTelemetry to an HTTPS origin without credentials or a path')
    return {
        'extraVolumes': [{'name': 'telemetry', 'secret': {'secretName': 'telemetry-client'}}],
        'extraVolumeMounts': [{'name': 'telemetry', 'mountPath': '/telemetry', 'readOnly': True}],
        'remoteWrite': [{'url': endpoint.rstrip('/') + path, 'tlsCAFile': '/telemetry/ca.crt',
                         'bearerTokenFile': '/telemetry/token'}],
    }


def check_site(site):
    if site.get('target') != CONTRACT['deploymentTarget']:
        sys.exit('Only a customer-sks workload site is supported')
    if not re.fullmatch(r'1\.\d+\.\d+', str(site.get('kubeVersion', ''))):
        sys.exit('Pin the customer Kubernetes kubeVersion as major.minor.patch')
    arches = site.get('workloadArchitectures')
    if not isinstance(arches, list) or not arches or not set(arches) <= {'amd64', 'arm64'}:
        sys.exit('List the customer workloadArchitectures: amd64 and/or arm64')
    if os.environ.get('PLATFORM_OFFLINE') == '1':
        lock = json.loads((ROOT.parent / 'offline/manifest.json').read_text())
        if not set(arches) <= set(lock['workload_arches']):
            sys.exit('Offline images do not cover the selected workload architectures')


def check_langfuse(values):
    # Connection locations only. The profile binds Secrets and disables local storage.
    def fields(mapping, prefix=''):
        for key, value in mapping.items():
            path = prefix + key
            if isinstance(value, dict) and value:
                yield from fields(value, path + '.')
            else:
                yield path, value

    flat = dict(fields(values))
    if set(flat) != {'langfuse.nextauth.url', 'postgresql.host', 'redis.host', 'clickhouse.host',
                     's3.endpoint', 's3.bucket', 's3.region'} or not all(isinstance(v, str) and v for v in flat.values()):
        sys.exit('Supply only the external Langfuse connection fields from the site example')
    for field in ('langfuse.nextauth.url', 'clickhouse.host', 's3.endpoint'):
        if not re.fullmatch(r'https://[a-zA-Z0-9.-]+(?::[0-9]+)?/?', flat[field]):
            sys.exit(f'Langfuse {field} requires an HTTPS origin')


def plan(site, selected):
    check_site(site)
    profiles = set(site.get('profiles', ['core']))
    if 'observability-full' in profiles:
        profiles.add('observability')
    if not profiles or not profiles <= PROFILES:
        sys.exit(f'Select profiles from: {sorted(PROFILES)}')
    if {'observability-full', 'external-telemetry'} <= profiles:
        sys.exit('Select only one of observability-full and external-telemetry')
    enabled, skipped = set(site.get('enable', [])), set(site.get('skip', []))
    values = site.get('values', {})
    unknown = (enabled | skipped | set(values) | selected) - CATALOG.keys()
    conflicts = (enabled | selected) & skipped
    if unknown or conflicts:
        sys.exit(f'Unknown or conflicting releases: {sorted(unknown | conflicts)}')
    if 'multica-route' in selected and not {'edge', 'multica'} <= selected:
        sys.exit('Select edge and multica together with multica-route')
    active = {name for name, release in CATALOG.items()
              if profiles.intersection(release.get('profiles', ['core'])) and name not in skipped}
    inactive = (enabled | selected) - active
    if inactive:
        sys.exit(f'Select the corresponding profiles for: {sorted(inactive)}')
    for name, release in CATALOG.items():
        if name not in active or selected and name not in selected:
            continue
        if release.get('optional') and name not in enabled:
            if name in selected:
                sys.exit(f'Enable {name} in the site configuration first')
            continue
        overlay = values.get(name, {})
        if name == 'multica-route':
            if not {'edge', 'multica'} <= active:
                continue
            hostname = multica_hostname(values)
            overlay = dict(values['edge'], hostname=hostname)
            if overlay.get('mode') not in CONTRACT['interfaces']['routing']:
                sys.exit('Select an existing gateway or ingress for Multica')
        if release.get('site') and not overlay:
            sys.exit(f'Site values required: {name}')
        if name == 'external-dns' and not (overlay.get('domainFilters') and overlay.get('txtOwnerId')):
            sys.exit('Scope ExternalDNS to a delegated zone and a unique owner')
        if name == 'external-dns' and values.get('edge', {}).get('mode') == 'ingress':
            overlay = {'sources': ['ingress'], **overlay}
        if name == 'postgres' and 'plugin-barman-cloud' not in enabled:
            sys.exit('Enable plugin-barman-cloud for scheduled PostgreSQL backups')
        if name == 'langfuse':
            check_langfuse(overlay)
        if name == 'victoria-metrics-agent' and not overlay.get('config', {}).get('scrape_configs'):
            sys.exit('Provide explicit customer scrape targets for external-telemetry')
        if release.get('chart') == 'resources':
            chart = ROOT / 'resources'
        else:
            pin = LOCK[name]
            chart = archive(pin)
            verify(chart, pin['sha256'])
        layers = [release.get('values')]
        layers.extend(v for profile, v in release.get('when', {}).items() if profile in profiles)
        if 'external-telemetry' in profiles and 'writePath' in release:
            layers.append(remote_write(site.get('externalTelemetry'), release['writePath']))
        layers.append(overlay)
        yield name, chart, release['namespace'], layers


def check_target(site, config, names):
    # First check the locally supplied credentials, before making any API request.
    cli = ['kubectl', '--kubeconfig', str(config)]
    view = json.loads(run(*cli, 'config', 'view', '-o', 'json', stdout=subprocess.PIPE).stdout)
    if len(view.get('clusters') or []) != 1 or len(view.get('contexts') or []) != 1:
        sys.exit('Supply a single-cluster, single-context customer kubeconfig')
    cluster = view['clusters'][0]['cluster']
    server = cluster['server']
    if server != site.get('server') or not re.fullmatch(r'https://[a-zA-Z0-9.-]+(?::\d+)?/?', server):
        sys.exit('Kubeconfig does not match the selected site API')
    if not site.get('context') or view.get('current-context') != site['context'] or cluster.get('insecure-skip-tls-verify'):
        sys.exit('Require the pinned customer SKS context and verified TLS')
    uid = site.get('namespaceUID', '')
    if not re.fullmatch(r'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}', str(uid)):
        sys.exit('Pin namespaceUID from the customer networking-system namespace')
    os.environ['KUBECONFIG'] = str(config)

    def get(*args):
        return run(*cli, '--request-timeout=15s', 'get', *args, text=True, stdout=subprocess.PIPE).stdout

    if get('namespace', CONTRACT['identityNamespace'], '-o', 'jsonpath={.metadata.uid}') != uid:
        sys.exit('Customer SKS namespace identity mismatch; re-approve rebuilt clusters')
    version = json.loads(get('--raw=/version'))['gitVersion']
    if not re.fullmatch(r'v' + re.escape(site['kubeVersion']) + r'(?:[-+].*)?', version):
        sys.exit('Requalify the customer Kubernetes version before deployment')
    values = site.get('values', {})
    if 'multica-route' in names:
        edge = values['edge']
        if edge['mode'] == 'gateway':
            gateway = json.loads(get('gateways.gateway.networking.k8s.io', edge['gateway'],
                                     '-n', 'networking-system', '-o', 'json'))
            hostname = multica_hostname(values)
            if not any(listener['name'] == edge['listener'] and listener['protocol'] == 'HTTPS'
                       and listener['port'] == 443 and listener.get('hostname') in (None, hostname, '*.' + edge['domain'])
                       for listener in gateway['spec']['listeners']):
                sys.exit('Gateway lacks the selected HTTPS listener for Multica on port 443')
        else:
            get('ingressclass', edge['ingressClass'])
            namespace = ['-n', 'servitor-apps']
            if get('secret', edge['tlsSecret'], *namespace, '-o', 'jsonpath={.type}') != 'kubernetes.io/tls':
                sys.exit('Expected a TLS Secret for Multica')
            service = edge['annotations'].get(edge.get('entryServiceAnnotation'))
            if not service or get('service', service, *namespace, '-o', 'jsonpath={.spec.type}') != 'LoadBalancer':
                sys.exit('Bind Ingress to an existing LoadBalancer entry Service')
    storage = set()
    if 'postgres' in names:
        storage.add(values['postgres']['storageClass'])
    if 'application-backup' in names:
        backup = values['application-backup']
        storage.add(backup['storageClass'])
        get('volumesnapshotclasses.snapshot.storage.k8s.io', backup['snapshotClass'])
        get('pvc', backup['sourcePVC'], '-n', 'servitor-apps')
    if 'multica' in names:
        persistence = values['multica']['backend'].get('uploads', {}).get('persistence', {})
        if persistence.get('storageClass'):
            storage.add(persistence['storageClass'])
    for name in sorted(storage):
        get('storageclass', name)
    # An omitted profile does not uninstall its releases. A mode switch needs
    # an approved retirement of the former agent before starting the new one.
    agents = {'victoria-metrics-agent', 'victoria-metrics-k8s-stack'}
    if names & agents:
        other, = agents - names
        current = run('helm', 'list', '--namespace', 'monitoring-system', '--short',
                      '--deployed', '--pending', '--failed', '--uninstalling', '--filter', f'^{other}$',
                      text=True, stdout=subprocess.PIPE).stdout
        if current.strip():
            sys.exit(f'Retire {other} before changing telemetry profiles')


def collect_images(data):
    if isinstance(data, list):
        for item in data:
            yield from collect_images(item)
    elif isinstance(data, dict):
        for key, value in data.items():
            if key in ('image', 'imageName') and isinstance(value, str) and value:
                yield value
            elif key != 'openAPIV3Schema':
                yield from collect_images(value)


def deploy(command, directory, site, selected, images):
    # Never inherit a cluster, namespace override or credentials from the shell.
    for key in list(os.environ):
        if key.startswith('HELM_KUBE') or key in ('HELMFILE_KUBE_CONTEXT', 'HELMFILE_NAMESPACE', 'HELM_NAMESPACE'):
            del os.environ[key]
    os.environ['KUBECONFIG'] = os.devnull
    with tempfile.TemporaryDirectory() as work:
        releases = []
        for name, chart, namespace, layers in plan(site, selected):
            # Plain files keep embedded Chaski templates out of Helmfile's template engine.
            paths = []
            for index, layer in enumerate(layers):
                if layer:
                    path = Path(work) / f'{name}-{index}.yaml'
                    path.write_text(json.dumps(layer))
                    paths.append(str(path))
            releases.append(dict(name=name, namespace=namespace, chart=str(chart), values=paths))
        if not releases:
            sys.exit('No releases selected')
        state = Path(work) / 'plan.yaml'
        state.write_text(json.dumps({'plan': releases}))
        helmfile = ['helmfile', '--file', ROOT / 'helmfile.yaml.gotmpl', '--state-values-file', state, '--skip-deps']
        live = command in ('install', 'preflight')
        if live:
            domains = r'example\.(org|com|net)\b' if site.get('useExampleLab') is True else r'example\.(internal|org|com|net)\b'
            if not directory.is_absolute() or re.search(domains, json.dumps(site)):
                sys.exit('Use an absolute private site path and replace example endpoints (or opt into the ops-01 lab)')
        # Resolve all charts against the approved customer version before any live request.
        inventory = command == 'images' or live and os.environ.get('PLATFORM_OFFLINE') == '1'
        output = subprocess.PIPE if inventory else None if command == 'render' else subprocess.DEVNULL
        manifest = run(*helmfile, 'template', '--kube-version', site['kubeVersion'], '--include-crds', stdout=output).stdout
        if inventory:
            for obj in yaml.load_all(manifest, Loader=getattr(yaml, 'CBaseLoader', yaml.BaseLoader)):
                images.update(collect_images(obj))
            if live and images:
                run(sys.executable, ROOT.parent / 'scripts/offline/bundle.py', 'check-images',
                    input='\n'.join(sorted(images)) + '\n', text=True)
        if live:
            config = directory / 'kubeconfig'
            check_target(site, config, {release['name'] for release in releases})
            if command == 'install':
                run(*helmfile, '--kubeconfig', config, '--kube-context', site['context'],
                    'sync', '--reset-values', '--hide-notes')
            else:
                print('Customer SKS target and selected prerequisites verified')


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('prepare')
    for command in ('install', 'preflight', 'render', 'images'):
        sub = commands.add_parser(command)
        if command in ('install', 'preflight'):
            sub.add_argument('site', type=Path)
        else:
            sub.add_argument('--site', type=Path)
        sub.add_argument('names', nargs='*', metavar='NAME')
    args = parser.parse_args()
    if args.command == 'prepare':
        prepare()
        return
    if args.site is None and args.names and args.names[0] not in CATALOG:
        args.site = Path(args.names.pop(0))
    settings = args.site / 'site.yaml' if args.site is not None else ROOT / 'site.example.yaml'
    site = yaml.safe_load(settings.read_text())
    selected = set(args.names)
    if args.site is None:
        # Exercise all compatible examples; never render two agents into the same cluster.
        exclude = 'observability-full' if 'victoria-metrics-agent' in selected else 'external-telemetry'
        site['profiles'] = PROFILES - {exclude}
        site['skip'] = []
        site['enable'] = [k for k, v in CATALOG.items() if v.get('optional') and exclude not in v.get('profiles', [])]
    images = set()
    deploy(args.command, args.site, site, selected, images)
    if args.command == 'images':
        if args.site is None:
            # The public inventory cannot export a private, site-built Grafana image.
            images.discard(site['values']['observability']['grafanaImage'])
            if not selected:
                external = dict(site, profiles=['external-telemetry'], enable=['victoria-logs-collector'])
                deploy('images', None, external, set(), images)
        print(*sorted(images), sep='\n')


if __name__ == '__main__':
    main()
