"""Fail closed on target drift, ownership conflicts or missing consumed capabilities."""

import json
import os
import re
import stat
import subprocess

from manifests import identity
from planner import CATALOG, ROOT, load, multica_hostname


def isolate():
    for key in list(os.environ):
        if key.startswith(('HELM_KUBE', 'HELMFILE_', 'ARGOCD_', 'KUBERNETES_SERVICE_')) or key in (
                'HELM_NAMESPACE', 'HELM_DRIVER', 'KUBERNETES_MASTER', 'KUBECTL_EXTERNAL_DIFF'):
            del os.environ[key]
    os.environ['KUBECONFIG'] = os.devnull


def private_site(site, directory):
    examples = 'org|com|net' if site.get('useExampleLab') else 'internal|org|com|net'
    if (not directory.is_absolute() or directory.resolve().is_relative_to(ROOT.parent) or
            re.search(r'example\.(' + examples + r')\b', json.dumps(site), re.I)):
        raise ValueError('Use an absolute private site path outside the pack and replace example endpoints')


def config_file(site, directory, work):
    path = directory / 'kubeconfig'
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600 or
            info.st_uid != os.getuid() or info.st_nlink != 1):
        raise ValueError('Require a private kubeconfig owned by the operator (chmod 600)')
    config = load(path)
    target = site['target']
    if len(config.get('contexts') or []) != 1 or len(config.get('clusters') or []) != 1:
        raise ValueError('Supply a single-cluster, single-context kubeconfig')
    cluster = config['clusters'][0]
    context = config['contexts'][0]
    endpoint = cluster['cluster']
    if endpoint.get('server') != target['server']:
        raise ValueError('Kubeconfig does not match the selected site API')
    if (config.get('current-context') != target['context'] or context['name'] != target['context'] or
            context['context']['cluster'] != cluster['name'] or set(endpoint) - {'server', 'certificate-authority-data'}):
        raise ValueError('Require the pinned context and verified TLS without endpoint overrides')
    users = config.get('users') or []
    if (len(users) != 1 or context['context'].get('user') != users[0]['name'] or
            set(users[0]['user']) not in ({'token'}, {'client-certificate-data', 'client-key-data'}) or
            not all(users[0]['user'].values())):
        raise ValueError('Require one embedded site credential; no plugins, impersonation or file references')
    # Freeze validated bytes for kubectl, Helm, Helmfile and Argo; no second read of site credentials.
    frozen = work / 'kubeconfig'
    frozen.touch(mode=0o600, exist_ok=False)
    frozen.write_text(json.dumps(config))
    os.environ['KUBECONFIG'] = str(frozen)
    return frozen


def kubectl(*args):
    return subprocess.check_output(['kubectl', '--kubeconfig', os.environ['KUBECONFIG'], '--request-timeout=15s',
                                    *args], text=True).strip()


def get(kind, name, namespace='', output='name'):
    args = ['-n', namespace] if namespace else []
    return kubectl('get', kind, *args, '-o', output, '--', name)


def verify_target(site):
    target = site['target']
    if get('namespace', target['identityNamespace'], output='jsonpath={.metadata.uid}') != target['namespaceUID']:
        raise ValueError('Namespace identity mismatch: re-approve rebuilt clusters')
    version = json.loads(kubectl('get', '--raw=/version'))['gitVersion']
    if not re.fullmatch('v' + re.escape(target['kubeVersion']) + r'(?:[-+].*)?', version):
        raise ValueError('Requalify the Kubernetes version before deployment')


def check_owner(site, release, meta):
    annotations = meta.get('annotations') or {}
    labels = meta.get('labels') or {}
    helm = (annotations.get('meta.helm.sh/release-name'), annotations.get('meta.helm.sh/release-namespace'))
    tracking = annotations.get('argocd.argoproj.io/tracking-id', '')
    if site['delivery']['engine'] == 'argocd':
        app = site['delivery']['argocd']['project'] + '-' + release['name']
        owned = not any(helm) and tracking.startswith(app + ':')
    else:
        owned = (not tracking and not annotations.get('argocd.argoproj.io/installation-id') and
                 helm == (release['name'], release['namespace']) and labels.get('app.kubernetes.io/managed-by') == 'Helm')
    if not owned or meta.get('deletionTimestamp'):
        raise ValueError(f"{release['name']}: ownership conflict or deletion in progress: {meta['name']}; no implicit adoption")


