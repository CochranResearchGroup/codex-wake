"""An interactive tmux control-mode client pinned to one existing window.

Ordinary clients share the session's active window. This client joins the same
session with ignore-size and renders the selected window without moving focus.
Only bytes actually typed by the operator are sent to its active pane.
"""
from contextlib import suppress
import os
from pathlib import Path
import select
import signal
import subprocess
import termios
import tty

from .direct_ssh_mux import rows, tmux
from .process import process_identity
from .shortcut_store import read, write
from .ssh_views import ViewError


def receipt(directory, pid):
    return Path(directory) / 'direct-ssh-mux' / 'clients' / (str(pid) + '.json')


def identify(directory, item, processes):
    """Join our control client to its real foreground SSH parent and window."""
    from .direct_ssh_mux import ssh_terminal
    pid = int(item['client_pid'])
    try:
        saved = read(receipt(directory, pid))
        fields = (Path('/proc') / str(pid) / 'stat').read_text().rsplit(')', 1)[1].split()
        parent = int(fields[1])
        if (parent not in processes or parent != saved['parent'] or
                process_identity(pid) != saved['birth'] or process_identity(parent) != saved['parent_birth']):
            return None
        source = ssh_terminal(Path('/proc') / str(parent))
        if source:
            return source, saved
    except (FileNotFoundError, PermissionError, ProcessLookupError):
        pass
    return None


def _screen(identity, window):
    socket = identity['socket']
    def same_server():
        info = Path(socket).stat()
        return (identity['socket_identity'] == [info.st_dev, info.st_ino]
                and process_identity(identity['server_pid']) == identity['birth'])
    if not same_server():
        raise ViewError('destination_mux_generation_changed')
    fields = ['pane_id', 'pane_left', 'pane_top', 'pane_width', 'pane_height', 'pane_active',
              'cursor_x', 'cursor_y', 'cursor_flag']
    panes = rows(socket, ['list-panes', '-t', window], fields)
    active = next((pane for pane in panes if pane['pane_active'] == '1'), None)
    if active is None:
        raise ViewError('destination_mux_window_unavailable')
    size = os.get_terminal_size(1)
    frame = ['\x1b[?25l\x1b[H\x1b[2J']
    for pane in panes:
        top, left = int(pane['pane_top']), int(pane['pane_left'])
        lines = tmux(socket, 'capture-pane', '-p', '-e', '-t', pane['pane_id']).split('\n')
        for index, line in enumerate(lines):
            if line and top+index < size.lines and left < size.columns:
                frame.append(f'\x1b[{1+top+index};{1+left}H\x1b[0m{line}')
    x = 1 + int(active['pane_left']) + int(active['cursor_x'])
    y = 1 + int(active['pane_top']) + int(active['cursor_y'])
    frame.append(f'\x1b[0m\x1b[{y};{x}H')
    if active['cursor_flag'] == '1' and x <= size.columns and y <= size.lines:
        frame.append('\x1b[?25h')
    if not same_server():
        raise ViewError('destination_mux_generation_changed')
    return active['pane_id'], {pane['pane_id'].encode() for pane in panes}, ''.join(frame).encode()


def present(directory, layout, window):
    if not os.isatty(0) or not os.isatty(1):
        raise ViewError('destination_mux_interactive_terminal_required')
    identity = layout['identity']
    socket, session = identity['socket'], identity['session_id']
    # Pin the control connection to the existing server. Read and write no
    # session-wide focus, size, hooks, pane pipes, or underlying process state.
    command = ['tmux', '-S', socket, '-C', 'attach-session', '-E', '-f', 'ignore-size', '-t', session]
    env = {key: value for key, value in os.environ.items() if key not in ('TMUX', 'TMUX_PANE')}
    control = subprocess.Popen(command, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    record = receipt(directory, control.pid)
    terminal = termios.tcgetattr(0)
    changes, notify = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
    def event(number, frame):
        with suppress(BlockingIOError):
            os.write(notify, bytes([number]))
    watched = (signal.SIGWINCH, signal.SIGHUP, signal.SIGTERM)
    handlers = {number: signal.signal(number, event) for number in watched}
    try:
        active, panes, frame = _screen(identity, window)
        if process_identity(identity['server_pid']) != identity['birth']:
            raise ViewError('destination_mux_generation_changed')
        parent = os.getpid()
        write(record, dict(parent=parent, parent_birth=process_identity(parent), birth=process_identity(control.pid),
                           session=session, window=window, identity=identity))
        tty.setraw(0)
        os.write(1, b'\x1b[?1049h\x1b[?7l' + frame)
        # Control mode reports output from all windows in the session. Redraw
        # only for the selected window; an idle attachment performs no polling.
        buffer = b''
        while control.poll() is None:
            ready, _, _ = select.select([0, control.stdout, changes], [], [])
            if changes in ready:
                signals = os.read(changes, 4096)
                if signal.SIGHUP in signals or signal.SIGTERM in signals:
                    break
                active, panes, frame = _screen(identity, window)
                os.write(1, frame)
            if control.stdout in ready:
                data = os.read(control.stdout.fileno(), 65536)
                if not data:
                    break
                buffer += data
                lines = buffer.split(b'\n')
                buffer = lines.pop()
                if len(buffer) > 1024 * 1024:
                    raise ViewError('destination_mux_output_capacity')
                dirty = False
                for line in lines:
                    fields = line.split(b' ', 2)
                    if fields[0] == b'%output':
                        dirty |= len(fields) > 1 and fields[1] in panes
                    elif fields[0] in (b'%layout-change', b'%window-pane-changed', b'%window-close'):
                        dirty |= len(fields) > 1 and fields[1] == window.encode()
                if dirty:
                    active, panes, frame = _screen(identity, window)
                    os.write(1, frame)
            if 0 in ready:
                data = os.read(0, 1024)
                typed, detach, _ = data.partition(b'\x1d')  # Ctrl-] detaches this presentation.
                if typed:
                    command = 'send-keys -t ' + active + ' -H ' + ' '.join(f'{byte:02x}' for byte in typed)
                    control.stdin.write(command.encode() + b'\n')
                    control.stdin.flush()
                if not data or detach:
                    break
    finally:
        record.unlink(missing_ok=True)
        for number, handler in handlers.items():
            signal.signal(number, handler)
        os.close(changes)
        os.close(notify)
        with suppress(OSError):
            os.write(1, b'\x1b[0m\x1b[?7h\x1b[?25h\x1b[?1049l')
        with suppress(OSError, termios.error):
            termios.tcsetattr(0, termios.TCSANOW, terminal)
        control.stdin.close()
        control.stdout.close()
        control.terminate()
        try:
            control.wait(timeout=1)
        except subprocess.TimeoutExpired:
            control.kill()
            control.wait()
