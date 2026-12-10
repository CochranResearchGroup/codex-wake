"""Durable launch provenance, separate from observed terminal binding authority.

A pending launch does not change a confirmed binding. Only an exact observed
client carrying this launch's nonce can confirm the launch association.
"""
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
import os
import socket
import stat
import struct
from pathlib import Path
import re
from uuid import uuid4, UUID

from .process import process_identity
from .records import WakeError
from .shortcut_store import locked, read, write


def _digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def _endpoint_equal(left,right):
    if left == right:return True
    return (isinstance(left,str) and isinstance(right,str) and left.startswith('unix:///') and right.startswith('unix:///')
            and Path(left[7:]).resolve()==Path(right[7:]).resolve())


def owned_client(binding,intent):
    process=binding.get('process') or {}
    pid=process.get('pid')
    if not isinstance(pid,int) or pid<=0:return False
    before=process_identity(pid)
    if not before or str(before['start_time_ticks'])!=str(process.get('start_ticks')):return False
    try:
        raw=(Path('/proc')/str(pid)/'environ').read_bytes()
        entries=raw.split(b'\0')
        home=binding.get('scope',{}).get('home')
        return (len(raw)<=262144 and ('CODEX_WAKE_LAUNCH_INTENT='+intent).encode() in entries
                and (not home or ('CODEX_HOME='+home).encode() in entries)
                and process_identity(pid)==before)
    except OSError:return False


class LaunchJournal:
    def __init__(self,root):
        self.directory=Path(root).absolute()/'tab-launches'

    def _path(self,intent):
        if not isinstance(intent,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}',intent):
            raise ValueError('launch_intent_invalid')
        return self.directory/'entries'/(_digest(intent)+'.json')

    def _load(self,intent):
        path=self._path(intent)
        if not path.exists():return None
        value=read(path)
        while (event:=self.directory/'events'/(_digest(intent)+'-%06d.json'%(value['sequence']+1))).exists():
            value=read(event)
        if value.get('schema_version')!=1 or value.get('intent')!=intent:
            raise ValueError('launch_journal_invalid')
        return value

    def _index(self):
        path=self.directory/'index.json'
        value=read(path) if path.exists() else dict(schema_version=1,entries={})
        if value.get('schema_version')!=1 or not isinstance(value.get('entries'),dict):
            raise ValueError('launch_journal_invalid')
        return value

    def _save(self,index,record):
        event=self.directory/'events'/(_digest(record['intent'])+'-%06d.json'%record['sequence'])
        write(event,record,compact=True)
        write(self._path(record['intent']),record,compact=True)
        index['entries'][record['intent']]={k:deepcopy(record.get(k)) for k in (
            'intent','fingerprint','home','endpoint','intended_attachment','status','phase','sequence',
            'requested_conversation_id','created_conversation_id','window_id','pane_id','attachment_key',
            'confirmed_conversation_id','process','reason','confirmation_source')}
        write(self.directory/'index.json',index,compact=True)

    def begin(self,intent=None,*,home,endpoint,intended_attachment,requested_conversation_id=None):
        if not isinstance(home,str) or not Path(home).is_absolute():raise ValueError('launch_home_required')
        if not isinstance(endpoint,str) or not endpoint.startswith('unix:///'):raise ValueError('launch_endpoint_required')
        if requested_conversation_id is not None and str(UUID(requested_conversation_id))!=requested_conversation_id:
            raise ValueError('launch_conversation_invalid')
        if not isinstance(intended_attachment,dict) or not all(intended_attachment.get(k) for k in ('server','session','name','cwd')):
            raise ValueError('launch_destination_required')
        parameters=dict(home=home,endpoint=endpoint,intended_attachment=deepcopy(intended_attachment),
                        requested_conversation_id=requested_conversation_id)
        fingerprint=_digest(parameters)
        with locked(self.directory):
            index=self._index()
            if intent is None:
                pending=[r for r in index['entries'].values() if r['fingerprint']==fingerprint and r['status']=='pending']
                if len(pending)>1:raise ValueError('launch_pending_ambiguous')
                intent=pending[0]['intent'] if pending else uuid4().hex
            previous=self._load(intent)
            if previous:
                if previous['fingerprint']!=fingerprint:raise ValueError('launch_intent_scope_changed')
                return deepcopy(previous)
            if len(index['entries'])>=1024:raise ValueError('launch_journal_capacity')
            record=dict(schema_version=1,intent=intent,fingerprint=fingerprint,sequence=1,
                        status='pending',phase='prepared',**parameters)
            self._save(index,record)
            return deepcopy(record)

    @contextmanager
    def execution(self,intent):
        self._path(intent)
        # Serialize a retry of this exact effect while keeping inspection and
        # unrelated launch intents available through the short state lock.
        with locked(self.directory/'executions'/_digest(intent)):
            yield

    def advance(self,intent,phase,**fields):
        phases={'starting_thread','thread_created','starting_client','client_started','confirmed','failed'}
        allowed={'created_conversation_id','window_id','pane_id','attachment_key','confirmed_conversation_id','process','reason','confirmation_source'}
        if phase not in phases or set(fields)-allowed:raise ValueError('launch_transition_invalid')
        with locked(self.directory):
            record=self._load(intent)
            if record is None:raise ValueError('launch_intent_unknown')
            if record['status'] in ('confirmed','failed'):return deepcopy(record)
            record=dict(record,sequence=record['sequence']+1,phase=phase,**fields)
            record['status']='confirmed' if phase=='confirmed' else 'failed' if phase=='failed' else 'pending'
            self._save(self._index(),record)
            return deepcopy(record)

    def confirm(self,intent,binding,*,require_nonce=True):
        record=self.show(intent)
        if record is None:raise ValueError('launch_intent_unknown')
        scope=binding.get('scope') or {}
        destination=record['intended_attachment']
        evidence=binding.get('evidence')
        store_evidence=evidence=='client_identity_and_native_store'
        if (binding.get('state')!='confirmed' or evidence not in (
                'client_identity_and_native_metadata','client_identity_and_native_store')
                or scope.get('home')!=record['home']
                or (not store_evidence and not _endpoint_equal(scope.get('endpoint'),record['endpoint']))
                or scope.get('server')!=destination['server']):
            return record
        location=binding.get('location') or {}
        if record.get('pane_id') and location.get('pane_id')!=record['pane_id']:return record
        if record.get('window_id') and location.get('window_id')!=record['window_id']:return record
        if require_nonce and not owned_client(binding,intent):return record
        expected=record.get('requested_conversation_id') or record.get('created_conversation_id')
        if expected and binding.get('conversation_id')!=expected:return record
        return self.advance(intent,'confirmed',window_id=location.get('window_id'),pane_id=location.get('pane_id'),
            attachment_key=binding['attachment_key'],confirmed_conversation_id=binding['conversation_id'],
            process=deepcopy(binding['process']),confirmation_source='native_store' if store_evidence else 'native_metadata')

    def show(self,intent):
        if not self.directory.exists():return None
        with locked(self.directory):return deepcopy(self._load(intent))

    def list(self,*,home=None):
        if not self.directory.exists():return []
        with locked(self.directory):
            rows=[self._load(intent) for intent in self._index()['entries']]
        return deepcopy([r for r in rows if r is not None and (home is None or r['home']==home)])

    def history(self,intent,*,limit=100):
        if type(limit) is not int or not 1<=limit<=1000:raise ValueError('launch_history_limit')
        record=self.show(intent)
        if not record:return []
        stop=max(0,record['sequence']-limit)
        return [read(self.directory/'events'/(_digest(intent)+'-%06d.json'%sequence))
                for sequence in range(record['sequence'],stop,-1)]


