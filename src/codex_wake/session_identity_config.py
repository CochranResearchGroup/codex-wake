"""Registered-home stock identity reporting with pinned, reversible settings.

Only the selected native config is edited. No client input, reload, daemon
lifecycle or provider method is involved. Prior bytes live only in private
operator-owned receipts and never leave this owner through its public results.
"""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import tomllib

from .build_commands import owner_from_root
from .controller_accounts import _set_registry_value
from .managed_inventory import InventoryError
from .shortcut_store import locked, read, write

from .native_title_capability import TITLE_ITEMS
_TOKEN = re.compile(r'[a-f0-9]{64}\Z')
_MAX = 1024 * 1024


def _digest(value):
    return hashlib.sha256(value).hexdigest()


def _file(path):
    try:
        fd=os.open(path,os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return dict(exists=False,bytes='',mode=0o600)
    with os.fdopen(fd,'rb') as stream:
        info=os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_size > _MAX or info.st_nlink != 1:
            raise InventoryError('configuration_unavailable','native config must be bounded and user-owned')
        raw=stream.read(_MAX+1)
        if len(raw)>_MAX:raise InventoryError('configuration_unavailable','native config exceeds limit')
        after=os.fstat(stream.fileno())
        if (info.st_ino,info.st_size,info.st_mtime_ns)!=(after.st_ino,after.st_size,after.st_mtime_ns):
            raise InventoryError('stale_target','native config changed during observation')
        return dict(exists=True,bytes=raw.hex(),mode=stat.S_IMODE(info.st_mode))


def _public_file(value):
    return dict(exists=value['exists'],sha256=_digest(bytes.fromhex(value['bytes'])),mode=value['mode'])


class IdentityConfiguration:
    def __init__(self,root,*,authorize=None):
        self.authorize=authorize
        self.root=Path(root).absolute()
        self.directory=self.root/'session-identity-configuration'

    def _context(self,account,channel):
        builds=owner_from_root(self.root)
        accounts=builds.accounts
        selected=accounts.execute('accounts.resolve',dict(selector=account))['account']
        rows=builds.execute('builds.list',dict(account=account))['builds']
        matches=[r for r in rows if r['name']==channel and r.get('status')!='held']
        if len(matches)!=1:
            raise InventoryError('selected_build_unavailable','selected native channel is not registered')
        build=matches[0]
        home=Path(selected['home'])
        logical=home/'config.toml';config=logical.resolve()
        # Shared native settings are allowed only when the existing registry
        # already names that shared root; arbitrary home symlinks stay held.
        from codex_profiles.config import load_settings
        settings=load_settings(accounts.path)
        allowed={home.resolve(),settings.shared_root.resolve()}
        if config.parent not in allowed or config.name!='config.toml':
            raise InventoryError('configuration_target_unsupported','native config points outside registered settings roots')
        if not config.parent.is_dir() or config.parent.stat().st_uid!=os.getuid():
            raise InventoryError('configuration_unavailable','selected settings directory is unavailable')
        affected=[]
        affected_targets=[]
        for item in accounts.execute('accounts.list',{})['accounts']:
            if (Path(item['home'])/'config.toml').resolve()==config:
                affected.append(item['id'])
                affected_targets.append({k:v for k,v in item['target'].items() if k!='configuration_revision'})
        target={k:v for k,v in selected['target'].items() if k!='configuration_revision'}
        version=build['upstream_version'].removeprefix('rust-v').removeprefix('v')
        pin=dict(target=target,channel=channel,build={k:build['target'][k] for k in
            ('executable','build_sha256','build_revision')},version=version,
            registry_sha256=_digest(accounts.path.read_bytes()),manifest_sha256=_digest(builds.manifest.read_bytes()),
            config=str(config),logical_config=str(logical),affected_accounts=sorted(affected),
            affected_targets=sorted(affected_targets,key=lambda t:t['home']))
        return pin

    def authorization_targets(self,account,channel='stock'):
        return deepcopy(self._context(account,channel)['affected_targets'])

    def _admit(self,pin):
        if self.authorize is not None:
            self.authorize(deepcopy(pin['affected_targets']))

    def _capability(self,pin):
        path=Path(pin['build']['executable'])
        info=path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_size>512*1024*1024:
            raise InventoryError('selected_build_unavailable','native build is not a bounded regular executable')
        from codex_profiles.stock_installation import executable_digest
        if executable_digest(path)!=pin['build']['build_sha256']:
            raise InventoryError('stale_target','selected native bytes no longer match their registration')
        try:
            result=subprocess.run([str(path),'--version'],capture_output=True,text=True,timeout=3,
                                  env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','SYSTEMROOT')})
        except subprocess.SubprocessError as error:
            raise InventoryError('selected_build_unavailable','native version probe failed: '+type(error).__name__) from None
        if result.returncode or result.stdout.strip()!='codex-cli '+pin['version']:
            raise InventoryError('unsupported_native_version','selected binary version does not match registered build metadata')
        from .native_title_capability import observe
        capability=observe(self.root,path,pin['build']['build_sha256'])
        if not capability.get('supported'):
            raise InventoryError(capability.get('reason','native_title_capability_unavailable'),'native title capability could not be verified offline')
        return True

    def preview(self,account,channel='stock'):
        pin=self._context(account,channel)
        base=dict(account=account,home=pin['target']['home'],target=pin['target'],build=pin['build'],
                  channel=channel,version=pin['version'],affected_accounts=pin['affected_accounts'],
                  activation='next_normal_launch',pending_activation=True,running_clients_restarted=False,
                  live_activation_verified=False,binding_evidence='not_observed')
        self._admit(pin)
        try:
            self._capability(pin)
        except InventoryError as error:
            if error.code in ('unsupported_native_version','native_title_capability_unavailable','native_title_probe_unavailable'):
                return dict(base,status='held',reason=error.code,supported=False)
            raise
        if self._context(account,channel)!=pin:
            raise InventoryError('stale_target','native selection changed during capability observation')
        self._admit(pin)
        before=_file(Path(pin['config']))
        raw=bytes.fromhex(before['bytes']).decode()
        try:
            parsed=tomllib.loads(raw)
            tui=parsed.get('tui',{})
            items=tui.get('terminal_title')
            if items is None:items=list(TITLE_ITEMS)
            if not isinstance(items,list) or any(not isinstance(item,str) for item in items):raise ValueError('title items must be strings')
            proposed=list(items)
            if 'session-id' not in proposed:proposed.append('session-id')
            # Existing repeated identity items are reduced without moving other items.
            seen=False;deduplicated=[]
            for item in proposed:
                if item=='session-id':
                    if seen:continue
                    seen=True
                deduplicated.append(item)
            proposed=deduplicated
            if tui.get('terminal_title')==proposed:
                after=deepcopy(before)
            else:
                text=_set_registry_value(raw,'tui','terminal_title',proposed)
                expected=deepcopy(parsed);expected.setdefault('tui',{})['terminal_title']=proposed
                if tomllib.loads(text)!=expected:raise ValueError('configuration layout cannot be edited without unrelated changes')
                after=dict(exists=True,bytes=text.encode().hex(),mode=before['mode'])
        except (ValueError,TypeError,AttributeError,UnicodeError) as error:
            raise InventoryError('configuration_layout_unsupported',str(error)) from None
        plan=dict(schema_version=1,pin=pin,before=before,after=after)
        token=_digest(json.dumps(plan,sort_keys=True,separators=(',',':')).encode())
        with locked(self.directory):
            path=self.directory/('preview-'+token+'.json')
            self._admit(pin)
            if path.exists():
                if read(path)!=plan:raise InventoryError('stale_target','retained preview does not match its identity')
            else:write(path,plan)
        return dict(base,status='preview',supported=True,snapshot=token,title_items=items,
                    proposed_title_items=proposed,change_required=before!=after,
                    previous=_public_file(before),proposed=_public_file(after))

    def _load(self,prefix,token):
        if not isinstance(token,str) or not _TOKEN.fullmatch(token):
            raise InventoryError('invalid_argument','exact retained configuration token required')
        return read(self.directory/(prefix+'-'+token+'.json'))

    def _guard(self,plan,account,channel):
        if self._context(account,channel)!=plan['pin']:
            raise InventoryError('stale_target','registered home, build or settings target changed')
        self._admit(plan['pin'])
        if not self._capability(plan['pin']):
            raise InventoryError('unsupported_native_version','selected native capability unavailable')
        if self._context(account,channel)!=plan['pin']:
            raise InventoryError('stale_target','native selection changed during capability observation')
        self._admit(plan['pin'])

    @staticmethod
    def _replace(path,before,after,authorize=None):
        # Recheck after preparing the temp file so ordinary concurrent edits
        # cannot be overwritten by a retained old preview.
        if _file(path)!=before:raise InventoryError('stale_target','native config changed since preview')
        if authorize is not None:authorize()
        if before==after:return
        if not after['exists']:
            if _file(path)!=before:raise InventoryError('stale_target','native config changed before rollback')
            path.unlink();return
        descriptor,temp=tempfile.mkstemp(prefix='.wake-identity-',dir=path.parent)
        try:
            with os.fdopen(descriptor,'wb') as stream:
                os.fchmod(stream.fileno(),after['mode']);stream.write(bytes.fromhex(after['bytes']));stream.flush();os.fsync(stream.fileno())
            if _file(path)!=before:raise InventoryError('stale_target','native config changed before replacement')
            if authorize is not None:authorize()
            os.replace(temp,path)
        finally:
            if os.path.exists(temp):os.unlink(temp)

    def apply(self,account,expected_snapshot,channel='stock'):
        with locked(self.directory):
            plan=self._load('preview',expected_snapshot)
            expected=_digest(json.dumps(plan,sort_keys=True,separators=(',',':')).encode())
            if expected!=expected_snapshot:raise InventoryError('stale_target','configuration preview contents changed')
            self._guard(plan,account,channel)
            path=self.directory/('receipt-'+expected_snapshot+'.json')
            if path.exists():
                receipt=read(path)
                current=_file(Path(plan['pin']['config']))
                if receipt['phase'] in ('applying','applied') and current==plan['after']:
                    if receipt['phase']=='applying':
                        receipt['phase']='applied';write(path,receipt)
                    return self._result(plan,expected_snapshot,'unchanged')
                if receipt['phase']=='applying' and current==plan['before']:
                    self._replace(Path(plan['pin']['config']),plan['before'],plan['after'],lambda:self._guard(plan,account,channel))
                    receipt['phase']='applied';write(path,receipt)
                    return self._result(plan,expected_snapshot,'applied')
                raise InventoryError('stale_target','prior apply was rolled back or its config changed')
            # Retain attribution before possible file effect. An interrupted
            # apply may reconcile either unchanged-before or exact-after bytes.
            receipt=dict(schema_version=1,phase='applying',plan=plan)
            write(path,receipt)
            self._replace(Path(plan['pin']['config']),plan['before'],plan['after'],lambda:self._guard(plan,account,channel))
            receipt['phase']='applied';write(path,receipt)
            return self._result(plan,expected_snapshot,'applied' if plan['before']!=plan['after'] else 'unchanged')

    def rollback(self,account,receipt_id,channel='stock'):
        with locked(self.directory):
            receipt=self._load('receipt',receipt_id);plan=receipt['plan'];self._guard(plan,account,channel)
            config=Path(plan['pin']['config'])
            if receipt['phase']=='rolled_back' and _file(config)==plan['before']:
                return self._result(plan,receipt_id,'unchanged')
            if receipt['phase']!='applied':raise InventoryError('stale_target','configuration receipt is not an attributable completed apply')
            self._replace(config,plan['after'],plan['before'],lambda:self._guard(plan,account,channel))
            receipt['phase']='rolled_back';write(self.directory/('receipt-'+receipt_id+'.json'),receipt)
            return self._result(plan,receipt_id,'rolled_back')

    @staticmethod
    def _result(plan,receipt,status):
        pin=plan['pin']
        return dict(status=status,receipt_id=receipt,account=pin['target']['account'],home=pin['target']['home'],
                    target=pin['target'],build=pin['build'],affected_accounts=pin['affected_accounts'],
                    activation='next_normal_launch',pending_activation=True,live_activation_verified=False,
                    running_clients_restarted=False,binding_evidence='not_observed')

    def execute(self,verb,arguments):
        allowed={'preview':{'account','channel'},'apply':{'account','channel','expected_snapshot'},'rollback':{'account','channel','receipt_id'}}
        if verb not in allowed or not isinstance(arguments,dict) or set(arguments)-allowed[verb] or not isinstance(arguments.get('account'),str):
            raise InventoryError('invalid_argument','invalid identity configuration operation')
        return getattr(self,verb)(**arguments)
