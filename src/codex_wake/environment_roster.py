"""Private recovery layouts derived from the shared monitor's observations."""
from copy import deepcopy
from pathlib import Path
import socket

from .restore_history import RecoveryHistory, digest as _digest, valid_id
from .shortcut_store import locked, read, write


def _pane(pane, evidence):
    traits = evidence.get('traits', {})
    binding = evidence.get('binding') or {}
    result = {'pane_id': pane.get('pane_id'), 'cwd': pane.get('pane_current_path')}
    for key in ('harness', 'build', 'remote_host', 'account'):
        trait = traits.get(key, {})
        if trait.get('status') == 'observed':
            result[key] = trait.get('value')
    if binding.get('fresh') and traits.get('session_presence', {}).get('status') == 'observed':
        result['binding'] = {k: binding[k] for k in
                             ('runtime', 'namespace', 'conversation_id', 'account', 'root', 'source')
                             if binding.get(k) is not None}
        native = binding.get('native_source') or {}
        result['binding'].update({k: native[k] for k in ('home', 'home_generation', 'endpoint', 'executable', 'build_sha256', 'model_provider') if native.get(k)})
    if evidence.get('direct_ssh'):
        result['direct_ssh'] = evidence['direct_ssh']
    return result


def project(resource):
    target = resource.get('target') or {}
    window = resource.get('window') or {}
    if (not target.get('workspace') or not window.get('window_id')
            or resource.get('monitor_unavailable')
            or resource.get('presentation_source', {}).get('available') is False):
        return None
    evidence = {p['pane_id']: p for p in resource.get('traits', {}).get('panes', [])}
    return dict(workspace=target['workspace'], session=resource.get('terminal_session') or
                resource.get('workspace_label') or target['workspace'],
                server=resource.get('terminal_server'), host=target.get('host'),
                environment=target.get('environment'), presentation=target.get('presentation'),
                title=window.get('name'), index=window.get('index'), window_id=window['window_id'],
                logical_id=window.get('logical_id'),
                **({'app_owner': window['app_owner']} if window.get('app_owner') else {}),
                panes=[_pane(p, evidence.get(p.get('pane_id'), {}))
                                                          for p in window.get('panes', [])])


def _saved_row(resource):
    row = project(resource)
    if row and resource.get('server_generation'):
        row['server_generation'] = resource['server_generation']
    return row


def _bindings(row):
    bindings = {(binding.get('runtime'), binding.get('namespace'), binding['conversation_id'])
                for pane in row['panes'] if (binding := pane.get('binding')) and binding.get('conversation_id')}
    for pane in row['panes']:
        remote = pane.get('direct_ssh') or {}
        conversation = remote.get('conversation') or {}
        nested = remote.get('nested')
        if nested:
            bindings.add(('ssh-mux', _digest(remote['scope']), nested['session'], nested['window']))
        if conversation.get('thread_id'):
            bindings.add(('ssh', _digest(remote.get('scope') or {}), conversation['thread_id']))
    owner = row.get('app_owner') or {}
    if owner.get('thread_id'):
        bindings.add((owner.get('application'), owner.get('bot_id'), owner['thread_id']))
    return bindings


