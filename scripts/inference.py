"""Check an approved application API. No Kubernetes client or platform admin access."""

import argparse
import http.client
import json
import os
from pathlib import Path
import re
import ssl
import time
from urllib.parse import urlsplit

import yaml


def request(site, generate):
    config = yaml.safe_load((site / 'inference.yaml').read_text())
    if not isinstance(config, dict) or set(config) != {'baseURL', 'model'}:
        raise SystemExit('Expected only baseURL and model')
    base = config['baseURL']
    if not isinstance(base, str) or not re.fullmatch(r'https://[a-zA-Z0-9.-]+(?::[0-9]+)?(?:/[a-zA-Z0-9_-]+)*/v1/?', base):
        raise SystemExit('Expected an HTTPS model endpoint ending in /v1 without credentials or query')
    url = urlsplit(base)
    model = config['model']
    if not isinstance(model, str) or not model.strip():
        raise SystemExit('Expected an approved model alias')
    ca = site / 'inference-ca.crt'
    context = ssl.create_default_context(cafile=ca if ca.is_file() else None)
    with (site / 'inference.token').open() as token:
        if os.fstat(token.fileno()).st_mode & 0o077:
            raise SystemExit('Restrict inference.token to its owner (chmod 600)')
        key = token.read().strip()
    if not re.fullmatch(r'[!-~]+', key):
        raise SystemExit('Expected a single application token')
    # No redirects or implicit proxy: never forward the bearer token to a second host.
    conn = http.client.HTTPSConnection(url.hostname, url.port, timeout=60, context=context)
    headers = {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'}
    path = url.path.rstrip('/')
    started = time.monotonic()
    try:
        if generate:
            body = json.dumps({'model': model, 'messages': [{'role': 'user', 'content': 'Reply with OK.'}],
                               'max_tokens': 32, 'stream': False})
            conn.request('POST', path + '/chat/completions', body, headers)
        else:
            conn.request('GET', path + '/models', headers=headers)
        response = conn.getresponse()
        if response.status != 200:
            raise SystemExit(f'Model API returned HTTP {response.status}; no redirects or retries')
        data = json.loads(response.read(2 * 1024 * 1024))
    finally:
        conn.close()
    if generate:
        content = data['choices'][0]['message']['content']
        if not isinstance(content, str) or not content.strip():
            raise SystemExit('Empty assistant reply')
    elif not any(entry.get('id') == model for entry in data['data']):
        raise SystemExit('Approved model alias is not available to this application')
    print(f'{"Inference" if generate else "Model access"} verified in {time.monotonic() - started:.2f}s')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('site', type=Path)
    parser.add_argument('--generate', action='store_true', help='Send one synthetic prompt; consumes quota')
    args = parser.parse_args()
    try:
        request(args.site, args.generate)
    except (OSError, http.client.HTTPException, yaml.YAMLError, ValueError, KeyError, IndexError, TypeError, AttributeError):
        # Parser and transport exceptions can contain headers or response bodies.
        raise SystemExit('Model API check failed: check private inputs, TLS, connectivity and response schema') from None
