"""Shared public operations for live and retained native terminal attachments."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import socket
import stat
import struct
from uuid import UUID

from .records import WakeError
from .process import process_identity
from .session_bindings import BindingHistory
from .sessions import observe, tmux_inventory, SharedSourceError
from .shortcut_store import default_root


_COMMON = dict(home={'type':'string'}, app_server={'type':'string'}, tmux_socket={'type':'string'},
               timeout={'type':'number','exclusiveMinimum':0,'maximum':10}, saved={'type':'boolean'})


def binding_tools():
    return {
        'wake_sessions_binding_'+action: ('sessions', 'bindings.'+action,
            'Inspect exact client-emitted native identity and retained terminal attachment history; observation grants no input authority.',
            dict(_COMMON, **({'selector':{'type':'string','minLength':1,'maxLength':1024}} if action != 'list' else {}),
                 **({'limit':{'type':'integer','minimum':1,'maximum':1000}} if action == 'history' else {})),
            ['selector'] if action != 'list' else [], True)
        for action in ('list', 'show', 'history')}


def add_parser(commands):
    bindings = commands.add_parser('bindings', help='inspect exact current and retained conversation/tab associations')
    actions = bindings.add_subparsers(dest='bindings_command', required=True)
    for name in ('list', 'show', 'history'):
        command = actions.add_parser(name)
        if name != 'list':command.add_argument('selector', help='attachment key or exact pane:%%ID selector')
        command.add_argument('--home', help='exact selected Codex home; verified against the connected daemon')
        command.add_argument('--app-server', default='unix://')
        command.add_argument('--tmux-socket')
        command.add_argument('--timeout', type=float, default=5)
        command.add_argument('--saved', action='store_true', help='read retained observations without native/terminal I/O')
        command.add_argument('--json', dest='as_json', action='store_true')
        if name == 'history':command.add_argument('--limit', type=int, default=100)
    return bindings


def _scope(snapshot, home, server):
    source = snapshot.get('sources', {}).get('app_server', {})
    selected = source.get('home')
    if not isinstance(selected, str) or not Path(selected).is_absolute():
        raise ValueError('binding_native_scope_unavailable')
    path = Path(selected)
    if path.resolve() != path or path.stat().st_uid != os.geteuid():
        raise ValueError('binding_home_unqualified')
    if home is not None and str(Path(home).expanduser().absolute()) != selected:
        raise ValueError('binding_home_changed')
    if not isinstance(server, str) or not Path(server).is_absolute():
        raise ValueError('binding_terminal_scope_required')
    info = Path(server).lstat()
    if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.geteuid():
        raise ValueError('binding_terminal_scope_unqualified')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(2)
        connection.connect(server)
        pid, uid, _ = struct.unpack('3i', connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    birth = process_identity(pid)
    if uid != os.geteuid() or not birth:
        raise ValueError('binding_terminal_generation_unavailable')
    generation = hashlib.sha256(json.dumps([info.st_dev, info.st_ino, pid, birth],
                                          sort_keys=True).encode()).hexdigest()
    return dict(host=socket.gethostname(), environment=os.environ.get('WSL_DISTRO_NAME') or os.name,
                home=selected, endpoint=source['endpoint'], server=server, server_generation=generation)


def request(root, action, *, selector=None, home=None, app_server='unix://', tmux_socket=None,
            timeout=5, saved=False, limit=100):
    """Canonical operation handler shared by CLI and registered transports."""
    if action not in ('list', 'show', 'history'):
        raise ValueError('binding_operation_unknown')
    if type(timeout) not in (int,float) or not 0 < timeout <= 10:
        raise ValueError('binding_observation_timeout')
    if selector is not None and (not isinstance(selector,str) or not 1 <= len(selector) <= 1024):
        raise ValueError('binding_selector_invalid')
    store = BindingHistory(root)
    sources, complete = {}, False
    if not saved and action != 'history':
        server = tmux_socket or (os.environ.get('TMUX') or '').split(',')[0] or None
        snapshot = observe(endpoint=app_server, socket_path=server, timeout=timeout)
        sources, complete = snapshot['sources'], snapshot['complete']
        if sources.get('app_server',{}).get('availability') == 'available':
            scope = _scope(snapshot, home, server)
            # Verify the same pane/client/identity after native observation in one
            # batched terminal read, rather than a /proc or tmux scan per tab.
            fresh = tmux_inventory(server, timeout)
            actual = {p['pane_id']:p for p in fresh}
            for row in snapshot['sessions']:
                for pane in row.get('attachments',[]):
                    current = actual.get(pane['pane_id'])
                    if current and current.get('client_pid'):
                        pid = current['client_pid']
                        try:
                            argv = (Path('/proc') / str(pid) / 'cmdline').read_bytes().decode(errors='replace').split('\0')
                            identity = process_identity(pid)
                            if identity and str(identity['start_time_ticks']) == str(current['client_start_time_ticks']) and 'resume' in argv:
                                index = argv.index('resume')
                                if index + 1 < len(argv) and str(UUID(argv[index+1])) == argv[index+1]:
                                    pane['launch_conversation_id'] = argv[index+1]
                        except (OSError,ValueError):
                            pass
                    fields = ('client_pid', 'client_start_time_ticks', 'pane_current_path', 'pane_title_raw')
                    if current is None or any(current.get(k) != pane.get(k) for k in fields):
                        row.update(binding_status='candidate', binding_reason='binding_client_changed')
            result = store.observe(snapshot, scope=scope)
        else:
            result = store.list()
    else:
        result = store.list()
    rows = result['bindings']
    if home is not None:
        selected = str(Path(home).expanduser().absolute())
        rows = [r for r in rows if r['scope']['home'] == selected]
    envelope = dict(schema_version=1, complete=complete, sources=sources,
                    live_verified=complete and not saved and action != 'history')
    if action == 'list':return dict(envelope, bindings=rows)
    matches = [r for r in rows if r['attachment_key'] == selector or selector == 'pane:'+r['location']['pane_id']]
    if len(matches) != 1:
        return dict(envelope, status='ambiguous' if matches else 'not_found',
                    candidates=[r['attachment_key'] for r in matches])
    if action == 'show':return dict(envelope, status='found', binding=matches[0])
    return dict(envelope, status='found', **store.history(matches[0]['attachment_key'], limit=limit))


def command(args):
    try:
        result = request(default_root(getattr(args,'wake_root',None)), args.bindings_command,
            selector=getattr(args,'selector',None), home=args.home, app_server=args.app_server,
            tmux_socket=args.tmux_socket, timeout=args.timeout, saved=args.saved,
            limit=getattr(args,'limit',100))
    except (ValueError,OSError,WakeError,SharedSourceError) as error:
        result = dict(status='unavailable', reason=str(error))
    if args.as_json:
        print(json.dumps(result,sort_keys=True))
    elif 'bindings' in result:
        for row in result['bindings']:
            location=row['location']
            print(f"{location['session_name']}:{location['window_index']} {location['window_name']}  "
                  f"{row['conversation_id'] or '—'}  {row['state']}  {row['attachment_key']}")
        if not result['bindings']:print('No retained terminal bindings.')
    else:
        print(json.dumps(result,indent=2,sort_keys=True))
    return 5 if result.get('status') == 'unavailable' else 0