def verify_objects(site, plan, manifests, available):
    introduced = {obj['spec']['group'] + '/' + obj['spec']['names']['kind']
                  for objects in manifests.values() for obj in objects if obj['kind'] == 'CustomResourceDefinition'
                  and obj['metadata']['name'] not in available}
    manual = plan['engine'] == 'manual'
    for release in plan['releases']:
        for obj in manifests[release['name']]:
            group, kind, namespace, name = identity(obj)
            if f'{group}/{kind}' in introduced:
                continue  # A new API cannot have existing instances yet.
            resource = kind.lower() + ('.' + group if group else '')
            scope = ['-n', namespace] if namespace else []
            meta = kubectl('get', resource, '--ignore-not-found', *scope, '-o', 'jsonpath={.metadata}', '--', name)
            if meta:
                check_owner(site, release, json.loads(meta))
            if manual:
                kubectl('auth', 'can-i', 'patch' if meta else 'create', resource, *scope, '--quiet')


def helm_status(name, namespace):
    return json.loads(subprocess.check_output(['helm', 'status', name, '-n', namespace, '-o', 'json']))


def verify_dependencies(site, plan, available):
    providers = site['profiles']
    selected = {release['name'] for release in plan['releases']}
    checks = {
        'kyverno': 'namespacedvalidatingpolicies.policies.kyverno.io',
        'external-secrets': 'externalsecrets.external-secrets.io', 'trust-manager': 'bundles.trust.cert-manager.io',
        'cert-manager': 'certificates.cert-manager.io', 'volsync': 'replicationsources.volsync.backube',
        'cloudnative-pg': 'clusters.postgresql.cnpg.io', 'plugin-barman-cloud': 'objectstores.barmancloud.cnpg.io',
        'grafana-operator': 'grafanas.grafana.integreatly.org', 'prometheus-crds': 'prometheusrules.monitoring.coreos.com',
    }
    for dep in sorted({dep for item in plan['releases'] for dep in item['requires']}):
        entry = CATALOG[dep]
        if dep in checks and checks[dep] not in available:
            raise ValueError(f'Missing prerequisite for {dep}: {checks[dep]}')
        if providers[entry['profile']]['provider'] != 'managed' and not entry.get('binding'):
            continue
        if plan['engine'] == 'manual':
            ready = helm_status(dep, entry['namespace'])['info']['status'] == 'deployed'
        else:
            cfg = site['delivery']['argocd']
            app = json.loads(get('applications.argoproj.io', cfg['project'] + '-' + dep, cfg['namespace'], 'json'))
            ready = (app['status']['sync']['status'] == 'Synced' and app['status']['health']['status'] == 'Healthy' and
                     app['metadata']['annotations']['platform-ops.io/argocd-owner'] == app['metadata']['name'])
        if not ready:
            raise ValueError(f'Include prerequisite {dep} or establish its health first')
    if 'gateway-api' not in selected and selected & {'kgateway', 'gateway-entry', 'multica-route'} and (
            site['contracts'].get('routing', {}).get('mode', 'gateway') == 'gateway'):
        for resource in ('gateways', 'httproutes', 'gatewayclasses'):
            if resource + '.gateway.networking.k8s.io' not in available:
                raise ValueError(f'Gateway API missing: {resource}')
    agents = {'victoria-metrics-agent', 'victoria-metrics-k8s-stack'}
    if agents & selected:
        other, = agents - selected
        existing = subprocess.check_output(['helm', 'list', '-n', 'monitoring-system', '--short', '--deployed',
                                            '--pending', '--failed', '--uninstalling', '--filter', f'^{other}$'])
        if existing.strip():
            raise ValueError(f'Retire {other} before switching telemetry mode')
    if 'applications.argoproj.io' in available and (plan['engine'] == 'manual' or selected & agents):
        owners = kubectl('get', 'applications.argoproj.io', '-A', '-o',
                         r'jsonpath={range .items[*]}{.metadata.annotations.platform-ops\.io/argocd-owner}{"\n"}{end}')
        forbidden = (selected if plan['engine'] == 'manual' else set()) | (agents - selected if agents & selected else set())
        for app in owners.splitlines():
            if any(app.endswith('-' + name) for name in forbidden):
                raise ValueError(f'Retire Argo CD owner {app} before changing delivery or collection mode')


