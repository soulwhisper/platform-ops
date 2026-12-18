"""One site contract and release graph for GitOps, Helmfile and the offline collector."""

import json
import os
import re
from functools import cache
from pathlib import Path
from urllib.parse import urlsplit

import fastjsonschema
import yaml

ROOT = Path(__file__).resolve().parent
CONTRACT = yaml.safe_load((ROOT.parent / 'compatibility.yaml').read_text())


class UniqueMappings:
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep)
        if len(result) != len(node.value):
            raise ValueError('Duplicate YAML mapping key; refusing an implicit override')
        return result


class UniqueLoader(UniqueMappings, yaml.SafeLoader):
    """Require unique keys in site inputs and the trusted catalog."""


def load(path):
    return yaml.load(path.read_text(), Loader=UniqueLoader)


@cache
def validator(name):
    schema = ROOT.parent / 'schemas' / f'{name}.schema.json'
    return fastjsonschema.compile(json.loads(schema.read_text()), use_default=False)


def validate(name, value):
    try:
        validator(name)(value)
    except fastjsonschema.JsonSchemaException as error:
        # Do not echo inputs (e.g. an accidentally pasted token) in validation errors.
        raise ValueError(f'Invalid {name} contract: {error.name} ({error.rule})') from None


def catalog():
    result = {}
    for path in sorted((ROOT / 'profiles').glob('*.yaml')):
        if path.stem == 'test':
            continue  # Controller-side tools, not a Helm release.
        entries = load(path)
        validate('profile', entries)
        for name, release in entries.items():
            if name in result:
                raise ValueError(f'Duplicate release owner: {name}')
            result[name] = dict(release, profile=path.stem)
    for name, release in result.items():
        if set(release.get('needs', [])) - result.keys():
            raise ValueError(f'Unknown catalog prerequisite for {name}')
    return result


CATALOG = catalog()
PROFILES = {entry['profile'] for entry in CATALOG.values()} | {'test'}


def private_values(data):
    if isinstance(data, dict):
        for key, value in data.items():
            if not isinstance(key, str) or re.fullmatch(
                    r'(password|passphrase|token|api[-_]?key|secret|client[-_]?secret|private[-_]?key|'
                    r'stringData|secretKey|bearerToken|authorization|accessKeyId|secretAccessKey)', key, re.I):
                raise ValueError('Supply Secret references only, not private values')
            private_values(value)
    elif isinstance(data, list):
        for value in data:
            private_values(value)
    elif isinstance(data, str):
        if '{{' in data or 'PRIVATE KEY-----' in data or re.search(r'://[^/\s]*@', data):
            raise ValueError('Embedded templates, private keys and credential URLs are not site values')
    elif data is not None and type(data) not in (int, float, bool):
        raise ValueError('Site values must be JSON-compatible')


def normalize(raw):
    validate('site', raw)
    private_values(raw.get('values', {}))
    preset = raw.get('preset', 'minimal')
    managed = CONTRACT['presets'][preset]
    profiles = {role: {'provider': 'managed' if role in managed else 'external'} for role in sorted(PROFILES)}
    profiles.update(raw.get('profiles', {}))
    applications = raw.get('applications', {})
    if applications.get('collaboration', {}).get('enabled'):
        profiles['collaboration'] = {'provider': 'managed'}
    observe = profiles['observe']
    if (observe['provider'] == 'external' and 'mode' in observe or
            observe['provider'] == 'existing' and observe.get('mode') == 'forward'):
        raise ValueError('An external observer has no local mode; forwarding requires a managed agent')
    delivery = raw.get('delivery', {})
    engine = delivery.get('engine', 'argocd')
    if engine == 'manual' and 'argocd' in delivery:
        raise ValueError('Do not mix manual delivery and Argo CD configuration')
    argo = {'provider': 'managed' if preset == 'self-hosted' else 'existing',
            'namespace': 'argocd', 'project': 'platform', 'ha': False, **delivery.get('argocd', {})}
    if os.environ.get('PLATFORM_OFFLINE') == '1':
        manifest = json.loads((ROOT.parent / 'offline/manifest.json').read_text())
        if not set(raw['target']['architectures']) <= set(manifest['workload_arches']):
            raise ValueError('Offline images do not cover all target architectures')
    return {**raw, 'preset': preset, 'profiles': profiles, 'applications': applications,
            'delivery': {'engine': engine, 'argocd': argo}, 'contracts': raw.get('contracts', {}),
            'values': raw.get('values', {})}


