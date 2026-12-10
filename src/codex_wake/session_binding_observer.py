"""Persist exact identities already reconciled by the retained metadata owner.

No transport, transcript reader, or history discovery is created here. Native
notifications are invalidations; only a complete current terminal/native snapshot
can confirm an attachment. Restart/source loss withdraws current certainty while
keeping the last confirmed identity and immutable transitions.
"""
from .session_bindings import BindingHistory
from .session_binding_cli import _scope


class BindingObserver:
    def __init__(self, root, *, servers=(), deferred=False):
        self.store = BindingHistory(root)
        self.scopes = {}
        self.fingerprints = {}
        self.unavailable_scopes = 0
        self.deferred = deferred
        self.snapshots = {}
        self.pending = set()
        selected = set(servers)
        for record in self.store.list()['bindings']:
            scope = record['scope']
            if scope['server'] in selected:
                self.scopes[self._key(scope)] = scope
        for endpoint in {scope['endpoint'] for scope in self.scopes.values()}:
            self.unavailable(endpoint)

    @staticmethod
    def _key(scope):
        return tuple(sorted(scope.items()))

    def observe(self, snapshot, server, *, session_ids=()):
        try:
            scope = _scope(snapshot, None, server)
        except (OSError, ValueError, KeyError, TypeError):
            self.unavailable_scopes += 1
            return
        key = self._key(scope)
        self.scopes[key] = scope
        if self.deferred:
            self.snapshots.setdefault(key, {})[tuple(sorted(session_ids))] = snapshot
            self.pending.add(key)
            return
        self._publish(snapshot, scope)

    def flush(self, *, complete=True):
        for key in self.pending:
            values = list(self.snapshots[key].values())
            rows = {}
            for value in values:
                for row in value['sessions']:
                    identifier = row.get('thread_id')
                    # Unbound pane rows have independent logical identities.
                    token = ((identifier, row.get('binding_status'), row.get('binding_reason')) if identifier else
                             tuple(p['pane_id'] for p in row.get('attachments', [])))
                    if token not in rows:
                        from copy import deepcopy
                        rows[token] = deepcopy(row)
                    else:
                        existing = {p['pane_id'] for p in rows[token]['attachments']}
                        rows[token]['attachments'].extend(p for p in row['attachments'] if p['pane_id'] not in existing)
            snapshot = dict(values[0], sessions=list(rows.values()),
                            complete=complete and all(v['complete'] for v in values))
            self._publish(snapshot, self.scopes[key])
        self.pending.clear()

    def _publish(self, snapshot, scope):
        key = self._key(scope)
        # BindingHistory itself deduplicates transitions. Avoid even its durable
        # pointer write for unchanged metadata snapshots (timestamps excluded).
        fingerprint = (snapshot.get('complete'), snapshot.get('sessions'))
        if self.fingerprints.get(key) == fingerprint:
            return
        from copy import deepcopy
        self.store.observe(snapshot, scope=scope)
        self.fingerprints[key] = deepcopy(fingerprint)

    def reset(self):
        """Withdraw source certainty when the host replaces its transport owners."""
        for endpoint in {scope['endpoint'] for scope in self.scopes.values()}:
            self.unavailable(endpoint)
        self.snapshots.clear()
        self.pending.clear()

    def terminal_unavailable(self, server):
        for endpoint in {scope['endpoint'] for scope in self.scopes.values() if scope['server'] == server}:
            self.unavailable(endpoint)

    def unavailable(self, endpoint):
        for key, scope in self.scopes.items():
            if scope['endpoint'] != endpoint:
                continue
            if self.fingerprints.get(key) is False:
                continue
            self.store.observe(dict(complete=False, sessions=[], sources=dict(
                app_server=dict(home=scope['home'], availability='unavailable'))), scope=scope)
            self.fingerprints[key] = False
            self.snapshots.pop(key, None)
            self.pending.discard(key)
