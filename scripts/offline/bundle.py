"""Collect a profile-aware offline payload, build and verify a ZIP64 release, or import its images."""

import argparse
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
from typing import NamedTuple
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile


ROOT = Path(__file__).resolve().parents[2]
CPUS = {'amd64': 'x86_64', 'arm64': 'aarch64'}
HEX = r'[0-9a-f]{64}'
HOST = r'[a-z0-9]+(?:[.-][a-z0-9]+)*(?::[0-9]+)?'
MANIFEST = 'offline/manifest.json'
SUMS = 'checksums.sha256'
LAYOUT = 'offline/images'
OCI_METADATA = (f'{LAYOUT}/oci-layout', f'{LAYOUT}/index.json')
MODES = ('standard', 'full', 'minimal', 'selected')
PROFILE = r'[a-z][a-z0-9]*(?:-[a-z0-9]+)*'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(stream, target=None, name=''):
    h = hashlib.sha256()
    tail = b''
    while block := stream.read(1024 * 1024):
        if name and not name.startswith(('.cache/', 'offline/tools/', 'offline/wheels/',
                                         'offline/images/blobs/')):
            require(not re.search(rb'-{5}BEGIN [A-Z0-9 ]*PRIVATE KEY-{5}', tail + block),
                    f'Private key in {name}')
            tail = block[-80:]
        h.update(block)
        if target:
            target.write(block)
    return h.hexdigest()


def file_hash(path):
    with path.open('rb') as stream:
        return digest(stream)


def members(archive):
    roots, seen, paths = set(), set(), set()
    for item in archive.infolist():
        path = item.filename.removesuffix('/')
        parts = path.split('/')
        mode = stat.S_IFMT(item.external_attr >> 16)
        require(item.orig_filename == item.filename and not {'', '..', '.'}.intersection(parts)
                and re.fullmatch(r'[A-Za-z0-9_.+@%~/\-]+', path) and path not in seen
                and mode in (0, stat.S_IFDIR if item.is_dir() else stat.S_IFREG),
                f'Unsafe or duplicate ZIP member: {path}')
        roots.add(parts[0])
        seen.add(path)
        if item.is_dir():
            require(not item.file_size, f'Nonempty ZIP directory: {path}')
        else:
            require(len(parts) > 1, f'Missing release directory: {path}')
            paths.add('/'.join(parts[1:]))
    require(len(roots) == 1, 'Expected one release directory')
    root = roots.pop()
    require(re.fullmatch(r'platform-ops-v\d+\.\d+\.\d+', root), f'Invalid release: {root}')
    for path in paths:
        require(not any(str(parent) in paths for parent in Path(path).parents),
                f'ZIP file used as directory: {path}')
    return root, paths


def text(opener, name):
    with opener(name) as stream:
        limit = 16 * 1024 * 1024
        data = stream.read(limit + 1)
    require(len(data) <= limit, f'Oversized metadata: {name}')
    return data.decode()


def parse(data):
    def unique(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs), 'Duplicate JSON member')
        return result
    return json.loads(data, object_pairs_hook=unique)


def encode(value):
    return (json.dumps(value, indent=2, sort_keys=True) + '\n').encode()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def image_ref(value):
    # Normalize Docker short names before applying the site registry prefix.
    require(isinstance(value, str), 'Expected an image string')
    base, _, pin = value.partition('@')
    require('@' not in value or re.fullmatch('sha256:' + HEX, pin), f'Invalid digest: {value}')
    first, _, rest = base.partition('/')
    if not rest or not ('.' in first or ':' in first or first == 'localhost'):
        first, rest = 'docker.io', base
    if first == 'docker.io' and '/' not in rest:
        rest = 'library/' + rest
    repo, _, tag = rest.partition(':')
    require(re.fullmatch(HOST, first) and re.fullmatch(r'[a-z0-9]+(?:[._/-]+[a-z0-9]+)*', repo)
            and not {'.', '..', ''}.intersection(repo.split('/'))
            and (re.fullmatch(r'[\w][\w.-]{0,127}', tag, re.ASCII) or (pin and ':' not in rest))
            and (pin or tag != 'latest'), f'Expected versioned image: {value}')
    return first + '/' + rest + ('@' + pin if pin else '')


