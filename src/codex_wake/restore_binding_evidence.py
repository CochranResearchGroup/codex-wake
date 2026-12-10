"""Select recovery intent from scoped durable identities, independently of recency."""
from collections import Counter,defaultdict
from copy import deepcopy
from pathlib import Path

from .session_bindings import BindingHistory
from .session_binding_corrections import Corrections
from .session_catalog import recent


def _same(tab, target, *, generation=True,aliases=()):
    if tab.get('server')!=target.get('server'):
        return False
    if generation:
        if any(target.get('server_generation')==(epoch or tab.get('server_generation')) and
               (target.get('window_id'),target.get('pane_id'))==(window,pane) for epoch,window,pane in aliases):return True
        return (tab.get('server_generation')==target.get('server_generation') and
                tab.get('window_id')==target.get('window_id') and
                tab['panes'][0].get('pane_id')==target.get('pane_id'))
    return tab['session']==target.get('session') and tab['index']==target.get('index') and tab['title']==target.get('title')


def _recovered_views(root):
    """Qualified completed placement links a logical view to its replacement pane."""
    from .tab_recovery import _load
    result=defaultdict(set)
    directory=Path(root)/'tab-recovery'
    paths=[*directory.glob('restore-*.json'),*directory.glob('completed-*.json')]
    if len(paths)>1024:raise ValueError('Completed restore capacity exceeded')
    for path in paths:
        receipt=_load(path);selection=receipt.get('selection',{});rows=receipt.get('rows',[])
        key=selection.get('intended_attachment')
        if receipt.get('status')!='completed' or selection.get('source')!='manual_environment' or not key or len(rows)!=1:continue
        row=rows[0];actual=row.get('actual',{})
        if row.get('status')=='resumed' and actual.get('window_id') and actual.get('pane_id'):
            result[key].add((actual.get('server_generation') or receipt.get('target',{}).get('server_generation'),actual['window_id'],actual['pane_id']))
    return result


def _aliases(tab,recovered):
    from .restore_local import attachment_key
    pending=[(tab.get('server_generation'),tab.get('window_id'),tab['panes'][0].get('pane_id'))]
    seen=set(pending);result=set()
    while pending:
        epoch,window,pane=pending.pop()
        role=dict(tab,server_generation=epoch,window_id=window,panes=[dict(tab['panes'][0],pane_id=pane)])
        for generation,actual_window,actual_pane in recovered.get(attachment_key(role),()):
            target=(generation or epoch,actual_window,actual_pane)
            result.add(target)
            if target not in seen:seen.add(target);pending.append(target)
    return result


def overlay(root,tabs,native):
    """Return authoritative indices; unknown observations retain last confirmed intent."""
    recovered=_recovered_views(root)
    observations=BindingHistory(root).list()['bindings']
    corrections=Corrections(root).list()
    mirrors=Counter((r['native']['home'],r['identity']['conversation_id']) for r in native.values())
    selected=set()
    for i,record in native.items():
        tab=tabs[i];home=record['native']['home'];aliases=_aliases(tab,recovered)
        candidates=[]
        for row in observations:
            scope=row['scope'];location=row['location']
            target=dict(server=scope['server'],server_generation=scope['server_generation'],
                session=location['session_name'],window_id=location['window_id'],pane_id=location['pane_id'],
                index=int(location['window_index']) if str(location.get('window_index','')).isdigit() else None,title=location['window_name'])
            if (scope['home']!=home or scope['host']!=tab.get('host') or
                    scope['environment']!=tab.get('environment') or not _same(tab,target,aliases=aliases)):
                continue
            identifier=row.get('last_confirmed_conversation_id')
            if identifier:candidates.append((row.get('last_confirmed_sequence') or row['sequence'],identifier,row))
        latest=max(candidates,default=None,key=lambda x:x[0])
        manual=[r for r in corrections if r['home']==home and
                r['target'].get('host')==tab.get('host') and r['target'].get('environment')==tab.get('environment') and
                (_same(tab,r['target'],aliases=aliases) or _same(tab,r['target'],generation=False))]
        correction=max(manual,default=None,key=lambda x:x['sequence'])
        if correction and (latest is None or latest[0]<=correction.get('binding_sequence',latest[0])):
            identifier=correction['conversation_id'];evidence='operator_correction';proof=correction['receipt_id']
        elif latest:
            # Re-observing the unchanged pin before a gap is not post-pin proof.
            # Leave that case to legacy candidate reconciliation, which holds
            # newer unassigned work instead of silently reopening the old ID.
            if (not correction and latest[1]==record['identity']['conversation_id']
                    and latest[2]['state']!='confirmed'
                    and mirrors[home,latest[1]]==1):continue
            identifier=latest[1];evidence='confirmed_tab_history';proof=latest[2]['attachment_key']
        elif mirrors[home,record['identity']['conversation_id']]>1:
            identifier=record['identity']['conversation_id'];evidence='saved_intentional_mirror';proof=None
        else:continue
        catalog=recent(home,thread_id=identifier,archived=True,limit=1)
        selected.add(i)
        if not catalog['complete'] or len(catalog['sessions'])!=1:
            tab['binding_resolution_error']='recorded_conversation_unavailable';continue
        session=catalog['sessions'][0];previous=record['identity']['conversation_id']
        tab['panes']=deepcopy(tab['panes'])
        tab['panes'][0]['binding'].update(conversation_id=identifier,root=session['cwd'])
        tab['panes'][0]['cwd']=session['cwd']
        tab['binding_selection']=dict(source='native_catalog',evidence=evidence,proof=proof,
            previous_conversation_id=previous,selected_conversation_id=identifier)
        if evidence=='confirmed_tab_history':
            row=latest[2];location=row['location']
            tab['binding_selection']['attachment']=dict(server_generation=row['scope']['server_generation'],
                window_id=location['window_id'],pane_id=location['pane_id'])
    return selected
