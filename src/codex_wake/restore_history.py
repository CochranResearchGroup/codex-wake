"""Durable progress for a server's historical recovery, independent of live inventory."""
from hashlib import sha256
import json
import re

from .process import process_identity
from .shortcut_store import locked, read, write


def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return sha256(raw.encode()).hexdigest()


def server_generation(snapshot):
    pid = str(snapshot.get('server', ''))
    if pid.isdecimal() and snapshot.get('socket_identity'):
        birth = process_identity(int(pid))
        if birth and birth.get('boot_id'):
            return digest([snapshot['socket_identity'], pid, birth])


def tab_key(tab):
    return digest({key: value for key, value in tab.items() if key not in {'observation', 'requested_destination', 'binding_selection', 'binding_resolution_error'}})


def location(generation, window_id):
    if generation and window_id:
        return digest([generation, window_id])


def valid_id(value):
    return isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value) is not None


def read_or(path, default):
    try:
        return read(path)
    except FileNotFoundError:
        return default


# An outcome may describe a layout, a native attachment or an owner-verified view.
# Other results are still eligible on every run.
SETTLED = frozenset({'already_attached', 'resumed', 'preserved', 'layout_present'})


class RecoveryHistory:
    def __init__(self, directory, server):
        self.directory = directory / 'recovery' / digest(server)
        self.path = self.directory / 'progress.json'

    def read(self):
        return read_or(self.path, {'active': None, 'states': {}, 'closed': {}, 'placements': {}, 'dismissed': None})

    def start(self, state):
        with locked(self.directory):
            record = self.read()
            record['states'].setdefault(state, {})
            if not record['active']:
                record['active'] = state
            write(self.path, record)

    def closed(self, record, tab):
        original = location(tab.get('server_generation'), tab.get('window_id'))
        # A verified reopening supersedes the original placement.
        current = record.get('placements', {}).get(tab_key(tab)) or original
        return record['closed'].get(current)

    def close(self, generation, window_id, source):
        key = location(generation, window_id)
        if key:
            with locked(self.directory):
                record = self.read()
                record['closed'][key] = source
                write(self.path, record)

    def update(self, state, tabs, outcomes, all_tabs, *, candidate):
        with locked(self.directory):
            record = self.read()
            progress = record['states'][state]
            for tab, outcome in zip(tabs, outcomes, strict=True):
                actual = outcome.get('actual') or {}
                key = tab_key(tab)
                entry = progress.setdefault(key, {})
                entry['status'] = outcome['status']
                seen = location(actual.get('server_generation'), actual.get('window_id'))
                if seen and outcome['status'] in SETTLED:
                    placements = record.setdefault('placements', {})
                    if seen == location(tab.get('server_generation'), tab.get('window_id')):
                        placements.pop(key, None)
                    else:
                        placements[key] = seen
            # Completion requires a current reconciliation of every tab on this
            # server. Old successes cannot certify survival after a second reboot.
            complete = len(tabs) == len(all_tabs) and all(
                o['status'] in SETTLED or o['status'] == 'skipped_closed' for o in outcomes)
            if complete:
                self._release(record, state, candidate)
            write(self.path, record)
            return complete

    def _release(self, record, state, candidate):
        record['states'].pop(state, None)
        if record['active'] == state:
            record['active'] = next(iter(record['states']), None)
        if candidate == state:
            record['dismissed'] = candidate

    def abandon(self, state, candidate):
        with locked(self.directory):
            record = self.read()
            self._release(record, state, candidate)
            write(self.path, record)