def https(url, *, origin=True):
    if not isinstance(url, str) or not re.fullmatch(r'https://[A-Za-z0-9.-]+(?::[0-9]+)?(?:/[A-Za-z0-9._/-]*)?', url):
        raise ValueError('Expected an HTTPS endpoint without credentials, query or fragment')
    parsed = urlsplit(url)
    if (not parsed.hostname or len(parsed.hostname) > 253 or
            not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', part)
                    for part in parsed.hostname.split('.')) or
            parsed.port == 0 or origin and parsed.path not in ('', '/')):
        raise ValueError('Expected an HTTPS origin')
    return parsed


def multica_hostname(site):
    route = site['contracts'].get('routing')
    if not route:
        raise ValueError('Set contracts.routing for Multica')
    url = site['values'].get('multica', {}).get('backend', {}).get('config', {}).get('appUrl')
    parsed = https(url)
    label, _, domain = parsed.hostname.partition('.')
    if (parsed.port not in (None, 443) or domain != route['domain'] or
            not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label)):
        raise ValueError('Multica appUrl must match the wildcard certificate on port 443 with exactly one label')
    return parsed.hostname


def check_langfuse(values):
    def fields(mapping, prefix=''):
        for key, value in mapping.items():
            if isinstance(value, dict) and value:
                yield from fields(value, prefix + key + '.')
            else:
                yield prefix + key, value

    flat = dict(fields(values))
    if (set(flat) != {'langfuse.nextauth.url', 'postgresql.host', 'redis.host', 'clickhouse.host',
                      's3.endpoint', 's3.bucket', 's3.region'} or not all(isinstance(v, str) and v for v in flat.values())):
        raise ValueError('Supply only the external Langfuse connection fields from the site example')
    for key in ('langfuse.nextauth.url', 's3.endpoint'):
        https(flat[key])
    if https(flat['clickhouse.host']).port is not None:
        raise ValueError('ClickHouse requires an HTTPS origin without a port')
    for key in ('postgresql.host', 'redis.host'):
        if not re.fullmatch(r'[a-z0-9-]+(?:\.[a-z0-9-]+)*', flat[key]):
            raise ValueError(f'{key} must be a DNS name without credentials, scheme or port')


def remote_write(endpoint, path):
    https(endpoint)
    return {
        'extraVolumes': [{'name': 'telemetry', 'secret': {'secretName': 'telemetry-client'}}],
        'extraVolumeMounts': [{'name': 'telemetry', 'mountPath': '/telemetry', 'readOnly': True}],
        'remoteWrite': [{'url': endpoint.rstrip('/') + path, 'tlsCAFile': '/telemetry/ca.crt',
                         'bearerTokenFile': '/telemetry/token'}],
    }


def check_scrapes(values):
    config = values.get('config', {})
    jobs = config.get('scrape_configs')
    if (set(values) != {'config'} or set(config) - {'scrape_configs', 'global'} or not jobs or
            set(config.get('global', {})) - {'external_labels'}):
        raise ValueError('Provide only explicit application scrape jobs and external labels')
    for job in jobs:
        if (set(job) - {'job_name', 'scheme', 'metrics_path', 'static_configs', 'scrape_interval'} or
                job.get('scheme') != 'https' or not job.get('static_configs')):
            raise ValueError('Require HTTPS static scrape targets; discovery and insecure overrides are not allowed')
        for group in job['static_configs']:
            if set(group) != {'targets'} or not group['targets'] or not all(
                    re.fullmatch(r'[A-Za-z0-9.-]+:[0-9]+', t) for t in group['targets']):
                raise ValueError('Require explicit host:port scrape targets')


