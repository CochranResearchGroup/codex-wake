"""Reconcile a validated selection using the saved indices of its sessions."""
from collections import Counter

from .restore_local import LocalRecovery


def reconcile_tab(local, tab, *, preview, reserved_indices):
    if any(p.get('direct_ssh') or p.get('remote_host') for p in tab.get('panes', [])):
        from .restore_direct_ssh import DirectRecovery
        if not hasattr(local, 'direct_ssh'):
            local.direct_ssh = DirectRecovery(local)
        return local.direct_ssh.reconcile(tab, preview=preview, reserved_indices=reserved_indices)
    return local.reconcile(tab, preview=preview, reserved_indices=reserved_indices)



def _assign_current(root, sessions):
    """Freeze one-to-one manual placement before executing the selected batch."""
    from .restore_history import tab_key
    from .restore_local import capture_record
    from .process import process_identity
    local = LocalRecovery(root)
    assigned, claimed, pending_rows = {}, set(), set()
    for session in sessions:
        tabs = [tab for tab in session['tabs'] if not tab.get('app_owner') and
                not any(p.get('direct_ssh') or p.get('remote_host') for p in tab.get('panes', [])) and
                capture_record(tab)[1] is None]
        if not tabs:
            continue
        runtime = local.runtime(tabs[0])
        context = runtime.context(tabs[0]['workspace'])
        if not context.get('session_id'):
            continue
        from .wake_restore_placement import _panes
        panes = _panes(runtime.terminal, None, context['session_id'])
        windows = {}
        for pane in panes:
            windows.setdefault(pane['window_id'], []).append(pane)

        def claim(tab, pane):
            identity = process_identity(int(pane['pane_pid']))
            if not identity or not identity.get('boot_id'):
                return
            key = (tab['server'], pane['window_id'])
            if key in claimed:
                return
            assigned[tab_key(tab)] = dict(server=tab['server'], session=tab['session'],
                session_id=pane['session_id'], window_id=pane['window_id'], pane_id=pane['pane_id'],
                index=int(pane['window_index']), title=pane['window_name'], pane_pid=int(pane['pane_pid']),
                pane_start_ticks=str(identity['start_time_ticks']), boot_id=identity['boot_id'])
            claimed.add(key)

        # An interrupted explicit placement remains assigned to its original
        # tab even when its exact native client is alive in staging.
        from .agent_resume import fingerprint
        from .tab_recovery import _load
        for tab in tabs:
            saved, _ = capture_record(tab)
            intent = 'manual-' + fingerprint(saved['identity'])
            path = local.directory / ('restore-' + fingerprint(intent) + '.json')
            if not path.is_file():
                continue
            prior = _load(path)
            target = prior.get('target', {}).get('restore_target')
            if prior.get('status') == 'completed' or not target:
                continue
            pending_rows.add(tab_key(tab))
            stage = (prior['rows'][0].get('placement') or {}).get('staging')
            if stage:
                claimed.add((tab['server'], stage['window_id']))
            members = windows.get(target['window_id'], [])
            pane = next((p for p in members if p['pane_id'] == target['pane_id']), None)
            if pane is not None:
                birth = process_identity(int(pane['pane_pid']))
                if (birth and int(pane['pane_pid']) == target['pane_pid']
                        and str(birth['start_time_ticks']) == str(target['pane_start_ticks'])
                        and birth.get('boot_id') == target.get('boot_id')):
                    claim(tab, pane)
        # Surviving exact native attachments reserve their destinations first.
        for tab in tabs:
            if tab_key(tab) in pending_rows:
                continue
            saved, _ = capture_record(tab)
            binding = runtime.binding(saved, context)
            if binding['state'] == 'ready':
                members = windows.get(binding['window_id'], [])
                pane = next((p for p in members if p['pane_id'] == binding['pane_id']), None)
                if pane is not None:
                    claim(tab, pane)
        remaining = [tab for tab in tabs if tab_key(tab) not in assigned and tab_key(tab) not in pending_rows]
        for tab in remaining:
            if tab.get('server_generation') == context.get('server_generation'):
                members = windows.get(tab.get('window_id'), [])
                if members and (tab['server'], members[0]['window_id']) not in claimed:
                    claim(tab, members[0])
        # Repeated titles are valid: pair the remaining compatible rows in
        # saved/current order, rather than multiplying or suffixing windows.
        for title in dict.fromkeys(tab['title'] for tab in remaining):
            saved_rows = sorted((tab for tab in remaining if tab['title'] == title and tab_key(tab) not in assigned),
                                key=lambda tab: tab['index'])
            current_rows = sorted((members[0] for members in windows.values() if members[0]['window_name'] == title and
                                   (tabs[0]['server'], members[0]['window_id']) not in claimed),
                                  key=lambda pane: int(pane['window_index']))
            for tab, pane in zip(saved_rows, current_rows):
                claim(tab, pane)
    return assigned


def select_current(root, sessions, target):
    """Select the saved row assigned to one exact current terminal window."""
    from .restore_history import tab_key
    assignments = _assign_current(root, sessions)
    matches = []
    for session in sessions:
        for tab in session['tabs']:
            assigned = assignments.get(tab_key(tab))
            if assigned and assigned['server'] == target['server'] and assigned['window_id'] == target['window_id']:
                if any(assigned[key] != target.get(key) for key in assigned):
                    raise ValueError('Invoking tab changed while resolving its saved conversation.')
                matches.append(tab)
    if len(matches) != 1:
        raise ValueError('No unique saved conversation is assigned to the invoking tab.')
    return matches[0]


def reconcile_selection(root, tabs, sessions, *, preview, rebuild_nested=False):
    local = LocalRecovery(root)
    local.rebuild_nested = rebuild_nested
    if not any(tab.get('restore_target') for tab in tabs):
        from .restore_assignment import assign
        selected = {(tab['server'], tab['session'], tab['index']) for tab in tabs}
        scopes = {(tab['server'], tab['session']) for tab in tabs}
        layout = [tab for session in sessions for tab in session['tabs']
                  if (tab['server'], tab['session']) in scopes]
        requests = {(tab['server'], tab['session'], tab['index']): tab['requested_destination']
                    for tab in tabs if 'requested_destination' in tab}
        layout = [dict(tab, requested_destination=requests[(tab['server'], tab['session'], tab['index'])])
                  if (tab['server'], tab['session'], tab['index']) in requests else tab for tab in layout]
        planned = assign(local, layout)
        tabs = [tab for tab in planned if (tab['server'], tab['session'], tab['index']) in selected]
    indices = {session['workspace']: [tab['index'] for tab in session['tabs']] for session in sessions}
    titles = Counter((session['workspace'], tab['title']) for session in sessions for tab in session['tabs'])
    from .restore_app_owner import reconcile_owner
    outcomes = []
    for tab in tabs:
        target = tab.get('restore_target')
        tab = dict(tab, unique_saved_title=titles[tab['workspace'], tab['title']] == 1, **({'restore_target': target} if target else {}))
        if tab.get('app_owner'):
            outcome = reconcile_owner(local, tab, preview=preview)
        else:
            outcome = reconcile_tab(local, tab, preview=preview, reserved_indices=indices[tab['workspace']])
        outcomes.append(outcome)
    return outcomes
