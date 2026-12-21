"""Explicit visible-tab lifecycle, separate from conversation archival."""
from __future__ import annotations

import json
from pathlib import Path
import shlex
import subprocess
import time
from uuid import UUID

from .native_protocol import native_request
from .records import WakeError, classify_record
from .sessions import observe, resolve, revalidate_attachment


def tmux_command(args, *command, preserve_output=False):
    effect_guard = getattr(args, 'effect_guard', None)
    if effect_guard:
        effect_guard()
    socket = ['-S', args.tmux_socket] if args.tmux_socket else []
    try:
        output = subprocess.run(['tmux', *socket, *command], check=True, text=True,
                                capture_output=True, timeout=args.timeout).stdout
        return output if preserve_output else output.strip()
    except (OSError, subprocess.SubprocessError):
        raise WakeError('tmux lifecycle command failed; inspect the target before retry') from None


def open_session(args, root=None):
    from copy import copy
    from .app_server import resolve_codex_cmd
    from .session_binding_cli import request as binding_request
    from .session_launches import LaunchJournal, owned_client
    from .shortcut_store import default_root
    from .managed_inventory import InventoryError, ManagedInventory
    from .managed_inventory_commands import RuntimeObserver, require_exact_attachment
    from .measurements import TimeUnavailable

    kwargs = dict(endpoint=args.app_server, socket_path=args.tmux_socket, timeout=args.timeout)
    selected_root = default_root(root if root is not None else getattr(args,'wake_root',None))
    snapshot = None

    def refresh_resume(conversation_id, expected_attachments=None):
        sample = RuntimeObserver(**kwargs, require_exact_client=True, allow_idle_saved=True)(
            {'conversation_id': conversation_id})
        if expected_attachments is not None:
            observed_panes = {pane['pane_id'] for pane in sample.attachments}
            expected_panes = {pane['pane_id'] for pane in expected_attachments}
            same_process = not expected_attachments or (
                sample.state == 'ready' and all(
                    pane['client_pid'] == sample.process['pid']
                    and pane['client_start_time_ticks'] == sample.process['start_ticks']
                    for pane in expected_attachments))
            if observed_panes != expected_panes or not same_process:
                raise InventoryError('attachment_identity_unqualified', 'native attachment changed before resume')
        result = ManagedInventory(selected_root).refresh_attachment(sample)
        agent = result.get('agent')
        return dict(status=result['status'], managed_agent_id=agent['managed_agent_id'] if agent else None)

    if args.resume:
        try:
            thread_id = str(UUID(args.resume))
        except ValueError:
            raise WakeError('resume requires an exact thread UUID') from None
        snapshot = observe(**kwargs)
        if not snapshot['complete']:
            raise WakeError('complete source inventory required before opening another attachment')
        try:
            row = resolve(snapshot, 'thread:' + thread_id)
        except Exception as exc:
            from .sessions import SelectionError
            if not isinstance(exc, SelectionError) or exc.code != 3:
                raise
            row = None
        require_exact_attachment(snapshot, row or {'attachments': []}, thread_id)
        resume_attachments = row['attachments'] if row else []
        resume_attachment = refresh_resume(thread_id, resume_attachments)
        if resume_attachments and not args.extra_attachment:
            existing_root = root if root is not None else getattr(args,'wake_root',None)
            prior = (LaunchJournal(default_root(existing_root)).show(args.intent)
                     if existing_root is not None and getattr(args,'intent',None) else None)
            if prior is None or prior['phase']=='prepared':
                return dict(action='reused', thread_id=thread_id, attachments=row['attachments'],
                            managed_attachment=resume_attachment)
    else:
        if not args.cwd or not Path(args.cwd).is_dir():
            raise WakeError('new conversation requires an existing --cwd directory')
        thread_id = None
    if not args.tmux_session:
        raise WakeError('opening a tab requires an explicit --tmux-session')
    if not args.name or any(c in args.name for c in '\n\r\t'):
        raise WakeError('tab name must be nonempty and single-line')
    tmux_command(args, 'has-session', '-t', args.tmux_session)
    server = args.tmux_socket or tmux_command(args,'display-message','-p','-t',args.tmux_session,'#{socket_path}')
    args = copy(args)
    args.tmux_socket = server
    kwargs['socket_path'] = server
    snapshot = snapshot or observe(**kwargs)
    source = snapshot.get('sources',{}).get('app_server',{})
    home = source.get('home')
    endpoint = source.get('endpoint')
    if source.get('availability') != 'available' or not home or not endpoint:
        raise WakeError('native home and endpoint metadata required before launch')
    codex=resolve_codex_cmd(args.codex_path,required=True)
    resume_metadata = (native_request(endpoint,codex,'thread/read',
        {'threadId':thread_id,'includeTurns':False},args.timeout)['thread'] if thread_id else None)
    journal = LaunchJournal(selected_root)
    destination = dict(server=server,session=args.tmux_session,name=args.name,
                       cwd=resume_metadata['cwd'] if resume_metadata else str(Path(args.cwd).resolve()),
                       extra_attachment=bool(args.extra_attachment))
    record = journal.begin(getattr(args,'intent',None),home=home,endpoint=endpoint,
                           intended_attachment=destination,requested_conversation_id=thread_id)
    intent = record['intent']

    def outcome(current):
        result = dict(action='reconciled' if current['status']=='confirmed' else current['status'],
                    ready=current['status']=='confirmed',intent=intent,launch_status=current['status'],
                    launch_phase=current['phase'],thread_id=current.get('confirmed_conversation_id') or
                    current.get('created_conversation_id') or current.get('requested_conversation_id'),
                    window_id=current.get('window_id'),pane_id=current.get('pane_id'),
                    reason=current.get('reason'))
        if args.resume and current['status'] == 'confirmed':
            try:
                result['managed_attachment'] = refresh_resume(thread_id)
            except (InventoryError, TimeUnavailable) as error:
                result['managed_attachment'] = dict(status='held', reason=getattr(error, 'code', str(error)))
        return result

    def reconcile():
        result=binding_request(selected_root,'list',home=home,app_server=endpoint,tmux_socket=server,
                               timeout=min(10,args.timeout))
        matches=[binding for binding in result['bindings'] if owned_client(binding,intent)]
        if len(matches)>1:
            return journal.advance(intent,'client_started',reason='launch_client_ambiguous')
        if matches:
            binding=matches[0]
            current=journal.advance(intent,'client_started',window_id=binding['location']['window_id'],
                                    pane_id=binding['location']['pane_id'])
            return journal.confirm(intent,binding) if result['live_verified'] else current
        return journal.show(intent)

    with journal.execution(intent):
        record=journal.show(intent)
        if record['status']!='pending':return outcome(record)
        codex=resolve_codex_cmd(args.codex_path,required=True)
        if record['phase']=='prepared':
            if thread_id is None:
                journal.advance(intent,'starting_thread')
                try:
                    response=native_request(endpoint,codex,'thread/start',
                        {'cwd':str(Path(args.cwd).resolve()),'ephemeral':False},args.timeout)
                except WakeError:
                    return outcome(journal.advance(intent,'starting_thread',reason='thread_creation_outcome_unknown'))
                thread_id=response['thread']['id']
                journal.advance(intent,'thread_created',created_conversation_id=thread_id)
            else:
                journal.advance(intent,'thread_created')
        record=journal.show(intent)
        if record['phase']=='starting_thread':return outcome(record)
        thread_id=record.get('created_conversation_id') or record.get('requested_conversation_id')
        if record['phase']=='thread_created':
            if args.resume:
                refresh_resume(thread_id, resume_attachments)
            metadata=native_request(endpoint,codex,'thread/read',
                {'threadId':thread_id,'includeTurns':False},args.timeout)['thread']
            if not metadata.get('name'):
                native_request(endpoint,codex,'thread/name/set',{'threadId':thread_id,'name':args.name},args.timeout)
            cwd=metadata['cwd']
            command=shlex.join(['env','-u','CODEX_THREAD_ID','-u','TMUX_PANE',
                'CODEX_HOME='+home,'CODEX_WAKE_LAUNCH_INTENT='+intent,codex,
                'resume','--no-alt-screen','-C',cwd,thread_id,'--remote',endpoint])
            journal.advance(intent,'starting_client')
            try:
                created=tmux_command(args,'new-window','-d','-P','-F','#{window_id}\t#{pane_id}',
                    '-t',args.tmux_session+':','-n',args.name,'-c',cwd,command)
                window_id,pane_id=created.split('\t')
                journal.advance(intent,'client_started',window_id=window_id,pane_id=pane_id)
            except (WakeError,ValueError):
                return outcome(journal.advance(intent,'starting_client',reason='client_creation_outcome_unknown'))
        deadline=time.monotonic()+args.timeout
        while time.monotonic()<deadline:
            record=reconcile()
            if record['status']=='confirmed':return dict(outcome(record),action='opened')
            time.sleep(min(.1,max(0,deadline-time.monotonic())))
        return outcome(record)