def layers(site, name, conditions):
    entry = CATALOG[name]
    contracts = site['contracts']
    route = contracts.get('routing', {})
    overlay = site['values'].get(name, {})
    if entry.get('site') and not overlay:
        raise ValueError(f'Site values required: {name}')
    if overlay and not entry.get('site') and name not in {'application-network', 'application-quota', 'alerts'}:
        raise ValueError(f'{name} does not accept site overrides')
    result = [entry.get('values')]
    result.extend(value for key, value in entry.get('when', {}).items() if key in conditions)
    storage = contracts.get('storage', {})
    if name in {'valkey', 'clickhouse', 'postgres', 'application-backup'}:
        required = {'storageClass'}
        if name == 'application-backup':
            required.add('snapshotClass')
        if not all(overlay.get(k) or storage.get(k) for k in required):
            raise ValueError(f'Set storage prerequisites for {name}: {sorted(required)}')
        result.append({k: storage[k] for k in required if k in storage})
    result.append(overlay)
    if name == 'multica':
        ref = contracts.get('database', {}).get('secretRef')
        if not ref or not storage.get('storageClass'):
            raise ValueError('Multica requires contracts.database.secretRef and contracts.storage.storageClass')
        multica_hostname(site)
        if set(overlay) != {'backend'} or set(overlay['backend']) != {'config'}:
            raise ValueError('Only the Multica backend configuration is a site overlay')
        config = overlay['backend']['config']
        if set(config) - {'appUrl', 'allowedEmails', 'accessAllowedEmails', 'workspaceCreationAllowedEmails',
                          'frontendOrigin', 'localUploadBaseUrl', 'googleRedirectUri'}:
            raise ValueError('Use Secret references and the supported Multica public configuration fields')
        url = config['appUrl'].rstrip('/')
        public = {'frontendOrigin': url, 'localUploadBaseUrl': url, 'googleRedirectUri': url + '/auth/callback'}
        if any(config.get(key, val) != val for key, val in public.items()):
            raise ValueError('Multica browser, upload and callback URLs must share the approved application origin')
        result.append({'existingSecret': ref, 'backend': {'config': public,
                       'uploads': {'persistence': {'storageClass': storage['storageClass']}}}})
    elif name == 'multica-route':
        result.append(dict(route, hostname=multica_hostname(site)))
    elif name == 'gateway-entry':
        if route.get('mode') != 'gateway' or not route.get('tlsSecret'):
            raise ValueError('A platform Gateway requires contracts.routing in gateway mode with a TLS Secret')
        if site['profiles']['gateway']['provider'] == 'existing' and not route.get('gatewayClass'):
            raise ValueError('Set the existing GatewayClass before creating a Gateway')
        result.append(route)
    elif name == 'external-dns':
        if (not route or overlay.get('domainFilters') != [route['domain']] or not overlay.get('txtOwnerId') or
                set(overlay) - {'domainFilters', 'txtOwnerId', 'provider', 'extraArgs', 'env'}):
            raise ValueError('Scope ExternalDNS to the delegated zone, upsert-only policy and a unique owner')
        if set(overlay.get('extraArgs', {})) - {'rfc2136-host', 'rfc2136-zone', 'rfc2136-tsig-keyname', 'rfc2136-tsig-secret-alg'}:
            raise ValueError('ExternalDNS credentials must use Secret references')
        for env in overlay.get('env', []):
            if set(env) != {'name', 'valueFrom'} or set(env['valueFrom']) != {'secretKeyRef'}:
                raise ValueError('ExternalDNS requires Secret references, not literal environment values')
    elif name == 'langfuse':
        check_langfuse(overlay)
    elif name == 'application-audit':
        result.append({'policy': load(ROOT / 'policies/application-security.yaml')})
    elif name == 'identity-config':
        for client in ('argocd', 'grafana', 'langfuse'):
            origin = https('https://' + overlay[client])
            if origin.path or '.' not in origin.hostname:
                raise ValueError(f'Set a DNS hostname and optional port for {client}')
        result.append({'blueprint': (ROOT / 'blueprints/applications.yaml').read_text()})
    elif name in ('secret-bindings', 'postgres'):
        key = 'server' if name == 'secret-bindings' else 'endpoint'
        origin = https(overlay.get(key))
        if origin.path:
            result.append({key: overlay[key].rstrip('/')})
    elif name == 'victoria-metrics-k8s-stack' and storage.get('storageClass'):
        result.append({'vmsingle': {'spec': {'storage': {'storageClassName': storage['storageClass']}}}})
    elif name == 'victoria-logs-single' and storage.get('storageClass'):
        result.append({'server': {'persistentVolume': {'storageClassName': storage['storageClass']}}})
    elif name == 'alerts':
        if set(overlay) - {'signals', 'collect', 'argoNamespace', 'argoProject'}:
            raise ValueError('Unsupported alerts overlay; select providers and releases explicitly')
    elif name == 'observability':
        if set(overlay) - {'grafanaImage', 'probe', 'modelProbe', 'metricsQuery', 'metricsWrite'}:
            raise ValueError('Select the observability mode in profiles.observe, not as chart values')
        if not isinstance(overlay.get('grafanaImage'), str) or not overlay['grafanaImage'].strip():
            raise ValueError('Set observability.grafanaImage to the approved site image')
        for key in ('probe', 'modelProbe', 'metricsQuery', 'metricsWrite'):
            if key == 'probe' or key in overlay or 'light' in conditions and key in ('metricsQuery', 'metricsWrite'):
                https(overlay.get(key), origin=False)
    elif name == 'victoria-metrics-agent':
        check_scrapes(overlay)
    if 'forward' in conditions and 'writePath' in entry:
        signal = 'metrics' if name == 'victoria-metrics-agent' else 'logs'
        result.append(remote_write(contracts.get('telemetry', {}).get(signal), entry['writePath']))
    return [layer for layer in result if layer]


