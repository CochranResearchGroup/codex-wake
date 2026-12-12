"""One-to-one inferred recovery; recorded/native identities always reserve first."""
from pathlib import Path

SHELL_OR_CODEX={'zsh','bash','sh','dash','ksh','fish','codex','codex-cli'}


def view_eligible(view):
    if len(view['panes'])!=1 or view.get('app_owner') or view.get('linked'):return False
    pane=view['panes'][0];command=pane.get('command')
    if command in ('ssh','mosh','tmux','byobu'):return False
    if command in SHELL_OR_CODEX:return True
    try:return (Path('/proc')/str(pane['pid'])/'exe').resolve(strict=True).name in SHELL_OR_CODEX
    except (KeyError,OSError):return False


def _resume_intent(pane,identifier,home,control):
    """Corroborate an explicit stock resume request, without calling it ID output."""
    import os
    from .process import process_identity
    from .restore_local import _client_scope
    try:
        pid=int(pane['client_pid']);birth=process_identity(pid);process=Path('/proc')/str(pid)
        argv=[os.fsdecode(a) for a in (process/'cmdline').read_bytes().split(b'\0') if a]
        if (not birth or str(birth['start_time_ticks'])!=str(pane['client_start_time_ticks'])
                or process.stat().st_uid!=os.getuid() or 'resume' not in argv):return False
        requested=argv[argv.index('resume')+1:]
        return identifier in requested and _client_scope(process,dict(codex_home=str(home),app_server='unix://'+str(control)),identifier)
    except (OSError,KeyError,ValueError,TypeError):return False


def allocate(root, home, cwd, server, session, generation, views, catalog, *, claims=None):
    """Return assignments, unused IDs and owned stages, without terminal effects."""
    from .session_bindings import BindingHistory
    from .session_binding_corrections import Corrections
    from .process import process_identity
    from .environment_roster import EnvironmentRoster
    from .restore_recent import _pending
    stages=[]
    pending=_pending(EnvironmentRoster(root),staging=stages)
    excluded=set()
    for v in views:
        if len(v['panes'])!=1:continue
        pane=v['panes'][0]
        if any(r['server_generation']==generation and r['window_id']==v['window_id']
               and r['pane_id']==pane.get('pane_id') and str(r['pane_pid'])==str(pane.get('pid'))
               and process_identity(int(r['pane_pid']))==dict(start_time_ticks=int(r['start_ticks']),boot_id=r['boot_id']) for r in stages):
            excluded.add(v['window_id'])
    eligible=[v for v in views if v['server']==server and v['session']==session
              and v['window_id'] not in excluded and view_eligible(v) and v['panes'][0].get('cwd')==cwd]
    if len(eligible)>128:raise ValueError('Current recovery view capacity exceeded')
    physical={(v['window_id'],v['panes'][0].get('pane_id')):v for v in eligible}
    chosen=dict(claims or {});ranks={};reserved=set()
    for row in BindingHistory(root).list()['bindings']:
        scope=row['scope'];location=row['location'];identifier=row.get('last_confirmed_conversation_id')
        key=(location['window_id'],location['pane_id'])
        if (identifier and scope['home']==str(home) and scope['server']==server
                and scope['server_generation']==generation):
            reserved.add(identifier)
            if key in physical and row.get('last_confirmed_sequence',0)>ranks.get(key,0):
                chosen[key[0]]=(identifier,'confirmed_tab_history');ranks[key]=row['last_confirmed_sequence']
    for row in Corrections(root).list(home):
        target=row['target'];key=(target['window_id'],target['pane_id'])
        if (target['server']==server and target['server_generation']==generation and key in physical
                and row['cwd']==cwd and target['process']==process_identity(int(physical[key]['panes'][0]['pid']))):
            chosen[key[0]]=(row['conversation_id'],'operator_correction');reserved.add(row['conversation_id'])
    # Live exact identity supersedes historical claims and excludes attachments
    # in other tabs/sessions from this inferred pool. No TUI output scraping.
    control=Path(home)/'app-server-control/app-server-control.sock'
    if control.exists():
        from .sessions import observe
        live=observe(endpoint='unix://'+str(control),socket_path=server,timeout=3,shell_metadata=True)
        if live.get('sources',{}).get('app_server',{}).get('home')==str(home):
            for row in live['sessions']:
                if row.get('cwd')!=cwd:continue
                identifier=row['thread_id']
                for pane in row['attachments']:
                    evidence=('current_native_binding' if row.get('binding_status')=='identity_matched' else
                              'native_resume_intent' if row.get('binding_status')=='metadata_matched'
                              and _resume_intent(pane,identifier,home,control) else None)
                    if not evidence:continue
                    reserved.add(identifier)
                    if (pane['window_id'],pane['pane_id']) in physical:
                        chosen[pane['window_id']]=(identifier,evidence)
    for key,attempts in pending.items():
        for _,record in attempts:
            if record['native']['home']==str(home) and record['identity']['root']==cwd:
                identifier=record['identity']['conversation_id'];reserved.add(identifier)
                targets=[v for v in eligible if v.get('logical_tab_key')==key]
                if len(attempts)==1 and len(targets)==1:
                    chosen[targets[0]['window_id']]=(identifier,'interrupted_restore')
    reserved.update(value[0] for value in chosen.values())
    pool=[row['id'] for row in catalog if row['id'] not in reserved]
    for view in sorted(eligible,key=lambda v:(v['index'],v['window_id'])):
        if view['window_id'] not in chosen and pool:
            chosen[view['window_id']]=(pool.pop(0),'current_cwd_recency')
    return chosen,pool,excluded


