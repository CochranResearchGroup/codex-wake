"""Foreground process evidence for a destination OpenSSH terminal."""
import os
import re

from .process import process_identity


def ssh_terminal(process):
    """Require a foreground process and both SSH terminal and transport evidence."""
    if process.stat().st_uid != os.geteuid():
        return None
    pid = int(process.name)
    birth = process_identity(pid)
    env = dict(pair.split(b'=', 1) for pair in (process / 'environ').read_bytes().split(b'\0')
               if pair.startswith((b'SSH_CONNECTION=', b'SSH_TTY=')))
    tty = os.fsdecode(env.get(b'SSH_TTY', b''))
    connection = os.fsdecode(env.get(b'SSH_CONNECTION', b'')).split()
    if len(connection) != 4 or not re.fullmatch(r'/dev/pts/\d+', tty):
        return None
    fields = (process / 'stat').read_text().rsplit(')', 1)[1].split()
    if (fields[2] != fields[5] or int(fields[4]) != os.stat(tty).st_rdev
            or not birth or not (process / 'fd/0').samefile(tty) or process_identity(pid) != birth):
        return None
    return dict(connection=connection, tty=tty, process=dict(pid=pid, birth=birth))