def plan(site, selected=()):
    profiles = site['profiles']
    mode = profiles['observe'].get('mode', 'full')
    enabled = set(site.get('enable', ()))
    selected = set(selected)
    unknown = ((enabled | set(site['values'])) - CATALOG.keys()) | (selected - CATALOG.keys() - PROFILES)
    if unknown:
        raise ValueError(f'Unknown profiles or releases: {sorted(unknown)}')
    active = {role for role, options in profiles.items() if options['provider'] != 'external'}
    candidates = {}
    for name, entry in CATALOG.items():
        role = entry['profile']
        if role not in active or profiles[role]['provider'] == 'existing' and not entry.get('binding'):
            continue
        if mode not in entry.get('modes', [mode]) or entry.get('optional') and name not in enabled:
            continue
        candidates[name] = list(entry.get('needs', []))
    invalid = (enabled | (selected & CATALOG.keys())) - candidates.keys()
    invalid.update(name for name in enabled if not CATALOG[name].get('optional'))
    if invalid:
        raise ValueError(f'Releases disabled by provider, mode or enable: {sorted(invalid)}')
    values = site['values']
    if ({'secret-bindings', 'application-certificate'} <= candidates.keys() and
            values.get('secret-bindings', {}).get('target') and
            values['secret-bindings']['target'] == values.get('application-certificate', {}).get('secretName')):
        raise ValueError('ExternalSecret and Certificate cannot own the same application Secret')
    if 'gateway-api' in candidates:
        candidates['kgateway-crds'].append('gateway-api')
    if 'multica-route' in candidates and 'gateway-entry' in candidates:
        candidates['multica-route'].append('gateway-entry')
    if 'victoria-logs-collector' in candidates and mode == 'full':
        candidates['victoria-logs-collector'].append('victoria-logs-single')
    requested = {n for n in candidates if not selected or n in selected or CATALOG[n]['profile'] in selected}
    if 'alerts' in requested:
        collect = values.get('alerts', {}).get('collect', {})
        if not isinstance(collect, dict):
            raise ValueError('Set alerts.collect to a mapping of approved sources')
        if collect.get('postgres'):
            if 'postgres' not in candidates:
                raise ValueError('PostgreSQL scraping requires the enabled postgres release')
            candidates['alerts'].append('postgres')
    conditions = {mode} if 'observe' in active else set()
    releases, inputs, visiting = [], {}, set()

    def visit(name):
        if name in visiting:
            raise ValueError(f'Cyclic release dependency at {name}')
        if name in inputs:
            return
        visiting.add(name)
        for dep in candidates[name]:
            if dep in requested:
                visit(dep)
            elif dep not in candidates and profiles[CATALOG[dep]['profile']]['provider'] == 'managed':
                raise ValueError(f'{name} requires {dep}; explicitly enable the dependency or use an existing provider')
        entry = CATALOG[name]
        namespace = entry['namespace']
        inputs[name] = layers(site, name, conditions)
        if name == 'gateway-entry':
            namespace = site['contracts']['routing']['namespace']
        releases.append({'profile': entry['profile'], 'name': name, 'namespace': namespace,
                         'chart': entry.get('chart', name), 'binding': entry.get('binding', False),
                         'needs': [d for d in candidates[name] if d in requested],
                         'requires': [d for d in candidates[name] if d not in requested]})
        visiting.remove(name)

    for name in candidates:
        if name in requested:
            visit(name)
    return ({'apiVersion': site['apiVersion'], 'engine': site['delivery']['engine'], 'preset': site['preset'],
             'profiles': profiles, 'applications': site['applications'], 'releases': releases,
             'result': 'READY' if releases else 'NO_CHANGES'}, inputs)
