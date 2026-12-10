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
        report['binding_observer']=dict(native_clients=3,terminal_windows=len(before.splitlines()),costs=observer.status()['costs'],history_events=len(store.history(key)['events']))
        report['checks'].extend(['retained-feed-disconnect-withdraws-live-binding','already-loaded-resume-while-disconnected-converges-without-event-replay','observer-restart-withdraws-persisted-confidence-before-reconciliation','unchanged-binding-no-duplicate-transition','one-retained-native-endpoint-window-names-preserved'])
    finally:observer.close()