def wake_target_relation(target, row):
    """Attribute known targets; ambiguous socket/pane identities still hold."""
    import re
    if not isinstance(target, dict):
        return 'unknown'
    identity=target.get('thread_id')
    if identity:
        return 'exact' if identity==row['thread_id'] else 'other'
    pane=target.get('pane');socket=target.get('tmux_socket')
    attachments=row.get('attachments',[])
    if (target.get('transport')!='tmux' or not isinstance(pane,str)
            or not re.fullmatch(r'%[0-9]+',pane) or not isinstance(socket,str)
            or not Path(socket).is_absolute() or not attachments):
        return 'unknown'
    for attachment in attachments:
        own=attachment.get('socket');own_pane=attachment.get('pane_id')
        if (not isinstance(own,str) or not Path(own).is_absolute()
                or not isinstance(own_pane,str) or not re.fullmatch(r'%[0-9]+',own_pane)
                or Path(own).resolve()!=Path(socket).resolve()):
            return 'unknown'
    return 'exact' if any(p['pane_id']==pane for p in attachments) else 'other'


def pending_thread_work(row, wake_root, bus_roots=()):
    """Read the same attributable wake/mailbox inventory for close and handoff."""
    bus_roots_requested = bus_roots
    roots = {Path(wake_root).resolve(), Path(row['cwd']) / '.codex/wake'}
    from .supervisor import default_registry_dir
    registry = default_registry_dir()
    pending = []
    if registry.exists():
        for entry in registry.glob('*.json'):
            try:
                roots.add(Path(json.loads(entry.read_text())['wake_root']).resolve())
            except (OSError, ValueError, KeyError, TypeError):
                pending.append(dict(wake_id='unknown', root=str(entry),
                                    attribution='unknown', reason='registry_unavailable'))
    # A close guard must account for damaged and unpublished records too.
    for root in roots:
        from .signal_records import signal_journal_path
        from .signal_store import pending_signal_targets, SignalStoreError
        try:
            signal_work = pending_signal_targets(signal_journal_path(root))
        except SignalStoreError:
            signal_work = [dict(wake_id='signal-journal', target={},
                                publication_state='unknown')]
        for work in signal_work:
            target = work['target']
            relation = wake_target_relation(target,row)
            if relation != 'other':
                if not any(item['wake_id'] == work['wake_id'] and item['root'] == str(root)
                           for item in pending):
                    pending.append(dict(wake_id=work['wake_id'], root=str(root),
                                        attribution=relation,
                                        publication_state=work['publication_state']))
        for state in ('pending', 'firing'):
            for path in (root / state).glob('*.json'):
                try:
                    record = json.loads(path.read_text())
                    relation = (wake_target_relation(record.get('target'),row)
                                if classify_record(record) != 'hold' else 'unknown')
                    known = relation != 'unknown'
                except (OSError, UnicodeError, json.JSONDecodeError):
                    known = False
                if not known:
                    pending.append(dict(wake_id=path.stem, root=str(root),
                                        attribution='unknown', path=str(path)))
                elif record['status'] in ('pending', 'firing') and relation == 'exact':
                    if not any(item['wake_id'] == record['id'] and item['root'] == str(root)
                               for item in pending):
                        pending.append(dict(wake_id=record['id'], root=str(root)))
    from .a2a_bus import BusStore, default_bus_root
    from .a2a_identity import BusError
    from .a2a_mailbox import Mailbox
    bus_roots = {path.parent for path in default_bus_root().parent.glob('*/mailbox.sqlite')}
    bus_roots.update(path.parent for path in
                     default_bus_root().parent.glob('*/.recovery-in-progress.json'))
    bus_roots.update(Path(path).absolute() for path in bus_roots_requested)
    messages = []
    for bus_root in sorted(bus_roots):
        try:
            work = Mailbox(BusStore(bus_root)).pending_thread_work(row['thread_id'])
        except BusError as exc:
            work = [dict(message_id='unknown', kind='inventory_unavailable', reason=exc.code)]
        messages.extend(dict(item, bus_root=str(bus_root)) for item in work)
    return dict(pending=pending, messages=messages, inspected_bus_roots=[str(path) for path in sorted(bus_roots)])


