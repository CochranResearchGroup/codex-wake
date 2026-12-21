"""Host-derived recovery for one admitted exact-self request."""
from pathlib import Path
import re

from .errors import WakeError
from .permission_wake import valid_context
from .records import WakeLifecycleLock
from .runtime_delivery import RuntimeTargetError
from .session_permissions import PermissionStore, check_operation
from .wake_live_restore import LiveWakeRestorer
from .wake_policy import _read, _write


SCOPE = re.compile(r'(?:wake_intent_[0-9a-f]{32}|schedule_[0-9a-f]{32}-[1-9][0-9]*)')


class RequestRestorer(LiveWakeRestorer):
    def __init__(self, root, request_id):
        super().__init__(root)
        if not SCOPE.fullmatch(request_id):
            raise WakeError('invalid_recovery_scope')
        self.directory = self.root / 'wake-recovery' / request_id
        if self.directory.resolve() != self.directory.absolute():
            raise WakeError('invalid_recovery_directory')

    def _configuration(self, thread_id):
        binding, config = super()._configuration(thread_id)
        verify_workspace(self.root, config['profiles'][binding['profile']]['tmux_socket'])
        return binding, config

    @property
    def binding_path(self):
        return self.directory / 'binding.json'


def for_request(root, request_id, thread):
    """Explicit operator decisions take precedence. Never infer scope from model input."""
    manual = LiveWakeRestorer(root)
    if not isinstance(request_id, str) or not SCOPE.fullmatch(request_id):
        return manual
    try:
        if thread in manual._bindings()['bindings']:
            return manual
    except FileNotFoundError:
        pass
    except (WakeError, OSError):
        return manual
    return RequestRestorer(root, request_id)


def candidate(root, target):
    from .sessions import observe
    from .shared_app_server import locate_shared_endpoint
    from .managed_inventory_commands import RuntimeObserver, require_exact_attachment
    from .turn_enrollment import ensure_enrollment

    endpoint = target['endpoint']
    if endpoint == 'unix://':
        endpoint = locate_shared_endpoint(codex_cmd=target['codex_cmd'], timeout=5)
    snapshot = observe(endpoint=endpoint, socket_path=target.get('tmux_socket'), timeout=5)
    thread = target['thread_id']
    rows = [row for row in snapshot['sessions'] if row.get('thread_id') == thread]
    if len(rows) != 1 or len(rows[0]['attachments']) != 1:
        raise WakeError('live_restore_exact_client_required')
    require_exact_attachment(snapshot, rows[0], thread)
    pane = rows[0]['attachments'][0]
    socket = pane['socket']
    verify_workspace(root, socket)
    sample = RuntimeObserver(endpoint=endpoint, socket_path=socket, timeout=5,
                             require_exact_client=True)({'conversation_id': thread})
    if (sample.state != 'ready' or sample.root != pane['pane_current_path']
            or sample.process['pid'] != pane['client_pid']
            or sample.process['start_ticks'] != pane['client_start_time_ticks']
            or len(sample.attachments) != 1 or sample.attachments[0]['pane_id'] != pane['pane_id']):
        raise WakeError('live_restore_attachment_changed')
    agent = ensure_enrollment(root, sample)
    if agent['enrollment'] != 'enrolled':
        raise WakeError('live_restore_enrollment_suppressed')
    profile = dict(cwd=sample.root, app_server=endpoint, codex_path=target['codex_cmd'],
                   codex_home=snapshot['sources']['app_server']['home'], tmux_socket=socket,
                   tmux_session=pane['session_name'], timeout=10)
    return agent, profile


def verify_workspace(root, socket):
    try:
        host = _read(Path(root) / 'controller-tabs.json')
        if (isinstance(socket, str) and Path(socket).is_absolute() and host['schema_version'] == 1
                and any(row.get('kind') in ('tmux', 'byobu') and row.get('socket_path') == socket
                        for row in host['workspaces'].values())):
            return
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    raise RuntimeTargetError('unavailable', 'live_restore_terminal_server_unqualified')


def provision(root, record, principal):
    target = record['target']
    if target.get('session_mode') != 'reopen_live':
        return None
    context = (record.get('wake_policy') or {}).get('permission_context')
    thread = target['thread_id']
    if (principal is None or principal.role != 'session' or principal.subject != thread
            or not valid_context(context) or context['role'] != 'session'
            or context['subject'] != thread or context['target'] != thread):
        return None
    try:
        with WakeLifecycleLock(root, 'setup-' + record['id']):
            owner = for_request(root, record['id'], thread)
            if not isinstance(owner, RequestRestorer) or owner.binding_path.exists():
                return owner.inspect(target)
            name = 'automatic'
            def authorize():
                if not PermissionStore(root).active():
                    raise WakeError('wake_permission_policy_unavailable')
                check_operation(root, 'wake.new_tab', principal, target=thread, task_id=context['task_id'])
                check_operation(root, 'resume.self', principal, target=thread,
                                task_id=context['task_id'], launch_profile=name)
            authorize()
            agent, profile = candidate(root, target)
            profiles = owner.directory / 'profiles.json'
            _write(profiles, dict(version=1, profiles={name: profile}, callers={thread: [name]}))
            owner.bind(target, profiles=profiles, managed_agent_id=agent['managed_agent_id'],
                       profile=name, authorize=authorize, expected_client=agent)
            return owner.inspect(target)
    except RuntimeTargetError as error:
        return dict(status='blocked', reason=error.reason)
    except (WakeError, OSError, ValueError, KeyError, TypeError) as error:
        code = getattr(error, 'code', None)
        if not code and type(error) is WakeError and str(error).startswith('live_restore_'):
            code = str(error)
        return dict(status='blocked', reason=code or 'live_restore_observation_unavailable')


def schedule_scope(identifier, revision):
    return f'{identifier}-{revision}'


def inherit_binding(root, source, destination, target):
    # Only the schedule owner supplies this relationship. Never interpret
    # arbitrary idempotency keys as authority to use a schedule's profile.
    if target.get('session_mode') != 'reopen_live':
        return
    prior = RequestRestorer(root, source)
    owner = RequestRestorer(root, destination)
    if not prior.binding_path.exists() or owner.binding_path.exists():
        return
    binding = prior._bindings()['bindings'][target['thread_id']]
    _write(owner.binding_path, dict(version=1, bindings={target['thread_id']: binding}))


def prepare_schedule(root, value, principal):
    if value['state'] != 'enabled' or value['request']['session_mode'] != 'reopen_live':
        return None
    scope = schedule_scope(value['id'], value['revision'])
    if value['revisions']:
        prior = value['revisions'][-1]
        if prior['target'] == value['target']:
            inherit_binding(root, schedule_scope(value['id'], prior['revision']), scope, value['target'])
    return provision(root, dict(value, id=scope), principal)
