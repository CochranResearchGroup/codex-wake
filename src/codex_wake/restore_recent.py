"""Resolve current stored conversations without conflating tabs sharing a cwd."""
from collections import Counter, defaultdict
from copy import deepcopy
import json
import os
import shutil
import subprocess
from uuid import UUID

from .restore_local import capture_record


_LIMIT = 128


def _native(tab):
    if tab.get('app_owner') or any(p.get('remote_host') or p.get('direct_ssh') for p in tab.get('panes', [])):
        return None
    try:
        record, reason = capture_record(tab)
        return record if not reason else None
    except (ValueError, KeyError, TypeError):
        return None


def _scope(record):
    return record['native']['home'], record['identity']['root']


def _catalog(home, cwd):
    command = shutil.which('codex-recent')
    if not command:
        raise ValueError('codex-recent is unavailable')
    result = subprocess.run([command, '--json', '--here', '-n', str(_LIMIT)], cwd=cwd,
                            env=dict(os.environ, CODEX_HOME=home), text=True, capture_output=True, timeout=3)
    if result.returncode or len(result.stdout) > 262144:
        raise ValueError('codex-recent did not return bounded metadata')
    rows = json.loads(result.stdout)
    if not isinstance(rows, list) or len(rows) > _LIMIT:
        raise ValueError('invalid codex-recent metadata')
    seen = set()
    for row in rows:
        identifier = row['id']
        if (str(UUID(identifier)) != identifier or identifier in seen or row['cwd'] != cwd
                or row.get('archived') not in (0, False) or row.get('name') is not None and not isinstance(row.get('name'), str)):
            raise ValueError('ambiguous codex-recent metadata')
        seen.add(identifier)
    # The utility owns session-store usage ordering. Roster display timestamps
    # and filesystem mtimes are deliberately not used to order conversations.
    return rows


def _slot(tab):
    if tab.get('server_generation') and tab.get('window_id'):
        return tab['server'], tab['session'], tab['server_generation'], tab['window_id']


def resolve(roster, sessions):
    """Overlay default historical geometry with current-store, per-tab bindings."""
    result = deepcopy(sessions)
    tabs = [tab for session in result for tab in session['tabs']]
    native = {i: record for i, tab in enumerate(tabs) if (record := _native(tab))}
    if not native:
        return result
    try:
        history = roster.binding_history([tabs[i] for i in native])
    except (ValueError, OSError, KeyError):
        for i in native:
            tabs[i]['binding_resolution_error'] = 'recent_binding_history_unavailable'
        return result
    by_slot = defaultdict(list)
    for tab in history:
        if record := _native(tab):
            by_slot[_slot(tab)].append((tab, record))
    groups = defaultdict(list)
    for i, record in native.items():
        groups[_scope(record)].append(i)
    for (home, cwd), members in groups.items():
        try:
            catalog = _catalog(home, cwd)
        except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError):
            for i in members:
                tabs[i]['binding_resolution_error'] = 'recent_sessions_unavailable'
            continue
        names = Counter(tabs[i]['title'] for i in members)
        options, records, evidence = {}, {}, {}
        for i in members:
            tab = tabs[i]
            own = [(tab, native[i])]
            if _slot(tab):
                own += [(row, record) for row, record in by_slot[_slot(tab)] if _scope(record) == (home, cwd)]
            records[i] = {record['identity']['conversation_id']: row for row, record in own}
            named = [row['id'] for row in catalog if row['name'] == tab['title']] if names[tab['title']] == 1 else []
            if len(members) == 1:
                options[i], evidence[i] = [row['id'] for row in catalog], 'single_tab_cwd'
            else:
                options[i] = [row['id'] for row in catalog if row['id'] in records[i] or row['id'] in named]
                evidence[i] = ('exact_session_name' if options[i] and options[i][0] in named
                               else 'recorded_tab_lineage')
            if not options[i]:
                tab['binding_resolution_error'] = 'recent_session_not_identified'
        first = defaultdict(list)
        for i, choices in options.items():
            if choices:
                first[choices[0]].append(i)
        for identifier, contenders in first.items():
            if len(contenders) < 2:
                continue
            named = [i for i in contenders if evidence[i] == 'exact_session_name']
            if len(named) == 1:
                for i in contenders:
                    if i != named[0]:
                        options[i] = [value for value in options[i] if value != identifier]
            elif len({tabs[i]['title'] for i in contenders}) > 1:
                for i in contenders:
                    tabs[i]['binding_resolution_error'] = 'recent_session_assignment_ambiguous'
        used = set()
        order = sorted(members, key=lambda i: (evidence[i] != 'exact_session_name', tabs[i]['index']))
        for i in order:
            tab = tabs[i]
            if tab.get('binding_resolution_error'):
                continue
            selected = next((value for value in options[i] if value not in used), None)
            if selected is None:
                tab['binding_resolution_error'] = 'recent_session_assignment_ambiguous'
                continue
            used.add(selected)
            previous = native[i]['identity']['conversation_id']
            if selected != previous:
                source = records[i].get(selected, tab)
                tab['panes'] = deepcopy(source['panes'])
                tab['panes'][0]['binding']['conversation_id'] = selected
            tab['binding_selection'] = dict(source='codex-recent', evidence=evidence[i],
                previous_conversation_id=previous, selected_conversation_id=selected)
    return result
