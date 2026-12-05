"""Drain package-owned request/tick admission before a standalone update."""
from contextlib import contextmanager
import json
import os
from pathlib import Path


class UpdateHeld(RuntimeError):
    pass


def installation_root():
    return Path(os.environ.get('CODEX_WAKE_INSTALL_ROOT', Path.home() / '.local/share/codex-wake'))


@contextmanager
def admission(prefix=None, *, drain=False):
    root = Path(prefix) if prefix is not None else installation_root()
    directory = root / 'lifecycle'
    # Unmanaged installations retain their existing behavior.
    if not directory.exists() and not drain:
        yield
        return
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (directory / 'admission.lock').open('a+b') as stream:
        if os.name == 'nt':
            import msvcrt
            stream.write(b'0')
            stream.flush()
            stream.seek(0)
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise UpdateHeld('request_or_delivery_in_flight') from None
        else:
            import fcntl
            try:
                fcntl.flock(stream, (fcntl.LOCK_EX if drain else fcntl.LOCK_SH) | fcntl.LOCK_NB)
            except BlockingIOError:
                raise UpdateHeld('request_or_delivery_in_flight') from None
        try:
            if not drain:
                state = directory / 'state.json'
                if state.exists() and json.loads(state.read_text()).get('attempt'):
                    raise UpdateHeld('release_activation_in_progress')
            yield
        finally:
            if os.name == 'nt':
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


class AdmissionMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope['method'] in ('GET', 'HEAD', 'OPTIONS'):
            return await self.app(scope, receive, send)
        try:
            with admission():
                await self.app(scope, receive, send)
        except UpdateHeld:
            from starlette.responses import JSONResponse
            await JSONResponse({'error': 'release_activation_in_progress'}, status_code=503,
                               headers={'Retry-After': '15'})(scope, receive, send)
