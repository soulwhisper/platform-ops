"""Controller-side test profile. Only the active subcommand contacts Kubernetes."""

import argparse
import gzip
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml

from offline.bundle import assets, controller_arch, extract_binary, fetch, file_hash, require

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'kubernetes/profiles/test.yaml'


def install_tools(directory):
    require(os.environ.get('PLATFORM_OFFLINE') != '1', 'Use the bundled tools when offline')
    pins = assets(lambda name: (ROOT / name).open('rb'), controller_arch(), {'test'})
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory) as work:
        for name, pin in pins.items():
            if pin.profile == 'test':
                archive = Path(work) / Path(name).name
                fetch(archive, pin.url, pin.sha)
                binary = archive.with_name(archive.name.removesuffix('.tar.gz'))
                extract_binary(archive, pin.binary, binary)
                binary.replace(directory / binary.name)
                archive.unlink()


def standalone(schema, definitions):
    # Include only the transitive references used by this Kubernetes kind.
    used = {}
    pending = [schema]
    while pending:
        node = pending.pop()
        if isinstance(node, dict):
            ref = node.get('$ref')
            if isinstance(ref, str):
                key = ref.removeprefix('#/definitions/')
                if key not in used:
                    used[key] = definitions[key]
                    pending.append(used[key])
            pending.extend(node.values())
        elif isinstance(node, list):
            pending.extend(node)
    return dict(schema, definitions=used)


def materialize_schemas(directory, catalog, kinds):
    path = ROOT / catalog['file']
    require(file_hash(path) == catalog['sha256'], 'Schema archive checksum mismatch')
    with gzip.open(path) as stream:
        registry = json.load(stream)
    builtin = {}
    for schema in registry['definitions'].values():
        for gvk in schema.get('x-kubernetes-group-version-kind', []):
            version = gvk['version']
            group = gvk['group'] or version
            builtin[f"{group}/{gvk['kind'].lower()}_{version}.json"] = schema
    for name in sorted(kinds):
        if name in builtin:
            schema = standalone(builtin[name], registry['definitions'])
        else:
            require(name in registry['custom'], f'Unpinned resource schema: {name}')
            schema = registry['custom'][name]
        target = directory / name
        target.parent.mkdir(exist_ok=True)
        with target.open('w') as stream:
            json.dump(schema, stream)


def validate(args, catalog, directory):
    schemas = catalog['schemas']
    require(args.kube_version in schemas['versions'], f"Pinned Kubernetes versions: {schemas['versions']}")
    manifest = args.file
    if not manifest:
        manifest = directory / 'rendered.yaml'
        with manifest.open('wb') as stream:
            shutil.copyfileobj(sys.stdin.buffer, stream)
    kinds = set()
    rules = []
    with manifest.open('rb') as stream:
        for obj in yaml.load_all(stream, Loader=getattr(yaml, 'CSafeLoader', yaml.SafeLoader)):
            if obj is None:
                continue
            api = obj['apiVersion']
            group, _, version = api.partition('/')
            kinds.add(f"{group}/{obj['kind'].lower()}_{version or group}.json")
            if (args.fixtures and api == 'monitoring.coreos.com/v1' and obj['kind'] == 'PrometheusRule'
                    and obj['metadata']['name'] == 'platform-health'):
                rules.append(obj['spec'])
    require(kinds, 'No rendered resources to validate')
    materialize_schemas(directory, schemas, kinds)
    location = directory / '{{ .Group }}/{{ .ResourceKind }}_{{ .ResourceAPIVersion }}.json'
    subprocess.run(['kubeconform', '-strict', '-summary', '-kubernetes-version', args.kube_version,
                    '-schema-location', location, manifest.resolve()], check=True)
    if args.fixtures:
        require(len(rules) == 1, 'Expected one rendered PrometheusRule/platform-health for fixtures')
        subprocess.run(['kyverno', 'test', catalog['policies']], cwd=ROOT, check=True)
        (directory / 'rules.yaml').write_text(yaml.safe_dump(rules[0]))
        shutil.copyfile(ROOT / catalog['alerts'], directory / 'test.yaml')
        subprocess.run(['vmalert-tool', 'unittest', '--files=test.yaml'], cwd=directory, check=True)