def images(content):
    return {image_ref(line.strip()) for line in content.splitlines() if line.strip()}


def profile_map(data):
    require(isinstance(data, dict), 'Expected an object mapping profiles to image lists')
    result = {}
    for role, refs in data.items():
        require(re.fullmatch(PROFILE, role) and isinstance(refs, list), f'Invalid profile: {role}')
        result[role] = sorted({image_ref(ref) for ref in refs})
    return result


def all_images(groups):
    return {ref for refs in groups.values() for ref in refs}


def release(opener, names):
    allow = '.github/field-pack.files'
    public = set(text(opener, allow).splitlines())
    require(public == set((ROOT / allow).read_text().splitlines()), 'Use the matching release allowlist')
    locks = {'kubernetes/charts.lock.yaml'} | {
        p for p in public if re.fullmatch(r'kubernetes/locks/[^/]+\.yaml', p)}
    definitions = {'kubernetes/profiles/secret.yaml', 'kubernetes/locks/secret.yaml',
                   'kubernetes/resources/templates/secret.yaml', 'docs/profiles/secret.md'}
    gateway = 'kubernetes/gateway-api.lock.yaml'
    inputs = {'.mise.toml', 'compatibility.yaml', 'scripts/offline/assets.json', gateway,
              'schemas/offline-manifest.schema.json', 'scripts/offline/run.sh', 'scripts/offline/bundle.py'}
    require(inputs | locks | {'justfile', allow} <= public, 'Incomplete public release')
    for path in inputs | locks | (public & definitions):
        require(text(opener, path) == (ROOT / path).read_text(), f'Use matching release pins: {path}')
    for path in public - definitions:
        require(not path.startswith(('offline/', '.cache/', 'site/')) and path != SUMS
                and not re.search(r'(^|/)(\.env(?!\.example$)|inventory\.ya?ml|kubeconfig|talosconfig|controlplane\.yaml|worker\.yaml|secrets?\.|id_rsa|id_ed25519)|\.kubeconfig(\.|$)|\.(key|pem|p12|pfx)$', path, re.I),
                f'Private or reserved path: {path}')
    public.update(('images.txt', 'profiles.json', 'kubernetes/resources/boards.yaml'))
    catalog = profile_map(parse(text(opener, 'profiles.json')))
    require(catalog.get('argocd') and all_images(catalog) == images(text(opener, 'images.txt')),
            'Expected Argo CD and complete profiles.json coverage of images.txt')
    for pin in parse(text(opener, 'scripts/offline/assets.json')).values():
        if 'profile' in pin:
            require(pin['profile'] in catalog, f'Missing tool profile in catalog: {pin["profile"]}')
    gateway_sha, = re.findall(rf'^sha256: ({HEX})$', text(opener, gateway), re.M)
    pins = {'.cache/gateway-api/standard.yaml': gateway_sha}
    for path in locks:
        data = text(opener, path)
        charts = re.findall(rf'^  sha256: ({HEX})$', data, re.M)
        require(charts and len(charts) == len(re.findall(r'^  chart:', data, re.M)),
                f'Missing or malformed chart hashes: {path}')
        pins.update({f'.cache/charts/{sha}.tgz': sha for sha in charts})
    public.update(pins)
    dashboards = {p for p in public if p.startswith('kubernetes/dashboards/source/') and p.endswith('.json')}
    if dashboards:
        sums = 'kubernetes/dashboards/SHA256SUMS'
        public.add(sums)
        for line in text(opener, sums).splitlines():
            sha, path = line.split('  ', 1)
            require(re.fullmatch(HEX, sha) and path in dashboards, f'Invalid dashboard checksum: {path}')
            dashboards.remove(path)
            pins[path] = sha
        require(not dashboards, f'Missing dashboard checksums: {sorted(dashboards)}')
    require(public == names, f'Unexpected or missing public files: {sorted(public ^ names)}')
    return pins, catalog


