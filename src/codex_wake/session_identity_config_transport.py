"""Registered identity configuration through existing discovery transports."""
from .session_identity_config_cli import definitions, execute
from .managed_inventory import InventoryError


def tool_specs():
    return {tool:('environment.discovery','identity_configuration.'+op.rsplit('.',1)[1],description,
                  schema['properties'],schema['required'],readonly)
            for op,(tool,description,schema,readonly) in definitions().items()}


def protected_operations():
    def invoke(authority,operations,token,operation,arguments):
        if operations.inventory is None:
            raise InventoryError('configuration_unavailable','Registered account owner is unavailable')
        required='observe' if operation.endswith('.preview') else 'admin'
        def authorize(targets):
            from .controller_http import permitted
            from .controller_auth import AuthError
            from .unified_connectors import check_action
            actor=authority.authenticate(token)
            check_action(actor,operation)
            if required not in actor.scopes:raise AuthError('insufficient_scope')
            if not targets or not all(permitted(actor,target) for target in targets):
                raise InventoryError('target_denied','Grant must cover every affected registered home')
        return execute(operations.inventory.root,operation,arguments,authorize=authorize)
    return {op:(tool,schema,'observe' if readonly else 'admin',invoke)
            for op,(tool,description,schema,readonly) in definitions().items()}
