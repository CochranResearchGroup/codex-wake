"""Isolated OpenSSH server for installed restore acceptance. It executes one fixed receiver."""
from contextlib import contextmanager
import getpass
import os
from pathlib import Path
import shlex
import socket
import subprocess
import tempfile
import time


@contextmanager
def endpoint(receiver, *, on_listen=None, benchmark_request_ids=False):
    receiver = Path(receiver).resolve(strict=True)
    if not os.access(receiver, os.X_OK):
        raise ValueError('Receiver must be executable')
    # OpenSSH checks the ownership and modes of ancestors of authorized_keys.
    with tempfile.TemporaryDirectory(prefix='wake-ssh-', dir=Path.home() / '.cache') as tmp:
        root = Path(tmp)
        for name in ('host', 'client'):
            subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(root / name)],
                           check=True, timeout=10, capture_output=True)
        with socket.socket() as test:
            test.bind(('127.0.0.1', 0))
            port = test.getsockname()[1]
        public_key = ' '.join((root / 'host.pub').read_text().split()[:2])
        (root / 'known').write_text(f'[127.0.0.1]:{port} {public_key}\n')
        server_config = root / 'sshd.conf'
        server_config.write_text(f'''ListenAddress 127.0.0.1
Port {port}
PidFile {root}/pid
HostKey {root}/host
AuthorizedKeysFile {root}/client.pub
AllowUsers {getpass.getuser()}
PasswordAuthentication no
KbdInteractiveAuthentication no
AuthenticationMethods publickey
UsePAM no
StrictModes yes
PermitUserEnvironment no
PermitUserRC no
DisableForwarding yes
PermitTunnel no
LogLevel ERROR
{'AcceptEnv WAKE_BENCH_REQUEST' if benchmark_request_ids else ''}
ForceCommand {shlex.quote(str(receiver))}
''')
        client = root / 'ssh_config'
        client.write_text(f'''Host fixture
  HostName 127.0.0.1
  Port {port}
  User {getpass.getuser()}
  IdentityFile {root}/client
  IdentitiesOnly yes
  UserKnownHostsFile {root}/known
  GlobalKnownHostsFile /dev/null
  BatchMode yes
  StrictHostKeyChecking yes
''')
        with (root / 'log').open('wb') as log:
            server = subprocess.Popen(['/usr/sbin/sshd', '-D', '-e', '-f', str(server_config)],
                                      stderr=log, stdout=log)
            try:
                deadline = time.monotonic()+5
                while time.monotonic() < deadline:
                    if server.poll() is not None:
                        raise RuntimeError((root / 'log').read_text())
                    try:
                        with socket.create_connection(('127.0.0.1', port), timeout=.1):
                            break
                    except OSError:
                        time.sleep(.03)
                else:
                    raise TimeoutError('Disposable SSH server did not listen')
                if on_listen is not None:
                    on_listen(server)
                yield client
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=2)