class Asset(NamedTuple):
    sha: str
    url: str
    profile: str | None
    binary: str


def assets(opener, arch, profiles):
    versions = dict(re.findall(r'^(\w+) = "([\d.]+)"$', text(opener, '.mise.toml'), re.M))
    versions.update(arch=arch, cpu=CPUS[arch], kyverno_arch='x86_64' if arch == 'amd64' else arch)
    result = {}
    for pattern, pin in parse(text(opener, 'scripts/offline/assets.json')).items():
        role = pin.get('profile')
        require(role in (None, 'argocd', 'test') and not (role and pattern.startswith('wheels/')),
                f'Invalid profile for {pattern}: {role}')
        if role and role not in profiles:
            continue
        path = 'offline/' + pattern.format(**versions)
        url = pin.get('url', '').format(**versions)
        binary = pin.get('binary', '').format(**versions).removeprefix('./')
        require(re.fullmatch(r'offline/(tools/[a-zA-Z0-9][\w.-]*|wheels/[\w.+-]+\.whl)', path)
                and path not in result and re.fullmatch(HEX, pin[arch])
                and (url.startswith('https://') or not url and path.endswith('.whl')),
                f'Invalid tool pin: {path}')
        if path.endswith('.tar.gz') and path != 'offline/tools/python.tar.gz':
            require(not {'', '.', '..'}.intersection(binary.split('/')), f'Invalid binary: {path}')
        else:
            require(not binary, f'Unexpected binary selector: {path}')
        result[path] = Asset(pin[arch], url, role, binary)
    return result


def fetch(path, url, sha):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not url:  # Wheel names and hashes are locked; PyPI only supplies the storage URL.
        package, version, _ = path.name.split('-', 2)
        with urlopen(f'https://pypi.org/pypi/{package}/{version}/json', timeout=60) as response:
            urls = json.load(response)['urls']
        url, = (entry['url'] for entry in urls if entry['filename'] == path.name)
    print('Collecting', path, flush=True)
    with urlopen(url, timeout=120) as response, path.open('xb') as out:
        require(digest(response, out) == sha, f'Bad download: {path}')


def reg_digest(binary, reference):
    result = subprocess.check_output([binary, 'image', 'digest', reference], text=True).strip()
    require(re.fullmatch('sha256:' + HEX, result), f'Bad registry digest for {reference}')
    return result


def selection(catalog, mode, requested, inventory):
    require(mode in MODES and isinstance(requested, list) and all(isinstance(r, str) for r in requested)
            and requested == sorted(set(requested)), 'Invalid profile selection')
    roles = set(requested)
    require(not roles or mode in ('standard', 'selected'), f'{mode} does not take --profile')
    require(mode != 'selected' or roles, 'selected requires --profile')
    if mode == 'full':
        roles.update(catalog)
    elif mode == 'standard':
        roles.add('argocd')
    site = {} if inventory is None else profile_map(inventory)
    require(inventory is None or site == inventory, 'Noncanonical site inventory')
    require(mode != 'selected' or site.keys() <= roles, 'Scope inventory to selected profiles')
    unknown = (roles | site.keys()) - catalog.keys()
    require(not unknown, f'Unknown profiles: {sorted(unknown)}')
    # A site-only role contributes the actual render, not every managed controller in its catalog.
    groups = {role: set(catalog[role]) for role in roles}
    for role, refs in site.items():
        groups.setdefault(role, set()).update(refs)
    return groups


def profile_files(lock, groups, tools):
    common = {key: lock[key] for key in ('public_release', 'public_sha256', 'controller_arch', 'workload_arches')}
    for role, refs in groups.items():
        yield f'offline/profiles/{role}.json', encode({
            **common, 'profile': role,
            'images': {ref: lock['images'][ref] for ref in refs},
            'tools': {name: asset.sha for name, asset in tools.items() if asset.profile == role},
        })


