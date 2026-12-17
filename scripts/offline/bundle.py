"""Collect SKS application images and controller tools, build, verify or import a ZIP64 release."""

import argparse
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
import tempfile
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile


ROOT = Path(__file__).resolve().parents[2]
CPUS = {'amd64': 'x86_64', 'arm64': 'aarch64'}
HEX = r'[0-9a-f]{64}'
HOST = r'[a-z0-9]+(?:[.-][a-z0-9]+)*(?::[0-9]+)?'
MANIFEST = 'offline/manifest.json'
SUMS = 'checksums.sha256'
LAYOUT = 'offline/images'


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
        if not item.is_dir():
            require(len(parts) > 1, f'Missing release directory: {path}')
            paths.add('/'.join(parts[1:]))
    require(len(roots) == 1, 'Expected one release directory')
    root = roots.pop()
    require(re.fullmatch(r'platform-ops-v\d+\.\d+\.\d+', root), f'Invalid release: {root}')
    return root, paths


def text(opener, name):
    with opener(name) as stream:
        limit = 16 * 1024 * 1024
        data = stream.read(limit + 1)
    require(len(data) <= limit, f'Oversized metadata: {name}')
    return data.decode()


def image_ref(value):
    # Normalize Docker short names before applying the site registry prefix.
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


def release(opener, names):
    allow = '.github/field-pack.files'
    public = set(text(opener, allow).splitlines())
    require(public == set((ROOT / allow).read_text().splitlines()), 'Use the matching release allowlist')
    for path in ('.mise.toml', 'compatibility.yaml', 'scripts/offline/assets.json', 'kubernetes/charts.lock.yaml'):
        require(text(opener, path) == (ROOT / path).read_text(), f'Use matching release pins: {path}')
    require({'justfile', 'scripts/offline/run.sh', 'scripts/offline/bundle.py',
             'scripts/offline/assets.json', allow} <= public, 'Incomplete public release')
    for path in public:
        require(not path.startswith(('offline/', '.cache/', 'site/'))
                and not re.search(r'(^|/)(\.env(?!\.example$)|inventory\.ya?ml|kubeconfig|talosconfig|controlplane\.yaml|worker\.yaml|secrets?\.|id_rsa|id_ed25519)|\.kubeconfig(\.|$)|\.(key|pem|p12|pfx)$', path, re.I),
                f'Private or reserved path: {path}')
    public.update(('images.txt', 'kubernetes/resources/boards.yaml'))
    required = images(text(opener, 'images.txt'))
    require(required, 'Empty images.txt')
    charts = re.findall(rf'^  sha256: ({HEX})$', text(opener, 'kubernetes/charts.lock.yaml'), re.M)
    require(charts, 'Missing chart hashes')
    pins = {f'.cache/charts/{sha}.tgz': sha for sha in charts}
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
    return pins, required


def assets(opener, arch):
    versions = dict(re.findall(r'^(\w+) = "([\d.]+)"$', text(opener, '.mise.toml'), re.M))
    versions.update(arch=arch, cpu=CPUS[arch])
    for pattern, pin in json.loads(text(opener, 'scripts/offline/assets.json')).items():
        yield pattern.format(**versions), pin.get('url', '').format(**versions), pin[arch]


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


def collect(args):
    arch = next((key for key, cpu in CPUS.items() if cpu == platform.machine()), None)
    require(platform.system() == 'Linux' and arch, 'Collect on Linux matching the amd64 or arm64 controller')
    payload = args.payload.resolve()
    payload.mkdir(parents=True)
    offline = payload / 'offline'
    with ZipFile(args.public) as archive:
        root, names = members(archive)
        def opener(name):
            return archive.open(f'{root}/{name}')
        _, refs = release(opener, names)
        if args.extra_images:
            refs.update(images(args.extra_images.read_text()))
        for path, url, sha in assets(opener, arch):
            fetch(offline / path, url, sha)
    lock = {'controller_arch': arch, 'workload_arches': sorted(set(args.workload_arch)),
            'public_sha256': file_hash(args.public), 'images': {}}
    binary = offline / 'tools/regctl'
    binary.chmod(0o755)
    for ref in sorted(refs):
        base, _, pin = ref.partition('@')
        sha = pin or reg_digest(binary, base)
        repo = base.rsplit(':', 1)[0] if ':' in base.split('/')[-1] else base
        local = f'ocidir://{payload}/{LAYOUT}:{sha[7:]}'
        subprocess.run([binary, 'image', 'copy', '--include-external', f'{repo}@{sha}', local], check=True)
        require(reg_digest(binary, local) == sha, f'OCI digest changed: {ref}')
        lock['images'][ref] = sha
    (payload / MANIFEST).write_text(json.dumps(lock, indent=2, sort_keys=True) + '\n')


