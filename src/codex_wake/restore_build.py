"""Select current registered stock for legacy stock captures; never replay retired paths."""
from pathlib import Path
import os
import subprocess
import tempfile
import time

from .build_commands import owner_from_root
from .managed_inventory import InventoryError
from .tab_traits import _image_digest


def selected_profile(root, record):
    profile=record['profile']
    executable=Path(profile['codex_path'])
    # Legacy snapshots identified stock by its installer family, not a channel.
    # Custom/modified paths keep their captured selection; never infer stock for them.
    stock=(executable.name=='codex' and executable.parent.name=='bin'
           and executable.parent.parent.parent.name=='releases'
           and executable.parent.parent.parent.parent.name in ('standalone','app-server-daemon'))
    if not stock:
        return dict(profile),None
    owner=owner_from_root(root)
    home=Path(profile['codex_home']).resolve()
    accounts=[a for a in owner.accounts.execute('accounts.list',{})['accounts'] if Path(a['home']).resolve()==home]
    if len(accounts)!=1:raise InventoryError('recovery_account_unavailable','Exact saved store requires one registered account.')
    rows=owner.execute('builds.list',dict(account=accounts[0]['id']))['builds']
    selected=[r for r in rows if r['name']=='stock' and r.get('status')!='held']
    if len(selected)!=1:raise InventoryError('recovery_build_unavailable','Selected stock build is unavailable.')
    target=selected[0]['target']
    try:valid=_image_digest(Path(target['executable']),time.monotonic()+2)==target['build_sha256']
    except OSError:valid=False
    if not valid:raise InventoryError('recovery_build_changed','Selected native build bytes are missing or changed.')
    return dict(profile,codex_path=target['executable']),target


def require_resume(profile):
    # Native argument parsing proves the invocation surface. The exact native
    # thread read separately proves the selected conversation/store capability.
    with tempfile.TemporaryDirectory(prefix='wake-resume-capability-') as directory:
        env=dict(os.environ,CODEX_HOME=directory,HOME=directory)
        try:
            result=subprocess.run([profile['codex_path'],'resume','--help'],env=env,cwd=directory,
                                  capture_output=True,text=True,timeout=3)
        except (OSError,subprocess.SubprocessError):
            raise InventoryError('recovery_resume_capability_unavailable','Selected build resume capability is unavailable.') from None
    if result.returncode or not all(flag in result.stdout for flag in
                                   ('SESSION_ID','--remote','--no-alt-screen','--cd')):
        raise InventoryError('recovery_resume_capability_unsupported','Selected build does not support the required exact-resume invocation.')
