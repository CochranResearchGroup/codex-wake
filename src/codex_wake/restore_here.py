"""Resolve a restore destination from the actual invoking terminal process."""
import os
from pathlib import Path
import re
import stat
import subprocess

from .process import process_identity


def _descends_from(pid):
    current = os.getpid()
    seen = set()
    for _ in range(256):
        if current == pid:
            return True
        if current <= 1 or current in seen:
            break
        seen.add(current)
        try:
            process = Path('/proc') / str(current)
            if process.stat().st_uid != os.geteuid():
                break
            current = int((process / 'stat').read_text().rsplit(')', 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            break
    return False


def current_target():
    """Return a pinned containing tab; inherited environment alone is insufficient."""
    context = os.environ.get('TMUX', '').rsplit(',', 2)
    pane = os.environ.get('TMUX_PANE', '')
    if (len(context) != 3 or not Path(context[0]).is_absolute()
            or not context[1].isdigit() or not context[2].isdigit()
            or not re.fullmatch(r'%[0-9]+', pane)):
        raise ValueError('--here requires an invoking tmux/Byobu tab; run it from that tab’s shell.')
    try:
        server = Path(context[0])
        info = server.stat()
        if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.geteuid():
            raise ValueError('Invoking terminal socket is unavailable or belongs to another user.')
        fields = ('session_id', 'session_name', 'window_id', 'pane_id', 'window_index',
                  'window_name', 'pane_pid', 'pid', 'pane_current_path', 'window_panes')
        result = subprocess.run(['tmux', '-S', str(server), 'list-panes', '-a', '-f',
                                 '#{==:#{pane_id},' + pane + '}', '-F',
                                 '\t'.join('#{' + field + '}' for field in fields)],
                                text=True, capture_output=True, timeout=2)
        rows = [dict(zip(fields, line.split('\t'), strict=True)) for line in result.stdout.splitlines()]
        rows = [row for row in rows if row['session_id'] == '$' + context[2]]
        if result.returncode or len(rows) != 1:
            raise ValueError('Invoking tab is missing or ambiguous; rerun from its current shell.')
        row = rows[0]
        if (row['pane_id'] != pane or row['pid'] != context[1]
                or not re.fullmatch(r'@[0-9]+', row['window_id'])
                or not row['pane_pid'].isdigit() or not row['window_index'].isdigit()):
            raise ValueError('Invoking terminal identity changed; rerun from the intended tab.')
        pid = int(row['pane_pid'])
        birth = process_identity(pid)
        caller = process_identity(os.getpid())
        if not birth or not caller or not _descends_from(pid):
            raise ValueError('Invoking pane does not contain this command; inherited terminal context is stale.')
        if (server.stat().st_dev, server.stat().st_ino) != (info.st_dev, info.st_ino):
            raise ValueError('Invoking terminal socket changed during resolution.')
        return dict(server=str(server), session=row['session_name'], session_id=row['session_id'],
                    window_id=row['window_id'], pane_id=pane, index=int(row['window_index']),
                    title=row['window_name'], cwd=row['pane_current_path'],
                    pane_pid=pid, pane_start_ticks=str(birth['start_time_ticks']), boot_id=birth.get('boot_id'),
                    invoker_pid=os.getpid(), invoker_start_ticks=str(caller['start_time_ticks']),
                    window_panes=int(row['window_panes']))
    except (OSError, subprocess.SubprocessError, KeyError, IndexError) as error:
        raise ValueError('Invoking terminal could not be verified; rerun from the intended tab.') from error
