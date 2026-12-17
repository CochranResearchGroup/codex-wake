"""Explicit peer HTTP transports. Plain requests stay on the selected Linux interface."""
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from ipaddress import IPv4Address, IPv4Network
import json
import re
import socket
import ssl
from urllib import error, parse, request

from .message_owner import _private
from .native_clock import NoRedirect
from .wake_network import _IDENTIFIER
from .wake_network_messages import PULL_RESPONSE_BYTES


_TAILNET = IPv4Network('100.64.0.0/10')
_INTERFACES = {'tailnet-http': 'tailscale0', 'loopback-http': 'lo'}
_CREDENTIAL_FILE_LIMIT = 4096


class ExchangeUnavailable(OSError):
    pass


def peer_path(peer):
    if not isinstance(peer, str) or not re.fullmatch(_IDENTIFIER, peer):
        raise ValueError('invalid Wake peer ID')
    return '/network/v1/peers/' + parse.quote(peer, safe='')


def checked_origin(origin, transport):
    url = parse.urlsplit(origin)
    if (not url.hostname or url.username is not None or url.password is not None
            or url.path not in ('', '/') or url.query or url.fragment
            or (url.port is not None and url.port < 1)):
        raise ValueError('explicit Wake peer origin required')
    if transport == 'https' and url.scheme == 'https':
        return url
    if transport not in _INTERFACES or url.scheme != 'http' or url.port is None:
        raise ValueError('explicit HTTP transport and port required')
    ip = IPv4Address(url.hostname)
    if (transport == 'tailnet-http' and ip not in _TAILNET
            or transport == 'loopback-http' and str(ip) != '127.0.0.1'
            or origin not in (f'http://{ip}:{url.port}', f'http://{ip}:{url.port}/')):
        raise ValueError('exact IPv4 peer transport address required')
    return url


def interface_socket(transport, *, timeout=None):
    if not hasattr(socket, 'SO_BINDTODEVICE'):
        raise OSError('private peer HTTP requires Linux interface binding')
    conn = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        interface = _INTERFACES[transport]
        socket.if_nametoindex(interface)
        conn.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, interface.encode() + b'\0')
        conn.settimeout(timeout)
        return conn
    except Exception:
        conn.close()
        raise


def open_listener(origin, transport):
    """Require that the literal IPv4 address belongs to the bound interface."""
    import fcntl
    import struct

    url = checked_origin(origin, transport)
    conn = interface_socket(transport)
    try:
        request_buffer = struct.pack('256s', _INTERFACES[transport].encode())
        local = socket.inet_ntoa(fcntl.ioctl(conn, 0x8915, request_buffer)[20:24])  # SIOCGIFADDR
        if local != url.hostname:
            raise ValueError('peer listener address is not assigned to the selected interface')
        conn.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        conn.bind((local, url.port))
        conn.listen()
        return conn
    except Exception:
        conn.close()
        raise


class InterfaceHTTPConnection(HTTPConnection):
    def __init__(self, host, port, transport, timeout):
        super().__init__(host, port, timeout=timeout)
        self.transport = transport

    def connect(self):
        conn = interface_socket(self.transport, timeout=self.timeout)
        try:
            conn.connect((self.host, self.port))
        except OSError:
            conn.close()
            raise
        self.sock = conn


class PeerTransport:
    def __init__(self, origin, peer, credential_file, *, transport='https', ca_file=None):
        self.endpoint = checked_origin(origin, transport)
        self.peer_path = peer_path(peer)
        self.origin = origin.rstrip('/') + self.peer_path
        self.credential_file = credential_file
        self.transport = transport
        if transport == 'https':
            context = ssl.create_default_context(cafile=ca_file)
            self.opener = request.build_opener(request.ProxyHandler({}), NoRedirect(),
                                               request.HTTPSHandler(context=context))
        elif ca_file is not None:
            raise ValueError('TLS trust settings require HTTPS')

    def _authorization(self):
        try:
            with _private(self.credential_file).open(encoding='utf-8') as stream:
                raw = stream.read(_CREDENTIAL_FILE_LIMIT + 1)
            secret = raw.strip()
            if len(raw) > _CREDENTIAL_FILE_LIMIT or not re.fullmatch(r'[A-Za-z0-9_-]{32,256}', secret):
                raise ValueError('invalid peer credential')
        except (OSError, ValueError):
            raise ExchangeUnavailable('peer_credential_unavailable') from None
        return 'Bearer ' + secret

    def __call__(self, verb, value):
        path = '/directory' if verb == 'directory' else '/messages/' + verb
        return self.exchange(path, value, method='PUT' if verb == 'directory' else 'POST')

    def exchange(self, path, value, *, method='POST', timeout=5):
        body = json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()
        headers = {'Authorization': self._authorization(), 'Content-Type': 'application/json'}
        try:
            if self.transport == 'https':
                call = request.Request(self.origin + path, data=body, headers=headers, method=method)
                try:
                    with self.opener.open(call, timeout=timeout) as response:
                        status = response.status
                        raw = self._read(response, status)
                except error.HTTPError as response:
                    with response:
                        status = response.code
                        raw = self._read(response, status)
            else:
                conn = InterfaceHTTPConnection(self.endpoint.hostname, self.endpoint.port, self.transport, timeout)
                with closing(conn):
                    conn.request(method, self.peer_path + path, body, headers)
                    with conn.getresponse() as response:
                        status = response.status
                        raw = self._read(response, status)
        except ExchangeUnavailable:
            raise
        except (OSError, HTTPException, ValueError):
            raise ExchangeUnavailable('network_unavailable') from None
        try:
            result = json.loads(raw)
        except (ValueError, UnicodeError):
            result = None
        if not 200 <= status < 300:
            reason = result.get('error') if isinstance(result, dict) else None
            raise ExchangeUnavailable(reason if isinstance(reason, str) and re.fullmatch(_IDENTIFIER, reason)
                                      else 'network_request_refused')
        if not isinstance(result, dict):
            raise ExchangeUnavailable('network_response_invalid')
        return result

    @staticmethod
    def _read(response, status):
        limit = PULL_RESPONSE_BYTES if 200 <= status < 300 else 4096
        value = response.read(limit + 1)
        if len(value) > limit:
            raise ExchangeUnavailable('network_response_too_large')
        return value


class PeerHTTPS(PeerTransport):
    def __init__(self, origin, peer, credential_file, *, ca_file=None):
        super().__init__(origin, peer, credential_file, ca_file=ca_file)