def annotate_bindings(root,result,*,home=None):
    """Enrich scoped observations with launch provenance; never alter bindings."""
    result=deepcopy(result)
    rows=result.get('bindings',[])
    if result.get('binding'):rows=[result['binding']]
    if 'events' in result:rows=result['events']
    homes={r['scope']['home'] for r in rows if r.get('scope')}
    if home is not None:homes={home}
    if not homes:
        source=result.get('sources',{}).get('app_server',{}).get('home')
        if source:homes={source}
    journal=LaunchJournal(root)
    intents=[r for selected in homes for r in journal.list(home=selected)]
    private=[r for r in intents if r['intended_attachment'].get('backend')=='private']
    private_rows=observe_private(root,private) if private and result.get('sources') else []
    if 'bindings' in result:
        replacements={row['attachment_key']:row for row in private_rows}
        result['bindings']=[replacements.pop(row['attachment_key'],row) for row in result['bindings']]
        result['bindings'].extend(replacements.values())
        rows=result['bindings']
    elif result.get('binding'):
        fresh=next((row for row in private_rows if row['attachment_key']==result['binding']['attachment_key']),None)
        if fresh:result['binding']=fresh
        rows=[result['binding']]
    if result.get('live_verified') or private_rows:
        for intent in intents:
            if intent['status']!='pending':continue
            for binding in rows:
                if owned_client(binding,intent['intent']):journal.confirm(intent['intent'],binding)
        intents=[r for selected in homes for r in journal.list(home=selected)]
    result['launch_intents']=[{k:deepcopy(r.get(k)) for k in ('intent','home','status','phase','requested_conversation_id',
        'created_conversation_id','confirmed_conversation_id','intended_attachment','window_id','pane_id','attachment_key','process','reason','confirmation_source')}
        for r in intents]
    for binding in rows:
        binding['launch_provenance']=[deepcopy(r) for r in result['launch_intents']
            if r.get('attachment_key')==binding.get('attachment_key') or (not r.get('attachment_key')
                and owned_client(binding,r['intent']) and r.get('pane_id')==binding.get('location',{}).get('pane_id')
                and r.get('window_id')==binding.get('location',{}).get('window_id')
                and r['home']==binding.get('scope',{}).get('home'))]
    return result



