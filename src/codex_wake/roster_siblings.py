"""Observe sibling sessions on explicitly configured sockets for local recovery.

The configured controller and its formatting, routing, and input grants never
receive these sibling adapters. One server metadata read invalidates cached
session observations without polling individual panes.
"""
from collections import defaultdict
import hashlib
import os
import socket
import subprocess
import time

from .controller_tab_adapters import TmuxAttachmentTransport
from .controller_tabs import ControllerTabs
from .records import WakeError
from .restore_app_owner import OWNER_FIELDS
from .shortcut_store import read


class RosterSiblings:
    def __init__(self, root):
        self.root = root
        self.cache = {}
        self.feeds = {}

    def observe(self, snapshot, resources):
        try:
            config = read(self.root / 'controller-tabs.json')
        except FileNotFoundError:
            return []
        if config.get('schema_version') != 1:
            return []
        sockets = defaultdict(set)
        for row in config.get('workspaces', {}).values():
            if row.get('kind') in ('tmux', 'byobu'):
                sockets[row['socket_path']].add(row['session_id'])
        for resource in resources:
            path = resource.get('terminal_server')
            if path in sockets and resource.get('terminal_session_id'):
                sockets[path].add(resource['terminal_session_id'])

        deadline = time.monotonic() + 1.5
        native_epochs = tuple((item.get('source_id'), item.get('epoch'), item.get('sequence'))
                              for item in (snapshot.get('observer') or {}).get('sources', [])
                              if item.get('source_kind') == 'native')
        # The monitor's retained, read-only control channel already lists all
        # panes on every configured socket. Its verified session IDs suffice
        # to rule out siblings without another child process or per-pane scan.
        known = defaultdict(set)
        for feed in self.feeds.values():
            if getattr(feed, 'state', None) == 'available' and getattr(feed, 'observed_sessions', None):
                known[feed.socket].update(feed.observed_sessions)
        result = []
        retained = {}
        for path, configured_ids in list(sockets.items())[:16]:
            if time.monotonic() >= deadline:
                break
            if path in known and known[path] <= configured_ids:
                continue
            try:
                transport = TmuxAttachmentTransport(path, '$0')
                fields = ('session_id', 'session_name', 'window_id', 'window_index', 'window_name',
                          'pane_id', 'pane_pid', 'pane_current_command', 'pane_current_path', 'pane_title', *OWNER_FIELDS)
                layout = transport.command(deadline, 'list-panes', '-a', '-F',
                                           '\t'.join('#{' + key + '}' for key in fields))
                sessions = defaultdict(list)
                for line in layout.splitlines():
                    values = line.split('\t')
                    if len(values) == len(fields) and values[0] not in configured_ids:
                        sessions[(values[0], values[1])].append(line)
                for (sid, label), lines in list(sessions.items())[:64]:
                    key = (path, sid)
                    signature = (tuple(transport.socket_identity), tuple(lines), native_epochs)
                    old = self.cache.get(key)
                    if old and old[0] == signature and time.monotonic() < old[2]:
                        retained[key] = old
                        result.extend(old[1])
                        continue
                    if time.monotonic() >= deadline:
                        break
                    name = 'tmux-' + hashlib.sha256(path.encode()).hexdigest()[:8] + '-' + sid[1:]
                    entry = dict(kind='tmux', label=label, session_id=sid, socket_path=path,
                                 transport=TmuxAttachmentTransport(path, sid))
                    owner = ControllerTabs(self.root, workspaces={name: entry}, host=socket.gethostname(),
                                           environment=os.environ.get('WSL_DISTRO_NAME') or os.name)
                    owner.observation_cache.direct_ssh_observe = True
                    observed = owner.execute('tabs.list', {}, deadline=deadline)
                    if not observed.get('unavailable'):
                        rows = observed['resources']
                        # Re-read SSH evidence once the shared destination worker
                        # has had time to publish its next observation.
                        has_ssh = any('ssh' in line.split('\t')[7] for line in lines)
                        expires = time.monotonic() + 10 if has_ssh else float('inf')
                        retained[key] = (signature, rows, expires)
                        result.extend(rows)
            except (OSError, ValueError, WakeError, subprocess.SubprocessError):
                continue
        self.cache = retained
        return result
