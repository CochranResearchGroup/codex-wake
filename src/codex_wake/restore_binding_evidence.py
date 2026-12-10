"""Select recovery intent from scoped durable identities, independently of recency."""
from collections import Counter
from copy import deepcopy

from .session_bindings import BindingHistory
from .session_binding_corrections import Corrections
from .session_catalog import recent


def _same(tab, target, *, generation=True):
    if tab.get('server')!=target.get('server'):
        return False
    if generation:
        return (tab.get('server_generation')==target.get('server_generation') and
                tab.get('window_id')==target.get('window_id') and
                tab['panes'][0].get('pane_id')==target.get('pane_id'))
    return tab['session']==target.get('session') and tab['index']==target.get('index') and tab['title']==target.get('title')


def overlay(root,tabs,native):
    """Return authoritative indices; unknown observations retain last confirmed intent."""
    observations=BindingHistory(root).list()['bindings']
    corrections=Corrections(root).list()
    mirrors=Counter((r['native']['home'],r['identity']['conversation_id']) for r in native.values())
    selected=set()
    for i,record in native.items():
        tab=tabs[i];home=record['native']['home']
        candidates=[]
        for row in observations:
            scope=row['scope'];location=row['location']
            target=dict(server=scope['server'],server_generation=scope['server_generation'],
                session=location['session_name'],window_id=location['window_id'],pane_id=location['pane_id'],
                index=int(location['window_index']) if str(location.get('window_index','')).isdigit() else None,title=location['window_name'])
            if (scope['home']!=home or scope['host']!=tab.get('host') or
                    scope['environment']!=tab.get('environment') or not _same(tab,target)):
                continue
            identifier=row.get('last_confirmed_conversation_id')
            if identifier:candidates.append((row.get('last_confirmed_sequence') or row['sequence'],identifier,row))
        latest=max(candidates,default=None,key=lambda x:x[0])
        manual=[r for r in corrections if r['home']==home and
                r['target'].get('host')==tab.get('host') and r['target'].get('environment')==tab.get('environment') and
                (_same(tab,r['target']) or _same(tab,r['target'],generation=False))]
        correction=max(manual,default=None,key=lambda x:x['sequence'])
        if correction and (latest is None or latest[0]<=correction.get('binding_sequence',latest[0])):
            identifier=correction['conversation_id'];evidence='operator_correction';proof=correction['receipt_id']
        elif latest:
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
    return selected
