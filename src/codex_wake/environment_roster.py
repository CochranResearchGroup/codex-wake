"""Private recovery layouts derived from the shared monitor's observations."""
from hashlib import sha256
import json
from pathlib import Path
import socket

from .shortcut_store import locked, read, write


def _digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return sha256(raw.encode()).hexdigest()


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


class EnvironmentRoster:
    def __init__(self, root):
        self.directory = Path(root) / 'environment-roster'

    def _head(self):
        try:
            return read(self.directory / 'latest.json')
        except FileNotFoundError:
            return None

    def observe(self, snapshot, resources):
        """Share immutable tab records across states; publish the complete head last."""
        rows = [row for resource in resources if (row := project(resource))]
        if not rows:
            return
        unavailable = {u.get('workspace') for u in snapshot.get('unavailable', [])}
        grouped = {}
        objects = {}
        for row in rows:
            key = _digest(row)
            objects[key] = row
            grouped.setdefault(row['workspace'], []).append(key)
        with locked(self.directory):
            prior = self._head() or {}
            sessions = dict(prior.get('sessions', {}))
            for workspace, keys in grouped.items():
                if workspace not in unavailable and None not in unavailable:
                    sessions[workspace] = sorted(keys)
            if sessions == prior.get('sessions', {}):
                return
            for key, row in objects.items():
                path = self.directory / 'tabs' / (key + '.json')
                if not path.exists():
                    write(path, row)
            state = dict(id=_digest(sessions), sessions=sessions, observed_at=snapshot['observed_at'],
                         time_basis=snapshot.get('observed_at_time_basis', 'unqualified_display'))
            write(self.directory / 'states' / (state['id'] + '.json'), state)
            write(self.directory / 'latest.json', state)

    def inventory(self, snapshot=None):
        head = self._head() or {}
        snapshot = snapshot or {}
        rows = [project(resource) for resource in snapshot.get('resources', [])]
        live = {_digest(row) for row in rows if row}
        revision = snapshot.get('roster_sibling_revision')
        if isinstance(revision, str) and len(revision) == 64 and all(c in '0123456789abcdef' for c in revision):
            try:
                live.update(read(self.directory / 'live' / (revision + '.json')))
            except FileNotFoundError:
                pass
        sessions = []
        for workspace, keys in head.get('sessions', {}).items():
            tabs = []
            for key in keys:
                row = read(self.directory / 'tabs' / (key + '.json'))
                status = ('observed' if key in live and snapshot.get('freshness') == 'fresh' else 'last-known')
                tabs.append(dict(row, observation=status))
            tabs.sort(key=lambda row: (row['index'], row['window_id']))
            known = snapshot.get('workspaces', [])
            absent = (snapshot.get('freshness') == 'fresh' and not snapshot.get('unavailable')
                      and workspace not in known and not live.intersection(keys))
            observation = ('missing' if absent else 'observed' if any(
                tab['observation'] == 'observed' for tab in tabs) else 'last-known')
            sessions.append(dict(workspace=workspace, name=tabs[0]['session'], server=tabs[0]['server'],
                                 observation=observation, tabs=tabs))
        return dict(host=socket.gethostname(), selected_state=head.get('id'), sessions=sessions,
                    observed_at=snapshot.get('observed_at'), freshness=snapshot.get('freshness', 'unknown'))
