"""Canonical registered binding operations; host owns runtime endpoints."""
from copy import deepcopy
import json
import os
from pathlib import Path

from .managed_inventory import InventoryError
from .session_binding_cli import binding_tools, request


def definitions():
    result = {}
    for tool, spec in binding_tools().items():
        properties = deepcopy(spec[3])
        for key in ('app_server', 'tmux_socket'):
            properties.pop(key, None)
        required = list(dict.fromkeys(['home', *spec[4]]))
        operation = 'environment.discovery.' + spec[1]
        result[operation] = (tool, spec[2], dict(type='object', properties=properties,
            required=required, additionalProperties=False), True)
    from .session_binding_corrections import definitions as correction_definitions
    result.update(correction_definitions())
    return result


def execute(root, operation, arguments, *, app_server='unix://', tmux_socket=None):
    from jsonschema import Draft202012Validator
    definition = definitions().get(operation)
    if not definition or not Draft202012Validator(definition[2]).is_valid(arguments):
        raise InventoryError('invalid_argument', 'Binding arguments do not match schema')
    if operation.rsplit('.',1)[1] in ('preview','correct'):
        from .session_binding_corrections import Corrections
        return Corrections(root).execute(operation,arguments)
    result = request(root, operation.rsplit('.', 1)[1], **arguments,
                     app_server=app_server, tmux_socket=tmux_socket)
    from .session_launches import annotate_bindings as annotate_launches
    result=annotate_launches(root,result,home=arguments.get('home'))
    from .session_binding_corrections import annotate_bindings
    return annotate_bindings(root,result,arguments.get('home'),selector=arguments.get('selector'),
                             history=operation.endswith('.history'))


def tool_specs():
    return {'wake_'+operation.replace('.', '_'):('environment.discovery', 'bindings.'+operation.rsplit('.',1)[1], description,
                  schema['properties'], schema['required'], readonly)
            for operation,(tool,description,schema,readonly) in definitions().items()}


def protected_operations():
    def invoke(authority, operations, token, operation, arguments):
        from jsonschema import Draft202012Validator
        from .controller_http import permitted
        schema = definitions()[operation][2]
        if not Draft202012Validator(schema).is_valid(arguments):
            raise InventoryError('invalid_argument', 'Binding arguments do not match schema')
        actor = authority.authenticate(token)
        home = Path(arguments['home']).expanduser().resolve()
        target = dict(home=str(home), account=home.name, uid=os.getuid(), provider='codex',
                      host=operations.host, environment=operations.environment)
        if 'workspace' in arguments:target['workspace']=arguments['workspace']
        if not permitted(actor, target):
            raise InventoryError('target_denied', 'Selected binding home is outside the caller grant')
        if operations.inventory is None:
            raise InventoryError('configuration_unavailable', 'Binding owner is unavailable')
        # Protected callers cannot inject an arbitrary endpoint or terminal socket.
        # Saved reads never touch either source. Live sources come from host config.
        root = operations.inventory.root
        if operation.rsplit('.',1)[1] in ('preview','correct'):
            from .session_binding_corrections import Corrections
            def authorize(target):
                current=authority.authenticate(token)
                if ('control' if operation.endswith('.correct') else 'observe') not in current.scopes:
                    raise InventoryError('insufficient_scope','Correction scope was revoked')
                from .unified_connectors import check_action
                check_action(current,operation)
                if not permitted(current,target):
                    raise InventoryError('target_denied','Correction target is outside the caller grant')
            return Corrections(root).execute(operation,arguments,authorize=authorize,
                actor=dict(subject=actor.subject,client_id=actor.client_id,grant_id=actor.grant_id,uid=os.getuid()))
        endpoint = getattr(operations, 'app_server', None)
        if endpoint is None:
            control = home / 'app-server-control/app-server-control.sock'
            endpoint = 'unix://'+str(control) if control.exists() else 'unix://'
        tmux_socket = getattr(operations, 'tmux_socket', None)
        if tmux_socket is None and not arguments.get('saved') and not operation.endswith('.history'):
            tabs = getattr(operations, 'tabs', None)
            if tabs is None:
                from .controller_tabs import controller_tabs_from_root
                tabs = controller_tabs_from_root(root)
            sockets = {str(config.get('socket_path') or getattr(config.get('transport'), 'socket', ''))
                       for config in tabs.workspaces.values()}
            sockets.discard('')
            if len(sockets) != 1:
                raise InventoryError('binding_terminal_scope_ambiguous', 'Host has no unique registered terminal server')
            tmux_socket = sockets.pop()
        return execute(root, operation, arguments, app_server=endpoint, tmux_socket=tmux_socket)
    return {op:(tool,schema,'observe' if readonly else 'control',invoke) for op,(tool,description,schema,readonly) in definitions().items()}


def command(args):
    from .shortcut_store import default_root
    arguments={key:getattr(args,key) for key in ('selector','timeout','saved','limit') if getattr(args,key,None) is not None}
    arguments['home']=args.home or os.environ.get('CODEX_HOME',str(Path.home()/'.codex'))
    try:
        result=execute(default_root(args.wake_root),'environment.discovery.bindings.'+args.bindings_command,
                       arguments,app_server=args.app_server,tmux_socket=args.tmux_socket)
        code=5 if result.get('status')=='unavailable' else 0
    except (InventoryError,ValueError,OSError) as error:
        result=dict(status='unavailable',error=dict(code=getattr(error,'code','binding_unavailable'),message=str(error)));code=2
    print(json.dumps(result,sort_keys=True) if args.as_json else json.dumps(result,indent=2))
    return code
