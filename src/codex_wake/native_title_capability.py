"""Provider-free, bounded native TUI title capability observation, cached by bytes."""
import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import tempfile
import sys
import uuid

from .session_bindings import title_identity
from .shortcut_store import locked, read, write

TITLE_ITEMS = ['activity','thread-name','project-name']
_CSI = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')
_OSC = re.compile(r'\x1b\][02];([^\x07\x1b]*)(?:\x07|\x1b\\)')


def _probe(binary, directory):
    if sys.platform != 'linux':
        return dict(supported=False,reason='native_title_probe_unavailable')
    import fcntl
    import pty
    import struct
    import termios
    canary='wake-title-probe-'+uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix='native-probe-',dir=directory) as temporary:
        root=Path(temporary);home=root/'home';work=root/'work';home.mkdir();work.mkdir()
        config=('model="wake-capability"\nmodel_provider="offline"\ncheck_for_update_on_startup=false\n'
                '[analytics]\nenabled=false\n[model_providers.offline]\nname="Offline capability"\n'
                'base_url="http://127.0.0.1:9/v1"\nwire_api="responses"\nrequires_openai_auth=false\n'
                '[projects.'+json.dumps(str(work))+']\ntrust_level="trusted"\n[tui]\nterminal_title='
                +json.dumps(TITLE_ITEMS+['session-id',canary])+'\n')
        (home/'config.toml').write_text(config)
        env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','SYSTEMROOT')}
        env.update(CODEX_HOME=str(home),XDG_CONFIG_HOME=str(root),XDG_CACHE_HOME=str(root),TERM='xterm-256color',
                   HTTP_PROXY='http://127.0.0.1:9',HTTPS_PROXY='http://127.0.0.1:9',ALL_PROXY='http://127.0.0.1:9',NO_PROXY='localhost,127.0.0.1')
        master,slave=pty.openpty();fcntl.ioctl(slave,termios.TIOCSWINSZ,struct.pack('HHHH',40,180,0,0))
        def setup():
            os.setsid();fcntl.ioctl(slave,termios.TIOCSCTTY,0)
        process=None;fuse=None;data=b'';opened=False;result=dict(supported=False,reason='native_title_capability_unavailable')
        try:
            # This only aborts I/O; native observations establish capability.
            # Reuse the existing fuse without starting any clock bridge.
            from .host_counter import _TransportFuse
            try:fuse=_TransportFuse(8)
            except ValueError:return dict(supported=False,reason='native_title_probe_unavailable')
            process=subprocess.Popen([str(binary),'--no-daemon','--no-alt-screen','-C',str(work)],env=env,
                                     stdin=slave,stdout=slave,stderr=slave,preexec_fn=setup)
            os.close(slave);slave=None
            while True:
                try:ready=fuse.wait([master],pause=.05)
                except TimeoutError:break
                if not ready:continue
                try:chunk=os.read(master,65536)
                except OSError:break
                if not chunk:break
                data+=chunk
                if len(data)>1024*1024:break
                for query,answer in [(b'\x1b[6n',b'\x1b[1;1R'),(b'\x1b[c',b'\x1b[?1;2c'),
                                     (b'\x1b]11;?',b'\x1b]11;rgb:0000/0000/0000\x1b\\'),
                                     (b'\x1b]10;?',b'\x1b]10;rgb:ffff/ffff/ffff\x1b\\')]:
                    if query in chunk:os.write(master,answer)
                text=data.decode(errors='replace');plain=_CSI.sub('',text)
                expected='Ignored invalid terminal title item: '+json.dumps(canary)+'.'
                identities=[identity for title in _OSC.findall(text) for identity in title_identity(title)]
                if expected in plain and identities:
                    result=dict(supported=True,evidence='native_title_and_rejected_canary',
                                identity_format='native_prefix' if identities[-1].endswith('...') else 'full_id')
                    break
                if not opened and b'warning' in data:
                    os.write(master,b'\x1bOQ');opened=True
        finally:
            if slave is not None:os.close(slave)
            if process is not None:
                # The isolated session group contains only this probe and its children.
                try:os.killpg(process.pid,signal.SIGTERM)
                except ProcessLookupError:pass
                # Keep the leader unreaped until the final group signal so its
                # PID cannot be reused for an unrelated group. A leader exit is
                # not proof that its children stopped.
                for _ in range(40):
                    if os.waitid(os.P_PID,process.pid,os.WEXITED|os.WNOHANG|os.WNOWAIT) is not None:break
                    select.select([],[],[],.05)
                try:os.killpg(process.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                process.wait(timeout=2)
            if fuse is not None:fuse.__exit__(None,None,None)
            os.close(master)
        return result


def observe(root, binary, digest):
    directory=Path(root)/'session-identity-configuration'/'native-capability-cache';directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    with locked(directory):
        path=directory/'native-capabilities.json';cache={}
        if path.exists() and path.stat().st_size<=32768:
            saved=read(path)
            if saved.get('schema_version')==1 and isinstance(saved.get('builds'),dict):cache=saved['builds']
        if digest in cache:return cache[digest]
        result=_probe(binary,directory)
        # An unavailable environment is not a permanent negative capability.
        if result.get('supported'):
            cache[digest]=result
            while len(cache)>16:cache.pop(next(iter(cache)))
            write(path,dict(schema_version=1,builds=cache))
        return result
