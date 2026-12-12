"""Explicit attributable recovery associations; never fabricate a live attachment.

Correction changes private association metadata only. It cannot send input,
replace a client, or discard a shell draft. Restore retains its own input guard.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import time

from .controller_tabs import controller_tabs_from_root
from .managed_inventory import InventoryError
from .process import process_identity
from .session_catalog import recent
from .shortcut_store import locked, read, write, default_root


def _digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def definitions():
    text=dict(type='string',minLength=1,maxLength=4096)
    properties=dict(home=text,workspace=text,pane=dict(type='string',pattern=r'^%[0-9]+$'),thread_id=text)
    result={}
    for verb in ('preview','correct'):
        selected=dict(properties)
        if verb=='correct':selected.update(expected_snapshot=dict(type='string',pattern='^[a-f0-9]{64}$'),idempotency_key=dict(type='string',minLength=1,maxLength=200))
        required=['home','workspace','pane']+(['thread_id','expected_snapshot','idempotency_key'] if verb=='correct' else [])
        operation='environment.discovery.bindings.'+verb
        result[operation]=('wake_environment_discovery_bindings_'+verb,
            'Preview or record an explicit recovery association; no client launch, terminal input or live binding claim.',
            dict(type='object',properties=selected,required=required,additionalProperties=False),verb=='preview')
    return result


class Corrections:
    def __init__(self,root):
        self.root=Path(root);self.directory=self.root/'tab-binding-corrections'

    def _state(self):
        path=self.directory/'current.json'
        return read(path) if path.exists() else dict(version=1,sequence=0,latest={})

    def list(self,home=None):
        rows=list(self._state()['latest'].values())
        return sorted([r for r in rows if home is None or r['home']==str(Path(home).expanduser().resolve())],key=lambda r:r['sequence'])

    def history(self,home=None):
        # Explicit manual history only; routine monitoring never scans these events.
        paths=sorted((self.directory/'events').glob('*.json'))
        if len(paths)>10000:raise InventoryError('correction_capacity','Manual correction history exceeds bounded read')
        rows=[read(p) for p in paths]
        return [r for r in rows if home is None or r['home']==str(Path(home).expanduser().resolve())]

    def _preview(self,args,*,require_ready=False):
        owner=controller_tabs_from_root(self.root)
        config=owner.workspaces.get(args['workspace'])
        if not config or config['kind'] not in ('tmux','byobu'):
            raise InventoryError('binding_target_unsupported','Select a registered local tmux/Byobu workspace')
        transport=config['transport'];deadline=time.monotonic()+5
        snapshot=transport.snapshot(deadline)
        windows=[window for window in snapshot['windows'] if any(p['pane_id']==args['pane'] for p in window['panes'])]
        if len(windows)!=1:raise InventoryError('binding_target_missing','Exact selected pane is unavailable')
        window=windows[0]
        if window.get('app_owner'):raise InventoryError('application_owned','Owning application must manage this association')
        if len(window['panes'])!=1 or window.get('linked'):
            raise InventoryError('binding_target_ambiguous','Select an unlinked single-pane attachment')
        pane=window['panes'][0]
        catalog=recent(args['home'],thread_id=args.get('thread_id'),cwd=None if args.get('thread_id') else pane['pane_current_path'],archived=True,limit=20)
        if not catalog['complete']:raise InventoryError('native_catalog_unavailable','Selected native store is unavailable')
        if args.get('thread_id') and not catalog['sessions']:
            raise InventoryError('conversation_not_found','Exact selected-store conversation does not exist')
        birth=process_identity(int(pane['pid']))
        if not birth:raise InventoryError('binding_process_unavailable','Selected pane process changed')
        from .wake_restore_placement import _panes, _idle_shell, _invocation_shell
        rows=_panes(lambda runtime,*argv:transport.command(deadline,*argv),None,transport.session)
        raw=next((row for row in rows if row['pane_id']==args['pane']),None)
        if not raw:raise InventoryError('stale_target','Selected pane disappeared')
        invoker=None
        try:
            from .restore_here import current_target
            invoking=current_target()
            if invoking['pane_id']==args['pane'] and invoking['server']==transport.socket:invoker=invoking
        except (ValueError,OSError):pass
        from .records import codex_client_identity_for_tty
        try:client=codex_client_identity_for_tty(raw['pane_tty'])
        except Exception:client=None
        readiness=dict(status='ready',can_record=bool(args.get('thread_id')),
                       reason=None if args.get('thread_id') else 'conversation_selection_required')
        try:
            if client:
                # A correction is not authority to contradict a currently verified
                # client. Unknown native clients are equally protected.
                from .sessions import observe
                control=Path(catalog['scope']['home'])/'app-server-control/app-server-control.sock'
                endpoint='unix://'+str(control) if control.exists() else 'unix://'
                live=observe(endpoint=endpoint,socket_path=transport.socket,timeout=3)
                matches=[r for r in live['sessions'] if r.get('binding_status')=='identity_matched' and
                    any(a['pane_id']==args['pane'] and a.get('client_pid')==client[0] and str(a.get('client_start_time_ticks'))==str(client[1]) for a in r['attachments'])]
                if (not live['complete'] or live['sources']['app_server'].get('home')!=catalog['scope']['home'] or len(matches)!=1):
                    raise InventoryError('active_client_unverified','Active client identity must be verified before correction')
                if args.get('thread_id') and matches[0]['thread_id']!=args['thread_id']:
                    raise InventoryError('active_conversation_conflict','Active conversation differs; leave it untouched')
            elif not (_idle_shell(raw) or _invocation_shell(raw,invoker)):
                raise InventoryError('binding_target_busy','Active work is preserved; retry from an eligible shell')
        except InventoryError as error:
            if require_ready:raise
            readiness=dict(status='held',can_record=False,reason=error.code,message=str(error),
                terminal_state=dict(command=raw['pane_current_command'],alternate_screen=raw['alternate_on']=='1',
                                    copy_mode=raw['pane_in_mode']!='0',linked_window=raw['window_linked']!='0'))
        from .restore_history import server_generation
        target=dict(host=owner.host,environment=owner.environment,uid=os.getuid(),provider='codex',
            home=catalog['scope']['home'],account=Path(catalog['scope']['home']).name,workspace=args['workspace'],
            server=transport.socket,server_generation=server_generation(snapshot),session_id=transport.session,
            session=transport.command(deadline,'display-message','-p','-t',transport.session+':','#{session_name}').strip(),
            window_id=window['window_id'],pane_id=pane['pane_id'],index=window['index'],title=window['name'],process=birth)
        role=_digest({k:v for k,v in target.items() if k not in ('process','index','title')})
        previous=self._state()['latest'].get(role)
        selected=catalog['sessions'][0] if args.get('thread_id') else None
        identity={key:selected[key] for key in ('id','cwd','archived')} if selected else None
        pin=dict(target=target,selected=identity,home=catalog['scope']['home'],previous=previous and previous['receipt_id'])
        return dict(status='preview' if selected else 'candidates',target=target,role=role,selected=selected,
            candidates=catalog['sessions'],snapshot=_digest(pin) if selected else None,
            previous=previous and previous['receipt_id'],readiness=readiness,live_verified=False,terminal_effects=False)

    def _publish(self, receipt):
        correction=receipt['correction'];state=self._state()
        sequence=correction['sequence'];receipt_id=correction['receipt_id']
        for path,value in ((self.directory/'receipts'/(receipt_id+'.json'),receipt),
                           (self.directory/'events'/(f'{sequence:012d}.json'),correction)):
            if path.exists():
                if read(path)!=value:raise InventoryError('correction_journal_conflict','Retained immutable correction conflicts')
            else:write(path,value,compact=True)
        if sequence>state['sequence']:
            if sequence!=state['sequence']+1:raise InventoryError('correction_journal_conflict','Correction sequence is discontinuous')
            state['sequence']=sequence;state['latest'][correction['role']]=correction
            write(self.directory/'current.json',state,compact=True)

    def execute(self,operation,args,*,authorize=None,actor=None):
        from jsonschema import Draft202012Validator
        definition=definitions().get(operation)
        if not definition or not Draft202012Validator(definition[2]).is_valid(args):
            raise InventoryError('invalid_argument','Correction arguments do not match schema')
        if operation.endswith('.preview'):
            preview=self._preview(args)
            if authorize:authorize(preview['target'])
            return preview
        receipt_id=_digest(['manual-binding',args['idempotency_key']])
        payload=_digest(args)
        with locked(self.directory):
            pending=self.directory/'pending.json'
            if pending.exists():
                self._publish(read(pending));pending.unlink()
            event_path=self.directory/'receipts'/(receipt_id+'.json')
            if event_path.exists():
                previous=read(event_path)
                if previous['payload']!=payload:raise InventoryError('idempotency_conflict','Intent already names a different correction')
                if authorize:authorize(previous['correction']['target'])
                return previous['result']
            preview=self._preview(args,require_ready=True)
            if preview['snapshot']!=args['expected_snapshot']:
                raise InventoryError('stale_target','Target, selected conversation or previous correction changed')
            if authorize:authorize(preview['target'])
            state=self._state();sequence=state['sequence']+1
            from .session_bindings import BindingHistory
            binding_sequence=max((r['sequence'] for r in BindingHistory(self.root).list()['bindings']),default=0)
            correction=dict(binding_sequence=binding_sequence,sequence=sequence,receipt_id=receipt_id,role=preview['role'],home=preview['target']['home'],
                conversation_id=args['thread_id'],cwd=preview['selected']['cwd'],target=preview['target'],
                supersedes=preview['previous'],evidence='operator_correction',live_verified=False,
                actor=actor or dict(uid=os.getuid(),subject='local-operator'))
            result=dict(status='corrected',receipt_id=receipt_id,correction=correction,live_verified=False,terminal_effects=False)
            receipt=dict(payload=payload,correction=correction,result=result)
            write(pending,receipt,compact=True)
            self._publish(receipt)
            pending.unlink()
            return result


def annotate_bindings(root,result,home=None,*,selector=None,history=False):
    result=dict(result);store=Corrections(root)
    result['corrections']=store.list(home)
    if history:
        events=store.history(home)
        if selector:
            events=[row for row in events if selector in (row['role'],row['receipt_id'],'pane:'+row['target']['pane_id'])]
        result['correction_events']=events[-100:]
        roles={row['role'] for row in events}
        if result.get('status')=='not_found' and len(roles)==1:
            result.update(status='found',events=events[-100:],history_kind='operator_correction',live_verified=False)
        elif result.get('status')=='not_found' and len(roles)>1:
            result.update(status='ambiguous',candidates=sorted(roles))
    return result


def add_parser(parser):
    commands=next(action for action in parser._actions if isinstance(action,argparse._SubParsersAction))
    for verb in ('preview','correct'):
        child=commands.add_parser(verb,help='record an explicit recovery association without changing the terminal')
        for name in ('home','workspace','pane'):child.add_argument('--'+name,required=True)
        child.add_argument('--thread-id',required=verb=='correct')
        if verb=='correct':
            child.add_argument('--expected-snapshot',required=True)
            child.add_argument('--idempotency-key',required=True)
        child.add_argument('--json',dest='as_json',action='store_true')


def command(args):
    values={key:getattr(args,key) for key in ('home','workspace','pane','thread_id','expected_snapshot','idempotency_key') if getattr(args,key,None) is not None}
    try:
        result=Corrections(default_root(args.wake_root)).execute('environment.discovery.bindings.'+args.bindings_command,values)
        code=0
    except (InventoryError,ValueError,OSError) as error:
        result=dict(status='held',error=dict(code=getattr(error,'code','binding_correction_unavailable'),message=str(error)));code=2
    print(json.dumps(result,sort_keys=True) if args.as_json else json.dumps(result,indent=2))
    return code