def close_session(args, wake_root):
    snapshot = observe(endpoint=args.app_server, socket_path=args.tmux_socket, timeout=args.timeout)
    if not snapshot['complete']:
        raise WakeError('complete source inventory required to close a tab')
    row = resolve(snapshot, args.selector, session=args.tmux_session)
    attachments = row['attachments']
    if args.selector.startswith('window:'):
        attachments = [p for p in attachments if p['window_id'] == args.selector[7:]]
    if args.selector.startswith('pane:'):
        attachments = [p for p in attachments if p['pane_id'] == args.selector[5:]]
    if len(attachments) != 1:
        raise WakeError('close requires one exact attached pane')
    attachment = attachments[0]
    panes = tmux_command(args, 'list-panes', '-t', attachment['window_id'],
                         '-F', '#{pane_id}').splitlines()
    if panes != [attachment['pane_id']]:
        raise WakeError('tab has multiple panes or changed identity; refusing tab close')
    work = pending_thread_work(row, wake_root, args.bus_root)
    pending, messages = work["pending"], work["messages"]
    if not args.force and (row['runtime_state'] != 'idle' or pending or messages):
        raise WakeError('tab has active/unknown work or pending wakes; explicit --force required')
    if not revalidate_attachment(attachment):
        raise WakeError('attached process identity changed; refusing close')
    # Only a verified single-pane tab is eligible for this operation.
    tmux_command(args, 'kill-pane', '-t', attachment['pane_id'])
    return dict(action='closed', thread_id=row['thread_id'], attachment=attachment,
                forced=bool(args.force), affected_wakes=pending, affected_messages=messages,
                inspected_bus_roots=work["inspected_bus_roots"], conversation='preserved')


def lifecycle_command(args, root):
    if not 0 < args.timeout <= 60:
        raise WakeError('--timeout must be positive and at most 60 seconds')
    from .sessions import SelectionError
    from .sessions_cli import emit
    try:
        result = open_session(args, root) if args.sessions_command == 'open' else close_session(args, root)
    except SelectionError as exc:
        emit(dict(code=exc.code, message=str(exc), selector=exc.selector,
                  candidates=exc.candidates), args.as_json)
        return exc.code
    print(json.dumps(result, sort_keys=True))
    return 0
