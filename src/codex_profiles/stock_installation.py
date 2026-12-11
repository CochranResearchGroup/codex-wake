"""Resolve a registered stock installer's selection without following arbitrary PATH."""
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import stat


@lru_cache(maxsize=32)
def _digest(path, device, inode, size, modified, changed):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def executable_digest(path):
    path=Path(path);info=path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_size>512*1024*1024:
        raise ValueError('selected native executable is not a bounded regular file')
    return _digest(str(path),info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)


def _owned(path, *, directory=False):
    info=path.stat()
    if path.is_symlink() or path!=path.resolve() or (hasattr(os,'getuid') and info.st_uid!=os.getuid()) or info.st_mode&0o022:
        raise ValueError('stock installer path must be canonical and user-owned without other writers')
    if directory and not stat.S_ISDIR(info.st_mode):raise ValueError('stock installer directory unavailable')
    return info


def resolve(row):
    """Return immutable selection facts only for the registered standalone layout."""
    mode=row.get('selection','installer')
    if mode not in ('installer','pinned'):raise ValueError('unsupported stock selection mode')
    path=Path(row['executable'])
    if mode=='pinned' or len(path.parts)<6 or path.parts[-5:-3]!=('standalone','releases') or path.parts[-2:]!=('bin','codex'):
        return None
    root=path.parents[3];releases=root/'releases';_owned(root,directory=True);_owned(releases,directory=True)
    pointer=root/'current'
    if not pointer.is_symlink():raise ValueError('registered stock installer selection is unavailable')
    selected=pointer.resolve(strict=True)
    if selected.parent!=releases:raise ValueError('stock selection escapes registered installer releases')
    _owned(selected,directory=True)
    metadata=selected/'codex-package.json';info=_owned(metadata)
    if not stat.S_ISREG(info.st_mode) or info.st_size>65536:raise ValueError('invalid stock package metadata')
    raw=metadata.read_bytes();package=json.loads(raw)
    version=package.get('version');target=package.get('target')
    if package.get('layoutVersion')!=1 or package.get('variant')!='codex' or not isinstance(version,str) or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?',version):
        raise ValueError('stock package identity is unsupported')
    if not isinstance(target,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}',target) or selected.name!=version+'-'+target:
        raise ValueError('stock package directory does not match metadata')
    for key,relative in [('entrypoint','bin/codex'),('execServer','bin/codex-exec-server'),('resourcesDir','codex-resources'),('pathDir','codex-path')]:
        if package.get(key)!=relative:raise ValueError('unsupported stock package layout')
        asset=selected/relative;info=_owned(asset,directory=key.endswith('Dir'))
        if key in ('entrypoint','execServer') and (not stat.S_ISREG(info.st_mode) or not info.st_mode&0o111):
            raise ValueError('stock package executable unavailable')
    native=selected/'bin/codex';digest=executable_digest(native);link=pointer.lstat()
    pin=dict(pointer=str(pointer),selected=str(selected),metadata_sha256=hashlib.sha256(raw).hexdigest(),sha256=digest,
             link=[link.st_dev,link.st_ino,link.st_mtime_ns,link.st_ctime_ns])
    if pointer.resolve(strict=True)!=selected or metadata.read_bytes()!=raw:raise ValueError('stock selection changed during observation')
    return dict(executable=native,sha256=digest,version=version,revision='installer-'+hashlib.sha256(json.dumps(pin,sort_keys=True).encode()).hexdigest(),source='installer-selection:'+str(pointer))
