"""Exact native recovery survives retirement of a captured executable."""
import hashlib
import json
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import threading
import unittest

from websockets.sync.server import unix_serve
from codex_wake.restore_batch import reconcile_selection
from test_session_identity_config import fixture


@unittest.skipUnless(shutil.which('tmux'), 'tmux required')
class RetiredBuildRestoreTests(unittest.TestCase):
    def _preview(self, *, capable=True, cutover=False, changed_bytes=False, custom=False):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);home=fixture(root,version='99.7.3',native_version='99.7.3')
            selected=root/'codex'
            selected.write_text('#!/bin/sh\nif [ "$1" = resume ] && [ "$2" = --help ]; then\n echo "Usage: codex resume [SESSION_ID] --remote --no-alt-screen --cd"\nelse exit 2; fi\n');selected.chmod(0o700)
            if not capable:selected.write_text('#!/bin/sh\necho "Usage: codex resume [SESSION_ID] --cd"\n')
            manifest=root/'builds.json';data=json.loads(manifest.read_text());data['builds']['stock']['sha256']=hashlib.sha256(selected.read_bytes()).hexdigest();manifest.write_text(json.dumps(data))
            server=str(root/'tmux');endpoint='unix://'+str(root/'native');identifier='11111111-1111-4111-8111-111111111111'
            def tmux(*args):return subprocess.check_output(['tmux','-f','/dev/null','-S',server,*args],text=True).strip()
            tmux('new-session','-d','-s','fixture','-n','gcloud','-c',directory,'/bin/bash --noprofile --norc')
            def handler(connection):
                for raw in connection:
                    message=json.loads(raw);method=message.get('method')
                    if method=='initialized':continue
                    if method=='initialize':result=dict(codexHome=str(home),userAgent='fixture')
                    elif method in ('thread/loaded/list','thread/list'):result=dict(data=[],nextCursor=None)
                    elif method=='thread/read':
                        result=dict(thread=dict(id=identifier,cwd=directory,modelProvider='fixture'))
                        if changed_bytes:
                            selected.write_text(selected.read_text()+'# replaced native image\n')
                        if cutover:
                            data['builds']['stock']['revision']='changed-during-native-read'
                            manifest.write_text(json.dumps(data))
                    else:raise AssertionError(method)
                    connection.send(json.dumps(dict(id=message['id'],result=result)))
            captured=root/('packages/app-server-daemon/custom/1.0.0/bin/codex' if custom else 'packages/app-server-daemon/releases/1.0.0-linux/bin/codex')
            binding=dict(runtime='codex',source='native_metadata',account=home.name,home=str(home),home_generation='historical',endpoint=endpoint,executable=str(captured),build_sha256='a'*64,model_provider='fixture',conversation_id=identifier,root=directory)
            tab=dict(host=socket.gethostname(),environment='posix',server=server,session='fixture',workspace='fixture',presentation='tmux',index=32,title='gcloud',panes=[dict(cwd=directory,harness='codex',account=home.name,binding=binding)])
            with unix_serve(handler,path=endpoint[7:]) as native:
                thread=threading.Thread(target=native.serve_forever,daemon=True);thread.start()
                try:
                    before=tmux('list-panes','-a','-F','#{window_id}:#{pane_id}:#{pane_pid}')
                    result=reconcile_selection(root,[tab],[dict(workspace='fixture',tabs=[tab])],preview=True)[0]
                    self.assertEqual(tmux('list-panes','-a','-F','#{window_id}:#{pane_id}:#{pane_pid}'),before)
                    return result,identifier
                finally:native.shutdown();thread.join(2);tmux('kill-server')

    def test_preview_uses_capable_selected_build_after_saved_binary_is_removed(self):
        result,identifier=self._preview()
        self.assertEqual(result['status'],'restoreable',result)
        self.assertEqual(result['conversation_id'],identifier)
        self.assertEqual(result['expected']['title'],'gcloud')
        self.assertEqual(result['expected']['index'],0)

    def test_selected_build_without_remote_resume_capability_holds_exact_tab(self):
        result,_=self._preview(capable=False)
        self.assertEqual(result['status'],'held',result)
        self.assertEqual(result['reason'],'recovery_resume_capability_unsupported')

    def test_selection_change_during_exact_thread_read_holds_without_launch(self):
        result,_=self._preview(cutover=True)
        self.assertEqual(result['status'],'held',result)
        self.assertEqual(result['reason'],'recovery_build_selection_changed')

    def test_changed_selected_bytes_hold_even_when_manifest_target_is_unchanged(self):
        result,_=self._preview(changed_bytes=True)
        self.assertEqual(result['status'],'held',result)
        self.assertEqual(result['reason'],'recovery_build_changed')

    def test_custom_path_with_stock_family_name_is_not_replaced_with_stock(self):
        result,_=self._preview(custom=True)
        self.assertEqual(result['status'],'held',result)