def collect_images(binary, payload, refs):
    locked, copied = {}, set()
    for ref in sorted(refs):
        base, _, pin = ref.partition('@')
        sha = pin or reg_digest(binary, base)
        if sha not in copied:
            repo = base.rsplit(':', 1)[0] if ':' in base.split('/')[-1] else base
            local = f'ocidir://{payload}/{LAYOUT}:{sha[7:]}'
            subprocess.run([binary, 'image', 'copy', '--include-external', f'{repo}@{sha}', local], check=True)
            require(reg_digest(binary, local) == sha, f'OCI digest changed: {ref}')
            copied.add(sha)
        locked[ref] = sha
    return locked


def controller_arch():
    arch = next((key for key, cpu in CPUS.items() if cpu == platform.machine()), None)
    require(platform.system() == 'Linux' and arch, 'Expected a Linux amd64 or arm64 controller')
    return arch


def collect(args):
    arch = controller_arch()
    payload = args.payload.resolve()
    require(not args.payload.is_symlink() and ':' not in str(payload), 'Invalid payload path')
    inventory = profile_map(parse(args.inventory.read_text())) if args.inventory else None
    extras = sorted(images(args.extra_images.read_text())) if args.extra_images else []
    requested = sorted(set(args.profile))
    with ZipFile(args.public) as archive:
        root, catalog, files_sha = process(archive, public_only=True)
        groups = selection(catalog, args.mode, requested, inventory)
        tools = assets(lambda name: archive.open(f'{root}/{name}'), arch, groups)
    lock = {'version': 2, 'public_release': root, 'public_sha256': file_hash(args.public),
            'public_files_sha256': files_sha, 'controller_arch': arch,
            'workload_arches': sorted(set(args.workload_arch)), 'mode': args.mode,
            'requested': requested, 'profiles': sorted(groups), 'inventory': inventory,
            'extra_images': extras, 'indexes': {}, 'tools': {p: tool.sha for p, tool in tools.items()}}
    payload.mkdir(parents=True)
    for path, tool in tools.items():
        fetch(payload / path, tool.url, tool.sha)
    binary = payload / 'offline/tools/regctl'
    binary.chmod(0o755)
    lock['images'] = collect_images(binary, payload, all_images(groups).union(extras))
    lock['oci'] = {path: file_hash(payload / path) for path in OCI_METADATA} if lock['images'] else {}
    for path, data in profile_files(lock, groups, tools):
        (payload / path).parent.mkdir(parents=True, exist_ok=True)
        (payload / path).write_bytes(data)
        lock['indexes'][path] = sha256(data)
    (payload / MANIFEST).write_bytes(encode(lock))


def image_pins(opener, refs, arches):
    # Walk the actual OCI descriptor graph, not merely a list of exported tags.
    if not refs:
        return {}
    layout, index = OCI_METADATA
    require(parse(text(opener, layout))['imageLayoutVersion'] == '1.0.0', 'Invalid OCI layout')
    roots = parse(text(opener, index))['manifests']
    pins = {}

    def blob(entry):
        sha = entry['digest']
        require(re.fullmatch('sha256:' + HEX, sha), 'Invalid OCI descriptor')
        path = f'{LAYOUT}/blobs/sha256/{sha[7:]}'
        pins[path] = sha[7:]
        return path

    def visit(entry):
        manifest = parse(text(opener, blob(entry)))
        if 'manifests' in manifest:
            available = set()
            for child in manifest['manifests']:
                available.update(visit(child))
            return available
        for layer in manifest['layers'] or ():
            blob(layer)
        config = parse(text(opener, blob(manifest['config'])))
        if config.get('os') != 'linux':
            return set()
        arch = config.get('architecture')
        declared = entry.get('platform')
        if declared and (declared.get('os'), declared.get('architecture')) != ('linux', arch):
            return set()
        return {arch}

    required = set(refs.values())
    require(len(roots) == len(required) and {item['digest'] for item in roots} == required,
            'OCI index does not match locked images')
    for entry in roots:
        require(entry['annotations']['org.opencontainers.image.ref.name'] == entry['digest'][7:],
                'Incorrect OCI tag')
        missing = arches - visit(entry)
        require(not missing, f'Missing Linux architectures {sorted(missing)} in {entry["digest"]}')
    return pins


