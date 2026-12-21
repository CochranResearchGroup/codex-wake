"""Host-derived recovery for one admitted exact-self request."""
import os
from pathlib import Path
import re

from .errors import WakeError
from .permission_wake import valid_context
from .records import WakeLifecycleLock
from .runtime_delivery import RuntimeTargetError
from .session_permissions import PermissionStore, Principal, check_operation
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
    def hold_path(self):
        return self.directory / 'setup-hold.json'

    def inspect(self, target):
        verdict = super().inspect(target)
        try:
            hold = _read(self.hold_path)
            if hold['thread_id'] == target['thread_id'] and isinstance(hold['reason'], str):
                return dict(status='blocked', reason=hold['reason'])
        except (OSError, WakeError, KeyError, TypeError):
            pass
        return verdict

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


def verified_launcher(command, identity):
    from .process import process_identity

    pid = identity['pid']
    expected = dict(start_time_ticks=identity['start_ticks'], boot_id=identity['boot_id'])
    process = Path('/proc') / str(pid)
    launcher = Path(command)
    try:
        if process_identity(pid) != expected or process.stat().st_uid != os.geteuid():
            raise ValueError
        image = process / 'exe'
        if not image.samefile(launcher):
            # A direct script invocation names its launcher after the shebang
            # interpreter. Require both to match the running process.
            with launcher.open('rb') as stream:
                header = stream.readline(256)
            shebang = header[2:].strip().split(maxsplit=1)
            if (not header.startswith(b'#!') or not shebang
                    or not Path(os.fsdecode(shebang[0])).is_absolute()
                    or not image.samefile(os.fsdecode(shebang[0]))):
                raise ValueError
            argv = (process / 'cmdline').read_bytes().split(b'\0')
            script = Path(os.fsdecode(argv[len(shebang)]))
            if not script.is_absolute() or not launcher.samefile(script):
                raise ValueError
        if process_identity(pid) != expected:
            raise ValueError
    except (OSError, ValueError, IndexError):
        raise RuntimeTargetError('unavailable', 'live_restore_launcher_unverified') from None
    return command


def candidate(root, target):
    from .sessions import observe
    from .shared_app_server import locate_shared_endpoint
    from .managed_inventory_commands import RuntimeObserver, require_exact_attachment
    from .turn_enrollment import ensure_enrollment

    endpoint = target['endpoint']
    if endpoint == 'unix://':
        endpoint = locate_shared_endpoint(timeout=5)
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
    launcher = verified_launcher(target['codex_cmd'], sample.process)
    agent = ensure_enrollment(root, sample)
    if agent['enrollment'] != 'enrolled':
        raise WakeError('live_restore_enrollment_suppressed')
    profile = dict(cwd=sample.root, app_server=endpoint, codex_path=launcher,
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


def setup_principal(record):
    policy = record.get('wake_policy') or {}
    context = policy.get('permission_context')
    thread = record['target']['thread_id']
    if (policy.get('version') == 2 and 'new_tab' in policy.get('routes', ())
            and valid_context(context) and context['role'] == 'session'
            and context['subject'] == thread and context['target'] == thread):
        return Principal(thread, 'session', tuple(context['tasks']))
    return None


def authorize_setup(root, record, principal):
    if not PermissionStore(root).active():
        raise WakeError('wake_permission_policy_unavailable')
    thread = record['target']['thread_id']
    task = record['wake_policy']['permission_context']['task_id']
    route = check_operation(root, 'wake.new_tab', principal, target=thread, task_id=task)
    resume = check_operation(root, 'resume.self', principal, target=thread, task_id=task,
                             launch_profile='automatic')
    if route['permission'] != 'allow' or resume['permission'] != 'allow':
        raise WakeError('wake_permission_policy_unavailable')


def provision(root, record, principal, *, prior_scopes=()):
    target = record['target']
    if target.get('session_mode') != 'reopen_live':
        return None
    thread = target['thread_id']
    admitted = setup_principal(record)
    if (principal is None or admitted is None or principal.role != admitted.role
            or principal.subject != admitted.subject or principal.tasks != admitted.tasks):
        return None
    principal = admitted
    try:
        with WakeLifecycleLock(root, 'setup-' + record['id']):
            owner = for_request(root, record['id'], thread)
            if not isinstance(owner, RequestRestorer):
                return owner.inspect(target)
            try:
                authorize_setup(root, record, principal)
                for source in prior_scopes:
                    if owner.binding_path.exists() or inherit_binding(root, source, record['id'], target):
                        break
                if not owner.binding_path.exists():
                    agent, profile = candidate(root, target)
                    profiles = owner.directory / 'profiles.json'
                    _write(profiles, dict(version=1, profiles={'automatic': profile},
                                          callers={thread: ['automatic']}))
                    owner.bind(target, profiles=profiles, managed_agent_id=agent['managed_agent_id'],
                               profile='automatic', expected_client=agent,
                               authorize=lambda: authorize_setup(root, record, principal))
                owner.hold_path.unlink(missing_ok=True)
                return owner.inspect(target)
            except (RuntimeTargetError, WakeError, OSError, ValueError, KeyError, TypeError) as error:
                hold = setup_failure(error)
                try:
                    _write(owner.hold_path, dict(thread_id=thread, reason=hold['reason']))
                except (WakeError, OSError):
                    pass
                return hold
    except (WakeError, OSError, ValueError) as error:
        return setup_failure(error)


def setup_failure(error):
    code = error.reason if isinstance(error, RuntimeTargetError) else getattr(error, 'code', None)
    if not code and type(error) is WakeError and str(error).startswith(('live_restore_', 'wake_permission_')):
        code = str(error)
    return dict(status='blocked', reason=code or 'live_restore_observation_unavailable')


def schedule_scope(identifier, revision):
    return f'{identifier}-{revision}'


def inherit_binding(root, source, destination, target):
    # Only the schedule owner supplies this relationship. Never interpret
    # arbitrary idempotency keys as authority to use a schedule's profile.
    if target.get('session_mode') != 'reopen_live':
        return False
    prior = RequestRestorer(root, source)
    owner = RequestRestorer(root, destination)
    if not prior.binding_path.exists() or owner.binding_path.exists():
        return False
    binding = prior._bindings()['bindings'][target['thread_id']]
    _write(owner.binding_path, dict(version=1, bindings={target['thread_id']: binding}))
    owner.hold_path.unlink(missing_ok=True)
    return True


def prepare_schedule(root, value, principal, *, revision=None):
    if value['state'] not in ('enabled', 'exhausted'):
        return None
    revisions = [*value['revisions'], value]
    for index, record in enumerate(revisions):
        if record['revision'] == (value['revision'] if revision is None else revision):
            break
    else:
        raise WakeError('occurrence_revision_context_missing')
    if record['request']['session_mode'] != 'reopen_live':
        return None

    scope = schedule_scope(value['id'], record['revision'])
    prior_scopes = []
    admitted = setup_principal(record)
    for prior in reversed(revisions[:index]):
        if prior['target'] != record['target'] or setup_principal(prior) != admitted:
            break
        prior_scopes.append(schedule_scope(value['id'], prior['revision']))
    return provision(root, dict(record, id=scope), principal, prior_scopes=prior_scopes)
