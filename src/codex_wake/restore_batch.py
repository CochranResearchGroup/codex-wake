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


def reconcile_selection(root, tabs, sessions, *, preview, rebuild_nested=False):
    local = LocalRecovery(root)
    local.rebuild_nested = rebuild_nested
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
        tab = dict(tab, unique_saved_title=titles[tab['workspace'], tab['title']] == 1)
        if tab.get('app_owner'):
            outcome = reconcile_owner(local, tab, preview=preview)
        else:
            outcome = reconcile_tab(local, tab, preview=preview, reserved_indices=indices[tab['workspace']])
        outcomes.append(outcome)
    return outcomes
