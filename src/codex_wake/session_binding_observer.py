"""Persist exact identities already reconciled by the retained metadata owner.

No transport, transcript reader, or history discovery is created here. Native
notifications are invalidations; only a complete current terminal/native snapshot
can confirm an attachment. Restart/source loss withdraws current certainty while
keeping the last confirmed identity and immutable transitions.
"""
from .session_bindings import BindingHistory
from .session_binding_cli import _scope


class BindingObserver:
    def __init__(self, root, *, servers=()):
        self.store = BindingHistory(root)
        self.scopes = {}
        self.fingerprints = {}
        self.unavailable_scopes = 0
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

    def observe(self, snapshot, server):
        try:
            scope = _scope(snapshot, None, server)
        except (OSError, ValueError, KeyError, TypeError):
            self.unavailable_scopes += 1
            return
        key = self._key(scope)
        self.scopes[key] = scope
        # BindingHistory itself deduplicates transitions. Avoid even its durable
        # pointer write for unchanged metadata snapshots (timestamps excluded).
        fingerprint = (snapshot.get('complete'), snapshot.get('sessions'))
        if self.fingerprints.get(key) == fingerprint:
            return
        from copy import deepcopy
        self.store.observe(snapshot, scope=scope)
        self.fingerprints[key] = deepcopy(fingerprint)

    def unavailable(self, endpoint):
        for key, scope in self.scopes.items():
            if scope['endpoint'] != endpoint:
                continue
            if self.fingerprints.get(key) is False:
                continue
            self.store.observe(dict(complete=False, sessions=[], sources=dict(
                app_server=dict(home=scope['home'], availability='unavailable'))), scope=scope)
            self.fingerprints[key] = False