def isolated_config(site, target, directory):
    source = site / 'test.kubeconfig'
    mode = source.lstat()
    require(stat.S_ISREG(mode.st_mode) and stat.S_IMODE(mode.st_mode) == 0o600
            and mode.st_uid == os.getuid() and mode.st_nlink == 1, 'Require private test.kubeconfig (0600)')
    config = yaml.safe_load(source.read_bytes())
    context, = config['contexts']
    cluster, = config['clusters']
    user, = config['users']
    require(config['current-context'] == context['name'] == target['context']
            and context['context']['cluster'] == cluster['name']
            and context['context']['user'] == user['name'], 'Test context mismatch')
    endpoint = cluster['cluster']
    require(endpoint['server'] == target['server'] and endpoint['server'].startswith('https://')
            and set(endpoint) <= {'server', 'certificate-authority-data'}, 'Expected pinned HTTPS test server')
    require(set(user['user']) in ({'token'}, {'client-certificate-data', 'client-key-data'})
            and all(user['user'].values()), 'Use embedded test credentials, not plugins or file references')
    # Freeze the validated config for both clients; ignore ambient and in-cluster credentials.
    path = directory / 'kubeconfig'
    path.touch(mode=0o600)
    path.write_text(json.dumps(config))
    return {'KUBECONFIG': str(path), 'HOME': str(directory), 'PATH': os.environ['PATH']}


def admission(args, suite, directory):
    site = yaml.safe_load((args.site / 'site.yaml').read_bytes())
    target = site['target']
    require(site.get('profiles', {}).get('test', {}).get('provider') in ('managed', 'existing'),
            'Explicitly select a managed or existing test profile on an isolated site')
    require(args.authorize_uid and args.authorize_uid == target['namespaceUID'], 'Site UID not authorized')
    env = isolated_config(args.site, target, directory)
    identity = json.loads(subprocess.check_output([
        'kubectl', '--request-timeout=15s', 'get', 'namespace', '-o', 'json', '--', target['identityNamespace'],
    ], env=env))['metadata']
    require(identity['uid'] == args.authorize_uid and identity.get('labels', {}).get(
        'platform-ops/allow-active-tests') == 'true', 'Wrong cluster or missing active-test authorization label')
    policy = yaml.safe_load((ROOT / suite['policy']).read_bytes())
    pod = yaml.safe_load((ROOT / suite['pod']).read_bytes())
    for resource, kind in ((policy, 'NamespacedValidatingPolicy'), (pod, 'Pod')):
        require(resource['kind'] == kind and 'namespace' not in resource['metadata'],
                f'Expected namespace-free {kind} fixture')
    policy['spec']['validationActions'] = ['Deny']
    (directory / 'policy.yaml').write_text(yaml.safe_dump(policy))
    (directory / 'compliant.yaml').write_text(yaml.safe_dump(pod))
    pod['spec']['hostPID'] = True
    (directory / 'host-pid.yaml').write_text(yaml.safe_dump(pod))
    shutil.copyfile(ROOT / suite['test'], directory / 'chainsaw-test.yaml')
    subprocess.run(['chainsaw', 'test', '--test-dir', '.'], cwd=directory, env=env, check=True)


def main():
    catalog = yaml.safe_load(CATALOG.read_bytes())
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    tools = commands.add_parser('tools', help='Download checksum-locked test binaries on a connected host')
    tools.add_argument('--bin', type=Path, required=True)
    static = commands.add_parser('static', help='Check rendered YAML without a cluster')
    static.add_argument('--file', type=Path, help='Rendered YAML (default: stdin)')
    static.add_argument('--kube-version', required=True)
    static.add_argument('--fixtures', action='store_true', help='Run the full example policy and alert fixtures')
    active = commands.add_parser('active', help='Run a named suite against an authorized isolated test cluster')
    active.add_argument('site', type=Path)
    active.add_argument('--suite', choices=catalog['active'], required=True)
    active.add_argument('--authorize-uid', required=True)
    args = parser.parse_args()
    if args.command == 'tools':
        install_tools(args.bin)
        return
    with TemporaryDirectory() as work:
        if args.command == 'static':
            os.environ['KUBECONFIG'] = os.devnull
            validate(args, catalog['static'], Path(work))
        else:
            admission(args, catalog['active'][args.suite], Path(work))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        sys.exit(f'Acceptance: {exc}')
    except yaml.YAMLError:
        sys.exit('Acceptance: invalid YAML')