def image_pins(opener, refs, arches):
    # Walk the actual OCI descriptor graph, not merely a list of exported tags.
    layout, index = f'{LAYOUT}/oci-layout', f'{LAYOUT}/index.json'
    require(json.loads(text(opener, layout))['imageLayoutVersion'] == '1.0.0', 'Invalid OCI layout')
    roots = json.loads(text(opener, index))['manifests']
    pins = {layout: None, index: None}

    def blob(entry):
        sha = entry['digest']
        require(re.fullmatch('sha256:' + HEX, sha), 'Invalid OCI descriptor')
        path = f'{LAYOUT}/blobs/sha256/{sha[7:]}'
        pins[path] = sha[7:]
        return path

    def visit(entry):
        manifest = json.loads(text(opener, blob(entry)))
        if 'manifests' in manifest:
            available = set()
            for child in manifest['manifests']:
                available.update(visit(child))
            return available
        for layer in manifest['layers'] or ():
            blob(layer)
        config = json.loads(text(opener, blob(manifest['config'])))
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


def payload_pins(opener, required, source):
    lock = json.loads(text(opener, MANIFEST))
    require(set(lock) == {'controller_arch', 'workload_arches', 'images', 'public_sha256'}
            and lock['controller_arch'] in CPUS
            and re.fullmatch(HEX, lock['public_sha256']) and (not source or source == lock['public_sha256']),
            'Invalid payload manifest or different public ZIP')
    arch, refs = lock['controller_arch'], lock['images']
    arches = set(lock['workload_arches'])
    require(arches and arches <= CPUS.keys() and sorted(arches) == lock['workload_arches'],
            'Invalid workload architectures')
    require(required <= refs.keys(), f'Missing image references: {sorted(required - refs.keys())}')
    tags = {}
    for ref, sha in refs.items():
        require(image_ref(ref) == ref and re.fullmatch('sha256:' + HEX, sha)
                and ('@' not in ref or ref.endswith('@' + sha)), f'Invalid image pin: {ref}')
        base = ref.partition('@')[0]
        if ':' in base.split('/')[-1]:
            require(tags.setdefault(base, sha) == sha, f'Conflicting image tag: {base}')
    pins = {MANIFEST: None}
    pins.update({'offline/' + path: sha for path, _, sha in assets(opener, arch)})
    pins.update(image_pins(opener, refs, arches))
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

    pins, refs = release(opener, public)
    if not public_only:
        expected = payload_pins(opener, refs, source)
        require(offline == expected.keys(), f'Unexpected or missing payload files: {sorted(offline ^ expected.keys())}')
        pins.update(expected)
    sums = []
    for name in sorted(public | offline):
        target = output.open(f'{root}/{name}', 'w', force_zip64=True) if output else nullcontext()
        with opener(name) as stream, target as dest:
            actual = digest(stream, dest, name)
        require(not pins.get(name) or pins[name] == actual, f'Checksum mismatch: {name}')
        if not public_only:
            sums.append(f'{actual}  {name}\n')
    if public_only:
        return
    if output:
        output.writestr(f'{root}/{SUMS}', ''.join(sums))
    else:
        require(text(opener, SUMS) == ''.join(sums), 'Bundle checksum list mismatch')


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


def import_images(args):
    for host in (args.registry, args.internal):
        if host is not None:
            require(re.fullmatch(HOST, host) and ('.' in host or ':' in host or host == 'localhost'),
                    'Expected a fully qualified site registry host or host:port')
    refs = json.loads((ROOT / MANIFEST).read_text())['images']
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
            cmd.add_argument('--extra-images', type=Path)
            cmd.add_argument('--workload-arch', choices=CPUS, action='append', required=True,
                             help='Required Linux workload architecture; repeat for mixed SKS pools')
    for action in ('verify', 'verify-public'):
        commands.add_parser(action).add_argument('archive', type=Path)
    commands.add_parser('check-images', help='Compare a rendered image list on stdin with the installed lock')
    cmd = commands.add_parser('import')
    cmd.add_argument('registry')
    cmd.add_argument('--internal', help='Additional site-owned registry to publish to directly')
    args = parser.parse_args()
    if args.command in ('verify', 'verify-public'):
        with ZipFile(args.archive) as archive:
            process(archive, public_only=args.command == 'verify-public')
        print(f'Verified {args.archive}')
    elif args.command == 'check-images':
        requested = images(sys.stdin.read())
        require(requested, 'No site images on stdin')
        missing = requested - json.loads((ROOT / MANIFEST).read_text())['images'].keys()
        require(not missing, f'Unstaged site images: {sorted(missing)}')
        print(f'All {len(requested)} rendered images are locked')
    else:
        {'collect': collect, 'build': build, 'import': import_images}[args.command](args)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, BadZipFile, subprocess.CalledProcessError) as exc:
        raise SystemExit(f'Offline bundle: {exc}') from exc
