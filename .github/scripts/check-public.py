"""Check both Compose modes and the files approved for public distribution."""

import json
import os
from pathlib import Path
import re
import subprocess


# Direct runtime pins must be installable from the disconnected wheel set.
assets = json.loads(Path('scripts/offline/assets.json').read_text())
for package, version in re.findall(r'(pyyaml|fastjsonschema)==([\d.]+)', Path('justfile').read_text()):
    prefix = f"wheels/{package.replace('-', '_')}-{version}-"
    if not any(path.startswith(prefix) for path in assets):
        raise SystemExit(f'Offline wheels do not match {package}=={version}')


zot = Path('examples/ops-01/zot')
offline = json.loads((zot / 'offline.json').read_text())
online = json.loads((zot / 'online.json').read_text())
if offline['http'] != online['http']:
    raise SystemExit('Zot authentication and access rules must match in both modes')
for registry in online['extensions']['sync']['registries']:
    rules = registry.get('content', [])
    if not rules or any(not re.fullmatch(r'[a-z0-9._/-]+', rule['prefix']) for rule in rules):
        raise SystemExit('Zot pull-through requires an explicit repository allowlist')

for mode in ('offline', 'online'):
    model = json.loads(subprocess.check_output(
        ['docker', 'compose', '-f', 'examples/ops-01/compose.yaml',
         '--profile', '*', 'config', '--format', 'json'],
        env={**os.environ, 'ZOT_MODE': mode},
    ))
    if model.get('volumes'):
        raise SystemExit('Named Docker volumes are not part of the ops-01 backup plan')
    for name, service in model['services'].items():
        for mount in service.get('volumes', []):
            if mount['type'] == 'tmpfs':
                continue
            if mount['type'] != 'bind':
                raise SystemExit(f'{name}: use a host bind mount, not {mount["type"]}')
            if not mount.get('read_only') and not Path(mount['source']).resolve().is_relative_to('/opt/apps'):
                raise SystemExit(f'{name}: writable mounts must live under /opt/apps/')

paths = Path('.github/field-pack.files').read_text().splitlines()
if len(paths) != len(set(paths)):
    raise SystemExit('Duplicate field pack input')
for line in paths:
    path = Path(line)
    if path.is_absolute() or '..' in path.parts or path.resolve() != Path.cwd() / path:
        raise SystemExit(f'Unsafe public file: {path}')
    if (path.name in {'.env', 'inventory.yaml', 'site.yaml', 'site.yml', 'secrets.yaml', 'talosconfig'}
            or 'kubeconfig' in path.name.lower() or path.suffix.lower() in
            {'.key', '.pem', '.p12', '.pptx', '.pdf', '.lic', '.token'}):
        raise SystemExit(f'Private path: {path}')
    if path.suffix == '.gz':
        import gzip
        text = gzip.decompress(path.read_bytes()).decode()
    else:
        text = path.read_text()
    if re.search(r'-----BEGIN [^\n]*PRIVATE KEY-----|^\s*client-key-data:\s*\S', text, re.M):
        raise SystemExit(f'Private key in {path}')
    if path.suffix == '.md':
        for link in re.findall(r'\]\(([^)\s]+)\)', text):
            target = link.split('#')[0]
            if target and '://' not in target:
                resolved = (path.parent / target).resolve().relative_to(Path.cwd())
                if not resolved.exists() or resolved.is_file() and str(resolved) not in paths:
                    raise SystemExit(f'{path}: missing field pack link {target}')