def group_plan(root,tabs,members,native,fresh,home,cwd,catalog,pending,authoritative):
    """Assign saved views and expose current shell views absent from an old pin."""
    from copy import deepcopy
    from .restore_local import LocalRecovery
    from .restore_recent import _logical_key
    plans={};extras=[]
    for server,session in sorted({(tabs[i]['server'],tabs[i]['session']) for i in members}):
        candidates=[i for i in members if (tabs[i]['server'],tabs[i]['session'])==(server,session)]
        scoped=[i for i in candidates if i not in authoritative]
        template=tabs[candidates[0]]
        views=[deepcopy(v) for v in fresh if v['server']==server and v['session']==session
               and [p.get('cwd') for p in v['panes']]==[cwd] and view_eligible(v)]
        if not views:continue
        runtime=LocalRecovery(root).runtime(template);context=runtime.context(template['workspace'])
        for v in views:
            v['server_generation']=context['server_generation']
            role=dict(template,**{k:v[k] for k in ('server','session','index','title','window_id')},server_generation=context['server_generation'])
            v['logical_tab_key']=_logical_key(role,native[candidates[0]])
        assignments,pool,excluded=allocate(root,home,cwd,server,session,context['server_generation'],views,catalog)
        protected={tabs[i]['panes'][0]['binding']['conversation_id'] for i in authoritative
                   if tabs[i]['panes'][0].get('binding',{}).get('home')==home}
        available=[v for v in views if v['window_id'] not in excluded and assignments.get(v['window_id'],(None,))[0] not in protected]
        used=set();destinations={}
        for i in sorted(scoped,key=lambda i:tabs[i]['index']):
            tab=tabs[i]
            interrupted=pending.get(_logical_key(tab,native[i]))
            matches=[]
            for v in available:
                if v['window_id'] in used:continue
                stable=tab.get('server_generation')==context['server_generation'] and tab.get('window_id')==v['window_id']
                identifier,proof=assignments.get(v['window_id'],(None,'current_cwd_recency'))
                if interrupted:
                    # A prior launch owns its original view, not every later
                    # attachment that happens to use the same conversation.
                    if not stable or proof!='current_cwd_recency' and identifier!=interrupted[0][1]['identity']['conversation_id']:continue
                    matches.append(v)
                elif stable or tab['title']==v['title'] or proof!='current_cwd_recency' and identifier==native[i]['identity']['conversation_id']:
                    matches.append(v)
            if matches:
                destination=min(matches,key=lambda v:(v['index']!=tab['index'],v['index']))
                destinations[i]=destination;used.add(destination['window_id'])
        for i in sorted(scoped,key=lambda i:tabs[i]['index']):
            if i in destinations or pending.get(_logical_key(tabs[i],native[i])):continue
            remaining=[v for v in available if v['window_id'] not in used
                       and assignments.get(v['window_id'],(None,'current_cwd_recency'))[1]=='current_cwd_recency']
            if remaining:
                destinations[i]=remaining[0];used.add(remaining[0]['window_id'])
        for i,v in destinations.items():
            plans[i]=(assignments.get(v['window_id'],(None,'current_cwd_recency')),v)
        for i in scoped:
            if i not in destinations and not pending.get(_logical_key(tabs[i],native[i])):
                plans[i]=((pool.pop(0) if pool else None,'current_cwd_recency'),None)
        for v in available:
            if v['window_id'] in used or v['window_id'] not in assignments:continue
            identifier,evidence=assignments[v['window_id']]
            tab=deepcopy(template)
            for field in ('logical_id','binding_resolution_error','assignment_reason','destination_window','allow_mirror'):
                tab.pop(field,None)
            tab.update({k:v[k] for k in ('server','session','index','title','window_id')})
            tab['server_generation']=context['server_generation'];tab['panes'][0].update(pane_id=v['panes'][0]['pane_id'],cwd=cwd)
            tab['panes'][0]['binding']['conversation_id']=identifier
            tab['requested_destination']=dict(index=v['index'],title=v['title'])
            tab['binding_selection']=dict(source='native_catalog',evidence=evidence,
                previous_conversation_id=None,selected_conversation_id=identifier,
                logical_tab_key=_logical_key(tab,native[candidates[0]]),
                attachment=dict(server_generation=context['server_generation'],window_id=v['window_id'],pane_id=v['panes'][0]['pane_id']))
            extras.append(tab)
    return plans,extras
