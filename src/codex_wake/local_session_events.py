"""Detached native turn collector and bounded response custody in the operation journal.

Only the admitted dispatcher starts this collector. Reopening output never starts
or repeats a prompt. Socket loss leaves an explicit history gap, never replay.
"""
import argparse
from contextlib import ExitStack, contextmanager
import fcntl
import json
import os
import select
import sqlite3
from pathlib import Path
import socket
import stat
import struct
import subprocess
import sys
import time
import threading

from websockets.sync.client import unix_connect
from .controller_runtime import ControllerRuntime, encoded
from .managed_inventory import InventoryError
from .process import process_identity
from . import measurements

MAX_EVENTS=2048
MAX_BYTES=2*1024*1024
MAX_EVENT_BYTES=16384
MAX_SECONDS=3600
MODES=('stream','transcript','final','silent')


def _metadata_time():
    try:return measurements.utc_time()
    except measurements.TimeUnavailable:return None


class TurnEvents:
    def __init__(self,root):
        self.runtime=ControllerRuntime(root)
        with self.runtime.connect() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS native_turn_events
                (operation_id TEXT, sequence INTEGER, payload TEXT, size INTEGER,
                 PRIMARY KEY(operation_id,sequence));
                CREATE TABLE IF NOT EXISTS native_turn_collectors
                (operation_id TEXT PRIMARY KEY, state TEXT);''')

    def _saved_state(self,identifier):
        with self.runtime.connect() as db:
            row=db.execute('SELECT state FROM native_turn_collectors WHERE operation_id=?',(identifier,)).fetchone()
        return json.loads(row[0]) if row else dict(status='unavailable',reason='native_event_history_unavailable',sequence=0,truncated=False)

    def collector_lock(self,identifier):
        return self.runtime.path.parent/(identifier+'.collector.lock')

    def state(self,identifier):
        state=self._saved_state(identifier)
        if state['status'] not in ('connecting','collecting'):
            return state
        try:
            # Only the exact operation's collector holds this lock for its
            # lifetime. A PID or a previously saved status cannot prove custody.
            with self.collector_lock(identifier).open('r') as lock:
                fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
                state=self._saved_state(identifier)
        except BlockingIOError:
            return state
        except FileNotFoundError:
            pass
        if state['status'] in ('connecting','collecting'):
            return dict(state,status='uncertain',reason='collector_ownership_lost')
        return state

    def publish_scope(self,record,row,connection,turn_id):
        from .native_protocol import _protective_scope
        with self.runtime.connect() as db:
            original=db.execute('SELECT fingerprint,record FROM operations WHERE id=?',(record['operation_id'],)).fetchone()
        current=json.loads(original[1])
        if (current['operation']!='sessions.prompt' or current['target']!=record['target']
                or current['payload_sha256']!=record['payload_sha256']):raise InventoryError('stale_target','original admission changed')
        scope=_protective_scope(connection,row,record,original[0],turn_id)
        with self.runtime.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            saved=db.execute('SELECT state FROM native_turn_collectors WHERE operation_id=?',(record['operation_id'],)).fetchone()
            state=json.loads(saved[0]) if saved else dict(sequence=0,truncated=False)
            prior=state.get('protective_scope')
            if prior:
                if any(prior.get(k)!=scope.get(k) for k in ('operation_id','admission_fingerprint','target_sha256','turn_id')):
                    raise InventoryError('stale_target','qualified protective ownership changed')
                return
            state['protective_scope']=scope
            state['protective_scope_status']='qualified'
            db.execute('INSERT OR REPLACE INTO native_turn_collectors VALUES(?,?)',(record['operation_id'],encoded(state)))

    def update(self,identifier,**values):
        stamp=_metadata_time()
        with self.runtime.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT state FROM native_turn_collectors WHERE operation_id=?',(identifier,)).fetchone()
            state=json.loads(row[0]) if row else dict(sequence=0,truncated=False,created_at=stamp)
            state.update(values,updated_at=stamp)
            state['metadata_clock_status']='qualified' if state['updated_at'] is not None else 'unavailable'
            db.execute('INSERT OR REPLACE INTO native_turn_collectors VALUES(?,?)',(identifier,encoded(state)))

    def _authorize_submission(self,db,identifier):
        record=json.loads(db.execute('SELECT record FROM operations WHERE id=?',(identifier,)).fetchone()[0])
        principal=record['principal']
        revoked=db.execute('SELECT 1 FROM revoked_grants WHERE issuer=? AND resource=? AND grant_id=?',
            (principal['issuer'],principal['resource'],principal['grant_id'])).fetchone()
        if record['phase']=='terminal' or record['cancellation']!='not_requested' or revoked:
            raise InventoryError('cancelled_before_submission','original operation was cancelled before native submission')

    def begin_submission(self,identifier):
        # Commit correlation before any possible send, including a crash in send.
        with self.runtime.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self._authorize_submission(db,identifier)
            state=json.loads(db.execute('SELECT state FROM native_turn_collectors WHERE operation_id=?',
                (identifier,)).fetchone()[0])
            state['native_client_id']=identifier
            db.execute('UPDATE native_turn_collectors SET state=? WHERE operation_id=?',(encoded(state),identifier))

    @contextmanager
    def submission(self,identifier,remaining):
        with self.runtime.connect() as db:
            db.execute('PRAGMA busy_timeout=0')
            while True:
                # Renew the qualified deadline outside write custody after
                # contention. Only local lock acquisition can be repeated.
                budget=remaining()
                try:
                    db.execute('BEGIN IMMEDIATE')
                except sqlite3.OperationalError as error:
                    if (error.sqlite_errorcode & 0xff) not in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED):
                        raise
                    time.sleep(min(.025,budget))
                    continue
                break
            self._authorize_submission(db,identifier)
            yield budget

    def append(self,identifier,kind,params):
        raw=encoded(params);cut=len(raw.encode())>MAX_EVENT_BYTES
        # An oversized event remains explicit and sequenced, never malformed JSON.
        if cut:params=dict(omitted=True,original_bytes=len(raw.encode()),reason='event_size_limit')
        stamp=_metadata_time()
        with self.runtime.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT state FROM native_turn_collectors WHERE operation_id=?',(identifier,)).fetchone()
            state=json.loads(row[0]);sequence=state['sequence']+1
            value=encoded(dict(sequence=sequence,kind=kind,params=params,truncated=cut,provenance='native_protocol_notification'))
            db.execute('INSERT INTO native_turn_events VALUES(?,?,?,?)',(identifier,sequence,value,len(value.encode())))
            count,total=db.execute('SELECT COUNT(*),COALESCE(SUM(size),0) FROM native_turn_events WHERE operation_id=?',(identifier,)).fetchone()
            while count>MAX_EVENTS or total>MAX_BYTES:
                first=db.execute('SELECT sequence,size FROM native_turn_events WHERE operation_id=? ORDER BY sequence LIMIT 1',(identifier,)).fetchone()
                db.execute('DELETE FROM native_turn_events WHERE operation_id=? AND sequence=?',(identifier,first[0]))
                count-=1;total-=first[1];state['truncated']=True
            state.update(sequence=sequence,updated_at=stamp,truncated=state['truncated'] or cut)
            state['metadata_clock_status']='qualified' if state['updated_at'] is not None else 'unavailable'
            db.execute('UPDATE native_turn_collectors SET state=? WHERE operation_id=?',(encoded(state),identifier))

    def read(self,identifier,cursor=0,limit=100):
        if type(cursor) is not int or cursor<0 or type(limit) is not int or not 1<=limit<=100:
            raise InventoryError('invalid_argument','nonnegative cursor and limit1..100 required')
        with self.runtime.connect() as db:
            state_row=db.execute('SELECT state FROM native_turn_collectors WHERE operation_id=?',(identifier,)).fetchone()
            state=json.loads(state_row[0]) if state_row else self.state(identifier)
            if cursor>state['sequence']:raise InventoryError('invalid_cursor','cursor is beyond retained native event history')
            first=db.execute('SELECT MIN(sequence) FROM native_turn_events WHERE operation_id=?',(identifier,)).fetchone()[0]
            rows=db.execute('SELECT payload FROM native_turn_events WHERE operation_id=? AND sequence>? ORDER BY sequence LIMIT ?',(identifier,cursor,limit)).fetchall()
        custody=self.state(identifier) if state['status'] in ('connecting','collecting') else state
        events=[json.loads(row[0]) for row in rows]
        return dict(events=events,next_cursor=events[-1]['sequence'] if events else cursor,latest_cursor=state['sequence'],
            retention=dict(max_events=MAX_EVENTS,max_bytes=MAX_BYTES,max_event_bytes=MAX_EVENT_BYTES,max_collector_seconds=MAX_SECONDS,
                expires_automatically=False,earliest_cursor=(first-1) if first else 0,
                truncated=state.get('truncated',False),cursor_gap=first is not None and cursor<first-1,
                history_complete=state.get('status')=='completed' and not state.get('truncated') and not state.get('unsupported_event_kinds'),
                excluded_item_types=['reasoning','userMessage'],unsupported_event_kinds=state.get('unsupported_event_kinds',[]),
                status=custody['status'],reason=custody.get('reason')))


def launch(root,identifier):
    deadline=measurements.deadline(10)
    store=TurnEvents(root)
    if deadline.expired():raise InventoryError('collector_deadline','collector launch deadline')
    # Dispatcher is called once by ControllerRuntime. This is never called by a retry/result.
    process=subprocess.Popen([sys.executable,'-m','codex_wake.local_session_events','--root',str(Path(root).resolve()),'--operation',identifier],
        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
        close_fds=True,start_new_session=True)
    threading.Thread(target=process.wait,daemon=True).start()
    while deadline.remaining()>0:
        record=store.runtime._load(identifier)
        if isinstance(record.get('result'),dict) and record['result'].get('turn_id'):
            if deadline.remaining()<=0:break
            return record['result']
        if store.state(identifier)['status'] in ('uncertain','failed'):raise InventoryError('uncertain_effect','collector could not qualify native acknowledgement; retrieve original operation')
        if process.poll() is not None:raise InventoryError('uncertain_effect','collector exited before acknowledgement; retrieve original operation')
        time.sleep(.01)
    raise InventoryError('uncertain_effect','collector acknowledgement deadline; original operation retained')


@contextmanager
def _send_fuse(sock,budget):
    """Abort blocking socket I/O. The qualified caller deadline owns admission."""
    from .host_counter import _TransportFuse
    with _TransportFuse(min(1,budget)) as fuse:
        stopped_r,stopped_w=os.pipe()
        try:
            poller=select.poll()
            poller.register(fuse.fd,select.POLLIN)
            poller.register(stopped_r,select.POLLIN)

            def abort():
                stopped=False
                try:
                    stopped=any(fd==stopped_r and event&select.POLLIN for fd,event in poller.poll())
                finally:
                    if not stopped:
                        try:sock.shutdown(socket.SHUT_RDWR)
                        except OSError:pass

            watcher=threading.Thread(target=abort,daemon=True)
            watcher.start()
            try:
                yield
            finally:
                os.write(stopped_w,b'1')
                watcher.join()
        finally:
            os.close(stopped_r)
            os.close(stopped_w)


def collect(root,identifier):
    store=TurnEvents(root);runtime=store.runtime;record=runtime._load(identifier)
    lock_path=store.collector_lock(identifier)
    with lock_path.open('a') as lock:
        os.chmod(lock_path,0o600)
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return
        if store.state(identifier)['status']!='unavailable':return
        store.update(identifier,status='connecting',pid=os.getpid(),process=process_identity(os.getpid()))
        row=record['payload']['session'];target=row['target'];thread=row['thread_id'];turn_id=None;pending=[];final_items={};final_truncated=False;transmitted=False
        try:
            lifetime=measurements.deadline(MAX_SECONDS)
            preparation=measurements.deadline(10)
            def remaining(deadline):
                value=min(deadline.remaining(),lifetime.remaining())
                if value<=0:raise InventoryError('collector_deadline','collector qualified deadline; work was not cancelled')
                return value
            from .local_sessions import resolve
            resolve(root,'thread:'+thread,target,endpoint=row['endpoint'])
            path=Path(row['endpoint'][7:]);info=path.lstat()
            if not stat.S_ISSOCK(info.st_mode) or info.st_uid!=os.getuid():raise InventoryError('stale_target','owned existing native socket required')
            with unix_connect(str(path),open_timeout=remaining(preparation),close_timeout=.2,max_size=4*1024*1024,compression=None) as ws:
                remaining(preparation)
                pid,uid,_=struct.unpack('3i',ws.socket.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
                if uid!=os.getuid() or pid!=target['process']['pid']:raise InventoryError('stale_target','native peer changed')
                counter=0
                def call(method,params,*,submission=False):
                    nonlocal counter,transmitted
                    deadline=preparation
                    counter+=1;request_id=counter
                    frame=encoded(dict(id=request_id,method=method,params=params))
                    if submission:
                        with ExitStack() as transport:
                            with store.submission(identifier,lambda:remaining(deadline)) as budget:
                                transport.enter_context(_send_fuse(ws.socket,budget))
                                transmitted=True
                                ws.send(frame)
                    else:
                        remaining(deadline)
                        ws.send(frame)
                    remaining(deadline)
                    while True:
                        frame=json.loads(ws.recv(timeout=remaining(deadline)))
                        remaining(deadline)
                        if frame.get('id')==request_id:
                            if 'error' in frame:raise InventoryError('native_rejected','native request rejected: '+method)
                            return frame['result']
                        if len(pending)>=256:raise InventoryError('capacity','native pre-acknowledgement event bound reached')
                        pending.append(frame)
                metadata=call('initialize',dict(clientInfo=dict(name='codex_wake_turn_collector',version='1'),capabilities=dict(experimentalApi=True)))
                if metadata.get('codexHome')!=target['home']:raise InventoryError('stale_target','native account home changed')
                ws.send(encoded(dict(method='initialized')))
                remaining(preparation)
                current=call('thread/read',dict(threadId=thread,includeTurns=False))['thread']
                if current.get('id')!=thread or current.get('status',{}).get('type')!='idle':
                    raise InventoryError('session_busy','target is busy; no implicit queue or steer')
                # Native events are connection-scoped: rejoin ONLY the already
                # loaded idle conversation, with no configuration/history overrides.
                attached=call('thread/resume',dict(threadId=thread,excludeTurns=True))['thread']
                if attached.get('id')!=thread:raise InventoryError('stale_target','native event attachment changed conversation')
                after=call('thread/read',dict(threadId=thread,includeTurns=False))['thread']
                settings=('id','model','modelProvider','reasoningEffort','cwd','environments')
                if any(after.get(key)!=current.get(key) for key in settings):
                    raise InventoryError('stale_target','native event attachment changed session settings')
                remaining(preparation)
                store.begin_submission(identifier)
                turn=call('turn/start',dict(threadId=thread,clientUserMessageId=identifier,
                    input=[dict(type='text',text=record['payload']['prompt'])]),submission=True)['turn']
                turn_id=turn.get('id')
                if not isinstance(turn_id,str) or not turn_id:raise InventoryError('uncertain_effect','native turn acknowledgement missing')
                handle=dict(kind='native_turn',local_control=True,turn_id=turn_id,target=target)
                record.update(result=handle,execution='running',delivery='submitted',acceptance='harness_accepted',phase='waiting',reason=None)
                try:store.publish_scope(record,row,ws,turn_id)
                except (ValueError,OSError,KeyError,TypeError) as error:
                    if not store.state(identifier).get('protective_scope'):
                        store.update(identifier,protective_scope_status='unqualified',protective_scope_error=type(error).__name__)
                remaining(preparation)
                runtime._save(record);store.update(identifier,status='collecting',turn_id=turn_id)
                while True:
                    budget=remaining(lifetime)
                    frame=pending.pop(0) if pending else json.loads(ws.recv(timeout=budget))
                    remaining(lifetime)
                    method=frame.get('method');params=frame.get('params')
                    if not isinstance(method,str) or not isinstance(params,dict):continue
                    # Requests requiring an interaction are never blindly approved.
                    if 'id' in frame:
                        if params.get('threadId')==thread and params.get('turnId')==turn_id:
                            store.update(identifier,interaction_required=True,interaction=dict(id=frame['id'],method=method))
                        continue
                    if params.get('threadId')!=thread:continue
                    event_turn=params.get('turnId') or (params.get('turn') or {}).get('id')
                    if event_turn!=turn_id:continue
                    allowed=('turn/started','turn/completed','item/started','item/completed','item/agentMessage/delta','item/commandExecution/outputDelta','item/mcpToolCall/progress','turn/moderationMetadata','thread/tokenUsage/updated','error')
                    if method not in allowed:
                        if not method.startswith(('codex/event/','item/reasoning/')):
                            omitted=store.state(identifier).get('unsupported_event_kinds',[])
                            if method not in omitted:store.update(identifier,unsupported_event_kinds=(omitted+[method])[:16])
                        continue
                    item=params.get('item',{})
                    if item.get('type') in ('reasoning','userMessage') or item.get('phase')=='analysis':continue
                    clean={key:params[key] for key in ('threadId','turnId','itemId','delta','metadata','tokenUsage') if key in params}
                    if 'turn' in params:clean['turn']={key:params['turn'][key] for key in ('id','status','error') if key in params['turn']}
                    if 'item' in params:clean['item']={key:item[key] for key in ('id','type','phase','text','command','status','exitCode','tool','server','name','arguments','result','changes') if key in item}
                    if method=='error':clean['error']=params.get('error');clean['willRetry']=params.get('willRetry')
                    store.append(identifier,method,clean)
                    if method=='item/completed' and item.get('type')=='agentMessage' and item.get('phase') in (None,'final_answer'):
                        text=item.get('text','')
                        if isinstance(text,str):
                            raw=text.encode();final_items={item.get('id','final'):raw[:32768].decode(errors='replace')};final_truncated=len(raw)>32768
                    if method=='turn/completed':
                        status=params['turn'].get('status');execution={'completed':'completed','failed':'failed','interrupted':'cancelled'}.get(status)
                        if execution is None:raise InventoryError('native_event_schema','unrecognized native terminal status')
                        raw='\n'.join(final_items.values()).encode()
                        record=runtime._load(identifier)
                        record.update(phase='terminal',execution=execution,delivery='retained',acceptance='owner_observed',reason=None,
                            answer=dict(text=raw[:32768].decode(errors='replace'),truncated=final_truncated or len(raw)>32768,source='native_turn_events',turn_id=turn_id))
                        remaining(lifetime)
                        runtime._save(record);store.update(identifier,status='completed');return
        except Exception as error:
            record=runtime._load(identifier)
            reason='stable_time_unavailable' if isinstance(error,measurements.TimeUnavailable) else getattr(error,'code','native_event_connection_lost')
            if record['phase']!='terminal':
                execution='unknown' if transmitted else 'cancelled' if reason=='cancelled_before_submission' else 'failed'
                record.update(phase='uncertain' if transmitted else 'terminal',execution=execution,delivery='uncertain' if transmitted else 'not_submitted',reason=reason)
                runtime._save(record)
            # Publish collector failure only after the operation journal retains
            # definitive pre-submit refusal. The dispatcher may return as soon
            # as it sees this status; publishing first races its uncertain save.
            store.update(identifier,status='uncertain' if transmitted else 'failed',reason=reason)


if __name__=='__main__':
    parser=argparse.ArgumentParser(__doc__);parser.add_argument('--root',required=True);parser.add_argument('--operation',required=True)
    args=parser.parse_args();collect(args.root,args.operation)