def payload_pins(opener, root, catalog, source, files_sha):
    # Verification must work with isolated system Python, before any bundled code is installed.
    lock = parse(text(opener, MANIFEST))
    require(isinstance(lock, dict) and set(lock) == {
        'version', 'controller_arch', 'workload_arches', 'images', 'public_release', 'public_sha256',
        'public_files_sha256', 'mode', 'requested', 'profiles', 'inventory', 'extra_images',
        'indexes', 'tools', 'oci'} and lock['version'] == 2
        and isinstance(lock['controller_arch'], str) and lock['controller_arch'] in CPUS
        and lock['public_release'] == root and files_sha == lock['public_files_sha256']
        and isinstance(lock['public_sha256'], str) and re.fullmatch(HEX, lock['public_sha256'])
        and (source is None or source == lock['public_sha256']),
        'Invalid payload manifest or different public ZIP')
    arch, refs = lock['controller_arch'], lock['images']
    workload = lock['workload_arches']
    require(isinstance(workload, list) and workload and all(isinstance(a, str) and a in CPUS for a in workload)
            and workload == sorted(set(workload)), 'Invalid workload architectures')
    groups = selection(catalog, lock['mode'], lock['requested'], lock['inventory'])
    require(lock['profiles'] == sorted(groups), 'Incorrect activated profiles')
    extras = lock['extra_images']
    require(isinstance(extras, list) and extras == sorted({image_ref(ref) for ref in extras}),
            'Invalid extra images')
    required = all_images(groups).union(extras)
    require(isinstance(refs, dict), 'Expected image pins')
    require(required == refs.keys(), f'Unexpected or missing image references: {sorted(required ^ refs.keys())}')
    tags = {}
    for ref, sha in refs.items():
        require(image_ref(ref) == ref and isinstance(sha, str) and re.fullmatch('sha256:' + HEX, sha)
                and ('@' not in ref or ref.endswith('@' + sha)), f'Invalid image pin: {ref}')
        base = ref.partition('@')[0]
        if ':' in base.split('/')[-1]:
            require(tags.setdefault(base, sha) == sha, f'Conflicting image tag: {base}')
    tools = assets(opener, arch, groups)
    require(lock['tools'] == {path: tool.sha for path, tool in tools.items()}, 'Incorrect tool pins')
    indexes = {path: sha256(data) for path, data in profile_files(lock, groups, tools)}
    require(lock['indexes'] == indexes, 'Incorrect profile indexes')
    oci = lock['oci']
    require(isinstance(oci, dict) and set(oci) == (set(OCI_METADATA) if refs else set())
            and all(isinstance(sha, str) and re.fullmatch(HEX, sha) for sha in oci.values()),
            'Incorrect OCI metadata pins')
    pins = image_pins(opener, refs, set(workload))
    pins.update(lock['tools'])
    pins.update(indexes)
    pins.update(oci)
    pins[MANIFEST] = sha256(encode(lock))
    return pins


def staged(payload):
    require(not payload.is_symlink() and payload.is_dir(), 'Expected a payload directory')
    paths = set()
    for path in payload.rglob('*'):
        require(not path.is_symlink() and (path.is_dir() or path.is_file()), f'Unsafe payload: {path}')
        if path.is_file():
            paths.add(path.relative_to(payload).as_posix())
    return paths


def process(archive, output=None, payload=None, source=None, public_only=False):
    root, entries = members(archive)
    if public_only:
        public, offline = entries, set()
    elif payload:
        public, offline = entries, staged(payload)
    else:
        offline = {path for path in entries if path.startswith('offline/')}
        public = entries - offline - {SUMS}

    def opener(name):
        if payload and name.startswith('offline/'):
            return (payload / name).open('rb')
        return archive.open(f'{root}/{name}')

    def copy_files(names, pins):
        for name in sorted(names):
            target = output.open(f'{root}/{name}', 'w', force_zip64=True) if output else nullcontext()
            with opener(name) as stream, target as dest:
                actual = digest(stream, dest, name)
            require(name not in pins or pins[name] == actual, f'Checksum mismatch: {name}')
            yield f'{actual}  {name}\n'

    pins, catalog = release(opener, public)
    sums = ''.join(copy_files(public, pins))
    files_sha = sha256(sums.encode())
    if public_only:
        return root, catalog, files_sha
    expected = payload_pins(opener, root, catalog, source, files_sha)
    require(offline == expected.keys(), f'Unexpected or missing payload files: {sorted(offline ^ expected.keys())}')
    sums += ''.join(copy_files(offline, expected))
    if output:
        output.writestr(f'{root}/{SUMS}', sums)
    else:
        require(text(opener, SUMS) == sums, 'Bundle checksum list mismatch')


