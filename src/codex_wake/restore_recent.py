"""Resolve current stored conversations without conflating tabs sharing a cwd."""
from collections import Counter, defaultdict
from copy import deepcopy
import json
import subprocess

from .restore_local import capture_record
from .agent_resume import fingerprint
from .tab_recovery import _load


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
    from .session_catalog import recent
    result = recent(home, cwd=cwd, limit=_LIMIT)
    if not result['complete']:
        raise ValueError(result['reason'])
    return result['sessions']


def _slot(tab):
    if tab.get('server_generation') and tab.get('window_id'):
        return tab['server'], tab['session'], tab['server_generation'], tab['window_id']


def _terminal_rows(server):
    fields = ('session_name', 'window_id', 'window_index', 'window_name', 'pane_current_path', 'pane_id', 'pane_pid', 'pane_current_command', 'window_linked', '@codex-bots-owner')
    value = subprocess.run(['tmux', '-S', server, 'list-panes', '-a', '-F',
                            '\t'.join('#{' + field + '}' for field in fields)],
                           text=True, capture_output=True, timeout=2)
    if value.returncode or len(value.stdout) > 1048576:
        raise ValueError('Current terminal layout is unavailable')
    windows = {}
    for line in value.stdout.splitlines():
        row = dict(zip(fields, line.split('\t'), strict=True))
        if not row['window_index'].isdigit():
            raise ValueError('Current terminal index is invalid')
        key = row['session_name'], row['window_id']
        window = windows.setdefault(key, dict(server=server, session=row['session_name'],window_id=row['window_id'],
            index=int(row['window_index']), title=row['window_name'],linked=row['window_linked']!='0',app_owner=row['@codex-bots-owner'] or None,panes=[]))
        window['panes'].append(dict(cwd=row['pane_current_path'],pane_id=row['pane_id'],pid=row['pane_pid'],command=row['pane_current_command']))
    return list(windows.values())


def _roles(rows, home, cwd, host):
    positions, names = set(), defaultdict(set)
    for tab in rows:
        if (tab.get('host') and host and tab['host'] != host
                or [pane.get('cwd') for pane in tab.get('panes', [])] != [cwd]):
            continue
        record = _native(tab)
        if record and record['native']['home'] != home:
            continue
        position = (tab.get('server'), tab['session'], tab['index'])
        positions.add(position)
        names[tab['title']].add(position)
    return positions, names


def _logical_key(tab, record):
    return fingerprint(dict(role={key: tab.get(key) for key in (
        'host', 'environment', 'server', 'session', 'workspace',
        'server_generation', 'window_id', 'index', 'title')}, scope=_scope(record)))


def _pending(roster, *, staging=None):
    result = defaultdict(list)
    paths = list((roster.directory.parent / 'tab-recovery').glob('restore-*.json'))
    if len(paths) > 1024:
        raise ValueError('Pending restore capacity exceeded')
    for path in paths:
        attempt = _load(path)
        selection = attempt.get('selection', {})
        trace = selection.get('binding_selection', {})
        if attempt.get('status') == 'completed' or not trace.get('logical_tab_key'):
            continue
        panes = selection.get('selected_panes')
        record = _native(dict(panes=panes, title="pending", index=0)) if isinstance(panes, list) else None
        rows = attempt.get('rows', [])
        if (not record or len(rows) != 1 or record['identity']['conversation_id'] != rows[0].get('conversation_id')
                or trace.get('selected_conversation_id') != rows[0].get('conversation_id')):
            raise ValueError('Pending restore selection is invalid')
        if staging is not None:
            placement=rows[0].get('placement') or {}
            generation=attempt.get('target',{}).get('server_generation')
            for stage in (placement.get('staging'),placement.get('pending_cleanup')):
                if generation and isinstance(stage,dict) and all(k in stage for k in ('window_id','pane_id','pane_pid','start_ticks','boot_id')):
                    staging.append(dict(stage,server_generation=generation))
        result[trace['logical_tab_key']].append((panes, record))
    return result


