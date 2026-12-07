"""Drain package-owned request/tick admission before a standalone update."""
from contextlib import contextmanager
import json
import math
import time
import os
from pathlib import Path


class UpdateHeld(RuntimeError):
    pass


def installation_root():
    return Path(os.environ.get('CODEX_WAKE_INSTALL_ROOT', Path.home() / '.local/share/codex-wake'))


@contextmanager
def admission(prefix=None, *, drain=False, clock=None, timeout=0):
    root = Path(prefix) if prefix is not None else installation_root()
    directory = root / 'lifecycle'
    # Unmanaged installations retain their existing behavior.
    if not directory.exists() and not drain:
        yield
        return
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    if (not isinstance(timeout, (int, float)) or isinstance(timeout, bool)
            or not math.isfinite(timeout) or not 0 <= timeout <= 300):
        raise ValueError('drain timeout must be between 0 and 300 seconds')
    deadline = None
    # The iteration ceiling also bounds a stalled/replayed authority sample.
    # Ordinary OS waits pace attempts; they never establish trusted elapsed time.
    attempts = math.ceil(timeout / 0.25) + 1 if drain else 1
    with (directory / 'admission.lock').open('a+b') as stream:
        if os.name == 'nt':
            import msvcrt
            stream.write(b'0')
            stream.flush()
            stream.seek(0)
        else:
            import fcntl
        for remaining in range(attempts - 1, -1, -1):
            try:
                if os.name == 'nt':
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(stream, (fcntl.LOCK_EX if drain else fcntl.LOCK_SH) | fcntl.LOCK_NB)
                break
            except OSError as error:
                import errno
                if error.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                if not remaining or clock is None:
                    raise UpdateHeld('request_or_delivery_in_flight') from None
                lower, upper = clock()
                if (not all(math.isfinite(value) for value in (lower, upper)) or lower > upper):
                    raise ValueError('trusted_time_unavailable')
                if deadline is None:
                    deadline = lower + timeout
                if upper >= deadline:
                    raise UpdateHeld('request_or_delivery_in_flight') from None
                time.sleep(0.25)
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
