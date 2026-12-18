"""Plan, render, verify and promote separately owned Kubernetes services."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

import gitops
import manifests
import target
from planner import CATALOG, PROFILES, ROOT, load, normalize, plan

SCRIPTS = ROOT.parent / 'scripts'


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('prepare')
    commands.add_parser('catalog', help='Public profile image index, including both Argo CD sizes')
    for action in ('validate', 'plan', 'inventory', 'bootstrap-argocd', 'export', 'render', 'images',
                   'preflight', 'status', 'manual', 'install', 'accept'):
        sub = commands.add_parser(action)
        sub.add_argument('--site' if action in ('render', 'images') else 'site', type=Path)
        if action == 'export':
            sub.add_argument('output', type=Path)
        if action == 'accept':
            sub.add_argument('--suite', choices=['admission'])
            sub.add_argument('--authorize-uid')
        if action != 'bootstrap-argocd':
            sub.add_argument('names', nargs='*', metavar='PROFILE_OR_RELEASE')
    return parser.parse_args()


def example(mode):
    raw = load(ROOT / 'site.example.yaml')
    raw['profiles']['observe']['mode'] = mode
    raw['enable'] = [name for name, item in CATALOG.items()
                     if item.get('optional') and mode in item.get('modes', [mode])]
    return normalize(raw)


def argo_images(site):
    if site['delivery']['argocd']['provider'] == 'existing':
        return set()
    stream = gitops.bootstrap(site, None, manifests.chart('argocd'), 'images')
    return {image for obj in manifests.parse(stream) for image in manifests.images(obj)}


def index(site, rendered, *, tools=True):
    groups = manifests.inventory(rendered)
    if tools:
        if site['delivery']['engine'] == 'argocd':
            groups['argocd'] = argo_images(site)
        if site['profiles']['test']['provider'] != 'external':
            groups['test'] = set()
    return groups


def serialize(groups):
    return json.dumps({key: sorted(value) for key, value in groups.items()}, sort_keys=True, indent=2)


def offline_check(groups, *, exact=False):
    if os.environ.get('PLATFORM_OFFLINE') == '1':
        cmd = [sys.executable, SCRIPTS / 'offline/bundle.py', 'check-inventory']
        if exact:
            cmd.append('--exact')
        subprocess.run(cmd, input=serialize(groups), text=True, check=True, stdout=sys.stderr)


def example_index():
    groups = {role: set() for role in PROFILES | {'argocd'}}
    for mode in ('full', 'light', 'forward'):
        site = example(mode)
        resolved, layers = plan(site, [] if mode == 'full' else ['observe'])
        with tempfile.TemporaryDirectory() as work:
            releases = manifests.state(resolved, layers, Path(work))
            rendered = manifests.render(site, releases)
            for role, refs in manifests.inventory(rendered).items():
                groups[role].update(refs)
        if mode == 'full':
            for ha in (False, True):
                site['delivery']['argocd']['ha'] = ha
                groups['argocd'].update(argo_images(site))
    groups['observe'].discard(site['values']['observability']['grafanaImage'])
    return groups


def acceptance(args, site, rendered, work):
    if bool(args.suite) != bool(args.authorize_uid):
        raise ValueError('Active tests require both --suite and --authorize-uid')
    cmd = [sys.executable, SCRIPTS / 'acceptance.py']
    provider = site['profiles']['test']['provider']
    if provider == 'external' and args.suite:
        raise ValueError('Active tests require an explicitly selected test provider')
    if args.suite and args.names:
        raise ValueError('Active tests use a separately authorized suite, not release selectors')
    if rendered and provider != 'external':
        path = work / 'rendered.yaml'
        with path.open('w') as stream:
            manifests.dump(rendered, stream)
        subprocess.run([*cmd, 'static', '--kube-version', site['target']['kubeVersion'], '--file', path], check=True)
    if args.suite:
        target.private_site(site, args.site)
        subprocess.run([*cmd, 'active', args.site, '--suite', args.suite, '--authorize-uid', args.authorize_uid], check=True)
    elif not rendered:
        print('NO_CHANGES')
    elif provider == 'external':
        print('Test provider is external; no local acceptance checks ran. Collect evidence from the site owner.')
    else:
        print('Static site checks passed; live readiness requires preflight and status')


def bootstrap(args, site, work):
    cfg = site['delivery']['argocd']
    if site['delivery']['engine'] != 'argocd' or cfg['provider'] != 'managed':
        raise ValueError('Bootstrap requires explicit managed Argo CD delivery')
    if not cfg.get('server'):
        raise ValueError('Set delivery.argocd.server for bootstrap')
    target.private_site(site, args.site)
    offline_check({'argocd': argo_images(site)})
    target.config_file(site, args.site, work)
    target.verify_target(site)
    gitops.bootstrap(site, args.site, manifests.chart('argocd'), 'install')


def execute(args, site, work):
    action = args.command
    if action == 'bootstrap-argocd':
        return bootstrap(args, site, work)
    selected = getattr(args, 'names', [])
    resolved, inputs = plan(site, selected)
    engine = resolved['engine']
    if action == 'plan':
        print(json.dumps(resolved, indent=2))
        return
    if action == 'manual' and engine != 'manual' or action in ('export', 'install') and engine != 'argocd':
        raise ValueError('Wrong delivery engine: disallow overlapping Helmfile and Argo CD ownership')
    if not inputs and action not in ('images', 'inventory', 'accept'):
        print('NO_CHANGES', file=sys.stderr if action == 'render' else sys.stdout)
        return
    if engine == 'argocd' and action in ('preflight', 'install', 'status'):
        cfg = site['delivery']['argocd']
        if not cfg.get('repository') or action in ('preflight', 'install') and not cfg.get('server'):
            raise ValueError('Set the approved Argo CD repository and live server')
        if action == 'install' and not cfg.get('revision'):
            raise ValueError('Argo CD promotion requires the full approved Git commit SHA')
    live = action in ('install', 'manual', 'status', 'preflight')
    if live:
        target.private_site(site, args.site)
        config = target.config_file(site, args.site, work)
    releases = manifests.state(resolved, inputs, work)
    rendered = manifests.render(site, releases)
    if action == 'render':
        return manifests.dump(rendered, sys.stdout)
    if action in ('inventory', 'images'):
        groups = index(site, rendered, tools=not selected)
        if action == 'inventory':
            print(serialize(groups))
        else:
            refs = set().union(*groups.values())
            if args.site is None:
                refs.discard(site['values']['observability']['grafanaImage'])
            for image in sorted(refs):
                print(image)
        return
    if os.environ.get('PLATFORM_OFFLINE') == '1':
        groups = index(site, rendered, tools=not selected)
        if selected and engine == 'argocd' and action in ('preflight', 'install'):
            groups['argocd'] = set()  # CLI only; bootstrap validates server images separately.
        if selected and action == 'accept' and site['profiles']['test']['provider'] != 'external':
            groups['test'] = set()
        offline_check(groups, exact=not selected)
    if action == 'validate':
        print(f"Validated {len(releases)} releases for Kubernetes {site['target']['kubeVersion']}")
    elif action == 'accept':
        acceptance(args, site, rendered, work)
    elif action == 'export':
        if args.output.resolve().is_relative_to(ROOT.parent):
            raise ValueError('Export outside the public checkout or field pack')
        gitops.deliver(action, site, args.site, resolved, rendered, args.output)
    elif live:
        target.verify_target(site)
        if action != 'status':
            target.preflight(site, resolved, rendered)
            if engine == 'argocd':
                gitops.preflight(site, args.site, resolved, rendered)
        if action == 'preflight':
            print('Verified target, ownership and selected prerequisites; no resources changed')
        elif engine == 'argocd':
            gitops.deliver(action, site, args.site, resolved, rendered, None)
        elif action == 'status':
            for release in releases:
                current = target.helm_status(release['name'], release['namespace'])
                print(release['name'], current['info']['status'], 'revision:', current['version'])
        else:
            manifests.manual(releases, work, site, config)


def main():
    os.umask(0o077)
    target.isolate()
    args = arguments()
    if args.command == 'prepare':
        return manifests.prepare()
    if args.command == 'catalog' or args.command == 'images' and not args.site and not args.names:
        groups = example_index()
        if args.command == 'catalog':
            print(serialize(groups))
        else:
            print(*sorted(set().union(*groups.values())), sep='\n')
        return
    if args.site is None:
        site = example('forward' if 'victoria-metrics-agent' in args.names else 'full')
    else:
        site = normalize(load(args.site / 'site.yaml'))
    with tempfile.TemporaryDirectory() as work:
        execute(args, site, Path(work))


if __name__ == '__main__':
    try:
        main()
    except yaml.YAMLError:
        sys.exit('Invalid YAML in site or rendered input')
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f'Platform: {error}')
    except (KeyError, TypeError, AttributeError) as error:
        sys.exit(f'Invalid or incomplete settings: {error}')
