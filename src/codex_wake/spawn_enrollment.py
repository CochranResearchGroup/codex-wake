"""Host evidence for the exact worker created by a Wake launch."""
from pathlib import Path
import socket
import struct
from uuid import UUID

from .a2a_identity import RuntimeIdentity
from .managed_inventory import InventoryError, ManagedInventory, Observation
from . import measurements
from .process import process_identity
from .records import WakeError
from .session_launches import owned_client
from .sessions import in_session


def native_configuration(connection, initialization, runtime):
    home = initialization.get('codexHome')
    if not isinstance(home, str) or not Path(home).is_absolute():
        raise WakeError('launch_native_home_unavailable')
    home = str(Path(home).resolve(strict=True))
    if getattr(runtime, 'codex_home', None) and home != str(Path(runtime.codex_home).resolve()):
        raise WakeError('launch_native_home_changed')
    terminal = runtime.tmux_socket
    if not isinstance(terminal, str) or not Path(terminal).is_absolute():
        raise WakeError('launch_terminal_socket_unavailable')
    path = Path(runtime.app_server[7:]).resolve(strict=True)
    socket_info = path.lstat()
    pid, uid, _ = struct.unpack('3i', connection.socket.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    peer = process_identity(pid)
    if uid != socket_info.st_uid or not peer or not peer.get('boot_id'):
        raise WakeError('launch_native_peer_unavailable')
    return dict(home=home, endpoint='unix://' + str(path), socket_generation=[socket_info.st_dev, socket_info.st_ino],
                peer=dict(pid=pid, **peer), client_executable=runtime.codex,
                cwd=str(Path(runtime.cwd).resolve()), tmux_socket=runtime.tmux_socket,
                tmux_session=runtime.tmux_session)


def created_identity(thread, configuration):
    identity = RuntimeIdentity.from_metadata(thread, {'codexHome': configuration['home']})
    if str(UUID(identity.thread_id)) != identity.thread_id or identity.cwd != configuration['cwd']:
        raise WakeError('launch_native_conversation_unqualified')
    return identity


def owned_attachment(receipt, attachment):
    configuration = receipt.get('verified_runtime')
    if not configuration or not receipt.get('launch_nonce'):
        return False
    return (
        attachment['socket'] == configuration['tmux_socket']
        and in_session(attachment, configuration['tmux_session'])
        and owned_client(dict(process=dict(pid=attachment['client_pid'],
                                           start_ticks=attachment['client_start_time_ticks']),
                              scope=dict(home=configuration['home'])), receipt['launch_nonce'])
    )


def enroll_spawn(root, receipt, attachment):
    configuration = receipt['verified_runtime']
    pid = attachment['client_pid']
    birth = process_identity(pid)
    if not birth or birth.get('start_time_ticks') != attachment['client_start_time_ticks'] or not birth.get('boot_id'):
        raise InventoryError('identity_unavailable', 'spawn client generation unavailable')
    fields = ('pane_id', 'window_id', 'session_id', 'window_index',
              'pane_index', 'window_name', 'session_name')
    clock = measurements.snapshot()
    if clock.get('utc') is None:
        raise InventoryError('observation_stale', 'launch observation has no qualified UTC')
    sample = Observation('codex', receipt['launch_namespace'], receipt['thread_id'],
                         configuration['cwd'], 'ready', clock['utc']['upper'], 'native_metadata',
                         dict(pid=pid, start_ticks=birth['start_time_ticks'], boot_id=birth['boot_id']),
                         [{key: attachment[key] for key in fields if key in attachment}],
                         {'inspect': 'supported', 'lifecycle_control': 'not_qualified',
                          'saved_resume': 'not_qualified'}, clock_observation=clock)
    view = ManagedInventory(root).enroll(sample)
    agent = view['agent']
    if view['status'] != 'enrolled' or not agent['binding_current']:
        raise InventoryError('enrollment_' + view['status'], 'spawn enrollment could not be verified')
    return dict(status='enrolled', managed_agent_id=agent['managed_agent_id'], process=sample.process)
