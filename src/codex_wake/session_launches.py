"""Durable launch provenance, separate from observed terminal binding authority.

A pending launch does not change a confirmed binding. Only an exact observed
client carrying this launch's nonce can confirm the launch association.
"""
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
from uuid import uuid4, UUID

from .process import process_identity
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
        return (len(raw)<=262144 and ('CODEX_WAKE_LAUNCH_INTENT='+intent).encode() in raw.split(b'\0')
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
            'confirmed_conversation_id','process','reason')}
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
        allowed={'created_conversation_id','window_id','pane_id','attachment_key','confirmed_conversation_id','process','reason'}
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
        if (binding.get('state')!='confirmed' or binding.get('evidence')!='client_identity_and_native_metadata'
                or scope.get('home')!=record['home'] or not _endpoint_equal(scope.get('endpoint'),record['endpoint'])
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
            process=deepcopy(binding['process']))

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
    if result.get('live_verified'):
        for intent in intents:
            if intent['status']!='pending':continue
            for binding in rows:
                if owned_client(binding,intent['intent']):journal.confirm(intent['intent'],binding)
        intents=[r for selected in homes for r in journal.list(home=selected)]
    result['launch_intents']=[{k:deepcopy(r.get(k)) for k in ('intent','home','status','phase','requested_conversation_id',
        'created_conversation_id','confirmed_conversation_id','intended_attachment','window_id','pane_id','attachment_key','process','reason')}
        for r in intents]
    for binding in rows:
        binding['launch_provenance']=[deepcopy(r) for r in result['launch_intents']
            if r.get('attachment_key')==binding.get('attachment_key') or (not r.get('attachment_key')
                and owned_client(binding,r['intent']) and r.get('pane_id')==binding.get('location',{}).get('pane_id')
                and r.get('window_id')==binding.get('location',{}).get('window_id')
                and r['home']==binding.get('scope',{}).get('home'))]
    return result