class EnvironmentRoster:
    def __init__(self, root):
        self.directory = Path(root) / 'environment-roster'
        self._projection_rows = {}

    def _head(self):
        try:
            return read(self.directory / 'latest.json')
        except FileNotFoundError:
            return None

    def observe(self, snapshot, resources, *, trusted_revisions=False):
        """Share immutable tab records across states; publish the complete head last."""
        unavailable = {u.get('workspace') for u in snapshot.get('unavailable', [])}
        grouped, objects, retained = {}, {}, {}
        for resource in resources:
            revision = resource.get('window_projection_revision', resource.get('projection_revision')) if trusted_revisions else None
            cached = self._projection_rows.get(revision) if revision else None
            if cached is None:
                row = _saved_row(resource)
                if row is None:
                    continue
                cached = _digest(row), deepcopy(row) if revision else row
            key, row = cached
            if revision:
                retained[revision] = cached
            objects[key] = row
            grouped.setdefault(row['workspace'], []).append(key)
        self._projection_rows = retained
        rows = objects.values()
        if not objects:
            return
        with locked(self.directory):
            prior = self._head() or {}
            sessions = dict(prior.get('sessions', {}))
            for workspace, keys in grouped.items():
                if workspace not in unavailable and None not in unavailable:
                    sessions[workspace] = sorted(keys)
            # Discovery keys contain tmux session IDs. A rebuilt session can
            # acquire a different ID on the same socket. Keep its previous
            # workspace in history and remove the duplicate from the live head.
            if snapshot.get('status') == 'complete' and not unavailable:
                observed = {(row.get('server'), row['session']) for row in rows}
                missing = set(sessions) - set(snapshot.get('workspaces', ())) - grouped.keys()
                for workspace in missing:
                    old = read(self.directory / 'tabs' / (sessions[workspace][0] + '.json'))
                    if (old.get('server'), old['session']) in observed:
                        del sessions[workspace]
            if sessions == prior.get('sessions', {}) and 'candidates' in prior:
                return
            for key, row in objects.items():
                path = self.directory / 'tabs' / (key + '.json')
                if not path.exists():
                    write(path, row, compact=True)
            candidates = self._candidates(prior)
            live_bindings = {binding for row in rows for binding in _bindings(row)}
            histories = {}
            generations = dict(prior.get('generations', {}))
            for row in rows:
                server, generation = row.get('server'), row.get('server_generation')
                if not server or not generation or row['workspace'] in unavailable or None in unavailable:
                    continue
                if server in generations and generations[server] != generation:
                    history = RecoveryHistory(self.directory, server)
                    progress = history.read()
                    histories[server] = (history, progress)
                    if not candidates.get(server) or candidates[server] == progress['dismissed']:
                        candidates[server] = prior['id']
                generations[server] = generation
            for workspace in grouped:
                if sessions.get(workspace) == prior.get('sessions', {}).get(workspace):
                    continue
                new_generations = {objects[key].get('server_generation') for key in grouped[workspace]}
                for key in set(prior.get('sessions', {}).get(workspace, [])) - set(sessions.get(workspace, [])):
                    old = read(self.directory / 'tabs' / (key + '.json'))
                    server = old.get('server')
                    if not server:
                        continue
                    changed_server = (old.get('server_generation') and None not in new_generations
                                      and old['server_generation'] not in new_generations)
                    if not changed_server and not (_bindings(old) - live_bindings):
                        continue
                    if server not in histories:
                        history = RecoveryHistory(self.directory, server)
                        histories[server] = (history, history.read())
                    history, progress = histories[server]
                    if history.closed(progress, old):
                        continue
                    if not candidates.get(server) or candidates[server] == progress['dismissed']:
                        candidates[server] = prior['id']
                    break
            state = dict(id=_digest(sessions), sessions=sessions, observed_at=snapshot['observed_at'],
                         time_basis=snapshot.get('observed_at_time_basis', 'unqualified_display'))
            path = self.directory / 'states' / (state['id'] + '.json')
            if not path.exists():
                write(path, state, compact=True)
            write(self.directory / 'latest.json', dict(state, candidates=candidates, generations=generations), compact=True)

    def _candidates(self, head):
        if 'candidates' in head or not head:
            return dict(head.get('candidates', {}))
        # Old monitors saved complete layouts without server generations or
        # predecessor links. Recover a known layout only if its bindings fit
        # the shell slots and it is unambiguously the most complete candidate.
        # Guest display timestamps cannot establish which conversation won a tie.
        records = {}

        def layouts(state):
            servers = {}
            for keys in state.get('sessions', {}).values():
                for key in keys:
                    if key not in records:
                        records[key] = read(self.directory / 'tabs' / (key + '.json'))
                    tab = records[key]
                    slot = (tab['session'], tab['index'], tab['title'], tuple(p.get('cwd') for p in tab['panes']))
                    servers.setdefault(tab.get('server'), {})[slot] = frozenset(_bindings(tab))
            return servers

        current = layouts(head)
        if all(bound for slots in current.values() for bound in slots.values()):
            return {}
        choices = {}
        for path in (self.directory / 'states').glob('*.json'):
            if path.stem == head['id']:
                continue
            for server, previous in layouts(self.state(path.stem)).items():
                live = current.get(server, {})
                if not previous.keys() <= live.keys():
                    continue
                if any(live[slot] and live[slot] != bound for slot, bound in previous.items()):
                    continue
                missing = frozenset((slot, bound) for slot, bound in previous.items() if bound and not live[slot])
                if missing:
                    choices.setdefault(server, {})[path.stem] = missing
        result = {}
        for server, matches in choices.items():
            largest = max(matches, key=lambda identifier: len(matches[identifier]))
            if all(other < matches[largest] for identifier, other in matches.items() if identifier != largest):
                result[server] = largest
        return result

    def candidate(self, server):
        return self._candidates(self._head() or {}).get(server)

    def state(self, identifier):
        if not valid_id(identifier):
            raise ValueError('Select a complete saved state ID from --history.')
        try:
            return read(self.directory / 'states' / (identifier + '.json'))
        except FileNotFoundError:
            raise ValueError('Saved state does not exist.') from None

    def binding_history(self, tabs):
        """Read bounded immutable observations for these exact tab lineages."""
        def slot(tab):
            return (tab.get('server'), tab['session'], tab.get('server_generation'), tab.get('window_id'))
        wanted = {slot(tab) for tab in tabs if tab.get('server_generation') and tab.get('window_id')}
        if not wanted:
            return []
        result = []
        for count, path in enumerate(sorted((self.directory / 'tabs').glob('*.json'))):
            if count >= 10000:
                raise ValueError('Saved binding history exceeds bounded recovery capacity')
            row = read(path)
            if not isinstance(row, dict):
                raise ValueError('Saved binding record is not an object')
            if slot(row) in wanted:
                result.append(row)
        return result

    def history(self, server=None):
        states = []
        for path in (self.directory / 'states').glob('*.json'):
            state = self.state(path.stem)
            sessions = state['sessions']
            if server:
                sessions = {name: keys for name, keys in sessions.items() if keys and
                            read(self.directory / 'tabs' / (keys[0] + '.json')).get('server') == server}
            if sessions:
                states.append(dict(id=state['id'], observed_at=state['observed_at'],
                                   time_basis=state.get('time_basis'), sessions=len(sessions),
                                   tabs=sum(len(keys) for keys in sessions.values())))
        return sorted(states, key=lambda s: (s['observed_at'], s['id']), reverse=True)

    def inventory(self, snapshot=None, *, state=None):
        head = self.state(state) if state else self._head() or {}
        snapshot = snapshot or {}
        rows = [_saved_row(resource) for resource in snapshot.get('resources', [])]
        live = {_digest(row) for row in rows if row}
        revision = snapshot.get('roster_sibling_revision')
        if isinstance(revision, str) and len(revision) == 64 and all(c in '0123456789abcdef' for c in revision):
            try:
                live.update(read(self.directory / 'live' / (revision + '.json')))
            except FileNotFoundError:
                pass
        sessions = []
        nested_layouts = {}
        for workspace, keys in head.get('sessions', {}).items():
            tabs = []
            for key in keys:
                row = read(self.directory / 'tabs' / (key + '.json'))
                status = ('observed' if key in live and snapshot.get('freshness') == 'fresh' else 'last-known')
                tabs.append(dict(row, observation=status))
                for pane in row['panes']:
                    nested = (pane.get('direct_ssh') or {}).get('nested') or {}
                    ref = nested.get('layout')
                    if valid_id(ref) and ref not in nested_layouts:
                        try:
                            layout = read(self.directory.parent / 'direct-ssh' / 'layouts' / (ref + '.json'))
                        except FileNotFoundError:
                            continue
                        if _digest(layout) == ref:
                            nested_layouts[ref] = layout
            tabs.sort(key=lambda row: (row['index'], row['window_id']))
            known = snapshot.get('workspaces', [])
            absent = (snapshot.get('freshness') == 'fresh' and not snapshot.get('unavailable')
                      and workspace not in known and not live.intersection(keys))
            observation = ('missing' if absent else 'observed' if any(
                tab['observation'] == 'observed' for tab in tabs) else 'last-known')
            sessions.append(dict(workspace=workspace, name=tabs[0]['session'], server=tabs[0]['server'],
                                 observation=observation, tabs=tabs))
        return dict(host=socket.gethostname(), selected_state=head.get('id'), sessions=sessions,
                    **({'nested_layouts': nested_layouts} if nested_layouts else {}),
                    observation_status=snapshot.get('status', 'unknown'),
                    unavailable=snapshot.get('unavailable', []),
                    observed_at=snapshot.get('observed_at'), freshness=snapshot.get('freshness', 'unknown'))