def build(args):
    path = args.output.absolute()
    require(not path.is_symlink() and path.resolve() != args.public.resolve()
            and not path.resolve().is_relative_to(args.payload.resolve()),
            'Write the result outside the inputs')
    with tempfile.TemporaryDirectory(dir=path.parent) as work:
        tmp = Path(work) / 'release.zip'
        with ZipFile(args.public) as public, ZipFile(tmp, 'w', allowZip64=True) as out:
            process(public, out, args.payload, file_hash(args.public))
        checksum = Path(work) / 'release.sha256'
        checksum.write_text(f'{file_hash(tmp)}  {path.name}\n')
        tmp.replace(path)
        checksum.replace(path.with_name(path.name + '.sha256'))


def extract_binary(path, binary, dest):
    # Extract just the pinned regular member, never links or unrelated archive paths.
    with tarfile.open(path, 'r|gz') as archive:
        for member in archive:
            if member.name.removeprefix('./') == binary:
                require(member.isfile(), f'Expected a regular binary: {member.name}')
                with archive.extractfile(member) as stream, dest.open('xb') as out:
                    shutil.copyfileobj(stream, out)
                dest.chmod(0o755)
                return
    raise ValueError(f'Missing binary: {binary}')


def prepare(args):
    runtime = ROOT / '.cache/controller'
    lock = parse((ROOT / MANIFEST).read_text())
    arch = controller_arch()
    require(lock['controller_arch'] == arch, f'Expected a Linux {arch} controller bundle')
    tools = assets(lambda name: (ROOT / name).open('rb'), arch, lock['profiles'])
    require(lock['tools'] == {path: tool.sha for path, tool in tools.items()}, 'Incorrect tool pins')
    for path, tool in tools.items():
        require(file_hash(ROOT / path) == tool.sha, f'Checksum mismatch: {path}')

    (runtime / 'bin').mkdir(parents=True)
    wheels = []
    for name, tool in tools.items():
        path = ROOT / name
        if name.startswith('offline/wheels/'):
            wheels.append(path)
        elif name == 'offline/tools/python.tar.gz':
            subprocess.run(['tar', '-xzf', path, '-C', runtime], check=True)
        elif tool.binary:
            dest = runtime / 'bin' / path.name.removesuffix('.tar.gz')
            extract_binary(path, tool.binary, dest)
        else:
            path.chmod(0o755)
            (runtime / 'bin' / path.name).symlink_to(path)
    pip = [runtime / 'python/bin/python3', '-I', '-m', 'pip', '--isolated', '--disable-pip-version-check']
    subprocess.run([*pip, 'install', '--no-index', '--no-cache-dir', '--no-deps', *wheels], check=True)
    subprocess.run([*pip, 'check'], check=True)


def check_inventory(lock, data, exact=False):
    site = profile_map(parse(data))
    inventory = lock['inventory']
    if exact and inventory is not None:
        require(site == inventory, 'Site inventory differs from collection')
    for role, refs in site.items():
        require(role in lock['profiles'], f'Unstaged profile: {role}')
        if inventory is not None:
            require(role in inventory and set(refs).issubset(inventory[role]),
                    f'{role} not covered by the collected site inventory')
        name = f'offline/profiles/{role}.json'
        content = (ROOT / name).read_bytes()
        require(sha256(content) == lock['indexes'][name], f'Checksum mismatch: {name}')
        missing = set(refs) - parse(content)['images'].keys()
        require(not missing, f'Unstaged {role} images: {sorted(missing)}')
    print(f'Checked {len(site)} site profiles')


