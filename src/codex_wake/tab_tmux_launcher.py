"""Keep finite tmux captures and formatting writes out of the monitor's large image."""
from contextlib import ExitStack
import locale
import os
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time


# Binary argv framing avoids shell evaluation, including for multi-line option
# values. The native command receives only stdin, stdout and stderr.
_LOOP = r'''
(( BASH_VERSINFO[0]>4 || (BASH_VERSINFO[0]==4 && BASH_VERSINFO[1]>=4) )) || exit 125
input=$1 out=$2 err=$3 program=$4 child=
printf R
trap 'if [[ -n "$child" ]]; then kill -KILL "$child" 2>/dev/null; wait "$child" 2>/dev/null; fi; exit 143' TERM
while IFS= read -r count; do
    mapfile -d '' -t args <&"$input" || exit 125
    [[ "$count" == "$((${#args[@]}-1))" && -z "${args[-1]}" ]] || exit 125
    unset 'args[-1]'
    (
        ulimit -f 8192
        exec "$program" "${args[@]}" </dev/null >&"$out" 2>&"$err" {input}>&- {out}>&- {err}>&-
    ) &
    child=$!
    wait "$child"
    code=$?
    child=
    unset args
    printf '%s\n' "$code"
done
'''


class TmuxCommandLauncher:
    """One lazy Linux child per monitor. Each submitted tmux command still exits."""

    def __init__(self, *, resource_gate=None):
        self.resource_gate = resource_gate
        self.lock = threading.Lock()
        self.process = None
        self.files = ExitStack()
        self.context = None
        self.closed = False
        self.starts = self.completed = 0

    def status(self):
        proc = self.process
        return dict(owned_pid=proc.pid if proc is not None and proc.poll() is None else None,
                    starts=self.starts, completed=self.completed)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        with self.lock:
            self.closed = True
            self._stop()

    def _stop(self):
        proc, self.process = self.process, None
        if proc is not None:
            proc.stdin.close()
            # A live or unreaped leader still pins our process-group ID.
            if proc.returncode is None:
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            try:
                proc.wait(timeout=.3)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
            proc.stdout.close()
        self.files.close()
        self.context = None

    def _start(self, executable, context, deadline):
        self._stop()
        try:
            self.arguments, self.output, self.errors = (
                self.files.enter_context(tempfile.TemporaryFile(dir='/dev/shm', buffering=0))
                for _ in range(3))
            fds = (self.arguments.fileno(), self.output.fileno(), self.errors.fileno())
            self.process = subprocess.Popen(
                ['/bin/bash', '--noprofile', '--norc', '-p', '-c', _LOOP, 'wake-tmux',
                 *map(str, fds), executable], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, bufsize=0, pass_fds=fds, start_new_session=True)
            os.set_blocking(self.process.stdin.fileno(), False)
            os.set_blocking(self.process.stdout.fileno(), False)
            remaining = deadline - time.monotonic()
            if (remaining <= 0 or not select.select([self.process.stdout], [], [], remaining)[0]
                    or os.read(self.process.stdout.fileno(), 1) != b'R'):
                raise OSError('tmux launcher unavailable before submission')
            self.context = context
            self.starts += 1
        except BaseException:
            self._stop()
            raise

    def run(self, args, deadline, *, validate=None):
        """Return None only before submission when the ordinary spawn is needed."""
        if not sys.platform.startswith('linux') or not os.access('/bin/bash', os.X_OK):
            return None
        words = [os.fsencode(arg) for arg in args]
        if any(b'\0' in word for word in words):
            raise ValueError('embedded null byte')
        frame = b'\0'.join([*words, b'', b''])
        if len(frame) > 1048576 or len(words) > 16384:
            return None
        timeout = max(0., deadline - time.monotonic())
        if timeout == 0 or not self.lock.acquire(timeout=timeout):
            raise subprocess.TimeoutExpired(['tmux', *args], timeout)
        gate_acquired = False
        try:
            if self.resource_gate is not None:
                remaining = max(0., deadline - time.monotonic())
                if not self.resource_gate.acquire(timeout=remaining):
                    raise subprocess.TimeoutExpired(['tmux', *args], timeout)
                gate_acquired = True
            if validate is not None:
                validate()
            if self.closed:
                return None
            found = shutil.which('tmux')
            if not found:
                return None
            try:
                executable = os.path.abspath(found)
                context = (executable, os.getcwd(), dict(os.environ))
            except OSError:
                return None
            if self.context != context or self.process.poll() is not None:
                try:
                    self._start(executable, context, deadline)
                except OSError:
                    return None
            proc = self.process
            for file in (self.arguments, self.output, self.errors):
                file.seek(0)
                file.truncate()
            try:
                # Bash can buffer a seekable file. Its delimiter reader on a
                # pipe otherwise performs a syscall for nearly every byte.
                data = memoryview(frame)
                while data:
                    written = self.arguments.write(data)
                    if not written:
                        raise OSError('incomplete tmux argument frame')
                    data = data[written:]
                self.arguments.seek(0)
                header = str(len(words)).encode() + b'\n'
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not select.select([], [proc.stdin], [], remaining)[1]:
                    raise subprocess.TimeoutExpired(['tmux', *args], timeout)
                if os.write(proc.stdin.fileno(), header) != len(header):
                    raise OSError('incomplete tmux command notification')
                reply = b''
                while b'\n' not in reply:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not select.select([proc.stdout], [], [], remaining)[0]:
                        raise subprocess.TimeoutExpired(['tmux', *args], timeout)
                    part = os.read(proc.stdout.fileno(), 16)
                    if not part or len(reply) + len(part) > 4:
                        raise OSError('tmux launcher lost its command reply')
                    reply += part
                code = int(reply)
                if not 0 <= code <= 255:
                    raise OSError('tmux launcher sent an invalid command reply')
            except BaseException:
                # A partial write or timeout has ambiguous effects. Kill the
                # owned process group and never replay a submitted mutation.
                self._stop()
                raise
            def text(file):
                from .tab_organization import TabError
                if os.fstat(file.fileno()).st_size > 4 * 1048576:
                    raise TabError('workspace_unavailable', 'inventory exceeds bounded output')
                raw = os.pread(file.fileno(), 4 * 1048576, 0)
                return raw.decode(locale.getpreferredencoding(False)).replace('\r\n', '\n').replace('\r', '\n')
            try:
                result = subprocess.CompletedProcess(['tmux', *args], code, text(self.output), text(self.errors))
            finally:
                # Captured pane contents must not survive a finite command.
                self.arguments.truncate(0)
                self.output.truncate(0)
                self.errors.truncate(0)
            self.completed += 1
            result.check_returncode()
            return result
        finally:
            if gate_acquired:
                self.resource_gate.release()
            self.lock.release()