def _store_scope(home,server):
    metadata=Path(server).lstat()
    if not stat.S_ISSOCK(metadata.st_mode) or metadata.st_uid!=os.geteuid():
        raise ValueError('private_launch_terminal_unqualified')
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as peer:
        peer.settimeout(2);peer.connect(server)
        pid,uid,_=struct.unpack('3i',peer.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
    birth=process_identity(pid)
    if uid!=os.geteuid() or not birth:raise ValueError('private_launch_terminal_generation_unavailable')
    from .restore_history import digest
    generation=digest([[metadata.st_dev,metadata.st_ino],str(pid),birth])
    return dict(host=socket.gethostname(),environment=os.environ.get('WSL_DISTRO_NAME') or os.name,
                home=home,endpoint='native-store://'+home,server=server,server_generation=generation)


def observe_private(root,intents):
    """Observe only nonce-owned private launches using the shared catalog/model."""
    from .session_catalog import recent
    from .session_bindings import BindingHistory, title_identity
    from .sessions import build_snapshot,tmux_inventory
    grouped={}
    for record in intents:
        if not record.get('pane_id') or not record.get('window_id'):continue
        grouped.setdefault((record['home'],record['intended_attachment']['server']),[]).append(record)
    results=[]
    for (home,server),records in grouped.items():
        try:
            panes=tmux_inventory(server,3)
            selected=[];threads={};cache={};complete=True
            for record in records:
                matching=[p for p in panes if p['pane_id']==record['pane_id'] and p['window_id']==record['window_id']]
                for pane in matching:
                    # run_build invokes pinned /proc/self/fd/N bytes; its comm
                    # need not be the literal 'codex'. Reuse the launch owner's
                    # qualified foreground PID, never an arbitrary descendant.
                    if pane.get('client_pid') is None and record.get('process'):
                        expected=record['process'];pid=expected.get('pid')
                        try:
                            birth=process_identity(pid)
                            executable=record['intended_attachment'].get('client_executable')
                            if (birth and str(birth['start_time_ticks'])==str(expected.get('start_ticks'))
                                    and executable and (Path('/proc')/str(pid)/'exe').samefile(executable)
                                    and os.readlink(Path('/proc')/str(pid)/'fd/0')==pane['pane_tty']):
                                pane=dict(pane,client_pid=pid,client_start_time_ticks=expected['start_ticks'])
                        except OSError:pass
                    sample=dict(process=dict(pid=pane.get('client_pid'),start_ticks=pane.get('client_start_time_ticks')),scope=dict(home=home))
                    if not owned_client(sample,record['intent']):continue
                    cwd=pane['pane_current_path']
                    if cwd not in cache:cache[cwd]=recent(home,cwd=cwd,limit=500)
                    catalog=cache[cwd]
                    if catalog.get('next_cursor'):
                        tokens=title_identity(pane.get('pane_title_raw',pane['pane_title']))
                        if len(tokens)!=1:complete=False;selected.append(pane);continue
                        token=tokens[0].removesuffix('...')
                        key=(cwd,token)
                        if key not in cache:cache[key]=recent(home,cwd=cwd,query=token,limit=500)
                        catalog=cache[key]
                    if not catalog['complete'] or catalog.get('next_cursor'):complete=False
                    for thread in catalog['sessions']:
                        threads[thread['id']]=dict(id=thread['id'],name=thread['name'],cwd=thread['cwd'])
                    selected.append(pane)
            source=dict(availability='available' if complete else 'unavailable',home=home)
            snapshot=build_snapshot(list(threads.values()),selected,dict(native_store=source,tmux=dict(availability='available')))
            scope=_store_scope(home,server)
            observed=BindingHistory(root).observe(snapshot,scope=scope)['bindings']
            results.extend(observed)
        except (OSError,ValueError,WakeError):
            # A disconnected private terminal is not a new launch or proof of
            # another conversation; retain the last qualified observation.
            continue
    return results
