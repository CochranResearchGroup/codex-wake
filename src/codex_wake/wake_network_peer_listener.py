"""Same-process socket routing for private Wake peer HTTP."""
from contextlib import ExitStack
import socket

from .wake_network_peer_transport import checked_origin, open_listener


_TRANSPORTS = {'tailnet': 'tailnet-http', 'loopback': 'loopback-http'}
_PEER_PREFIX = '/network/v1/peers/{peer_id}'
_PEER_PATHS = frozenset(_PEER_PREFIX + suffix for suffix in (
    '/directory', '/messages/send', '/messages/status', '/messages/pull', '/messages/receipt',
    '/management/pull', '/management/start', '/management/complete',
))


def listeners(policy):
    if not isinstance(policy, dict) or 'tailnet' not in policy or set(policy) - _TRANSPORTS.keys():
        raise ValueError('explicit Tailnet listener and optional loopback listener required')
    return {transport: checked_origin(policy[key], transport)
            for key, transport in _TRANSPORTS.items() if key in policy}


def peer_routes(routes):
    return [route for route in routes if route.path in _PEER_PATHS]


def dispatch(public_app):
    """Select by the accepted socket, independent of Host and forwarded headers."""
    async def application(scope, receive, send):
        address = scope.get('server')
        selected = public_app.state.peer_apps.get(tuple(address[:2])) if address else None
        await (selected or public_app)(scope, receive, send)
    return application


def run(public_app, port, policy, config):
    import uvicorn

    with ExitStack() as stack:
        public = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
        public.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        public.bind(('127.0.0.1', port))
        public.listen()
        sockets = [public]
        for transport, url in listeners(policy).items():
            sockets.append(stack.enter_context(open_listener(url.geturl(), transport)))
        uvicorn.Server(uvicorn.Config(dispatch(public_app), **config)).run(sockets=sockets)
