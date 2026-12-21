"""Host-side enrollment on a native UserPromptSubmit event.

The event identifies a candidate only. Never take a store, launch setting or
permission from the prompt, and never make prompt admission depend on Wake.
"""
import os
from pathlib import Path
from uuid import UUID

from .managed_inventory import ManagedInventory
from .records import resolve_wake_root


def observe_prompt(payload):
    from .managed_inventory_commands import RuntimeObserver
    if payload.get('hook_event_name') != 'UserPromptSubmit':
        return
    thread = payload.get('session_id')
    turn = payload.get('turn_id')
    if (not isinstance(turn, str) or not turn.strip() or not isinstance(thread, str)
            or payload.get('thread_id', thread) != thread):
        return
    try:
        if str(UUID(thread)) != thread:
            return
        sample = RuntimeObserver(timeout=2, require_exact_client=True)({'conversation_id': thread})
        if (sample.runtime != 'codex' or sample.conversation_id != thread
                or sample.root != payload.get('cwd') or sample.state != 'ready'):
            return
        legacy = os.environ.get('CODEX_WAKE_LIFECYCLE_ROOT')
        if legacy and not os.environ.get('CODEX_WAKE_WAKE_ROOT'):
            root = Path(legacy)
            if not root.is_absolute():
                return
        else:
            root = resolve_wake_root(cwd=Path(sample.root))
        ensure_enrollment(root, sample, wait_for_lock=False)
    except (ValueError, OSError, TimeoutError):
        # A later event can reobserve. Registration checks readiness independently.
        return


def ensure_enrollment(root, sample, *, wait_for_lock=True):
    """Honor existing identity, suppression and account continuity on replay."""
    inventory = ManagedInventory(root, wait_for_lock=wait_for_lock)
    return inventory.refresh_attachment(sample, enroll_missing=True)['agent']
