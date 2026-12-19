"""Public paths bound to stable controller handler and receipt identifiers.

Only registered paths are accepted on the wire. Owner keys are private.
"""
from .unified_contract import tool_name

PATHS = {
    'flows.advance': 'programs.runs.advance',
    'flows.cancel': 'programs.runs.cancel',
    'flows.definition': 'programs.definitions.show',
    'flows.inspect': 'programs.runs.show',
    'flows.propose': 'programs.definitions.propose',
    'flows.publish': 'programs.definitions.publish',
    'flows.reconcile': 'programs.runs.reconcile',
    'flows.start': 'programs.runs.start',
}

PATHS.update({'accounts.' + verb: 'accounts.profiles.' + verb for verb in (
    'create', 'init', 'list', 'readiness', 'resolve', 'status',
)})
PATHS.update({'builds.' + verb: 'harnesses.builds.' + verb for verb in (
    'build', 'cleanup', 'launch', 'list', 'prepare', 'qualify', 'resume', 'rollback', 'run',
    'select', 'stage', 'status',
)})
PATHS.update({'configuration.' + verb: 'accounts.configuration.' + verb for verb in (
    'explain', 'sync.apply', 'sync.preview',
)})
PATHS.update({'daemons.' + verb: 'harnesses.runtimes.' + verb for verb in (
    'list', 'restart', 'start', 'status', 'stop', 'update',
)})
PATHS.update({'governor.' + verb: 'programs.governor.' + verb for verb in (
    'activate', 'advisory', 'disable', 'extend', 'reset', 'resume', 'status',
)})
PATHS.update({'grok.' + verb: 'harnesses.grok.' + verb for verb in (
    'cancel', 'capabilities', 'checkpoint', 'create', 'fork', 'health', 'load', 'prompt', 'wait',
)})
PATHS.update({'health.' + verb: 'environment.health.' + verb for verb in (
    'observe',
)})
PATHS.update({'history.' + verb: 'environment.conversations.history.' + verb for verb in (
    'import', 'read', 'resume', 'search',
)})
PATHS.update({'hosts.' + verb: 'connectors.hosts.' + verb for verb in (
    'list', 'resolve', 'route',
)})
PATHS.update({'inventory.' + verb: 'environment.resources.' + verb for verb in (
    'list', 'resolve',
)})
PATHS.update({'local.' + verb: 'environment.conversations.' + verb for verb in (
    'observation.cancel', 'observation.output', 'observation.result', 'observe', 'slash.cancel',
    'slash.list', 'slash.respond', 'slash.result', 'slash.run',
)})
PATHS.update({'migration.' + verb: 'accounts.migration.' + verb for verb in (
    'apply', 'preview', 'rollback',
)})
PATHS.update({'notices.' + verb: 'operations.notices.' + verb for verb in (
    'list', 'publish', 'reconcile',
)})
PATHS.update({'recovery.' + verb: 'harnesses.recovery.' + verb for verb in (
    'apply', 'check', 'configure', 'disable', 'enable', 'list', 'reconcile', 'show', 'tick',
)})
PATHS.update({'sessions.' + verb: 'programs.sessions.' + verb for verb in (
    'cancel', 'capabilities', 'checkpoint', 'create', 'fork', 'prompt', 'wait',
)})
PATHS.update({'stores.' + verb: 'accounts.stores.' + verb for verb in (
    'list', 'reconcile.apply', 'reconcile.preview', 'register', 'resolve',
)})
PATHS.update({'tabs.' + verb: 'environment.tabs.' + verb for verb in (
    'apply', 'capture', 'close', 'create', 'destroy', 'family.accept', 'family.adopt',
    'family.bind', 'family.focus', 'family.list', 'family.open', 'family.register', 'family.show',
    'focus', 'format.configure', 'format.enable', 'format.inspect', 'format.override-clear',
    'format.override-inspect', 'format.override-set', 'format.pause', 'format.reenable',
    'format.reset', 'format.resume', 'format.rollback', 'format.status', 'group-delete',
    'group-list', 'group-save', 'group-show', 'input', 'list', 'monitor.refresh', 'monitor.start',
    'monitor.status', 'monitor.stop', 'move', 'park', 'policy.configure', 'policy.disable',
    'policy.enable', 'policy.pause', 'policy.status', 'policy.tick', 'preview', 'reattach-apply',
    'reattach-preview', 'reattach-status', 'recovery.apply', 'recovery.capture', 'recovery.preview',
    'recovery.status', 'relocate.apply', 'relocate.preview', 'relocate.status', 'relocate.undo',
    'rename', 'restore', 'route.delete', 'route.enable', 'route.hold', 'route.list', 'route.pause',
    'route.pin', 'route.resume', 'route.save', 'route.show', 'route.status', 'route.tick',
    'route.unpin', 'show', 'undo', 'unlink', 'view-delete', 'view-evaluate', 'view-list',
    'view-save', 'view-show',
)})
PATHS.update({'tabs.session.' + verb: 'environment.sessions.' + verb for verb in (
    'create', 'delete', 'ensure', 'list', 'open', 'show', 'update',
)})

def register(tools):
    """Bind each published path to exactly one stable handler."""
    owners = {}
    for name, (owner, _) in tools.items():
        path = PATHS.get(owner, owner)
        if name != tool_name(path) or path in owners:
            raise ValueError('invalid controller registration ' + name)
        owners[path] = owner
    return owners
