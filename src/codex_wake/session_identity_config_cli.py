"""Shared operation definitions and CLI adapter for native identity settings."""
import json

from .managed_inventory import InventoryError
from .session_identity_config import IdentityConfiguration
from .shortcut_store import default_root

PREFIX='environment.discovery.identity_configuration.'


def definitions():
    text=dict(type='string',minLength=1,maxLength=256)
    result={}
    for verb in ('preview','apply','rollback'):
        properties=dict(account=text,channel=dict(type='string',enum=['stock','modded']))
        required=['account']
        if verb=='apply':properties['expected_snapshot']=dict(type='string',pattern='^[a-f0-9]{64}$');required.append('expected_snapshot')
        if verb=='rollback':properties['receipt_id']=dict(type='string',pattern='^[a-f0-9]{64}$');required.append('receipt_id')
        result[PREFIX+verb]=('wake_environment_discovery_identity_configuration_'+verb,
            'Preview or reversibly configure stock session identity output in registered homes; running clients are never restarted.',
            dict(type='object',properties=properties,required=required,additionalProperties=False),verb=='preview')
    return result


def execute(root,operation,arguments,*,authorize=None):
    from jsonschema import Draft202012Validator
    definition=definitions().get(operation)
    if not definition or not Draft202012Validator(definition[2]).is_valid(arguments):
        raise InventoryError('invalid_argument','identity configuration arguments do not match schema')
    return IdentityConfiguration(default_root(root),authorize=authorize).execute(operation.rsplit('.',1)[1],arguments)


def add_parser(commands):
    parser=commands.add_parser('identity-config',help='preview or configure native session identity for subsequent launches')
    actions=parser.add_subparsers(dest='identity_config_command',required=True)
    for verb in ('preview','apply','rollback'):
        child=actions.add_parser(verb)
        child.add_argument('--account',required=True,help='existing registered account/store selector')
        child.add_argument('--channel',choices=('stock','modded'),default='stock')
        if verb=='apply':child.add_argument('--expected-snapshot',required=True)
        if verb=='rollback':child.add_argument('--receipt-id',required=True)
        child.add_argument('--json',dest='as_json',action='store_true')


def command(args):
    try:
        values={key:getattr(args,key) for key in ('account','channel','expected_snapshot','receipt_id') if getattr(args,key,None) is not None}
        value=execute(getattr(args,'wake_root',None),PREFIX+args.identity_config_command,values)
    except (ValueError,OSError) as error:
        value=dict(status='held',reason=getattr(error,'code','configuration_unavailable'),message=str(error))
    if args.as_json:print(json.dumps(value,sort_keys=True))
    else:
        print('Identity configuration: '+value['status'])
        if value.get('reason'):print('Reason: '+value['reason'])
        if value.get('snapshot'):print('Snapshot: '+value['snapshot'])
        if value.get('receipt_id'):print('Receipt: '+value['receipt_id'])
        if value.get('proposed_title_items'):print('Title items: '+', '.join(value['proposed_title_items']))
        if value.get('activation'):print('Activation: next normal launch; running clients unchanged')
    return 5 if value['status']=='held' else 0
