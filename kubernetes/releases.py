"""Prepare digest-pinned charts or deploy a private RKE2 site using offline Helmfile."""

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


def plan(site, selected):
    profiles = set(site.get('profiles', ['core']))
    if not profiles or not profiles <= PROFILES:
        sys.exit(f'Select profiles from: {sorted(PROFILES)}')
    if {'observability', 'external-telemetry'} <= profiles:
        sys.exit('Select only one of observability and external-telemetry')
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
            overlay = {'hostname': multica_hostname(values)}
        if release.get('site') and not overlay:
            sys.exit(f'Site values required: {name}')
        if name == 'external-dns' and not (overlay.get('domainFilters') and overlay.get('txtOwnerId')):
            sys.exit('Scope ExternalDNS to a delegated zone and a unique owner')
        if name == 'postgres' and 'plugin-barman-cloud' not in enabled:
            sys.exit('Enable plugin-barman-cloud for scheduled PostgreSQL backups')
        if name == 'seaweedfs':
            volumes = overlay.get('volume', {}).get('dataDirs')
            if not all(overlay.get(part, {}).get('data', {}).get('storageClass') for part in ('master', 'filer')) or not volumes or not all(
                d.get('storageClass') and d.get('type') == 'persistentVolumeClaim' for d in volumes
            ):
                sys.exit('Select enterprise CSI storage for every SeaweedFS component')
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
    # Do not let ambient Helm flags redirect sync away from the API checked below.
    for key in list(os.environ):
        if key.startswith('HELM_KUBE') or key in ('HELMFILE_KUBE_CONTEXT', 'HELMFILE_NAMESPACE'):
            del os.environ[key]
    os.environ['KUBECONFIG'] = str(config)
    kubectl = ['kubectl', '--kubeconfig', config]
    server = run(*kubectl, 'config', 'view', '--minify', '-o', 'jsonpath={.clusters[0].cluster.server}',
                 stdout=subprocess.PIPE, text=True).stdout
    if server != site['server'] or not server.startswith('https://'):
        sys.exit('Kubeconfig does not match the selected site API')
    nodes = json.loads(run(*kubectl, 'get', 'nodes', '-o', 'json', stdout=subprocess.PIPE).stdout)['items']
    if not nodes or not all('Ubuntu 22.04' in node['status']['nodeInfo']['osImage'] for node in nodes):
        sys.exit('Expected Ubuntu 22.04 nodes')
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
        if command == 'install':
            domains = r'example\.(org|com|net)\b' if site.get('useExampleLab') is True else r'example\.(internal|org|com|net)\b'
            if not directory.is_absolute() or re.search(domains, json.dumps(site)):
                sys.exit('Use an absolute private site path and replace example endpoints (or opt into the ops-01 lab)')
            config = directory / 'kubeconfig'
            check_target(site, config, {release['name'] for release in releases})
            helmfile.extend(['--kubeconfig', config])
        # Validate every selected chart before mutating the first namespace.
        output = {'images': subprocess.PIPE, 'install': subprocess.DEVNULL, 'render': None}[command]
        manifest = run(*helmfile, 'template', '--kube-version', '1.37.0', '--include-crds', stdout=output).stdout
        if command == 'install':
            run(*helmfile, 'sync', '--reset-values', '--hide-notes')
        elif command == 'images':
            # CRD enums may contain bare '=' and other YAML 1.1 implicit tags.
            for obj in yaml.load_all(manifest, Loader=getattr(yaml, 'CBaseLoader', yaml.BaseLoader)):
                images.update(collect_images(obj))


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('prepare')
    for command in ('install', 'render', 'images'):
        sub = commands.add_parser(command)
        if command == 'install':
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
        exclude = 'observability' if 'victoria-metrics-agent' in selected else 'external-telemetry'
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
                external = dict(site, profiles=['external-telemetry'], enable=[])
                deploy('images', None, external, set(), images)
        print(*sorted(images), sep='\n')


if __name__ == '__main__':
    main()
