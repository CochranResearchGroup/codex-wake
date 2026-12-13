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
    """Pin process identities using the same one-to-one mapping as a batch."""
    import subprocess
    from .restore_assignment import assign
    from .restore_history import tab_key
    from .process import process_identity
    from .wake_restore_placement import _panes
    local = LocalRecovery(root)
    tabs = [tab for session in sessions for tab in session['tabs']]
    planned = assign(local, [dict(tab, _restore_selection_key=tab_key(tab)) for tab in tabs])
    assigned = {}
    for tab in planned:
        key = tab.pop('_restore_selection_key')
        if tab.get('assignment_reason') or not tab.get('destination_window'):
            continue
        try:
            runtime = local.runtime(tab)
            context = runtime.context(tab['workspace'])
            panes = _panes(runtime.terminal, None, context['session_id'])
            members = [row for row in panes if row['window_id'] == tab['destination_window']]
            if not members:
                continue
            pane = members[0]
            birth = process_identity(int(pane['pane_pid']))
            if not birth or not birth.get('boot_id'):
                continue
            assigned[key] = dict(server=tab['server'], session=tab['session'],
                session_id=pane['session_id'], window_id=pane['window_id'], pane_id=pane['pane_id'],
                index=int(pane['window_index']), title=pane['window_name'], pane_pid=int(pane['pane_pid']),
                pane_start_ticks=str(birth['start_time_ticks']), boot_id=birth['boot_id'])
        except (ValueError, OSError, KeyError, subprocess.SubprocessError):
            continue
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
    if len(matches) > 1:
        # An old pending row and its discovered current replacement can both
        # reconcile to one client. --here selects the row with exact current
        # attachment evidence, rather than treating the alias as a second view.
        current = [tab for tab in matches if all(
            (tab.get('binding_selection', {}).get('attachment') or {}).get(key) == target[key]
            for key in ('window_id', 'pane_id'))]
        if len(current) == 1:
            matches = current
    if not matches:
        from .restore_local import capture_record
        # --here explicitly identifies its destination. A renamed shell can
        # use a unique otherwise-unclaimed saved slot with the exact cwd;
        # stronger current/title assignments above retain first claim.
        for session in sessions:
            for tab in session['tabs']:
                if (tab_key(tab) in assignments or tab['server'] != target['server']
                        or tab['session'] != target['session'] or tab['index'] != target['index']
                        or [pane.get('cwd') for pane in tab['panes']] != [target.get('cwd')]):
                    continue
                record, reason = capture_record(tab)
                if record and not reason and not tab.get('app_owner'):
                    matches.append(tab)
    if not matches:
        from .restore_here_catalog import select_unbound
        fallback=select_unbound(root,sessions,target)
        if fallback is not None:matches.append(fallback)
    if len(matches) != 1:
        raise ValueError('No unique saved conversation is assigned to the invoking tab.')
    return matches[0]


def reconcile_selection(root, tabs, sessions, *, preview, rebuild_nested=False):
    from .restore_assignment import intended_views
    from .restore_history import tab_key
    originals=[tab for session in sessions for tab in session['tabs']]
    layout=[dict(view,_restore_selection_key=tab_key(original))
            for original,view in zip(originals,intended_views(originals),strict=True)]
    mirrored={t['_restore_selection_key'] for t in layout if t.get('allow_mirror')}
    tabs=[dict(t,allow_mirror=tab_key(t) in mirrored,_restore_selection_key=tab_key(t)) for t in tabs]
    local = LocalRecovery(root)
    local.rebuild_nested = rebuild_nested
    if not any(tab.get('restore_target') for tab in tabs):
        from .restore_assignment import assign
        selected = {tab['_restore_selection_key'] for tab in tabs}
        scopes = {(tab['server'], tab['session']) for tab in tabs}
        layout = [tab for tab in layout if (tab['server'], tab['session']) in scopes]
        requests = {tab['_restore_selection_key']: tab['requested_destination']
                    for tab in tabs if 'requested_destination' in tab}
        layout = [dict(tab, requested_destination=requests[tab['_restore_selection_key']])
                  if tab['_restore_selection_key'] in requests else tab for tab in layout]
        planned = assign(local, layout)
        tabs = [tab for tab in planned if tab['_restore_selection_key'] in selected]
    indices = {session['workspace']: [tab['index'] for tab in session['tabs']] for session in sessions}
    titles = Counter((session['workspace'], tab['title']) for session in sessions for tab in session['tabs'])
    from .restore_app_owner import reconcile_owner
    outcomes = []
    for tab in tabs:
        tab=dict(tab)
        tab.pop('_restore_selection_key',None)
        target = tab.get('restore_target')
        tab = dict(tab, unique_saved_title=titles[tab['workspace'], tab['title']] == 1, **({'restore_target': target} if target else {}))
        if tab.get('app_owner'):
            outcome = reconcile_owner(local, tab, preview=preview)
        else:
            outcome = reconcile_tab(local, tab, preview=preview, reserved_indices=indices[tab['workspace']])
        outcomes.append(outcome)
    return outcomes
