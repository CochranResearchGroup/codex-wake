"""Reconcile a validated selection using the saved indices of its sessions."""
from .restore_local import LocalRecovery


def reconcile_tab(local, tab, *, preview, reserved_indices):
    return local.reconcile(tab, preview=preview, reserved_indices=reserved_indices)


def reconcile_selection(root, tabs, sessions, *, preview):
    local = LocalRecovery(root)
    indices = {session['workspace']: [tab['index'] for tab in session['tabs']] for session in sessions}
    return [reconcile_tab(local, tab, preview=preview, reserved_indices=indices[tab['workspace']])
            for tab in tabs]
