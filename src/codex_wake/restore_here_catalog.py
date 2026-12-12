"""Exact current-store fallback for an invoking tab absent from an older pin."""
import os
import shlex
import subprocess
import time
from pathlib import Path

from .build_commands import owner_from_root
from .managed_inventory import InventoryError
from .restore_local import LocalRecovery
from .restore_build import require_resume
from .tab_traits import _image_digest
from .restore_recent import _terminal_rows
from .runtime_identity_key import codex_identity
from .session_catalog import recent
from .shared_app_server import SharedAppServerReader


class UnboundSelectionError(ValueError):
    def __init__(self, message, root, template, target, accounts):
        super().__init__(message)
        self.recovery=dict(action='preview_and_choose_exact_session',terminal_effects=False,
            commands=[shlex.join(['codex-wake','--wake-root',str(root),'sessions','bindings','preview',
                '--home',account['home'],'--workspace',template['workspace'],'--pane',target['pane_id']])
                for account in accounts])


def _current_correction(root,template,target,context,pane):
    from .session_binding_corrections import Corrections
    from .process import process_identity
    expected=dict(host=template['host'],environment=template.get('environment',os.name),
        uid=os.getuid(),provider='codex',workspace=template['workspace'],server=target['server'],
        server_generation=context.get('server_generation'),session=target['session'],
        session_id=target['session_id'],window_id=target['window_id'],pane_id=target['pane_id'],
        process=process_identity(int(pane['pid'])))
    if not expected['server_generation'] or not expected['process']:return None
    matches=[r for r in Corrections(root).list() if r['cwd']==target.get('cwd') and
             all(r['target'].get(k)==v for k,v in expected.items())]
    homes={r['home'] for r in matches}
    if len(homes)>1:raise ValueError('Multiple native stores claim this current tab; choose an exact store association.')
    return max(matches,key=lambda r:r['sequence'],default=None)


def select_unbound(root, sessions, target):
    try:
        return _select_unbound(root,sessions,target)
    except (OSError,KeyError,TypeError,subprocess.SubprocessError):
        raise ValueError('Current native catalog binding evidence is unavailable; retry when the source is ready.') from None


