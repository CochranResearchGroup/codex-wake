"""Source and real-socket boundary coverage for the split peer transport."""
import json
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

from codex_wake.wake_network_peer_transport import ExchangeUnavailable, PeerTransport, checked_origin, open_listener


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

        with socket.socket() as candidate:
            candidate.bind(('127.0.0.1', 0))
            port = candidate.getsockname()[1]
        server = HTTPServer(('127.0.0.1', port), Handler, bind_and_activate=False)
        server.socket.close()
        server.socket = open_listener(f'http://127.0.0.1:{port}', 'loopback-http')
        server.server_port = port
        owner = threading.Thread(target=server.serve_forever, daemon=True)
        owner.start()
        try:
            with tempfile.TemporaryDirectory() as directory:
                credential = Path(directory) / 'key'
                credential.touch(mode=0o600)
                credential.write_text('x' * 40)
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
        with socket.socket() as candidate:
            candidate.bind(('127.0.0.1', 0))
            port = candidate.getsockname()[1]
        with open_listener(f'http://127.0.0.1:{port}', 'loopback-http') as listener:
            device = listener.getsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, 16)
            self.assertEqual(device.rstrip(b'\0'), b'lo')
            self.assertEqual(listener.getsockname(), ('127.0.0.1', port))
