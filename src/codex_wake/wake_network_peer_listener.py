"""Same-process socket routing for private Wake peer HTTP."""
import asyncio
from contextlib import nullcontext
import logging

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


def private_app(routes):
    """Serve only peer routes, under the same release admission as the public app."""
    from starlette.applications import Starlette
    from .release_admission import AdmissionMiddleware

    app = Starlette(routes=peer_routes(routes))
    app.router.redirect_slashes = False
    app.add_middleware(AdmissionMiddleware)
    return app


def run(public_app, port, policy, config):
    import uvicorn

    class PeerServer(uvicorn.Server):
        def capture_signals(self):
            return nullcontext()

    async def serve():
        public = uvicorn.Server(uvicorn.Config(public_app, host='127.0.0.1', port=port, **config))
        stopped = asyncio.Event()
        running = []

        async def run_peer(transport, url, app):
            while not public.started:
                if stopped.is_set():
                    return
                await asyncio.sleep(.05)
            logger = logging.getLogger(__name__)
            reported = False
            while not stopped.is_set():
                try:
                    listener = open_listener(url.geturl(), transport)
                except (OSError, ValueError):
                    if not reported:
                        logger.warning('Wake %s listener unavailable; will retry', transport)
                        reported = True
                    try:
                        await asyncio.wait_for(stopped.wait(), timeout=2)
                    except TimeoutError:
                        pass
                    continue
                with listener:
                    peer = PeerServer(uvicorn.Config(app, **dict(config, lifespan='off')))
                    running.append(peer)
                    await peer.serve(sockets=[listener])
                return

        tasks = [
            asyncio.create_task(run_peer(transport, url, public_app.state.peer_apps[url.hostname, url.port]))
            for transport, url in listeners(policy).items()
        ]
        try:
            await public.serve()
        finally:
            stopped.set()
            for peer in running:
                peer.should_exit = True
            await asyncio.gather(*tasks)

    asyncio.run(serve())
