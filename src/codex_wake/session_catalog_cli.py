"""Native catalog public operation and CLI adapters."""
import json
import os
from pathlib import Path
import socket

from .managed_inventory import InventoryError
from .session_catalog import recent


def definitions():
    text = dict(type='string', minLength=1, maxLength=4096)
    properties = dict(home=text, cwd=text, archived=dict(type='boolean'), query=dict(type='string', maxLength=1024),
                      limit=dict(type='integer', minimum=1, maximum=500), cursor=text)
    return {'environment.discovery.catalog.'+verb: (
        'wake_environment_discovery_catalog_'+verb,
        'Read saved native conversation metadata without loading threads or starting clients.',
        dict(type='object', properties=dict(properties, **({'thread_id':text} if verb=='show' else {})),
             required=['home']+(['thread_id'] if verb=='show' else []), additionalProperties=False), True)
        for verb in ('list', 'show')}


def _validate(operation, arguments):
    from jsonschema import Draft202012Validator
    definition = definitions().get(operation)
    if not definition or not Draft202012Validator(definition[2]).is_valid(arguments):
        raise InventoryError('invalid_argument', 'Native catalog arguments do not match schema')


def execute(operation, arguments):
    _validate(operation, arguments)
    values = dict(arguments); home = values.pop('home')
    if operation.endswith('.show'):
        values['archived'] = True
    return recent(home, **values)


def add_parser(commands):
    parser = commands.add_parser('catalog', help='inspect recent saved native conversations without another utility')
    sub = parser.add_subparsers(dest='catalog_command', required=True)
    for verb in ('list', 'show'):
        child = sub.add_parser(verb)
        child.add_argument('--home', default=os.environ.get('CODEX_HOME', str(Path.home()/'.codex')))
        child.add_argument('--cwd')
        child.add_argument('--here', action='store_true')
        child.add_argument('--archived', action='store_true')
        child.add_argument('--query', default='')
        child.add_argument('--limit', type=int, default=100)
        child.add_argument('--cursor')
        if verb == 'show':
            child.add_argument('--thread-id', required=True)
        child.add_argument('--json', dest='as_json', action='store_true')


def command(args):
    values = {key:getattr(args,key) for key in ('home','cwd','archived','query','limit','cursor') if getattr(args,key,None) is not None}
    if args.here:
        if args.cwd:
            raise InventoryError('invalid_argument', '--here and --cwd are mutually exclusive')
        values['cwd'] = str(Path.cwd())
    if args.catalog_command == 'show':
        values['thread_id'] = args.thread_id
    result = execute('environment.discovery.catalog.'+args.catalog_command, values)
    if args.as_json:
        print(json.dumps(result, sort_keys=True))
    elif not result['complete']:
        print('Catalog unavailable: '+result['reason'])
    else:
        print('CONVERSATION ID                       UPDATED (MS)  NAME  CWD')
        for row in result['sessions']:
            print(f"{row['id']}  {row['updated_ms']}  {row['name'] or '(untitled)'}  {row['cwd']}")
        if result['next_cursor']:
            print('More results: use --cursor '+result['next_cursor'])
    return 0 if result['complete'] else 5


def tool_specs():
    return {tool:('environment.discovery','catalog.'+operation.rsplit('.',1)[1],description,
                  schema['properties'],schema['required'],readonly)
            for operation,(tool,description,schema,readonly) in definitions().items()}


def protected_operations():
    def invoke(authority, operations, token, operation, arguments):
        actor = authority.authenticate(token)
        _validate(operation, arguments)
        home = Path(arguments.get('home','')).expanduser().resolve()
        target = dict(home=str(home), account=home.name, uid=os.getuid(), provider='codex',
                      host=socket.gethostname(), environment=os.environ.get('WSL_DISTRO_NAME') or os.name)
        from .controller_http import permitted
        if not permitted(actor, target):
            raise InventoryError('target_denied', 'Selected Codex home is outside the caller grant')
        return execute(operation, arguments)
    return {op:(tool,schema,'observe',invoke) for op,(tool,description,schema,readonly) in definitions().items()}
