"""Identity settings journey through the existing installed native/tmux fixture."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import time
import tomllib


def identity_config_case(tmux, ids, windows, workspace, report, root, env, wake, binary, endpoint):
    from codex_wake.controller_accounts import _set_registry_value
    from codex_wake.session_identity_config_cli import execute, PREFIX
    from codex_wake.session_binding_cli import request
    from codex_wake.managed_inventory import InventoryError
    home=Path(env['CODEX_HOME']);config=home/'config.toml';original=config.read_bytes()
    version=subprocess.check_output([str(binary),'--version'],text=True).strip().removeprefix('codex-cli ')
    manifest=root/'identity-builds.json'
    manifest.write_text(json.dumps(dict(schema_version=1,builds=dict(stock=dict(
        executable=str(binary),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
        upstream_version=version,revision='stock-identity-acceptance',selection='pinned',
        source='https://github.com/openai/codex/releases/download/rust-v'+version+'/qualified-fixture')))))
    registry=wake/'controller-accounts.toml';registry.write_text(registry.read_text()+'\n[builds]\nmanifest='+json.dumps(str(manifest))+'\n')
    def op(verb,**arguments):return execute(wake,PREFIX+verb,dict(account='test',**arguments))
    def layout():return tmux('list-windows','-t','fixture','-F','#{window_id}:#{window_name}').splitlines()
    def clients():return tmux('list-panes','-a','-F','#{pane_id}:#{pane_pid}').splitlines()
    before=layout();before_clients=clients()
    preview=op('preview')
    assert preview['title_items']==['activity','thread-name','project-name'],preview
    assert preview['proposed_title_items']==['activity','thread-name','project-name','session-id'],preview
    assert config.read_bytes()==original and clients()==before_clients and layout()==before
    applied=op('apply',expected_snapshot=preview['snapshot'])
    assert applied['activation']=='next_normal_launch' and applied['pending_activation'] and not applied['running_clients_restarted']
    assert clients()==before_clients and layout()==before
    after=config.read_bytes();modified=config.stat().st_mtime_ns
    repeated=op('apply',expected_snapshot=preview['snapshot'])
    assert repeated['status']=='unchanged' and config.read_bytes()==after and config.stat().st_mtime_ns==modified
    op('rollback',receipt_id=applied['receipt_id'])
    assert config.read_bytes()==original
    custom=_set_registry_value(original.decode(),'tui','terminal_title',['project-name','thread-name'])
    custom=_set_registry_value(custom,'tui','status_line',['model-name']).encode()
    config.write_bytes(custom)
    preview=op('preview')
    assert preview['title_items']==['project-name','thread-name'],preview
    applied=op('apply',expected_snapshot=preview['snapshot'])
    parsed=tomllib.loads(config.read_text())
    expected=tomllib.loads(custom.decode());expected['tui']['terminal_title']=['project-name','thread-name','session-id']
    assert parsed==expected
    assert clients()==before_clients and layout()==before
    # Ordinary stock invocation, deliberately outside any Wake launcher.
    created=tmux('new-window','-d','-P','-F','#{window_id}','-t','fixture:','-n','ordinary-client',
                 '-c',str(workspace),shlex.join([str(binary),'--remote',endpoint,'resume',ids[0],'--no-alt-screen']))
    try:
        deadline=time.monotonic()+15
        mux=str(root/('tmux-'+str(os.getuid()))/'default')
        while True:
            observed=request(wake,'list',home=str(home),app_server=endpoint,tmux_socket=mux)
            matches=[r for r in observed['bindings'] if r['location']['window_id']==created]
            if matches and matches[0]['state']=='confirmed' and matches[0]['conversation_id']==ids[0]:break
            assert time.monotonic()<deadline,('ordinary stock client identity unavailable',observed)
            time.sleep(.05)
        assert tmux('display-message','-p','-t',created,'#{window_name}')=='ordinary-client'
        assert len(layout())==len(before)+1
        assert config.read_bytes()!=custom
        op('rollback',receipt_id=applied['receipt_id'])
        assert config.read_bytes()==custom
    finally:
        tmux('kill-window','-t',created)
    assert layout()==before and clients()==before_clients
    stale=op('preview');config.write_bytes(custom+b'\n# concurrent operator edit\n')
    changed=config.read_bytes()
    try:op('apply',expected_snapshot=stale['snapshot'])
    except InventoryError as error:assert error.code=='stale_target'
    else:raise AssertionError('concurrent config edit was overwritten')
    assert config.read_bytes()==changed
    config.write_bytes(original)
    unsupported=json.loads(manifest.read_text());unsupported['builds']['stock']['upstream_version']='0.173.0';manifest.write_text(json.dumps(unsupported))
    held=op('preview');assert held['reason']=='unsupported_native_version' and not held['supported']
    assert config.read_bytes()==original and clients()==before_clients and layout()==before
    report['checks'].extend([
        'registered-native-default-title-items-retained-plus-one-session-id',
        'configuration-preview-no-native-file-or-client-change',
        'apply-retry-idempotent-and-exact-byte-rollback',
        'custom-title-order-statusline-and-existing-window-names-preserved',
        'running-client-processes-unchanged-activation-on-normal-stock-launch',
        'ordinary-stock-client-outside-wake-reports-exact-native-conversation',
        'concurrent-edit-held-without-clobbering-and-mismatched-version-held'])