def _select_unbound(root, sessions, target):
    templates=[tab for group in sessions for tab in group['tabs']
               if tab['server']==target['server'] and tab['session']==target['session']]
    if not templates:return None
    template=templates[0]
    runtime=LocalRecovery(root).runtime(template)
    context=runtime.context(template['workspace'])
    if context.get('session_id')!=target['session_id']:raise ValueError('Invoking terminal session changed.')
    current=[w for w in context['windows'] if w['window_id']==target['window_id']]
    if (len(current)!=1 or current[0].get('app_owner') or len(current[0]['panes'])!=1
            or current[0]['panes'][0]['pane_id']!=target['pane_id']):return None
    pane=current[0]['panes'][0]
    if pane.get('pane_current_command') in ('ssh','mosh','tmux','byobu'):return None
    if 'pane_pid' in target and str(pane['pid'])!=str(target['pane_pid']):
        raise ValueError('Invoking pane process changed during selection.')
    cwd=target.get('cwd')
    owner=owner_from_root(root)
    accounts=owner.accounts.execute('accounts.list',{})['accounts']
    if len(accounts)>128:raise ValueError('Registered account capacity exceeded.')
    correction=_current_correction(root,template,target,context,pane)
    peers=[row for row in _terminal_rows(target['server']) if any(p.get('cwd')==cwd for p in row['panes'])]
    candidates=[];seen=set()
    for account in accounts:
        home=Path(account['home']).resolve()
        if correction and str(home)!=correction['home']:continue
        if home in seen:continue
        seen.add(home)
        if not any(p.stem[6:].isdigit() for p in home.glob('state_*.sqlite')):continue
        for attempt in range(2):
            try:
                catalog=recent(home,cwd=cwd,thread_id=correction['conversation_id'] if correction else None,archived=bool(correction),limit=128)
                break
            except InventoryError as error:
                if attempt or error.code!='stale_cursor':raise
        if not catalog['complete']:raise ValueError('Current native catalog evidence is unavailable.')
        candidates.extend((account,home,row) for row in catalog['sessions'])
        if len({str(h) for _,h,_ in candidates})>1:
            raise UnboundSelectionError('Several native stores match this tab; select an exact store association.',root,template,target,accounts)
    if not candidates:return None
    account,home,_=candidates[0]
    from .restore_recency_assignment import allocate
    from .restore_recent import _logical_key
    scope_record=dict(native=dict(home=str(home)),identity=dict(root=cwd))
    for view in peers:
        role=dict(template,**{k:view[k] for k in ('server','session','index','title','window_id')},server_generation=context.get('server_generation'))
        view['logical_tab_key']=_logical_key(role,scope_record)
    assignment,_,_=allocate(root,home,cwd,target['server'],target['session'],context.get('server_generation'),
        peers,[r for _,_,r in candidates])
    selected=(correction['conversation_id'],'operator_correction') if correction else assignment.get(target['window_id'])
    if not selected:raise ValueError('No unused recent conversation is available for this tab.')
    session=next((r for _,_,r in candidates if r['id']==selected[0]),None)
    if session is None:raise ValueError('Recorded conversation is unavailable in the selected store.')
    endpoint='unix://'+str((home/'app-server-control/app-server-control.sock').resolve(strict=True))
    with SharedAppServerReader(endpoint,timeout=3) as reader:
        thread=reader.read_thread(session['id']);metadata=reader.server_metadata
    reported_home=metadata.get('codexHome')
    if not isinstance(reported_home,str) or not Path(reported_home).is_absolute():
        raise ValueError('Native server store metadata is unavailable.')
    if Path(reported_home).resolve()!=home:
        raise ValueError('Native server belongs to another store.')
    _,identifier,actual_cwd=codex_identity(thread,metadata)
    if identifier!=session['id'] or actual_cwd!=cwd:
        raise ValueError('Native conversation does not match this tab and catalog selection.')
    builds=owner.execute('builds.list',dict(account=account['id']))['builds']
    builds=[b for b in builds if b['name']=='stock' and b.get('status')!='held']
    if len(builds)!=1:raise ValueError('Selected native build is unavailable.')
    build=builds[0]['target']
    if _image_digest(Path(build['executable']),time.monotonic()+2)!=build['build_sha256']:
        raise ValueError('Selected native build bytes changed.')
    require_resume(dict(codex_path=build['executable']))
    binding=dict(runtime='codex',source='native_metadata',account=home.name,home=str(home),
        home_generation=account['target']['home_generation'],endpoint=endpoint,
        executable=build['executable'],build_sha256=build['build_sha256'],
        model_provider=thread['modelProvider'],conversation_id=identifier,root=cwd)
    tab=dict(workspace=template['workspace'],session=target['session'],server=target['server'],
        host=template['host'],environment=template.get('environment',os.name),presentation=template['presentation'],
        server_generation=context.get('server_generation'),window_id=target['window_id'],
        index=target['index'],title=target['title'],panes=[dict(pane_id=target['pane_id'],cwd=cwd,harness='codex',account=home.name,binding=binding)],
        binding_selection=dict(source='native_catalog',evidence='unbound_unique_catalog',assignment_evidence=selected[1],
            previous_conversation_id=None,selected_conversation_id=identifier,
            **({'recovery_association':correction['receipt_id']} if correction else {})))
    tab['binding_selection']['logical_tab_key']=_logical_key(tab,scope_record)
    return tab


def revalidate(root, tab):
    target=dict(server=tab['server'],session=tab['session'],session_id=tab['restore_target']['session_id'],
        window_id=tab['window_id'],pane_id=tab['panes'][0]['pane_id'],index=tab['index'],title=tab['title'],cwd=tab['panes'][0]['cwd'])
    selected=select_unbound(root,[dict(tabs=[tab])],target)
    if (not selected or selected['panes'][0]['binding']!=tab['panes'][0]['binding']
            or selected['binding_selection'].get('recovery_association')!=tab['binding_selection'].get('recovery_association')):
        raise ValueError('Unbound catalog selection changed during restore; rerun from the tab.')
