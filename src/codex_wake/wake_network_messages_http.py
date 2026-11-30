"""HTTP routing for Wake network message custody."""
from starlette.routing import Route

from .wake_network_http import guard
from .wake_network_messages import MESSAGE_REQUEST_BYTES


def message_routes(messages, verifier, host):
    guarded = guard(verifier, host)
    entries = (
        ('/network/v1/messages/status', messages.client_status, True),
        ('/network/v1/peers/{peer_id}/messages/status', messages.peer_status, False),
        ('/network/v1/peers/{peer_id}/messages/pull', messages.pull, False),
        ('/network/v1/peers/{peer_id}/messages/receipt', messages.receipt, False),
    )
    return [
        Route('/network/v1/messages/send',
              guarded(messages.client_send, client=True, client_body_limit=MESSAGE_REQUEST_BYTES), methods=['POST']),
        Route('/network/v1/peers/{peer_id}/messages/send',
              guarded(messages.peer_send, peer_body=(messages.authorize_peer, MESSAGE_REQUEST_BYTES)),
              methods=['POST']),
        *[Route(path, guarded(handler, client=client), methods=['POST']) for path, handler, client in entries],
    ]
