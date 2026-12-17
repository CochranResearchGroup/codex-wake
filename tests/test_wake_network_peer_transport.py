"""Source and real-socket boundary coverage for the split peer transport."""
import importlib.util
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
import socket
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

from codex_wake.wake_network_peer_transport import ExchangeUnavailable, PeerTransport, checked_origin, open_listener


def ephemeral_loopback_listener():
    endpoint = SimpleNamespace(hostname='127.0.0.1', port=0)
    with patch('codex_wake.wake_network_peer_transport.checked_origin', return_value=endpoint):
        return open_listener('http://127.0.0.1:8444', 'loopback-http')


class WakePeerTransportTests(unittest.TestCase):
    def test_plain_transport_requires_exact_mode_address_and_port(self):
        pairs = [
            ('http://100.64.1.1:8080', 'https'),
            ('http://100.64.1.1', 'tailnet-http'),
            ('http://100.64.1.1:0', 'tailnet-http'),
            ('http://192.168.1.10:8080', 'tailnet-http'),
            ('http://wake.example:8080', 'tailnet-http'),
            ('http://127.0.0.1:8080', 'tailnet-http'),
            ('http://127.0.0.2:8080', 'loopback-http'),
            ('http://user@100.64.1.1:8080', 'tailnet-http'),
            ('http://100.64.1.1:8080/other', 'tailnet-http'),
        ]
        for origin, mode in pairs:
            with self.subTest(origin=origin, mode=mode), self.assertRaises(ValueError):
                checked_origin(origin, mode)
        self.assertEqual(checked_origin('http://100.64.1.1:8080', 'tailnet-http').hostname, '100.64.1.1')

    @unittest.skipUnless(hasattr(socket, 'SO_BINDTODEVICE'), 'requires Linux interface binding')
    def test_loopback_mode_ignores_proxy_and_does_not_follow_redirect(self):
        calls = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                calls.append((self.path, bool(self.headers.get('Authorization'))))
                if self.path.endswith('/redirect'):
                    self.send_response(302)
                    self.send_header('Location', '/disallowed')
                    self.end_headers()
                else:
                    data = json.dumps({'status': 'ready'}).encode()
                    self.send_response(200)
                    self.send_header('Content-Length', str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)

            def log_message(self, *args):
                pass

        server = HTTPServer(('127.0.0.1', 0), Handler, bind_and_activate=False)
        server.socket.close()
        server.socket = ephemeral_loopback_listener()
        server.server_port = server.socket.getsockname()[1]
        owner = threading.Thread(target=server.serve_forever, daemon=True)
        owner.start()
        try:
            with tempfile.TemporaryDirectory() as directory:
                credential = Path(directory) / 'key'
                credential.touch(mode=0o600)
                credential.write_text('  ' + 'x' * 256 + '\n\n')
                origin = f'http://127.0.0.1:{server.server_port}'
                peer = PeerTransport(origin, 'fixture', credential, transport='loopback-http')
                with patch.dict('os.environ', {'http_proxy': 'http://127.0.0.1:1', 'no_proxy': ''}):
                    self.assertEqual(peer('pull', {}), {'status': 'ready'})
                    with self.assertRaisesRegex(ExchangeUnavailable, 'network_request_refused'):
                        peer('redirect', {})
        finally:
            server.shutdown()
            owner.join(2)
            server.server_close()
        self.assertEqual(calls, [('/network/v1/peers/fixture/messages/pull', True),
                                 ('/network/v1/peers/fixture/messages/redirect', True)])

    @unittest.skipUnless(hasattr(socket, 'SO_BINDTODEVICE'), 'requires Linux interface binding')
    def test_listener_binds_loopback_device(self):
        with ephemeral_loopback_listener() as listener:
            device = listener.getsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, 16)
            self.assertEqual(device.rstrip(b'\0'), b'lo')
            self.assertEqual(listener.getsockname()[0], '127.0.0.1')
            self.assertGreater(listener.getsockname()[1], 0)

    @unittest.skipUnless(importlib.util.find_spec('starlette'), 'requires MCP HTTP dependencies')
    def test_private_peer_app_holds_writes_during_release_activation(self):
        from starlette.responses import PlainTextResponse
        from starlette.routing import Route
        from codex_wake.release_admission import AdmissionMiddleware
        from codex_wake.wake_network_peer_listener import private_app

        async def peer(request):
            return PlainTextResponse('ok')
        path = '/network/v1/peers/{peer_id}/messages/send'
        app = private_app([Route(path, peer, methods=['POST']), Route('/token', peer, methods=['POST'])])
        self.assertEqual([route.path for route in app.routes], [path])
        self.assertIn(AdmissionMiddleware, [item.cls for item in app.user_middleware])
        self.assertFalse(app.router.redirect_slashes)

    @unittest.skipUnless(importlib.util.find_spec('uvicorn') and importlib.util.find_spec('starlette'),
                         'requires MCP HTTP dependencies')
    def test_public_http_starts_when_private_binding_fails(self):
        from urllib.error import HTTPError
        from urllib.request import urlopen

        code = """
import socket
from unittest.mock import patch
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from codex_wake.wake_network_peer_listener import run

async def discovery(request):
    return PlainTextResponse('issuer available')
app = Starlette(routes=[Route('/.well-known/oauth-authorization-server', discovery)])
async def peer(request):
    return PlainTextResponse('peer available')
app.state.peer_apps = {('100.64.0.1', 8444): Starlette(routes=[Route('/peer', peer)])}
attempts = 0
def bind_after_delay(*args):
    global attempts
    attempts += 1
    if attempts == 1:
        raise OSError('private interface unavailable')
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0))
    listener.listen()
    print(f'Private retry bound port {listener.getsockname()[1]}', flush=True)
    return listener
with patch('codex_wake.wake_network_peer_listener.open_listener', side_effect=bind_after_delay):
    run(app, 0, {'tailnet': 'http://100.64.0.1:8444'}, {'access_log': False})
"""
        with tempfile.TemporaryDirectory() as directory:
            log_path = Path(directory) / 'server.log'
            with log_path.open('ab') as log, subprocess.Popen(
                    [sys.executable, '-c', code], stdout=log, stderr=log) as process:
                try:
                    deadline = time.monotonic() + 8
                    while time.monotonic() < deadline:
                        output = log_path.read_text()
                        address = re.search(r'Uvicorn running on http://127\.0\.0\.1:(\d+)', output)
                        if address or process.poll() is not None:
                            break
                        time.sleep(.05)
                    self.assertIsNotNone(address, output)
                    with urlopen(f'http://127.0.0.1:{address[1]}/.well-known/oauth-authorization-server',
                                 timeout=2) as response:
                        self.assertEqual(response.read(), b'issuer available')
                    while time.monotonic() < deadline:
                        output = log_path.read_text()
                        private = re.search(r'Private retry bound port (\d+)', output)
                        if private:
                            break
                        time.sleep(.05)
                    self.assertIsNotNone(private, output)
                    with urlopen(f'http://127.0.0.1:{private[1]}/peer', timeout=2) as response:
                        self.assertEqual(response.read(), b'peer available')
                    with self.assertRaises(HTTPError) as denied:
                        urlopen(f'http://127.0.0.1:{private[1]}/.well-known/oauth-authorization-server', timeout=2)
                    self.assertEqual(denied.exception.code, 404)
                    denied.exception.close()
                finally:
                    if process.poll() is None:
                        process.terminate()
                    process.wait(timeout=5)