def resolve(roster, sessions, *, current=(), current_complete=False):
    """Overlay default historical geometry with current-store, per-tab bindings."""
    result = deepcopy(sessions)
    tabs = [tab for session in result for tab in session['tabs']]
    native = {i: record for i, tab in enumerate(tabs) if (record := _native(tab))}
    if not native:
        return result
    try:
        fresh_current=[row for server in {tabs[i]['server'] for i in native} for row in _terminal_rows(server)]
        current = [*current, *fresh_current]
        current_complete = True
    except (ValueError, OSError, TypeError, subprocess.SubprocessError):
        current_complete = False
        fresh_current=[]
    try:
        history = roster.binding_history([tabs[i] for i in native])
        pending = _pending(roster)
    except (ValueError, OSError, KeyError):
        for i in native:
            tabs[i]['binding_resolution_error'] = 'recent_binding_history_unavailable'
        return result
    from .restore_binding_evidence import overlay
    authoritative=overlay(roster.directory.parent,tabs,native)
    for i in authoritative:
        key=_logical_key(tabs[i],native[i])
        trace=tabs[i].get('binding_selection')
        if trace:
            trace['logical_tab_key']=key
            if pending.get(key) and any(r['identity']['conversation_id']!=trace['selected_conversation_id'] for _,r in pending[key]):
                tabs[i]['binding_resolution_error']='recent_session_restore_pending'
    all_native={i:(_native(tabs[i]) or r) for i,r in native.items()}
    native={i:r for i,r in native.items() if i not in authoritative}
    by_slot = defaultdict(list)
    for tab in history:
        if record := _native(tab):
            by_slot[_slot(tab)].append((tab, record))
    groups = defaultdict(list)
    for i, record in all_native.items():
        groups[_scope(record)].append(i)
    for (home, cwd), members in groups.items():
        try:
            catalog = _catalog(home, cwd)
        except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError):
            for i in members:
                if i not in authoritative:tabs[i]['binding_resolution_error'] = 'recent_sessions_unavailable'
            continue
        from .restore_recency_assignment import group_plan
        try:
            plans,extras=group_plan(roster.directory.parent,tabs,members,all_native,fresh_current,home,cwd,catalog,pending,authoritative)
        except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError):
            plans,extras={},[]
        for extra in extras:
            group=next(g for g in result if g['tabs'] and g['tabs'][0]['server']==extra['server'] and g['tabs'][0]['session']==extra['session'])
            if not any(t.get('window_id')==extra['window_id'] and t.get('server_generation')==extra['server_generation'] for t in group['tabs']):group['tabs'].append(extra)
        members=[i for i in members if i not in authoritative]
        if not members:continue
        names = Counter(tabs[i]['title'] for i in members)
        _, current_names = _roles([*tabs, *current], home, cwd, tabs[members[0]].get('host'))
        intended=[tab for tab in tabs if any(p.get('harness')=='codex' or
                  (p.get('binding') or {}).get('runtime')=='codex' for p in tab['panes'])]
        saved_positions,_=_roles(intended,home,cwd,tabs[members[0]].get('host'))
        fresh_positions,_=_roles(fresh_current,home,cwd,tabs[members[0]].get('host'))
        options, records, evidence = {}, {}, {}
        for i in members:
            tab = tabs[i]
            key = _logical_key(tab, native[i])
            interrupted = pending.get(key, [])
            own = [(tab, native[i])]
            if _slot(tab):
                own += [(row, record) for row, record in by_slot[_slot(tab)] if _scope(record) == (home, cwd)]
            records[i] = {record['identity']['conversation_id']: row for row, record in own}
            for panes, record in interrupted:
                if _scope(record) == (home, cwd):
                    records[i][record['identity']['conversation_id']] = dict(panes=panes)
            unique_name = (current_complete and names[tab['title']] == 1
                           and len(current_names[tab['title']]) == 1)
            named = [row['id'] for row in catalog if row['name'] == tab['title']] if unique_name else []
            if (current_complete and len(saved_positions)==1 and len(fresh_positions)==1
                    and next(iter(fresh_positions))[:2]==(tab['server'],tab['session'])):
                options[i], evidence[i] = [row['id'] for row in catalog], 'current_single_tab_cwd'
            else:
                options[i] = [row['id'] for row in catalog if row['id'] in records[i] or row['id'] in named]
                evidence[i] = ('exact_session_name' if options[i] and options[i][0] in named
                               else 'recorded_tab_lineage')
            if i in plans and not interrupted:
                (identifier,proof),destination=plans[i]
                options[i]=[identifier] if identifier else []
                if not identifier:tab['binding_resolution_error']='recent_sessions_exhausted'
                evidence[i]=('current_single_tab_cwd' if len(saved_positions)==1 and len(fresh_positions)==1 else proof)
                if destination:
                    tab['requested_destination']=dict(index=destination['index'],title=destination['title'])
            if interrupted:
                identifier = interrupted[0][1]['identity']['conversation_id']
                if (len(interrupted)!=1 or _scope(interrupted[0][1])!=(home,cwd)
                        or not any(row['id']==identifier for row in catalog)):
                    tab['binding_resolution_error'] = 'recent_session_restore_pending'
                else:
                    options[i]=[identifier]
                    evidence[i] = 'interrupted_restore'
            if not options[i]:
                tab.setdefault('binding_resolution_error','recent_session_not_identified')
        known = {identifier for values in records.values() for identifier in values}
        known.update(identifier for i in members if evidence[i] == 'exact_session_name' for identifier in options[i])
        for row in current:
            record = _native(row)
            if record and _scope(record) == (home, cwd):
                known.add(record['identity']['conversation_id'])
        rank = {row['id']: position for position, row in enumerate(catalog)}
        unassigned = [rank[row['id']] for row in catalog if row['id'] not in known]
        for i, choices in options.items():
            if i not in plans and evidence[i]!='interrupted_restore' and choices and unassigned and min(unassigned) < rank[choices[0]]:
                tabs[i].setdefault('binding_resolution_error', 'recent_session_assignment_ambiguous')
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
                        tabs[i]['binding_resolution_error'] = 'recent_session_assignment_ambiguous'
            else:
                for i in contenders:
                    tabs[i]['binding_resolution_error'] = 'recent_session_assignment_ambiguous'
        used = set()
        order = sorted(members, key=lambda i: (evidence[i] != 'exact_session_name', tabs[i]['index']))
        for i in order:
            tab = tabs[i]
            if tab.get('binding_resolution_error'):
                tab['binding_selection'] = dict(source='native_catalog', evidence='ambiguous',
                    previous_conversation_id=native[i]['identity']['conversation_id'], candidates=options[i][:8],
                    unassigned_newer=[row['id'] for row in catalog if row['id'] not in known][:8])
                continue
            selected = options[i][0] if options[i] and options[i][0] not in used else None
            if selected is None:
                tab['binding_resolution_error'] = 'recent_session_assignment_ambiguous'
                continue
            used.add(selected)
            previous = native[i]['identity']['conversation_id']
            if selected != previous:
                source = records[i].get(selected, tab)
                tab['panes'] = deepcopy(source['panes'])
                tab['panes'][0]['binding']['conversation_id'] = selected
            if evidence[i]=='current_single_tab_cwd':
                destination=next(row for row in fresh_current if (row['server'],row['session'],row['index']) in fresh_positions)
                tab.setdefault('requested_destination',dict(index=destination['index'],title=destination['title']))
            tab['binding_selection'] = dict(source='native_catalog', evidence=evidence[i],
                previous_conversation_id=previous, selected_conversation_id=selected,
                logical_tab_key=_logical_key(tab, native[i]))
            if i in plans and plans[i][1] and evidence[i]!='interrupted_restore':
                destination=plans[i][1]
                tab['binding_selection']['attachment']=dict(server_generation=destination['server_generation'],window_id=destination['window_id'],pane_id=destination['panes'][0]['pane_id'])
    return result
