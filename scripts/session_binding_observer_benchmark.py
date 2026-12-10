"""Forty-tab incremental observer persistence benchmark; no native client claim."""
import argparse
import json
from pathlib import Path
import resource
import tempfile
import time
from unittest.mock import patch

from codex_wake.session_binding_observer import BindingObserver
from codex_wake.sessions import build_snapshot


def run(candidate):
    ids=['01a25d06-adf8-79b0-b9f2-%012x'%i for i in range(41)]
    threads=[dict(id=x,cwd='/work',name='Shared') for x in ids]
    panes=[dict(window_id='@'+str(i),pane_id='%'+str(i),client_pid=i+1,client_start_time_ticks='4',
                pane_title=ids[i],pane_current_path='/work',window_name='Shared') for i in range(40)]
    scope=dict(host='fixture',environment='linux',home='/private/home',endpoint='unix:///private/native',server='/private/tmux',server_generation='birth')
    sources=dict(app_server=dict(availability='available',home=scope['home'],endpoint=scope['endpoint']),tmux=dict(availability='available'))
    def io():return {k:int(v) for k,v in (line.split(':') for line in Path('/proc/self/io').read_text().splitlines())}
    with tempfile.TemporaryDirectory() as root, patch('codex_wake.session_binding_observer._scope',return_value=scope):
        owner=BindingObserver(root,servers=[scope['server']])
        def one():
            snapshot=build_snapshot(threads,panes,sources)
            if candidate:owner.observe(snapshot,scope['server'])
        one()
        results={}
        for mode,count in [('idle',20),('change',10)]:
            before=io();cpu=time.process_time()
            for i in range(count):
                if mode=='change':panes[0]['pane_title']=ids[40] if i%2==0 else ids[0]
                one()
            elapsed=time.process_time()-cpu;after=io()
            results[mode]=dict(passes=count,cpu_seconds=elapsed,io={k:after[k]-before[k] for k in after})
        results['getrusage_peak_rss_bytes']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024
        memory={line.split(':',1)[0]:line.split(':',1)[1].strip() for line in Path('/proc/self/status').read_text().splitlines() if ':' in line}
        results['proc_memory']={key:memory[key] for key in ('VmRSS','VmHWM','VmSize','VmPeak')}
        results['peak_rss_bytes']=int(memory['VmHWM'].split()[0])*1024
        results['workload']=dict(tabs=40,native_clients=0,native_connections=0,terminal_queries=0,metadata_queries=0,scope='incremental persistence seam only')
        return results

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--candidate',action='store_true');args=parser.parse_args()
    print(json.dumps(run(args.candidate),sort_keys=True))
