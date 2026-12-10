"""Retained binding convergence in the isolated stock-native fixture."""
import time


def binding_observer_case(tmux, ids, windows, workspace, report, root, env, wake, binary, endpoint):
    from codex_wake.tab_observer import TabObserver
    from codex_wake.session_bindings import BindingHistory
    observer=TabObserver(wake,native_endpoints=[endpoint],settings=dict(health=False,errors=False,fallback_interval=.05))
    store=BindingHistory(wake)
    def target():
        return next((r for r in store.list()['bindings'] if r['location']['window_id']==windows[0]),None)
    def until(identifier):
        deadline=time.monotonic()+15
        while True:
            observer.tick()
            row=target()
            if row and row['state']=='confirmed' and row['conversation_id']==identifier:return row
            assert time.monotonic()<deadline,('retained observer did not converge',row,observer.status())
            time.sleep(.05)
    before=tmux('list-windows','-a','-F','#{window_id}:#{window_name}')
    try:
        original=until(ids[0]);key=original['attachment_key']
        feed=observer.native[endpoint]
        # Disconnect the sole metadata observer, while normal TUI clients stay live.
        feed.close();observer.native.pop(endpoint)
        observer.native_state.pop(endpoint,None);observer._source_lost(endpoint)
        assert target()['state']!='confirmed' and target()['last_confirmed_conversation_id']==ids[0]
        command='/resume '+ids[1]
        tmux('send-keys','-t',windows[0],'-l',command)
        deadline=time.monotonic()+5
        while command not in tmux('capture-pane','-p','-t',windows[0],'-S','-12'):
            assert time.monotonic()<deadline
            time.sleep(.05)
        tmux('send-keys','-t',windows[0],'Enter')
        # No observer poll/event replay during this already-loaded conversation switch.
        deadline=time.monotonic()+10
        while ids[1][:29] not in tmux('display-message','-p','-t',windows[0],'#{pane_title}'):
            assert time.monotonic()<deadline
            time.sleep(.05)
        recovered=until(ids[1]);assert recovered['process']==original['process']
        count=len(store.history(key)['events'])
        for _ in range(3):observer.tick()
        assert len(store.history(key)['events'])==count
        observer.close()
        observer=TabObserver(wake,native_endpoints=[endpoint],settings=dict(health=False,errors=False,fallback_interval=.05))
        assert target()['state']!='confirmed'
        restarted=until(ids[1]);assert restarted['attachment_key']==key
        assert len(observer.native)==1
        assert tmux('list-windows','-a','-F','#{window_id}:#{window_name}')==before
        tmux('respawn-pane','-k','-t',windows[0],'-c',str(workspace),'exec bash --noprofile --norc -i')
        deadline=time.monotonic()+10
        while target()['state']=='confirmed':
            observer.tick()
            assert time.monotonic()<deadline,('exited-client-binding-stayed-confirmed',target())
            time.sleep(.05)
        assert target()['last_confirmed_conversation_id']==ids[1]
        report['checks'].append('native-client-exit-shell-only-pane-withdraws-live-binding')
        report['binding_observer']=dict(native_clients=2,terminal_windows=len(before.splitlines()),costs=observer.status()['costs'],history_events=len(store.history(key)['events']))
        # Representative terminal cardinality with bounded stock native clients.
        # This deliberately does not claim forty native app-server clients.
        import resource
        from pathlib import Path
        from unittest.mock import patch
        extras=[]
        try:
            for index in range(40-len(before.splitlines())):
                extras.append(tmux('new-window','-d','-P','-F','#{window_id}','-t','fixture:',
                                   '-n','resource-'+str(index),'exec sleep 120'))
            observer.tick()
            def counters():
                return {k:int(v) for k,v in (line.split(':') for line in Path('/proc/self/io').read_text().splitlines())}
            def memory():
                return {line.split(':')[0]:line.split(':')[1].strip() for line in Path('/proc/self/status').read_text().splitlines() if line.startswith(('VmRSS:','VmHWM:'))}
            benchmark={}
            for mode in ('baseline','candidate'):
                benchmark[mode]={}
                context=patch.object(observer.binding_observer,'observe',return_value=None) if mode=='baseline' else __import__('contextlib').nullcontext()
                with context:
                    for workload,count in [('idle',20),('change',10)]:
                        io_before=counters();cpu=time.process_time();cost=dict(observer.costs)
                        native_before={key:feed.request_sequence for key,feed in observer.native.items()}
                        native_objects={key:id(feed) for key,feed in observer.native.items()}
                        terminal_owners={key:feed.status()['owned_pid'] for key,feed in observer.tmux.items()}
                        for index in range(count):
                            if workload=='change':tmux('select-pane','-t',extras[0],'-T','resource-'+mode+'-'+str(index))
                            # Force each representative reconciliation pass without
                            # sleeping or altering trusted service timestamps.
                            observer.last_inventory=-float('inf')
                            observer.tick()
                        io_after=counters()
                        benchmark[mode][workload]=dict(passes=count,cpu_seconds=time.process_time()-cpu,
                            io={k:io_after[k]-io_before[k] for k in io_before},memory=memory(),
                            native_protocol_requests={key:feed.request_sequence-native_before.get(key,0) for key,feed in observer.native.items()},
                            native_connections_replaced=sum(native_objects.get(key)!=id(feed) for key,feed in observer.native.items()),
                            terminal_owners_replaced=sum(terminal_owners.get(key)!=feed.status()['owned_pid'] for key,feed in observer.tmux.items()),
                            retained_terminal_feeds=len(observer.tmux),
                            costs={k:observer.costs[k]-cost[k] for k in cost if isinstance(cost[k],(int,float))})
                benchmark[mode]['getrusage_peak_rss_bytes']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024
            report['binding_observer_resources']=dict(tabs=40,native_clients=2,native_endpoints=len(observer.native),results=benchmark,
                limits='40 terminal windows; two stock native clients; forced scoped reconciliations, not40 native clients')
        finally:
            for window in extras:tmux('kill-window','-t',window)
        # Exercise real discovery reconfiguration before old feed-loss polling.
        tmux('new-session','-d','-s','observer-removed','-n','anchor','exec sleep 120')
        tmux('move-window','-s',windows[2],'-t','observer-removed:1')
        import json
        config=wake/'controller-tabs.json';configured=json.loads(config.read_text())
        removed_session=tmux('display-message','-p','-t','observer-removed:','#{session_id}')
        configured['workspaces']['removed']=dict(kind='tmux',socket_path=str(root/('tmux-'+str(__import__('os').getuid()))/'default'),session_id=removed_session)
        config.write_text(json.dumps(configured))
        deadline=time.monotonic()+10
        while True:
            observer.last_inventory=-float('inf');observer.tick()
            moved=next((r for r in store.list()['bindings'] if r['location']['window_id']==windows[2]),None)
            if moved and moved['state']=='confirmed' and moved['location']['session_id']==removed_session:break
            assert time.monotonic()<deadline,('moved observer client not qualified',moved)
            time.sleep(.05)
        tmux('kill-session','-t','observer-removed')
        configured['workspaces'].pop('removed');config.write_text(json.dumps(configured))
        deadline=time.monotonic()+5
        while True:
            observer.last_inventory=-float('inf');observer.tick()
            removed=store.show(moved['attachment_key'])['binding']
            if removed['state']!='confirmed':break
            assert time.monotonic()<deadline,('removed-session-binding-remained-confirmed',removed)
            time.sleep(.05)
        assert removed['last_confirmed_conversation_id']==ids[2]
        report['checks'].append('configuration-rebuild-with-deleted-session-withdraws-stale-client')
        tmux('kill-server')
        deadline=time.monotonic()+5
        while any(row['state']=='confirmed' for row in store.list()['bindings']):
            observer.tick()
            assert time.monotonic()<deadline, 'terminal source loss retained confirmed bindings'
            time.sleep(.05)
        report['checks'].append('terminal-server-loss-withdraws-all-live-certainty')
        report['checks'].extend(['retained-feed-disconnect-withdraws-live-binding','already-loaded-resume-while-disconnected-converges-without-event-replay','observer-restart-withdraws-persisted-confidence-before-reconciliation','unchanged-binding-no-duplicate-transition','one-retained-native-endpoint-window-names-preserved'])
    finally:observer.close()
