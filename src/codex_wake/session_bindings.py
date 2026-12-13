"""Scoped client-emitted identity and append-only terminal attachment observations.

Display identity corroborated with native metadata is not a daemon attestation.
Legacy name/CWD matches remain inferred and never enter confirmed history.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re

from .shortcut_store import locked, read, write

_ID = r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}'
_PREFIX = r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{5}\.\.\.'
_TOKEN = re.compile(r'(?:' + _ID + '|' + _PREFIX + r')\Z')


def title_identity(title):
    """Return stock ID items, accepting exact delimiter-separated items only."""
    if not isinstance(title, str) or len(title) > 4096:
        return []
    return sorted({part for part in re.split(r'\s+[|·]\s+', title) if _TOKEN.fullmatch(part)})


def identity_match(rows, pane):
    """Resolve client output within one daemon's metadata; never guess a prefix."""
    tokens = title_identity(pane.get('pane_title_raw', pane.get('pane_title')))
    if not tokens:
        return None
    if len(tokens) != 1:
        return [], 'identity_output_conflict'
    token = tokens[0]
    prefix = token[:-3] if token.endswith('...') else None
    candidates = [row for row in rows if isinstance(row.get('thread_id'), str)
                  and (row['thread_id'].startswith(prefix) if prefix else row['thread_id'] == token)]
    if len(candidates) != 1:
        return candidates, 'identity_prefix_ambiguous' if candidates else 'identity_not_loaded'
    full_status = pane.get('status_conversation_id')
    if full_status is not None and full_status != candidates[0]['thread_id']:
        return [], 'identity_output_conflict'
    if candidates[0].get('cwd') != pane.get('pane_current_path'):
        return [], 'identity_project_conflict'
    return candidates, None


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _attachment_key(scope, pane):
    return _digest(dict(scope=scope, window_id=pane['window_id'], pane_id=pane['pane_id']))


