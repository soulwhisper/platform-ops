"""Serve a single exported test release over TLS inside the disposable CI cluster."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import ssl
import subprocess
from urllib.parse import urlsplit


class GitHandler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def serve_git(self):
        url = urlsplit(self.path)
        if (self.command, url.path) not in {('GET', '/site.git/info/refs'), ('POST', '/site.git/git-upload-pack')}:
            self.send_error(404)
            return
        env = dict(os.environ, GIT_PROJECT_ROOT='/tmp', GIT_HTTP_EXPORT_ALL='1',
                   PATH_INFO=url.path, QUERY_STRING=url.query, REQUEST_METHOD=self.command,
                   CONTENT_TYPE=self.headers.get('Content-Type', ''), REMOTE_ADDR=self.client_address[0])
        result = subprocess.check_output(['git', 'http-backend'], env=env,
                                         input=self.rfile.read(int(self.headers.get('Content-Length', '0'))))
        headers, body = result.split(b'\r\n\r\n', 1)
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        for header in headers.decode().splitlines():
            self.send_header(*header.split(': ', 1))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = serve_git


if __name__ == '__main__':
    # Build a one-commit Git protocol fixture in the pod's disposable filesystem.
    contents = Path('/input/resources.yaml').read_bytes()
    subprocess.run(['git', 'init', '--bare', '--initial-branch=approved', '/tmp/site.git'], check=True)
    prefix = (b'commit refs/heads/approved\ncommitter Fixture <ci@example.invalid> 1700000000 +0000\n'
              b'data 8\napproved\nM 100644 inline releases/application-network/resources.yaml\n')
    subprocess.run(['git', '-C', '/tmp/site.git', 'fast-import', '--quiet'], check=True,
                   input=prefix + f'data {len(contents)}\n'.encode() + contents + b'\n\ndone\n')
    server = ThreadingHTTPServer(('0.0.0.0', 8443), GitHandler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain('/tls/tls.crt', '/tls/tls.key')
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server.serve_forever()