def import_images(args):
    for host in (args.registry, args.internal):
        if host is not None:
            require(re.fullmatch(HOST, host) and ('.' in host or ':' in host or host == 'localhost'),
                    'Expected a fully qualified site registry host or host:port')
    refs = parse((ROOT / MANIFEST).read_text())['images']
    require(refs, 'No images to import')
    targets = {}
    for ref, sha in refs.items():
        require(re.fullmatch('sha256:' + HEX, sha) and ('@' not in ref or ref.endswith('@' + sha)),
                f'Invalid image pin: {ref}')
        base = image_ref(ref).split('@')[0]
        if ':' not in base.split('/')[-1]:
            base += ':sha256-' + sha[7:]
        host, _, repo = base.partition('/')
        if host in (args.registry, args.internal):
            target = base
        else:
            require(':' not in host, f'Cannot mirror a host:port as a repository prefix: {host}')
            target = f'{args.registry}/{host}/{repo}'
        require(targets.setdefault(target, sha) == sha, f'Conflicting destination: {target}')
    for target, sha in targets.items():
        local = f'ocidir://{ROOT}/{LAYOUT}:{sha[7:]}'
        require(reg_digest('regctl', local) == sha, f'Local digest differs: {target}')
        subprocess.run(['regctl', 'image', 'copy', '--force-recursive', '--include-external', local, target], check=True)
        require(reg_digest('regctl', target) == sha, f'Imported digest differs: {target}')
        print(target, sha, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for action in ('collect', 'build'):
        cmd = commands.add_parser(action)
        cmd.add_argument('public', type=Path)
        cmd.add_argument('payload', type=Path)
        if action == 'build':
            cmd.add_argument('output', type=Path)
        else:
            cmd.add_argument('--mode', choices=MODES, default='standard')
            cmd.add_argument('--profile', action='append', default=[], help='Catalog profile; repeat as needed')
            cmd.add_argument('--inventory', type=Path, help='JSON profile map from just inventory SITE')
            cmd.add_argument('--extra-images', type=Path)
            cmd.add_argument('--workload-arch', choices=CPUS, action='append', required=True,
                             help='Required Linux workload architecture; repeat for mixed pools')
    for action in ('verify', 'verify-public'):
        cmd = commands.add_parser(action)
        cmd.add_argument('archive', type=Path)
        if action == 'verify':
            cmd.add_argument('--public-sha256', help='Require the approved public ZIP digest')
    commands.add_parser('prepare', help='Initialize the verified controller from run.sh')
    cmd = commands.add_parser('check-inventory', help='Check site profile and image coverage on stdin')
    cmd.add_argument('--exact', action='store_true', help='Require the entire site inventory if bound')
    commands.add_parser('check-images', help='Compare a rendered image list on stdin with the installed lock')
    cmd = commands.add_parser('import')
    cmd.add_argument('registry')
    cmd.add_argument('--internal', help='Additional site-owned registry to publish to directly')
    args = parser.parse_args()
    if args.command in ('verify', 'verify-public'):
        with ZipFile(args.archive) as archive:
            process(archive, source=getattr(args, 'public_sha256', None), public_only=args.command == 'verify-public')
        print(f'Verified {args.archive}')
    elif args.command == 'check-inventory':
        check_inventory(parse((ROOT / MANIFEST).read_text()), sys.stdin.read(), args.exact)
    elif args.command == 'check-images':
        requested = images(sys.stdin.read())
        require(requested, 'No site images on stdin')
        missing = requested - parse((ROOT / MANIFEST).read_text())['images'].keys()
        require(not missing, f'Unstaged site images: {sorted(missing)}')
        print(f'All {len(requested)} rendered images are locked')
    else:
        {'collect': collect, 'build': build, 'import': import_images, 'prepare': prepare}[args.command](args)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, BadZipFile, tarfile.TarError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f'Offline bundle: {exc}') from exc
