"""Canonical resource names; existing owners retain execution and authority."""
from copy import deepcopy
import argparse

FAMILIES=('environment','wakes','programs','accounts','harnesses','operations','connectors')
# Whole legacy parser owners are reused, including their validation and root rules.
CLI_ALIASES={('environment','sessions'):('tabs','sessions'),
 ('environment','tabs'):('tabs',),('environment','agents'):('agents',),
 ('environment','discovery'):('sessions',),
 ('environment','conversations','history'):('history',),
 ('environment','conversations'):('control',),
 ('programs','flows'):('flows',),('programs','sessions'):('flow-sessions',),
 ('accounts','profiles'):('accounts',),('accounts','stores'):('stores',),
 ('accounts','configuration'):('configuration',),
 ('harnesses','builds'):('builds',),('harnesses','runtimes'):('daemons',),
 ('connectors','hosts'):('hosts',),('wakes','intents'):('native',),
 ('wakes','schedules'):('schedules',)}

FLOW_NAMES={'propose':'definitions.propose','publish':'definitions.publish','definition':'definitions.show',
            'start':'runs.start','inspect':'runs.show','advance':'runs.advance','reconcile':'runs.reconcile','cancel':'runs.cancel'}
for _verb,_path in FLOW_NAMES.items():
    CLI_ALIASES[tuple(['programs',*_path.split('.')])]=('flows',_verb)

def tool_name(operation):return 'wake_'+operation.replace('.','_')

def local_operations(definitions):
    from .unified_environment import definitions as environment_definitions
    definitions.update(environment_definitions())
    from .unified_wakes import definitions as wake_definitions
    definitions.update(wake_definitions())
    from .unified_terminal import definitions as terminal_definitions
    definitions.update(terminal_definitions())
    from .unified_session_input import definitions as input_definitions
    definitions.update(input_definitions())
    from .unified_session_presentation import definitions as presentation_definitions
    definitions.update(presentation_definitions())
    from .unified_connectors import definitions as connector_definitions
    definitions.update(connector_definitions())
    from .unified_bulk import definitions as bulk_definitions
    definitions.update(bulk_definitions())
    return definitions

def metadata():
    from .local_control_service import definitions
    from .controller_http import TOOLS, OWNERS, ProtectedOperations
    from .controller_paths import PATHS
    operations={}
    for operation,(tool,description,schema,handler,readonly) in definitions().items():
        operations.setdefault(operation,{})['local']={'schema':schema,'mcp':tool,'readonly':readonly,'admission':'authenticated_controller_transport_required' if operation.startswith(('connectors.grants.','programs.bulk.')) else 'same_user_private_connection','available':not operation.startswith(('connectors.grants.','programs.bulk.'))}
    for tool,(operation,schema) in TOOLS.items():
        path = PATHS.get(operation, operation)
        operations.setdefault(path, {})['protected'] = {
            'schema': schema, 'mcp': tool,
            'required_scope': ProtectedOperations.READ_POLICIES[operation][0],
            'admission': 'fresh_authenticated_actor_and_exact_target',
            'supported_registration': True,
        }
    from .unified_connectors import delegated_content_scope
    for operation,transports in operations.items():
        if 'protected' in transports:
            policy=transports['protected']
            extra=delegated_content_scope(OWNERS[operation])
            policy['delegated_required_scopes']=sorted(set(filter(None,(policy['required_scope'],extra))))
    return dict(schema_version=1,families=list(FAMILIES),operations=operations,
                admission='Transport-owned identity and permission checks remain authoritative.',
                compatibility='Canonical controller operations retain their original owners and receipts.',
                capability_notes='Registration is not current target readiness. Harness-specific capability and exact target observation remain required; unsupported actions never fall back.')

def _subs(parser):
    return next((a for a in parser._actions if isinstance(a,argparse._SubParsersAction)),None)

def _parser(parser,path):
    for part in path:
        action=_subs(parser)
        if action is None or part not in action.choices:return None
        parser=action.choices[part]
    return parser

