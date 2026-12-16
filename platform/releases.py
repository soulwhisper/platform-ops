"""Build a chart cache on a connected host; render and install without chart repositories."""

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


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def verify(file, digest):
    with file.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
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
        url = pin['chart']
        if url.startswith('oci://'):
            run('helm', 'pull', url, '--version', pin['version'], '--destination', staging)
            file, = Path(staging).glob('*.tgz')
        else:
            file = Path(staging) / 'chart.tgz'
            run('curl', '--proto', '=https', '-fsSL', '--retry', '3', url, '-o', file)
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
        sys.exit('Set infra.values.multica.backend.config.appUrl for multica-route')
    domain = values.get('edge', {}).get('domain')
    if not isinstance(domain, str) or not domain:
        sys.exit('Set infra.values.edge.domain for multica-route')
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


def plan(role, site, selected):
    catalog = yaml.safe_load((ROOT / f'{role}.yaml').read_text())
    enabled, skipped = set(site['enable']), set(site['skip'])
    unknown = (enabled | skipped | set(site['values']) | set(selected)) - catalog.keys()
    if unknown or enabled & skipped or set(selected) & skipped:
        sys.exit(f'Unknown or conflicting releases: {unknown | (enabled & skipped) | (set(selected) & skipped)}')
    if 'multica-route' in selected and not {'edge', 'multica'}.issubset(selected):
        sys.exit('Select edge and multica together with multica-route')
    for name, release in catalog.items():
        if selected and name not in selected or name in skipped:
            continue
        if release.get('optional') and name not in enabled:
            if name in selected:
                sys.exit(f'Enable {name} in the site configuration first')
            continue
        overlay = site['values'].get(name, {})
        if name == 'multica-route':
            if skipped & {'edge', 'multica'}:
                continue
            overlay = {'hostname': multica_hostname(site['values'])}
        if release.get('site') and not overlay:
            sys.exit(f'Site values required: {name}')
        if name == 'external-dns' and not (overlay.get('domainFilters') and overlay.get('txtOwnerId')):
            sys.exit('Scope ExternalDNS to a delegated zone and a unique owner')
        if name == 'postgres' and 'plugin-barman-cloud' not in enabled:
            sys.exit('Enable plugin-barman-cloud for scheduled PostgreSQL backups')
        if name == 'seaweedfs':
            storage = overlay['master']['data']['storageClass']
            if not storage or not overlay['filer']['data']['storageClass'] or not overlay['volume']['dataDirs'] or not all(
                d.get('storageClass') and d['type'] == 'persistentVolumeClaim' for d in overlay['volume']['dataDirs']
            ):
                sys.exit('Select enterprise CSI storage for every SeaweedFS component')
        if release.get('chart') == 'resources':
            chart = ROOT / 'resources'
        else:
            pin = LOCK[name]
            chart = archive(pin)
            verify(chart, pin['sha256'])
        yield name, chart, release['namespace'], release.get('values', {}), overlay


def check_target(role, site, config):
    # Do not fall back to the controller's current context or the mise RKE2 default.
    kubectl = ['kubectl', '--kubeconfig', config]
    server = run(*kubectl, 'config', 'view', '--minify', '-o', 'jsonpath={.clusters[0].cluster.server}', stdout=subprocess.PIPE, text=True).stdout
    if server != site['server'] or not server.startswith('https://'):
        sys.exit('Kubeconfig does not match the selected site API')
    nodes = json.loads(run(*kubectl, 'get', 'nodes', '-o', 'json', stdout=subprocess.PIPE).stdout)['items']
    os_name = 'Talos' if role == 'infra' else 'Ubuntu 22.04'
    if not nodes or not all(os_name in node['status']['nodeInfo']['osImage'] for node in nodes):
        sys.exit(f'Expected {os_name} nodes for {role}')


def collect_images(data):
    if isinstance(data, list):
        for item in data:
            yield from collect_images(item)
    elif isinstance(data, dict):
        for key, value in data.items():
            if key == 'image' and isinstance(value, str) and value:
                yield value
            elif key != 'openAPIV3Schema':
                yield from collect_images(value)


def deploy(args):
    role = args.role
    example = args.site is None
    directory = args.site or ROOT
    settings = directory / ('site.example.yaml' if example else 'site.yaml')
    site = yaml.safe_load(settings.read_text())[role]
    if example:
        # Exercise every optional chart during release assembly.
        catalog = yaml.safe_load((ROOT / f'{role}.yaml').read_text())
        site['enable'] = [k for k, v in catalog.items() if v.get('optional')]
    releases = list(plan(role, site, args.names))
    config = directory / role / 'kubeconfig'
    if args.command == 'install':
        if example or not directory.is_absolute() or re.search(r'example\.(org|com|net)\b', json.dumps(site)):
            sys.exit('Use a private absolute site path with real endpoints')
        check_target(role, site, config)
    images = set()
    with tempfile.TemporaryDirectory() as work:
        commands = []
        for name, chart, ns, defaults, overlay in releases:
            print(f'{role}/{ns}: {name}', file=sys.stderr)
            flags = ['--namespace', ns]
            for index, values in enumerate((defaults, overlay)):
                if values:
                    path = Path(work) / f'{name}-{index}.yaml'
                    path.write_text(json.dumps(values))
                    flags.extend(['-f', path])
            manifest = run('helm', 'template', name, chart, *flags, '--kube-version', '1.37.0', '--include-crds', stdout=subprocess.PIPE).stdout
            if args.command == 'render':
                sys.stdout.buffer.write(manifest + b'\n')
            elif args.command == 'images':
                # CRD enums include bare '=' and other YAML 1.1 implicit tags.
                # Image discovery needs scalar strings, not type coercion.
                for obj in yaml.load_all(manifest, Loader=yaml.CBaseLoader):
                    images.update(collect_images(obj))
            commands.append(['helm', 'upgrade', '--install', name, chart, *flags, '--kubeconfig', config,
                             '--create-namespace', '--reset-values', '--wait', '--wait-for-jobs', '--timeout', '10m', '--hide-notes'])
        if args.command == 'install':
            # Validate every chart before mutating the first namespace.
            for cmd in commands:
                run(*cmd)
        elif args.command == 'images':
            print(*sorted(images), sep='\n')


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('prepare')
    for command in ('install', 'render', 'images'):
        sub = commands.add_parser(command)
        roles = sub.add_subparsers(dest='role', required=True)
        for role in ('infra', 'gpu'):
            target = roles.add_parser(role)
            target.add_argument('site' if command == 'install' else '--site', type=Path)
            target.add_argument('names', nargs='*')
    args = parser.parse_args()
    if args.command == 'prepare':
        prepare()
    else:
        deploy(args)


if __name__ == '__main__':
    main()
