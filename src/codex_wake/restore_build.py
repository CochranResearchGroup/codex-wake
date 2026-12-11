"""Select current registered stock for legacy stock captures; never replay retired paths."""
from pathlib import Path
import os
import subprocess
import tempfile

from .build_commands import owner_from_root
from .managed_inventory import InventoryError


def selected_profile(root, record):
    profile=record['profile']
    executable=Path(profile['codex_path'])
    # Legacy snapshots identified stock by its installer family, not a channel.
    # Custom/modified paths keep their captured selection; never infer stock for them.
    stock=any(executable.parent.parent.parent.parent.name==family for family in
              ('standalone','app-server-daemon')) and executable.parent.name=='bin'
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
