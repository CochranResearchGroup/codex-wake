"""Synthetic StableTime observations for isolated, cross-process unit tests."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import ssl
import subprocess
import tempfile
import threading
import time
from uuid import uuid4

from tests.test_native_clock import response


@contextmanager
def stable_time_fixture(*, utc_origin=None):
    with tempfile.TemporaryDirectory(prefix='cw-time-') as directory:
        root = Path(directory)
        certificate, key = root / 'ca.pem', root / 'key.pem'
        subprocess.run([
            'openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
            '-keyout', str(key), '-out', str(certificate), '-days', '1',
            '-subj', '/CN=localhost', '-addext',
            'subjectAltName=DNS:localhost,IP:127.0.0.1',
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        key.chmod(0o600)
        token = secrets.token_hex(32)
        token_file = root / 'token'
        token_file.write_text(token)
        token_file.chmod(0o600)
        epoch = str(uuid4())
        started = time.monotonic_ns()

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path != '/v1/time':
                    self.send_error(404)
                    return
                if not secrets.compare_digest(self.headers.get('Authorization', ''), 'Bearer ' + token):
                    self.send_error(401)
                    return
                counter = time.monotonic_ns()
                point = (datetime.now(timezone.utc) if utc_origin is None else
                         utc_origin + timedelta(microseconds=(counter - started) / 1000))
                value = response()
                value.update(epoch=epoch, operators=['fixture-a', 'fixture-b'])
                value['measurement'] = dict(counter=str(counter), frequency_hz='1000000000')
                value['estimate'] = dict(
                    earliest_utc=(point - timedelta(microseconds=1)).isoformat(),
                    utc=point.isoformat(),
                    latest_utc=(point + timedelta(microseconds=1)).isoformat(),
                    maximum_error_ns=1000, maximum_error_ms=.001,
                )
                body = json.dumps(value).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certificate, key)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        configuration = root / 'client.json'
        configuration.write_text(json.dumps(dict(
            url=f'https://127.0.0.1:{server.server_port}',
            token_file=str(token_file), ca_file=str(certificate))))
        configuration.chmod(0o600)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield configuration
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=5)
            if worker.is_alive():
                raise RuntimeError('unit-test clock thread did not exit')
