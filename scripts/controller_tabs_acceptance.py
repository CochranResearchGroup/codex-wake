#!/usr/bin/env python3
"""Installed-only public presentation acceptance on an isolated tmux server.

Generated OAuth credential stays in the private disposable fixture. No provider,
production terminal, native shared service or running peer is touched.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def main():
    from codex_wake.controller_auth import OAuthAuthority
    import codex_wake.controller_tabs as source
    executable = str(Path(sys.executable).parent / 'codex-wake')
    env = dict(os.environ)
    env.pop('PYTHONPATH',None)
    with tempfile.TemporaryDirectory(prefix='wake-tabs503-') as directory:
        root = Path(directory)/'wake'
        root.mkdir(mode=0o700)
        mux = str(Path(directory)/'tmux.sock')
        subprocess.run(['tmux','-S',mux,'new-session','-d','-s','fixture','sleep 60'],check=True)
        listener = None
        def cli(*args):
            if args and args[0] == 'tabs' and '--json' not in args:
                args = (*args, '--json')
            result = subprocess.run([executable,'--wake-root',str(root),*args],env=env,cwd=directory,text=True,capture_output=True,timeout=30)
            assert result.returncode==0,(result.stdout,result.stderr)
            return json.loads(result.stdout)
        try:
            config = root/'controller-tabs.json'
            config.write_text(json.dumps(dict(schema_version=1,workspaces={'fixture':dict(kind='byobu',socket_path=mux,session_id='$0',evidence_scope='disposable_fixture',privacy='safe')})))
            config.chmod(0o600)
            local = cli('tabs','list')
            target = local['resources'][0]['target']
            assert cli('tabs','show','--arguments',json.dumps(dict(workspace='fixture',selector='@0')))['resources'][0]['target']==target
            reserve = socket.socket();reserve.bind(('127.0.0.1',0));port=reserve.getsockname()[1];reserve.close()
            base = f'http://127.0.0.1:{port}'
            cli('controller','auth-configure','--issuer',base,'--resource',base+'/controller','--owner','fixture')
            auth = OAuthAuthority(root/'controller-auth/authority.sqlite',issuer=base,resource=base+'/controller')
            client = auth.register(dict(redirect_uris=['http://127.0.0.1/callback']))
            def token(scopes):
                verifier='v'*43
                challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
                grant={k:v for k,v in target.items() if k!='generation'}
                grants=[grant]+[dict(host=target['host'],environment=target['environment'],workspace=w,presentation='logical') for w in ('@views','@monitor','@policy','@recovery')]
                code=auth.authorize(subject='fixture',principal_kind='owner',client_id=client['client_id'],redirect_uri=client['redirect_uris'][0],resource=auth.resource,scopes=scopes,targets=grants,code_challenge=challenge)
                return auth.token(dict(grant_type='authorization_code',client_id=client['client_id'],code=code,code_verifier=verifier,redirect_uri=client['redirect_uris'][0],resource=auth.resource))['access_token']
            access=token(['observe','control'])
            observe=token(['observe'])
            token_file=Path(directory)/'caller.token';token_file.write_text(access);token_file.chmod(0o600)
            listener=subprocess.Popen([executable,'--wake-root',str(root),'controller','serve','--port',str(port)],env=env,cwd=directory,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
            def http(path,value,bearer=access):
                try:
                    with urlopen(Request(base+path,data=json.dumps(value).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+bearer}),timeout=5) as response:
                        return response.status,json.load(response)
                except HTTPError as error:return error.code,json.load(error)
            for _ in range(100):
                try:
                    status,api=http('/operations',dict(operation='environment.tabs.list',arguments={}));break
                except OSError:time.sleep(.02)
            else:raise AssertionError('listener did not start')
            assert status==200 and api['result']['resources'][0]['target']==target,api
            remote=cli('controller','remote','--endpoint',base,'--token-file',str(token_file),'tabs.list')
            assert remote['result']['resources'][0]['target']==target
            def mcp(name,args):
                status,result=http('/mcp',dict(jsonrpc='2.0',id=1,method='tools/call',params=dict(name=name,arguments=args)))
                assert status==200,result
                return result['result']['structuredContent']
            assert mcp('wake_environment_tabs_show',dict(workspace='fixture',selector='@0'))['result']['resources'][0]['target']==target
            payload=dict(workspace='fixture',expected_target=target,pane='%0',lines=5)
            payload['_request']=dict(operation_id='capture',idempotency_key='capture',correlation_id='capture',binding='fixture',target=target)
            assert http('/operations',dict(operation='environment.tabs.capture',arguments=payload),observe)[0]==403
            captured=mcp('wake_environment_tabs_capture',payload)
            record=captured['result']['operation']
            assert record['phase']=='terminal' and record['result']['fallback'] is True,record
            local_grant = dict(subject='fixture-local',client_id='fixture-client',grant_id='fixture-local-grant',issuer=base,resource=auth.resource,
                scopes=['observe','control'],targets=[{k:v for k,v in target.items() if k!='generation'}]+[dict(host=target['host'],environment=target['environment'],workspace=w,presentation='logical') for w in ('@views','@monitor','@policy','@recovery')],expires_at=time.time()+600)
            messaging = root/'controller-messaging.json'
            messaging.write_text(json.dumps(dict(version=1,local_caller=local_grant)))
            messaging.chmod(0o600)
            local_payload = dict(payload,_request=dict(payload['_request'],operation_id='local-capture',idempotency_key='local-capture',correlation_id='local-capture'))
            local_capture = cli('tabs','capture','--arguments',json.dumps(local_payload))
            assert local_capture['result']['operation']['phase']=='terminal',local_capture
            from codex_wake.mcp_server import CommandRunner
            native,failed = CommandRunner(wake_root=root).call('wake_environment_tabs_capture',local_payload)
            assert not failed and native['result']['operation']['operation_id']=='local-capture',native
            same=http('/operations',dict(operation='environment.tabs.capture',arguments=payload))[1]
            assert same['result']['operation']['operation_id']==record['operation_id']
            saved=cli('tabs','view-save','errors','--filter','error=present','--group-by','harness')
            assert saved['result']['operation']['execution']=='completed',saved
            shown=http('/operations',dict(operation='environment.tabs.view-show',arguments=dict(name='errors')))
            assert shown[0]==200 and shown[1]['result']['view']['name']=='errors',shown
            assert mcp('wake_environment_tabs_view-list',{})['result']['views'][0]['name']=='errors'
            native_views,failed=CommandRunner(wake_root=root).call('wake_environment_tabs_view-show',dict(name='errors'))
            assert not failed and native_views['result']['view']['name']=='errors',native_views
            monitor=cli('tabs','monitor-start','--interval','.3','--probe-timeout','.5','--stale-after','2')
            assert monitor['result']['operation']['execution']=='completed',monitor
            try:
                status=cli('tabs','monitor-status')
                assert status['monitor']['status']=='running',status
                status,value=http('/operations',dict(operation='environment.tabs.monitor.status',arguments={}))
                assert status==200 and value['result']['monitor']['status']=='running',value
                observed=mcp('wake_environment_tabs_monitor_status',{})
                assert observed['result']['monitor']['status']=='running',observed
                configured=cli('tabs','policy-configure','--workspace','fixture','--debounce-seconds','0')
                assert configured['result']['operation']['execution']=='completed',configured
                assert cli('tabs','policy-status')['policy']['state']=='disabled'
                enabled=cli('tabs','policy-enable')
                assert enabled['result']['operation']['execution']=='completed',enabled
                assert mcp('wake_environment_tabs_policy_status',{})['result']['policy']['state']=='enabled'
                status,value=http('/operations',dict(operation='environment.tabs.policy.status',arguments={}))
                assert status==200 and value['result']['policy']['state']=='enabled',value
                assert cli('tabs','policy-pause')['result']['operation']['result']['policy']['state']=='paused'
                assert cli('tabs','policy-disable')['result']['operation']['result']['policy']['state']=='disabled'
                captured=cli('tabs','recovery-capture','--workspace','fixture','--capture-id','acceptance503')
                assert captured['result']['operation']['execution']=='completed',captured
                preview=cli('tabs','recovery-preview','--workspace','fixture','--capture-id','acceptance503')
                assert preview['status']=='ready',preview
                assert mcp('wake_environment_tabs_recovery_preview',dict(workspace='fixture',capture_id='acceptance503'))['result']['status']=='ready'
                assert mcp('wake_environment_tabs_recovery_status',{})['result']['captures'][0]['capture_id']=='acceptance503'
                restored=cli('tabs','recovery-apply','--workspace','fixture','--capture-id','acceptance503','--intent','acceptance503')
                assert restored['result']['operation']['execution']=='completed',restored
                assert restored['result']['operation']['result']['status']=='completed',restored


            finally:
                stopped=cli('tabs','monitor-stop')
                assert stopped['result']['operation']['execution']=='completed',stopped
            print(json.dumps(dict(status='passed',module=source.__file__,local_cli=True,remote_cli=True,oauth_api=True,mcp=True,observe_cannot_capture=True,retained_intent=True,native_mcp=True,local_mutation_cli=True,real_isolated_tmux=True,windows_matrix=False,saved_views=True,bounded_monitor=True,opt_in_policy=True,workspace_recovery_routing=True),sort_keys=True))
        finally:
            if listener:
                listener.terminate()
                try:listener.wait(timeout=5)
                except subprocess.TimeoutExpired:listener.kill();listener.wait()
            subprocess.run(['tmux','-S',mux,'kill-server'],check=False)


if __name__=='__main__': main()
