"""Provider-free real native recovery after the saved stock path has disappeared."""
import hashlib
import json
from pathlib import Path
import subprocess
import time


def retired_build_case(tmux, bindings, ids, windows, workspace, report, cli, root, env, prefix, wake, binary, endpoint):
    from codex_wake.environment_roster import EnvironmentRoster
    home=Path(env['CODEX_HOME'])
    manifest=root/'builds.json'
    # An explicit existing host selection is sufficient; no version comparison.
    manifest.write_text(json.dumps(dict(schema_version=1,builds=dict(stock=dict(
        executable=str(binary.resolve()),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
        selection='pinned',upstream_version='unseen-capability-qualified',revision='acceptance-selected',
        source='https://github.com/openai/codex/releases/download/fixture/native')))))
    with (wake/'controller-accounts.toml').open('a') as stream:
        stream.write('\n[builds]\nmanifest='+json.dumps(str(manifest))+'\n')
    sample=cli('monitor-status')['snapshot']
    changed=False
    for resource in sample['resources']:
        for pane in resource.get('traits',{}).get('panes',[]):
            binding=pane.get('binding') or {}
            if binding.get('conversation_id')==ids[0]:
                binding['native_source']['executable']=str(root/'packages/standalone/releases/retired-fixture/bin/codex')
                binding['native_source']['build_sha256']='a'*64
                changed=True
    assert changed,'Exact captured native source missing'
    EnvironmentRoster(wake).observe(sample,sample['resources'])
    def restore(*argv):
        return json.loads(subprocess.check_output([str(prefix/'bin/codex-wake'),'--wake-root',str(wake),
            'restore','--session','fixture',*argv,'--json'],env=env,text=True,timeout=30))
    state=restore('--state','latest')['selected_state']
    current=restore('--state',state,'--title','native-0','--preview')['outcomes'][0]
    assert current['status']=='already_attached' and current['conversation_id']==ids[0],current
    report['checks'].append('current-native-client-recognized-with-retired-captured-build')
    target=windows[0]
    tmux('respawn-pane','-k','-t',target,'-c',str(workspace),"env PS1='fixture$ ' bash --noprofile --norc -i")
    until=time.monotonic()+10
    while bindings().get(ids[0]):
        assert time.monotonic()<until,'Original fixture native client did not detach'
        time.sleep(.05)
    before=tmux('list-windows','-t','fixture','-F','#{window_id} #{window_name}')
    preview=restore('--state',state,'--title','native-0','--preview')['outcomes'][0]
    assert preview['status']=='restoreable' and preview['conversation_id']==ids[0],preview
    applied=restore('--state',state,'--title','native-0')['outcomes'][0]
    assert applied['status']=='resumed' and applied['actual']['window_id']==target,applied
    assert tmux('list-windows','-t','fixture','-F','#{window_id} #{window_name}')==before
    again=restore('--state',state,'--title','native-0')['outcomes'][0]
    assert again['status']=='already_attached' and len(bindings()[ids[0]])==1,again
    report['checks']+=['retired-captured-build-resumes-exact-thread-in-former-tab',
        'selected-capable-build-with-unseen-version-is-accepted',
        'restore-repeat-reuses-one-client-with-no-new-or-renamed-tabs']
    pane=bindings()[ids[0]][0]
    client_pid=tmux('display-message','-p','-t',pane,'#{pane_pid}')
    # Resolve the native descendant from the public observation rather than
    # treating the shell wrapper as an executable identity.
    from codex_wake.sessions import observe
    view=observe(endpoint=endpoint,socket_path=str(root/('tmux-'+str(__import__('os').getuid()))/'default'),timeout=3,shell_metadata=True)
    matches=[a for row in view['sessions'] if row['thread_id']==ids[0] for a in row['attachments']]
    assert len(matches)==1
    assert (Path('/proc')/str(matches[0]['client_pid'])/'exe').samefile(binary)
    report['checks'].append('restored-client-executable-matches-current-selected-native')
    report['restored_fixture_pane_pid']=int(client_pid)
