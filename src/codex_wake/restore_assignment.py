"""Freeze one-to-one local destinations before a manual recovery batch."""
from collections import defaultdict

from .restore_local import capture_record
from .wake_restore_placement import _panes


def assign(local, tabs):
    result = [dict(tab) for tab in tabs]
    groups = defaultdict(list)
    for index, tab in enumerate(result):
        record, reason = capture_record(tab)
        if not reason and not tab.get('app_owner'):
            groups[(tab['server'], tab['session'])].append((index, tab, record))
    for members in groups.values():
        runtime = local.runtime(members[0][1])
        context = runtime.context(members[0][1]['workspace'])
        if not context['session_id']:
            continue
        rows = _panes(runtime.terminal, None, context['session_id'])
        windows = {}
        for row in rows:
            windows.setdefault(row['window_id'], []).append(row)
        used = set()
        pending = sorted(members, key=lambda item: (item[1]['index'], item[2]['identity']['conversation_id']))
        # Surviving exact conversations always reserve their own attachments.
        for index, tab, record in pending:
            binding = runtime.binding(record, context)
            if binding['state'] == 'ready':
                tab['destination_window'] = binding['window_id']
                used.add(binding['window_id'])
        for index, tab, record in pending:
            if 'destination_window' in tab:
                continue
            stable = (tab.get('window_id') if tab.get('server_generation') == context.get('server_generation')
                      and tab.get('server_generation') else None)
            candidates = [panes[0] for wid, panes in windows.items() if wid not in used and
                          (wid == stable or panes[0]['window_name'] == tab['title'])]
            ranked = sorted(candidates, key=lambda row: (
                row['window_id'] != stable,
                int(row['window_index']) != tab['index'],
                row['pane_current_path'] != record['identity']['root'],
                int(row['window_index'])))
            if ranked:
                tab['destination_window'] = ranked[0]['window_id']
                used.add(ranked[0]['window_id'])
            else:
                tab['destination_window'] = None
    return result
