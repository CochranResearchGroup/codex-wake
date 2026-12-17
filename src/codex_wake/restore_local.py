"""Manual local recovery from a saved roster row using the exact-resume runtime."""
import os
import re
import socket
import subprocess
import time
from pathlib import Path

from .agent_resume import fingerprint
from .managed_inventory import InventoryError
from .runtime_identity_key import codex_identity
from .wake_restore_placement import _panes, plan_placement, launch_placed
from .goal_supervision import _save
from .shortcut_store import private_directory
from .tab_monitor import _lock
from .tab_organization import TmuxTransport
from .tab_recovery import WorkspaceRecoveryRuntime, _load, pending_recovery


def _restore_context(context):
    # Pane display titles include live progress spinners. They do not identify
    # placement; retain all window, pane and process fields in the guard.
    return dict(context, windows=[dict(window, panes=[
        {key: value for key, value in pane.items() if key != 'pane_title'}
        for pane in window.get('panes', [])]) for window in context.get('windows', [])])


def capture_record(tab):
    if len(tab['panes']) != 1:
        return None, 'multiple_or_unknown_panes'
    pane = tab['panes'][0]
    if pane.get('remote_host'):
        return None, 'remote_binding_requires_destination'
    binding = pane.get('binding') or {}
    if pane.get('harness') != 'codex' or binding.get('runtime') != 'codex':
        return None, 'no_exact_local_conversation'
    fields = ('account', 'home', 'home_generation', 'endpoint', 'executable', 'build_sha256',
              'model_provider', 'conversation_id', 'root')
    if binding.get('source') != 'native_metadata' or not all(binding.get(key) for key in fields):
        return None, 'native_identity_incomplete'
    if (binding['account'] != Path(binding['home']).name or pane.get('account') != binding['account']
            or not binding['endpoint'].startswith('unix:///')):
        return None, 'account_scope_unqualified'
    namespace, identifier, cwd = codex_identity(dict(id=binding['conversation_id'], cwd=binding['root'],
                            modelProvider=binding['model_provider']), dict(codexHome=binding['home']))
    identity = dict(runtime='codex', namespace=namespace, conversation_id=identifier, root=cwd)
    native = {key: binding[key] for key in ('home', 'account', 'home_generation', 'build_sha256')}
    return dict(kind='codex', logical_id=tab.get('logical_id') or fingerprint(identity),
                identity=identity, native=native, name=tab['title'], index=tab['index'],
                profile=dict(app_server=binding['endpoint'], codex_path=binding['executable'],
                             codex_home=binding['home'], cwd=cwd, timeout=3)), None


def _binding_in_tab(tab, context, binding, prior, cwd):
    target = tab.get('restore_target')
    if target:
        return binding['window_id'] == target['window_id']
    if (tab.get('binding_selection') or {}).get('evidence')=='current_single_tab_cwd':
        matches=[w for w in context['windows'] if any(p['pane_current_path']==cwd for p in w['panes'])]
        return len(matches)==1 and matches[0]['window_id']==binding['window_id']
    proof=(tab.get('binding_selection') or {}).get('attachment')
    if proof and proof.get('server_generation')==context.get('server_generation') and all(
            proof.get(k)==binding.get(k) for k in ('window_id','pane_id')):return True
    placement = ((prior or {}).get('rows') or [{}])[0].get('placement') or {}
    if ((prior or {}).get('target', {}).get('workspace_identity') == context.get('identity')
            and placement.get('window_id') == binding['window_id']
            and placement.get('pane_id') == binding['pane_id']):
        return True
    windows = context['windows']
    if (tab.get('server_generation') and tab['server_generation'] == context.get('server_generation')
            and tab.get('window_id')):
        return binding['window_id'] == tab['window_id']
    candidates = [window for window in windows if window['name'] == tab['title'] and
                  [pane['pane_current_path'] for pane in window['panes']] == [cwd]]
    exact = [window for window in candidates if window['index'] == tab['index']]
    candidates = exact or candidates
    return len(candidates) == 1 and candidates[0]['window_id'] == binding['window_id']