def apply_cli(parser):
    parser._unified_direct_paths = set()
    sources={path:deepcopy(_parser(parser,source)) for path,source in CLI_ALIASES.items() if _parser(parser,source)}
    for path,source in sorted(sources.items(),key=lambda item:len(item[0])):
        parent=parser
        for part in path[:-1]:
            action=_subs(parent) or parent.add_subparsers(dest='_unified_'+part,required=True)
            parent=action.choices.get(part) or action.add_parser(part)
        action=_subs(parent) or parent.add_subparsers(dest='_unified_action',required=True)
        if path[-1] not in action.choices:action.add_parser(path[-1],parents=[source],add_help=False)
    connectors=_parser(parser,('connectors',))
    serve=_subs(connectors).add_parser('serve',help='serve the external OAuth MCP connector from private host policy')
    serve.add_argument('--config',type=__import__('pathlib').Path,required=True)
    serve.set_defaults(_external_connector=True)
    environment=_parser(parser,('environment',));action=_subs(environment)
    for verb in ('snapshot','children'):
        item=action.add_parser(verb)
        item.set_defaults(_unified_operation='environment.'+verb)
        if verb=='children':item.add_argument('resource_id')
    action.add_parser('capabilities',help='discover canonical operation contracts and transport capabilities')
    from .local_control_service import definitions
    entries=dict(definitions())
    from .controller_http import TOOLS
    from .controller_paths import PATHS
    for tool,(legacy,schema) in TOOLS.items():
        operation=PATHS.get(legacy, legacy)
        if operation not in entries:
            entries[operation]=(tool,'Authenticated canonical controller operation.',schema,None,False)
    for operation,(tool,description,schema,handler,readonly) in entries.items():
        if operation.split('.')[0] not in FAMILIES or _parser(parser,operation.split('.')) is not None:continue
        parent=parser
        parts=operation.split('.')
        for part in parts[:-1]:
            children=_subs(parent) or parent.add_subparsers(dest='_unified_'+part,required=True)
            parent=children.choices.get(part) or children.add_parser(part)
        children=_subs(parent) or parent.add_subparsers(dest='_unified_action',required=True)
        item=children.add_parser(parts[-1],help=description)
        parser._unified_direct_paths.add(tuple(parts))
        item.set_defaults(_unified_operation=operation,_unified_fields=list(schema['properties']))
        item.add_argument('--arguments',type=__import__('json').loads,default={})
        if handler is None or operation.startswith(('connectors.grants.','programs.bulk.')):
            item.set_defaults(_unified_route='protected')
            item.add_argument('--controller-endpoint',required=True)
            item.add_argument('--controller-token-file',type=__import__('pathlib').Path,required=True)
            item.add_argument('--controller-transport',choices=('api','mcp'),default='api')
        for field,prop in schema['properties'].items():
            if field=='arguments':continue
            options=dict(default=argparse.SUPPRESS,dest=field)
            kind=prop.get('type')
            if kind in ('object','array'):options['type']=__import__('json').loads
            elif kind=='integer':options['type']=int
            elif kind=='number':options['type']=float
            elif kind=='boolean':options['action']=argparse.BooleanOptionalAction
            if 'enum' in prop:options['choices']=prop['enum']
            item.add_argument('--'+field.replace('_','-'),**options)
    def update_usage(node,prog):
        node.prog=prog
        children=_subs(node)
        if children is not None:
            children._prog_prefix=prog
            for name,child in children.choices.items():update_usage(child,prog+' '+name)
    for path in CLI_ALIASES:
        node=_parser(parser,path)
        if node is not None:update_usage(node,parser.prog+' '+' '.join(path))
    return parser

def expand_cli(argv,parser=None):
    import sys
    args=list(sys.argv[1:] if argv is None else argv);offset=0
    # Preserve global options; do not rewrite text in option values or prompts.
    while offset<len(args) and args[offset].startswith('-'):
        if args[offset]=='--wake-root':offset+=2
        elif args[offset].startswith('--wake-root='):offset+=1
        else:break
    rest=args[offset:]
    if rest==['environment','capabilities']:return args,True
    for path in getattr(parser, '_unified_direct_paths', ()):
        if rest[:len(path)]==list(path):return args,False
    for path,legacy in sorted(CLI_ALIASES.items(),key=lambda item:-len(item[0])):
        if rest[:len(path)]==list(path):return args[:offset]+list(legacy)+rest[len(path):],False
    return args,False
