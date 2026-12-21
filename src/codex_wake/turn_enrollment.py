"""Host-side enrollment on a native UserPromptSubmit event.

The event identifies a candidate only. Never take a store, launch setting or
permission from the prompt, and never make prompt admission depend on Wake.
"""
import os
from pathlib import Path
from uuid import UUID

from .managed_inventory import ManagedInventory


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
        state = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state')
        root = Path(os.environ.get('CODEX_WAKE_LIFECYCLE_ROOT') or state / 'codex-wake/lifecycle')
        if not root.is_absolute():
            return
        sample = RuntimeObserver(timeout=2, require_exact_client=True)({'conversation_id': thread})
        if (sample.runtime != 'codex' or sample.conversation_id != thread
                or sample.root != payload.get('cwd') or sample.state != 'ready'):
            return
        inventory = ManagedInventory(root)
        for agent in inventory.inspect()['agents']:
            if (agent['runtime'], agent['namespace'], agent['conversation_id']) == (
                    'codex', sample.namespace, thread):
                if (agent['enrollment'] == 'suppressed' or agent['profile'] is not None
                        or (agent['binding_current'] and agent['process'] == sample.process
                            and agent['attachments'] == sample.attachments)):
                    return
        inventory.enroll(sample)
    except (ValueError, OSError, TimeoutError):
        # A later event can reobserve. Registration checks readiness independently.
        return