def _client_scope(process, profile, conversation_id):
    # Only compare the process account and endpoint. Neither environment nor
    # command-line contents belong in the result or recovery journal.
    homes = {}
    for entry in (process / 'environ').read_bytes().split(b'\0'):
        key, _, value = entry.partition(b'=')
        if key in (b'HOME', b'CODEX_HOME'):
            homes[key] = os.fsdecode(value)
    home = Path(homes.get(b'CODEX_HOME') or Path(homes.get(b'HOME', '')) / '.codex')
    if not home.is_absolute() or home.resolve() != Path(profile['codex_home']).resolve():
        return False
    argv = [os.fsdecode(a) for a in (process / 'cmdline').read_bytes().split(b'\0') if a]
    if 'resume' in argv:
        identifiers = [a for a in argv[argv.index('resume')+1:] if re.fullmatch(
            r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}', a)]
        if conversation_id is not None and any(value != conversation_id for value in identifiers):
            return False
    endpoints = [a.split('=', 1)[1] for a in argv if a.startswith('--remote=')]
    endpoints.extend(argv[i+1] for i, a in enumerate(argv[:-1]) if a == '--remote')
    if not endpoints:
        endpoints = ['unix://' + str(home / 'app-server-control/app-server-control.sock')]
    expected = Path(profile['app_server'].removeprefix('unix://')).resolve(strict=True)
    return len(endpoints) == 1 and endpoints[0].startswith('unix:///') and (
        Path(endpoints[0].removeprefix('unix://')).resolve(strict=True) == expected)


class ManualRecoveryRuntime(WorkspaceRecoveryRuntime):
    def __init__(self, root, transport, session, session_id):
        super().__init__(root)
        self.transport = transport
        self.session = session
        self.session_id = session_id

    def _selected_profile(self, record):
        from .restore_build import selected_profile, require_resume
        profile,target=selected_profile(self.root,record)
        key=(record['native']['home'] if 'home' in record['native'] else profile['codex_home'])
        if not hasattr(self,'_selected_builds'):self._selected_builds={}
        if key in self._selected_builds and self._selected_builds[key]!=target:
            raise InventoryError('recovery_build_selection_changed','Selected build changed during recovery.')
        if key not in self._selected_builds:
            if target is not None:require_resume(profile)
            self._selected_builds[key]=target
        return profile,target

    def _profile(self, record, context):
        profile,_=self._selected_profile(record)
        return dict(profile,tmux_socket=context['socket_path'],tmux_session=context['session_id'])

    def identity(self, record, context):
        _,target=self._selected_profile(record)
        if target is None:return super().identity(record,context)
        return self.saved.identity(record['identity'],self._profile(record,context))

    def terminal(self, unused, *args):
        return self.transport.command(time.monotonic()+3, *args).rstrip('\n')

    def context(self, workspace):
        context = dict(workspace=workspace, socket_path=self.transport.socket, session_id=self.session_id)
        if not self.session_id:
            return context
        view = self.transport.snapshot(time.monotonic()+3)
        if self.terminal(None, 'display-message', '-p', '-t', self.session_id+':', '#{session_name}') != self.session:
            raise InventoryError('stale_target', 'Destination session changed')
        from .restore_history import server_generation
        generation = fingerprint({key: view[key] for key in ('server', 'session_id', 'socket_identity')})
        return dict(context, identity=generation, windows=view['windows'], server_generation=server_generation(view))

    def binding(self, record, context):
        from .sessions import observe, revalidate_attachment
        from .tab_traits import _image_digest

        profile,selected = self._selected_profile(record)
        identity = record['identity']
        snapshot = observe(endpoint=profile['app_server'], socket_path=context['socket_path'], timeout=3,
                           shell_metadata=True)
        if not snapshot['complete']:
            return dict(state='unknown', reason='native_inventory_partial')
        matches = [r for r in snapshot['sessions'] if r['thread_id'] == identity['conversation_id']]
        uncertain = [r for r in snapshot['sessions'] if not r['thread_id'] and
                     any(a.get('client_pid') or a.get('pane_current_command') in ('codex', 'codex-cli')
                         for a in r['attachments']) and
                     (identity['conversation_id'] in r.get('candidates', []) or r['cwd'] == identity['root'])]
        if uncertain or len(matches) > 1:
            return dict(state='unknown', reason='ambiguous_native_binding')
        attachments = matches[0]['attachments'] if matches else []
        if not attachments:
            # A changed pane title can make metadata point at a different loaded
            # thread. An explicit native resume argv contradicts that absence.
            for row in snapshot['sessions']:
                for pane in row.get('attachments', []):
                    pid = pane.get('client_pid')
                    if not pid:
                        continue
                    argv = (Path('/proc') / str(pid) / 'cmdline').read_bytes().split(b'\0')
                    if b'resume' in argv and os.fsencode(identity['conversation_id']) in argv:
                        return dict(state='unknown', reason='conflicting_native_metadata')
            return dict(state='absent')
        if record.get('allow_mirror'):
            attachments=[p for p in attachments if p['window_id']==record.get('intended_window')]
            if not attachments:return dict(state='absent')
        if len(attachments) != 1 or matches[0]['binding_status'] not in ('metadata_matched','identity_matched'):
            return dict(state='unknown', reason='ambiguous_native_binding')
        pane = attachments[0]
        process = Path('/proc') / str(pane.get('client_pid'))
        if (pane.get('socket') != context['socket_path'] or pane.get('pane_current_path') != identity['root']
                or process.stat().st_uid != os.geteuid()
                or (not (process / 'exe').samefile(profile['codex_path'])
                    and _image_digest(process / 'exe', time.monotonic()+2) not in {record['native']['build_sha256'], (selected or {}).get('build_sha256')})):
            return dict(state='unknown', reason='native_attachment_scope_changed')
        if not _client_scope(process, profile, None if matches[0]['binding_status']=='identity_matched' else identity['conversation_id']) or not revalidate_attachment(pane):
            return dict(state='unknown', reason='native_attachment_scope_changed')
        return dict(state='ready', server_generation=context.get('server_generation'), evidence='native_metadata_and_client_generation',
                    session=pane['session_name'], index=int(pane['window_index']), title=pane['window_name'],
                    window_id=pane['window_id'], pane_id=pane['pane_id'])


def attachment_key(tab):
    fields=('host','environment','server','session','server_generation','window_id','index','title')
    if tab.get('server_generation') and tab.get('window_id') and len(tab.get('panes',[]))==1:
        return fingerprint(dict(host=tab.get('host'),environment=tab.get('environment'),server=tab['server'],
            generation=tab['server_generation'],window=tab['window_id'],pane=tab['panes'][0].get('pane_id')))
    return fingerprint({key:tab.get(key) for key in fields}) if tab.get('server') else None


def manual_receipt(directory,tab,identity):
    legacy='manual-'+fingerprint(identity)
    old=directory/('restore-'+fingerprint(legacy)+'.json')
    if old.exists() and _load(old)['status']!='completed':return legacy,old
    key=attachment_key(tab)
    intent='manual-'+fingerprint(dict(identity=identity,attachment=key)) if key else legacy
    return intent,directory/('restore-'+fingerprint(intent)+'.json')


def scoped_record(tab,saved,context,prior=None):
    record=dict(saved)
    stage=((prior or {}).get('rows') or [{}])[0].get('placement') or {}
    record['intended_window']=(stage.get('staging') or stage).get('window_id') or (tab.get('restore_target') or {}).get('window_id') or tab.get('destination_window')
    if record['intended_window'] is None and tab.get('server_generation')==context.get('server_generation'):
        record['intended_window']=tab.get('window_id')
    record['allow_mirror']=tab.get('allow_mirror',False)
    return record


class LocalRecovery:
    def __init__(self, root):
        self.root = root
        self.directory = root / 'tab-recovery'

    def runtime(self, tab):
        # tmux session ids are server-generation local. Re-resolve the exact saved
        # name on its qualified socket after Byobu has rebuilt the layout.
        if tab['host'] != socket.gethostname() or tab['presentation'] not in ('byobu', 'tmux'):
            raise InventoryError('unsupported_target', 'Saved tab belongs to another host or presentation')
        probe = TmuxTransport(tab['server'], '$0')
        sessions = probe.command(time.monotonic()+2, 'list-sessions', '-F', '#{session_name}\t#{session_id}')
        ids = [row.split('\t')[1] for row in sessions.splitlines()
               if len(row.split('\t')) == 2 and row.split('\t')[0] == tab['session']]
        if len(ids) > 1:
            raise InventoryError('ambiguous_session', 'Saved session is ambiguous')
        transport = TmuxTransport(tab['server'], ids[0]) if ids else probe
        if probe.socket_identity != transport.socket_identity:
            raise InventoryError('stale_target', 'Terminal socket changed')
        return ManualRecoveryRuntime(self.root, transport, tab['session'], ids[0] if ids else None)

    def _ordinary_layout(self, tab):
        # The roster carries no executable replay authority for ordinary windows.
        # Report their layout separately from a verified conversation attachment.
        runtime = self.runtime(tab)
        if runtime.session_id:
            context = runtime.context(tab['workspace'])
            rows = context['windows']
            matches = [window for window in rows if window['name'] == tab['title'] and
                       [p['pane_current_path'] for p in window['panes']] == [p['cwd'] for p in tab['panes']]]
            exact = [window for window in matches if window['index'] == tab['index']]
            candidates = exact or (matches if tab.get('unique_saved_title', True) else [])
            if len(candidates) == 1:
                window = candidates[0]
                return dict(status='layout_present', reason='layout_only', actual=dict(session=tab['session'],
                            server_generation=context.get('server_generation'), index=window['index'],
                            title=window['name'], window_id=window['window_id']))
        return dict(status='held', reason='no_exact_local_conversation')

    def reconcile(self, tab, *, preview, reserved_indices=()):
        result = dict(session=tab['session'], index=tab['index'], title=tab['title'])
        try:
            if tab.get('assignment_reason'):
                return dict(result, status='held', reason=tab['assignment_reason'])
            saved, reason = capture_record(tab)
            if reason:
                from .harness_catalog import LAYOUT_ONLY_RESTORE
                if reason == 'no_exact_local_conversation' and not any(
                        (p.get('harness') and p['harness'] not in LAYOUT_ONLY_RESTORE)
                        or p.get('binding') or p.get('remote_host') for p in tab['panes']):
                    return dict(result, **self._ordinary_layout(tab))
                return dict(result, status='held', reason=reason)
            result.update(conversation_id=saved['identity']['conversation_id'], account=saved['native']['account'],
                          harness='codex', cwd=saved['identity']['root'])
            if tab.get('binding_selection'):
                result['binding_selection'] = tab['binding_selection']
            if tab.get('binding_resolution_error'):
                return dict(result, status='held', reason=tab['binding_resolution_error'])
            runtime = self.runtime(tab)
            if preview:
                return dict(result, **self._reconcile(tab, saved, runtime, True, reserved_indices))
            private_directory(self.directory)
            with _lock(self.directory / 'restore.lock'):
                return dict(result, **self._reconcile(tab, saved, runtime, False, reserved_indices))
        except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
            return dict(result, status='held', reason=getattr(error, 'code', 'local_evidence_unavailable'))

    def _reconcile(self, tab, saved, runtime, preview, reserved_indices):
        workspace = tab['workspace']
        context = runtime.context(workspace)
        target = tab.get('restore_target')
        in_place = bool(target and target.get('invoker_pid') == os.getpid())
        if target and not in_place:
            return dict(status='held', reason='restore_invoker_unqualified')
        if target and (target['server'] != tab['server'] or target['session'] != tab['session']
                       or target['session_id'] != context.get('session_id')):
            return dict(status='held', reason='restore_target_changed')
        if any(window.get('app_owner') for window in context.get('windows', [])):
            # Historical rows may predate ownership capture. A newly owned
            # destination cannot receive a generic exact-resume launch.
            return dict(status='held', reason='saved_owner_binding_unavailable')
        if (tab.get('binding_selection') or {}).get('evidence')=='unbound_unique_catalog':
            from .restore_here_catalog import revalidate
            revalidate(self.root,tab)
        if runtime.identity(saved, context) != saved['identity']:
            return dict(status='held', reason='native_identity_changed')
        selection = tab.get('binding_selection') or {}
        identity = saved['identity']
        intent,receipt=manual_receipt(self.directory,tab,identity)
        prior = _load(receipt) if receipt.exists() else None
        pending = prior and prior['status'] != 'completed'
        saved=scoped_record(tab,saved,context,prior if pending else None)
        binding=runtime.binding(saved,context)
        if not pending and selection.get('evidence') == 'current_single_tab_cwd':
            current = [window for window in context['windows'] if any(
                pane['pane_current_path'] == saved['identity']['root'] for pane in window['panes'])]
            if (len(current) != 1 or binding['state'] == 'ready'
                    and binding['window_id'] not in {window['window_id'] for window in current}):
                return dict(status='held', reason='recent_session_assignment_ambiguous')
        resume_stage = None
        original_target = prior.get('target', {}).get('restore_target') if pending else None
        if original_target:
            previous_placement = prior['rows'][0].get('placement') or {}
            if binding['state'] != 'ready':
                return dict(status='uncertain', reason='previous_launch_not_observed', intent=intent,
                            previous_placement=previous_placement)
            if previous_placement.get('pending_cleanup'):
                if not preview:
                    from .wake_restore_placement import cleanup_manual_placeholder
                    cleanup_manual_placeholder(runtime.terminal, None, previous_placement, target)
                return dict(status='held', reason='restore_interrupted_cleanup_requires_original_invoker',
                            intent=intent, previous_placement=previous_placement)
            stage = previous_placement.get('staging')
            if previous_placement.get('phase') != 'staged' or not stage:
                return dict(status='uncertain', reason='restore_launch_identity_unjournaled', intent=intent,
                            previous_placement=previous_placement)
            if (not in_place or any(target.get(key) != original_target.get(key) for key in
                    ('server', 'session', 'session_id', 'window_id', 'pane_id', 'index', 'title',
                     'pane_pid', 'pane_start_ticks', 'boot_id'))):
                return dict(status='held', reason='restore_resume_from_original_tab_required', intent=intent,
                            previous_placement=previous_placement)
            if binding.get('window_id') != stage['window_id'] or binding.get('pane_id') != stage['pane_id']:
                return dict(status='held', reason='restore_interrupted_placement_requires_reconciliation',
                            intent=intent, previous_placement=previous_placement)
            resume_stage = stage
        if binding['state'] == 'ready' and resume_stage is None:
            staged = prior['rows'][0].get('placement') if pending else None
            if (staged and staged.get('destination') and binding.get('pane_id') == staged['pane_id']):
                row = staged['destination']['row']
                if preview:
                    return dict(status='restoreable', reason='staged_client_relocation_pending', preserve_shell=True,
                                expected=dict(session=tab['session'], index=int(row['window_index']), title=row['window_name']))
                from .restore_in_place import transfer
                actual = transfer(lambda unused, *a: runtime.terminal(None, *a), dict(session=tab['session']),
                                  staged, staged['destination'])
                _save(receipt, dict(prior, status='completed', rows=[dict(prior['rows'][0], status='resumed', actual=actual)]))
                return dict(status='resumed', actual=actual)
            if (selection and selection.get('selected_conversation_id') != selection.get('previous_conversation_id')
                    and not (pending and selection.get('evidence') == 'interrupted_restore')
                    and not _binding_in_tab(tab, context, binding, prior, saved['identity']['root'])):
                return dict(status='held', reason='recent_session_attached_elsewhere', actual=binding)
            if not preview and pending:
                placement = prior['rows'][0].get('placement') or {}
                if placement.get('pending_cleanup'):
                    from .wake_restore_placement import cleanup_manual_placeholder
                    cleanup_manual_placeholder(runtime.terminal, None, placement)
                _save(receipt, dict(prior, status='completed',
                                    rows=[dict(prior['rows'][0], status='resumed', actual=binding)]))
            return dict(status='already_attached', actual=binding)
        if pending and resume_stage is None:
            return dict(status='uncertain', reason='previous_launch_not_observed', intent=intent,
                        previous_placement=prior['rows'][0].get('placement'))
        if binding['state'] != 'absent' and resume_stage is None:
            return dict(status='held', reason=binding.get('reason', 'ambiguous_attachment'))
        if not context['session_id']:
            return dict(status='held', reason='saved_session_unavailable')
        other = pending_recovery(self.directory, receipt, {(identity['namespace'], identity['conversation_id'])},attachment=attachment_key(tab))
        if other:
            return dict(status='uncertain', reason='recovery_original_intent_required', intent=other)
        terminal = runtime.terminal
        placement = dict(session=tab['session'], title=saved['name'], index=saved['index'],
                         assigned='destination_window' in tab, window_id=tab.get('destination_window',
                         tab.get('window_id') if tab.get('server_generation') == context.get('server_generation') else None),
                         unique_saved_title=tab.get('unique_saved_title', True), restore_target=target)
        cwd = saved['identity']['root']
        panes = _panes(terminal, None, context['session_id'])
        if in_place:
            candidate, name, destination = plan_placement(panes, placement, cwd, reserved_indices, require_title=True, manual=True)
        else:
            from .restore_in_place import plan as plan_in_place
            assigned = plan_in_place(panes, placement, cwd, lambda unused, *a: terminal(None, *a))
            occupied = {int(p['window_index']) for p in panes}
            destination = saved['index'] if saved['index'] not in occupied else max(occupied.union(reserved_indices)) + 1
            candidate = assigned['row'] if assigned else None
            name = candidate['window_name'] if candidate else saved['name']
        if preview:
            return dict(status='restoreable', preserve_shell=bool(candidate),
                        expected=dict(session=tab['session'], title=name,
                                      index=int(candidate['window_index']) if candidate else destination))

        def guard():
            if selection.get('evidence')=='unbound_unique_catalog':
                from .restore_here_catalog import revalidate
                revalidate(self.root,tab)
            fresh = runtime.context(workspace)
            if (_restore_context(fresh) != _restore_context(context) or runtime.identity(saved, fresh) != saved['identity']
                    or runtime.binding(saved, fresh) != binding):
                raise InventoryError('stale_target', 'Terminal or exact conversation changed')

        guard()
        row = dict(logical_id=saved['logical_id'], namespace=identity['namespace'],
                   conversation_id=identity['conversation_id'], status='starting', effects_attempted=1)
        attempt = dict(schema_version=1, intent=intent, status='running',
                       selection=dict(source='manual_environment', workspace=workspace,intended_attachment=attachment_key(tab),
                                      binding_selection=selection, selected_panes=tab.get('panes', [])),
                       target=dict(workspace_identity=context['identity'],server_generation=context.get('server_generation'), **({'restore_target': target} if in_place else {})), rows=[row])
        if prior and prior['status']=='completed':
            archive=self.directory/('completed-'+fingerprint(prior)+'.json')
            if archive.exists():
                if _load(archive)!=prior:raise InventoryError('recovery_history_conflict','Completed recovery history conflicts')
            else:
                if sum(1 for _ in self.directory.glob('completed-*.json'))>=1024:
                    raise InventoryError('recovery_history_capacity','Completed recovery history exceeds bounded capacity')
                _save(archive,prior)
        _save(receipt, attempt)
        try:
            def launch(name, target):
                if target.split(':')[0] != context['session_id']:
                    raise InventoryError('stale_target', 'Byobu replaced the selected destination')
                return runtime.saved.launch(saved['identity'], runtime._profile(saved, context), guard,
                                            name, window_target=target)
            if in_place:
                def journal_placement(value):
                    row['placement'] = value
                    _save(receipt, attempt)
                placement = launch_placed(terminal, None, placement, cwd, launch, reserved_indices=reserved_indices,
                                          require_title=True, manual=in_place, on_placement=journal_placement, resume_stage=resume_stage)
            else:
                def retain(staged):
                    row['placement'] = staged
                    _save(receipt, attempt)
                from .restore_in_place import launch as launch_in_place
                placement = launch_in_place(lambda unused, *a: terminal(None, *a), placement, cwd, launch,
                                            assigned, reserved_indices, retain=retain)
            row['placement'] = placement
            saved['intended_window']=placement.get('window_id')
            _save(receipt, attempt)
            from .tab_restore_marker import mark_restored
            mark_restored(terminal, None, placement)
            deadline = time.monotonic()+saved['profile']['timeout']
            while time.monotonic() < deadline:
                binding = runtime.binding(saved, runtime.context(workspace))
                if binding['state'] == 'ready' and binding['pane_id'] == placement['pane_id']:
                    row.update(status='resumed', actual=binding)
                    _save(receipt, dict(attempt, status='completed'))
                    return dict(status='resumed', actual=binding, preserved_shell=placement['placeholder'])
                time.sleep(.1)
        except (ValueError, OSError, KeyError, subprocess.SubprocessError):
            pass
        row.update(status='uncertain', reason='native_launch_not_verified')
        _save(receipt, dict(attempt, status='partial'))
        return dict(status='uncertain', reason=row['reason'], intent=intent, previous_placement=row.get('placement'))