class BindingHistory:
    """Persist observations, exposing immutable transition history and latest facts."""
    def __init__(self, root):
        self.directory = Path(root).absolute() / 'tab-bindings'

    def _event_path(self, sequence):
        name = '%020d.json' % sequence
        legacy = self.directory / 'events' / name
        if sequence <= 10000 or legacy.exists():
            return legacy
        # Bound each directory without imposing a lifetime observation limit.
        # Existing events and their sequence links are never moved or rewritten.
        return self.directory / 'events' / ('segment-%08d' % ((sequence - 1) // 10000)) / name

    def _state(self):
        path = self.directory / 'current.json'
        state = read(path) if path.exists() else dict(schema_version=1, next_sequence=1, latest={})
        if state.get('schema_version') != 1 or not isinstance(state.get('latest'), dict):
            raise ValueError('binding_history_invalid')
        # Recover a durable event whose pointer publication was interrupted.
        while (path := self._event_path(state['next_sequence'])).exists():
            event = read(path)
            if event.get('sequence') != state['next_sequence'] or not isinstance(event.get('attachment_key'), str):
                raise ValueError('binding_history_invalid')
            state['latest'][event['attachment_key']] = event
            state['next_sequence'] += 1
        return state

    def observe(self, snapshot, *, scope):
        """Record only exact live identity; missing sources invalidate live certainty."""
        if (not isinstance(scope, dict) or not all(isinstance(scope.get(k), str) and scope[k]
                for k in ('host', 'environment', 'home', 'endpoint', 'server', 'server_generation'))):
            raise ValueError('binding_scope_incomplete')
        sources=snapshot.get('sources', {})
        metadata=sources.get('app_server') if 'app_server' in sources else sources.get('native_store', {})
        if metadata.get('home') != scope['home']:
            raise ValueError('binding_home_changed')
        evidence=('client_identity_and_native_metadata' if 'app_server' in sources
                  else 'client_identity_and_native_store')
        complete = snapshot.get('complete') is True
        observations = []
        for row in snapshot.get('sessions', []):
            for pane in row.get('attachments', []):
                key = _attachment_key(scope, pane)
                exact = (complete and metadata.get('availability') == 'available'
                         and row.get('binding_status') == 'identity_matched'
                         and pane.get('client_pid') is not None and pane.get('client_start_time_ticks') is not None)
                record = dict(attachment_key=key, scope=deepcopy(scope),
                    location={k:pane.get(k) for k in ('session_id', 'session_name', 'window_id', 'window_index',
                              'window_name', 'pane_id', 'pane_index', 'pane_tty')},
                    process=dict(pid=pane.get('client_pid'), start_ticks=pane.get('client_start_time_ticks')),
                    conversation_id=row.get('thread_id') if exact else None,
                    forked_from_id=row.get('forked_from_id') if exact else None,
                    launch_conversation_id=pane.get('launch_conversation_id'),
                    status_conversation_id=pane.get('status_conversation_id'),
                    state='confirmed' if exact else 'unknown',
                    evidence=evidence if exact else 'inferred' if row.get('thread_id') else 'unavailable',
                    reason=None if exact else row.get('binding_reason') or 'exact_identity_unavailable')
                observations.append(record)
        with locked(self.directory):
            state = self._state()
            seen = set()
            for record in observations:
                key = record['attachment_key']
                if key in seen:
                    raise ValueError('binding_attachment_ambiguous')
                seen.add(key)
                self._append(state, record)
            # A complete terminal observation proves that prior clients are gone.
            # An incomplete observation only withdraws live certainty.
            for key, previous in list(state['latest'].items()):
                if previous['scope'] != scope or key in seen or previous['state'] != 'confirmed':
                    continue
                record = {k:deepcopy(v) for k,v in previous.items() if k not in ('sequence', 'previous_sequence')}
                record.update(state='historical', reason='client_not_observed' if complete else 'source_unavailable')
                self._append(state, record)
            write(self.directory / 'current.json', state, compact=True)
        return self.list(scope=scope)

    def _append(self, state, record):
        previous = state['latest'].get(record['attachment_key'])
        record = dict(record)
        last_process = (previous or {}).get('last_confirmed_process')
        new_process = previous is not None and last_process is not None and last_process != record['process']
        if record['state'] == 'confirmed' and new_process:
            same_pending = previous['process'] == record['process']
            initial = previous.get('startup_candidate_conversation_id') if same_pending else None
            identifier = record['conversation_id']
            corroborated = (identifier == record.get('launch_conversation_id')
                            or identifier == record.get('status_conversation_id'))
            if not corroborated and not (initial and initial != identifier):
                record.update(state='unknown', conversation_id=None,
                              evidence='unavailable', reason='client_identity_not_refreshed',
                              startup_candidate_conversation_id=initial or identifier)
        if record['state'] == 'confirmed':
            continuity = ('initial_identity_observation' if last_process is None else
                          'observed_identity_transition' if record['conversation_id'] != (previous or {}).get('last_confirmed_conversation_id') else
                          (previous or {}).get('continuity', 'same_client'))
            record.update(last_confirmed_conversation_id=record['conversation_id'],
                          last_confirmed_process=record['process'],last_confirmed_sequence=(previous or {}).get('last_confirmed_sequence'), continuity=continuity)
        else:
            record.update(last_confirmed_conversation_id=(previous or {}).get('last_confirmed_conversation_id'),
                          last_confirmed_process=last_process,last_confirmed_sequence=(previous or {}).get('last_confirmed_sequence'), continuity='unverified')
        content = {k:v for k,v in (previous or {}).items() if k not in ('sequence', 'previous_sequence')}
        if content == record:
            return
        if record['state']=='confirmed':record['last_confirmed_sequence']=state['next_sequence']
        event = dict(record, sequence=state['next_sequence'], previous_sequence=previous.get('sequence') if previous else None)
        write(self._event_path(event['sequence']), event, compact=True)
        state['latest'][event['attachment_key']] = event
        state['next_sequence'] += 1

    def list(self, *, scope=None):
        if not self.directory.exists():
            return dict(schema_version=1, bindings=[])
        with locked(self.directory):
            rows = list(self._state()['latest'].values())
        return dict(schema_version=1, bindings=deepcopy(sorted(
            (row for row in rows if scope is None or row['scope'] == scope), key=lambda row:row['attachment_key'])))

    def show(self, attachment_key):
        rows = [r for r in self.list()['bindings'] if r['attachment_key'] == attachment_key]
        return dict(schema_version=1, binding=rows[0] if rows else None,
                    status='found' if rows else 'not_found')

    def history(self, attachment_key, *, limit=100):
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError('binding_history_limit')
        if not self.directory.exists():
            return dict(schema_version=1, events=[])
        with locked(self.directory):
            state = self._state()
            event = state['latest'].get(attachment_key)
            rows = []
            while event and len(rows) < limit:
                rows.append(event)
                previous = event.get('previous_sequence')
                event = read(self._event_path(previous)) if previous else None
        return dict(schema_version=1, events=deepcopy(rows), truncated=bool(event))