def prerequisites(site, plan):
    names = {release['name'] for release in plan['releases']}
    values, contracts = site['values'], site['contracts']
    storage = contracts.get('storage', {})
    route = contracts.get('routing', {})
    if 'application-audit' in names and site['profiles']['policy']['provider'] == 'managed':
        if get('namespace', 'servitor-apps', output='jsonpath={.metadata.labels.platform-ops/policy}') != 'audit':
            raise ValueError('Label the application namespace platform-ops/policy=audit before enabling admission')
    if 'gateway-entry' in names:
        if 'kgateway' not in names:
            get('gatewayclass', route.get('gatewayClass', 'kgateway'))
        if get('secret', route['tlsSecret'], route['namespace'], 'jsonpath={.type}') != 'kubernetes.io/tls':
            raise ValueError('Expected a Gateway TLS Secret')
    if 'multica-route' in names and 'gateway-entry' not in names:
        if route['mode'] == 'gateway':
            gateway = json.loads(get('gateways.gateway.networking.k8s.io', route['gateway'], route['namespace'], 'json'))
            hostname = multica_hostname(site)
            if not any(listener['name'] == route['listener'] and listener['protocol'] == 'HTTPS' and
                       listener['port'] == 443 and listener.get('hostname') in (None, hostname, '*.' + route['domain'])
                       for listener in gateway['spec']['listeners']):
                raise ValueError('Gateway lacks the selected HTTPS listener for Multica on port 443')
        else:
            get('ingressclass', route['ingressClass'])
            if get('secret', route['tlsSecret'], 'servitor-apps', 'jsonpath={.type}') != 'kubernetes.io/tls':
                raise ValueError('Expected an Ingress TLS Secret')
            if route.get('entryServiceAnnotation'):
                service = route.get('annotations', {}).get(route['entryServiceAnnotation'])
                if not service or get('service', service, 'servitor-apps', 'jsonpath={.spec.type}') != 'LoadBalancer':
                    raise ValueError('Bind Ingress to the approved LoadBalancer Service')
    classes = {values[name].get('storageClass') or storage['storageClass']
               for name in names & {'postgres', 'valkey', 'clickhouse', 'application-backup', 'multica'}}
    if names & {'victoria-metrics-k8s-stack', 'victoria-logs-single'} and storage.get('storageClass'):
        classes.add(storage['storageClass'])
    for name in sorted(classes):
        get('storageclass', name)
    if 'alerts' in names and values.get('alerts', {}).get('collect', {}).get('postgres'):
        if not get('configmap', 'platform-db-ca', 'monitoring-system', r'jsonpath={.data.ca\.crt}'):
            raise ValueError('ConfigMap monitoring-system/platform-db-ca requires a nonempty data.ca.crt for PostgreSQL scraping')
    if 'application-backup' in names:
        backup = values['application-backup']
        get('volumesnapshotclasses.snapshot.storage.k8s.io', backup.get('snapshotClass') or storage['snapshotClass'])
        get('pvc', backup['sourcePVC'], 'servitor-apps')
        get('secret', backup['repository'], 'servitor-apps')
    if 'multica' in names:
        get('secret', contracts['database']['secretRef'], 'servitor-apps')
    if 'trust-bundle' in names:
        get('configmap', values['trust-bundle']['roots'], 'trust-system')
    if 'application-certificate' in names:
        cert = values['application-certificate']
        cluster = cert.get('issuerKind') == 'ClusterIssuer'
        get('clusterissuer' if cluster else 'issuer', cert['issuer'], '' if cluster else 'servitor-apps')
    secrets = {'authentik': ['authentik-config', 'platform-oidc-clients'], 'postgres': ['backup-s3', 'db-owner'],
               'valkey': ['valkey-auth', 'valkey-tls'], 'clickhouse': ['clickhouse-auth', 'clickhouse-tls'],
               'webhook-relay': ['relay-token', 'relay-target'], 'langfuse': ['langfuse-client', 'langfuse-trust'],
               'victoria-metrics-agent': ['telemetry-client']}
    if site['profiles']['observe'].get('mode') == 'light':
        secrets.update({'observability': ['app-metrics-reader'], 'opentelemetry-collector': ['app-metrics-writer']})
    for name in sorted(names & secrets.keys()):
        for secret in secrets[name]:
            get('secret', secret, CATALOG[name]['namespace'])


def preflight(site, plan, manifests):
    available = set(kubectl('api-resources', '--cached=false', '-o', 'name').splitlines())
    verify_dependencies(site, plan, available)
    prerequisites(site, plan)
    verify_objects(site, plan, manifests, available)
