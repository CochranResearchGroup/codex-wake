"""Recover a saved SSH presentation using current evidence from both terminals."""
import shlex
import sqlite3
import subprocess
import time
from pathlib import Path

from . import direct_ssh
from .agent_resume import fingerprint
from .shortcut_store import locked, read, write
from .ssh_views import ViewError
from .tab_traits import _processes, _ssh_destination
from .wake_restore_placement import _panes, launch_placed, plan_placement


class DirectRecovery:
    def __init__(self, local):
        self.local = local
        self.observations = direct_ssh.Observations()

    def _actual(self, runtime, config, observation, saved):
        """Find the actual placement even if a person reopened in another session."""
        if observation['status'] != 'observed':
            raise ViewError(observation.get('reason', 'direct_ssh_destination_unavailable'))
        payload = observation['payload']
        if payload['scope'] != saved['scope']:
            raise ViewError('destination_scope_changed')
        columns = ('session_name', 'window_index', 'window_name', 'window_id', 'pane_id', 'pane_pid', 'pane_current_command', 'pane_title')
        fmt = '\t'.join('#{' + col + '}' for col in columns)
        panes = runtime.terminal(None, 'list-panes', '-a', '-F', fmt)
        placements = {}
        saved_source_present = False
        for line in panes.splitlines():
            session, index, title, window, pane, pid, foreground, pane_title = line.split('\t', 7)
            if Path(foreground).name != 'ssh':
                continue
            rows, complete = _processes(int(pid), time.monotonic()+1)
            ssh = [row for row in rows if Path(row['executable']).name == 'ssh']
            if not complete or len(ssh) != 1 or _ssh_destination(ssh[0]['argv']) != saved['alias']:
                continue
            try:
                source = direct_ssh.source(ssh[0])
            except (ValueError, OSError):
                continue
            saved_source_present |= source == saved['source']
            placements.setdefault(tuple(source['connection']), []).append((pane_title, source, dict(
                session=session, index=int(index), title=title, window_id=window, pane_id=pane)))
        actual = []
        original = []
        uncertain = None
        for remote in payload['clients']:
            if remote.get('terminal_kind') == 'shell':
                continue
            views = placements.get(tuple(remote['connection']), [])
            candidates = [r['conversation'] for r in remote.get('candidates', [])]
            exact = saved.get('conversation')
            nested = saved.get('nested')
            other = remote.get('nested')
            if other:
                if not nested:
                    continue
                target = (nested['session'], nested['window'])
                possible = any((v.get('session'), v.get('window')) == target for v in (other, other.get('previous', {})))
                if not possible:
                    continue
            else:
                possible = bool(exact and (remote.get('conversation') == exact or exact in candidates))
                if nested and not possible:
                    continue
            if len(views) == 1:
                title, source, view = views[0]
                identified = direct_ssh.conversation(remote, title)
                if other or exact and identified == exact:
                    placement = dict(view, destination_tty=remote['tty'])
                    if other:
                        placement['remote_window'] = other['window']
                        placement['remote_session'] = other['session']
                    actual.append(placement)
                    if source == saved['source'] and remote['tty'] == saved['tty']:
                        original.append(placement)
                elif identified is None and (possible or not remote.get('conversation') and not candidates):
                    uncertain = 'destination_terminal_unverified'
            elif possible or not remote.get('conversation') and not candidates:
                uncertain = 'source_placement_unverified'
        if len(original) == 1:
            actual = original
        elif uncertain:
            raise ViewError(uncertain)
        if len(actual) > 1:
            raise ViewError('destination_terminal_ambiguous')
        if not actual and saved_source_present:
            raise ViewError('destination_terminal_changed')
        if actual:
            try:
                from .restore_history import server_generation
            except ModuleNotFoundError as error:
                if error.name != 'codex_wake.restore_history':
                    raise
            else:
                server = runtime.terminal(None, 'display-message', '-p', '-t', actual[0]['pane_id'], '#{pid}')
                generation = server_generation(dict(server=server, socket_identity=runtime.transport.socket_identity))
                if generation:
                    actual[0]['server_generation'] = generation
            return actual[0]
        return None

    def reconcile(self, tab, *, preview, reserved_indices):
        result = dict(session=tab['session'], title=tab['title'], index=tab['index'])
        if tab.get('presentation') == 'psmux':
            return dict(result, status='held', reason='windows_source_ssh_tty_correlation_unavailable')
        if len(tab['panes']) != 1:
            return dict(result, status='held', reason='multiple_or_unknown_panes')
        pane = tab['panes'][0]
        saved = pane.get('direct_ssh') or {}
        try:
            if (not all(saved.get(k) for k in ('alias', 'scope', 'tty', 'source', 'verified_at'))
                    or not (saved.get('nested') or saved.get('conversation'))):
                raise ViewError(saved.get('reason', 'remote_binding_requires_destination'))
            config = direct_ssh.route(self.local.root, saved['alias'], saved['scope']['account'])
            result.update(account=saved['scope']['account'], harness='tmux' if saved.get('nested') else saved['scope']['harness'],
                          verified_at=saved['verified_at'], verification_time_basis=saved.get('time_basis'),
                          native_account=saved['scope'].get('native_account'), destination=saved['scope']['owner'])
            if saved.get('conversation'):
                result.update(cwd=saved['conversation']['cwd'], conversation_id=saved['conversation']['thread_id'])
            if saved.get('nested'):
                result['nested'] = saved['nested']
            runtime = self.local.runtime(tab)
            directory = self.local.root / 'tab-recovery'
            if preview:
                outcome = self._recover(runtime, config, saved, tab, directory, True, reserved_indices)
            else:
                with locked(directory):
                    outcome = self._recover(runtime, config, saved, tab, directory, False, reserved_indices)
            return dict(result, **outcome)
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, subprocess.SubprocessError) as error:
            return dict(result, status='held', reason=str(error) if isinstance(error, ViewError)
                        else 'direct_ssh_binding_unavailable')

    def _action(self, config, saved):
        nested = saved.get('nested')
        if nested:
            from .restore_history import digest, valid_id
            if not valid_id(nested['layout']):
                raise ViewError('destination_mux_layout_unverified')
            request = dict(scope=saved['scope'], nested={k: nested[k] for k in ('session', 'window', 'layout')})
            check = direct_ssh.query(config, 'check', request)
            if check.get('owner') != config['owner'] or check.get('nested') != request['nested']:
                raise ViewError('destination_mux_layout_unverified')
            if check.get('allowed') is True and check.get('state') == 'surviving':
                return request, 'reconnect_nested_window'
            if check.get('state') != 'lost':
                raise ViewError(check.get('reason', 'destination_mux_unavailable'))
            if getattr(self.local, 'rebuild_nested', False):
                path = self.local.root / 'direct-ssh' / 'layouts' / (nested['layout'] + '.json')
                try:
                    layout = read(path)
                except FileNotFoundError:
                    raise ViewError('saved_mux_layout_unavailable') from None
                if digest(layout) != nested['layout']:
                    raise ViewError('destination_mux_layout_unverified')
                request['rebuild'] = True
                check = direct_ssh.query(config, 'check', request)
                if (check.get('owner') != config['owner'] or check.get('nested') != request['nested']
                        or check.get('state') != 'rebuild' or check.get('allowed') is not True):
                    raise ViewError(check.get('reason', 'destination_mux_rebuild_unqualified'))
                return request, 'rebuild_nested'
            if not saved.get('conversation'):
                raise ViewError('destination_mux_lost_no_verified_direct_conversation')
        request = {key:saved[key] for key in ('scope', 'conversation')}
        check = direct_ssh.query(config, 'check', request)
        if (check.get('conversation') != request['conversation'] or check.get('owner') != config['owner']
                or not check.get('allowed') or check.get('state') not in ('idle', 'active', 'notLoaded')):
            raise ViewError('destination_exact_resume_unqualified')
        return request, 'resume_saved' if check['state'] == 'notLoaded' else 'reconnect'

    def _recover(self, runtime, config, saved, tab, directory, preview, reserved):
        nested = saved.get('nested')
        if nested:
            identity = dict(scope=saved['scope'], session=nested['session'], window=nested['window'])
        else:
            identity = {key:saved[key] for key in ('scope', 'conversation')}
        journal = directory / ('direct-ssh-' + fingerprint(identity) + '.json')
        actual = self._actual(runtime, config, self.observations.get(config), saved)
        if actual:
            if not preview and journal.exists() and read(journal).get('status') == 'starting':
                write(journal, dict(status='completed', actual=actual))
            return dict(status='already_attached', actual=actual)
        if journal.exists() and read(journal).get('status') == 'starting':
            return dict(status='uncertain', reason='previous_launch_not_observed')
        request, action = self._action(config, saved)
        if not runtime.session_id:
            raise ViewError('saved_session_unavailable')
        placement = {key:tab[key] for key in ('session', 'title', 'index')}
        placement['unique_saved_title'] = tab.get('unique_saved_title', True)
        cwd = tab['panes'][0]['cwd']
        panes = _panes(runtime.terminal, None, runtime.session_id)
        candidate, name, index = plan_placement(panes, placement, cwd, reserved, require_title=True)
        if preview:
            return dict(status='restoreable', action=action, expected=dict(session=tab['session'], title=name,
                        index=int(candidate['window_index']) if candidate else index))
        argv = direct_ssh.command(config, 'present', request)
        def launch(name, target):
            if target.split(':')[0] != runtime.session_id:
                raise ViewError('source_session_changed')
            return runtime.terminal(None, 'new-window', '-d', '-P', '-F', '#{window_id}\t#{pane_id}',
                                    '-t', target, '-n', name.replace('#', '##'), '-c', cwd.replace('#', '##'), shlex.join(argv))
        write(journal, dict(status='starting', placement=placement))
        try:
            placed = launch_placed(runtime.terminal, None, placement, cwd, launch, reserved_indices=reserved, require_title=True)
            from .tab_restore_marker import mark_restored
            mark_restored(runtime.terminal, None, placed)
            for _ in range(6):
                observation = self.observations.get(config, force=True)
                if observation['status'] != 'observed':
                    break
                try:
                    actual = self._actual(runtime, config, observation, saved)
                except ViewError as error:
                    if str(error) not in ('destination_terminal_unverified', 'source_placement_unverified'):
                        raise
                    actual = None
                if actual and actual['pane_id'] == placed['pane_id']:
                    write(journal, dict(status='completed', actual=actual))
                    return dict(status='resumed', action=action, actual=actual)
                time.sleep(.15)
        except (ValueError, OSError, KeyError, subprocess.SubprocessError):
            pass
        return dict(status='uncertain', reason='direct_ssh_launch_unverified')
