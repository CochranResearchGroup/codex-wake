"""Windows Task Scheduler adapter for the shared standalone release lifecycle."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import time


class WindowsServices:
    def __init__(self, config):
        self.prefix = Path(config['prefix']).resolve()
        if config.get('roles') != ['spoke']:
            raise ValueError('native Windows lifecycle supports the spoke role only')
        self.configuration = Path(config.get('configuration_directory', self.prefix / 'config'))
        self.task = config.get('spoke_task', 'CodexWake-Spoke')
        if not isinstance(self.task, str) or not self.task or len(self.task) > 128:
            raise ValueError('an explicit native spoke task is required')

    def _powershell(self, source):
        executable = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        value = {'task': self.task, 'prefix': str(self.prefix), 'configuration': str(self.configuration), 'updater_pid': os.getpid()}
        command = "$ErrorActionPreference='Stop';$v=ConvertFrom-Json ([Console]::In.ReadToEnd());" + source
        result = subprocess.run([str(executable), '-NoProfile', '-NonInteractive', '-Command', command],
                                input=json.dumps(value), capture_output=True, text=True, check=True, timeout=30)
        return json.loads(result.stdout) if result.stdout.strip() else None

    def _task_action(self, action):
        if action not in ('start', 'stop'):
            raise ValueError('unsupported native task action')
        return self._powershell("$s=New-Object -ComObject 'Schedule.Service';$s.Connect();$t=$s.GetFolder('\\').GetTask($v.task);" +
                               ("if($t.State -ne 4){$null=$t.Run($null)}" if action == 'start' else "if($t.State -eq 4){$t.Stop(0)}"))

    def _snapshot(self):
        return self._powershell(r'''
$s=New-Object -ComObject 'Schedule.Service';$s.Connect();$t=$s.GetFolder('\').GetTask($v.task)
$all=@(Get-CimInstance Win32_Process)
$invocationPath=Join-Path $v.configuration '..\logs\invocation.json'
$invocation=$null
if(Test-Path -LiteralPath $invocationPath){$invocation=Get-Content -LiteralPath $invocationPath -Raw|ConvertFrom-Json}
$wrapper=$null
if($invocation){$wrapper=$all|Where-Object {$_.ProcessId -eq $invocation.wrapper_pid -and $_.Name -eq 'powershell.exe' -and $_.CommandLine.Contains((Join-Path $v.configuration 'run-spoke.ps1'))}}
$ids=@()
if($wrapper){$ids+=@([int]$wrapper.ProcessId);do{$added=@($all|Where-Object {$_.ParentProcessId -in $ids -and $_.ProcessId -notin $ids}|ForEach-Object {[int]$_.ProcessId});$ids+=$added}while($added.Count)}
$processes=@($all|Where-Object {$_.ProcessId -ne $v.updater_pid -and ($_.ProcessId -in $ids -or ($_.ExecutablePath -and $_.ExecutablePath.StartsWith($v.prefix+'\',[StringComparison]::OrdinalIgnoreCase)))}|ForEach-Object {
 $worker=($_.Name -eq 'python.exe' -and $_.CommandLine -and $_.CommandLine.Contains('codex_wake.entrypoint wake-network-spoke') -and $_.CommandLine.Contains((Join-Path $v.configuration 'spoke.json')))
 @{pid=$_.ProcessId;parent=$_.ParentProcessId;name=$_.Name;executable=$_.ExecutablePath;worker=$worker}
})
@{state=[int]$t.State;processes=$processes;invocation=$invocation}|ConvertTo-Json -Depth 6 -Compress
''')

    def _package(self, version):
        if not isinstance(version, str) or not version or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.+-' for c in version):
            raise ValueError('an exact release version is required')
        return self.prefix / 'releases' / version

    @staticmethod
    def _contract(package):
        value = json.loads((package / 'share/wake-lifecycle.json').read_text())
        if set(value) != {'state_schema', 'peer_protocol', 'rollback_readable'}:
            raise ValueError('unsupported lifecycle compatibility metadata')
        return value

    def _environment(self):
        environment = dict(os.environ, CODEX_WAKE_INSTALL_ROOT=str(self.prefix))
        settings = self.configuration / 'runtime-environment.json'
        if settings.is_file():
            value = json.loads(settings.read_text(encoding='utf-8-sig'))
            environment['CODEX_WAKE_STABLE_TIME_CONFIG'] = value['stable_time_config']
        return environment

    def preflight(self, version):
        try:
            current = json.loads((self.prefix / 'current.json').read_text(encoding='utf-8-sig'))
            before, after = self._contract(self._package(current['version'])), self._contract(self._package(version))
            compatible = before['peer_protocol'] == after['peer_protocol'] == 1
            safe = (before['state_schema'] == after['state_schema'] == 1
                    and 1 in before['rollback_readable'] and 1 in after['rollback_readable'])
            subprocess.run([str(self._package(version) / 'python/python.exe'), '-I', '-B', '-m',
                            'codex_wake.entrypoint', 'wake-network-spoke', '--config',
                            str(self.configuration / 'spoke.json'), 'validate'],
                           check=True, capture_output=True, timeout=60, env=self._environment())
            return {'compatible': compatible, 'rollback_safe': safe, 'settings_complete': True}
        except (KeyError, ValueError, OSError, subprocess.SubprocessError):
            return {'compatible': False, 'rollback_safe': False, 'settings_complete': False,
                    'reason': 'candidate_or_baseline_contract_unqualified'}

    def quiesce(self, lease):
        state = self._snapshot()
        processes = state['processes']
        if state['state'] != 4 and not processes:
            return {'status': 'quiescent', 'lease': lease}
        workers = [process for process in processes if process['worker']]
        invocation = state['invocation']
        if state['state'] != 4 or len(workers) != 1 or not invocation:
            return {'status': 'busy', 'reason': 'service_state_unobserved'}
        expected = {workers[0]['pid'], invocation['wrapper_pid']}
        # Task Scheduler's hidden console host is launcher infrastructure, not
        # a harness turn. Admit only the observed system binary and direct parent.
        console = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/conhost.exe'
        consoles = [process for process in processes if process['parent'] == invocation['wrapper_pid']
                    and process.get('executable') and Path(process['executable']).resolve() == console.resolve()]
        if len(consoles) <= 1:
            expected.update(process['pid'] for process in consoles)
        if {process['pid'] for process in processes} != expected or workers[0]['parent'] != invocation['wrapper_pid']:
            return {'status': 'busy', 'reason': 'owned_work_active_or_unobserved'}
        return {'status': 'quiescent', 'lease': lease}

    def stop(self):
        self._task_action('stop')
        for attempt in range(30):
            if not self._snapshot()['processes']:
                return
            if attempt == 29:
                raise ValueError('native task stopped but owned processes remain')
            time.sleep(.1)

    def start(self):
        self._task_action('start')

    def resume(self, lease):
        # The common lifecycle engine owns the durable admission barrier.
        pass

    def _local(self, version):
        state = self._snapshot()
        workers = [process for process in state['processes'] if process['worker']]
        invocation = state['invocation']
        expected = self._package(version) / 'python/python.exe'
        if (state['state'] != 4 or len(workers) != 1 or not invocation
                or Path(workers[0]['executable']).resolve() != expected.resolve()
                or workers[0]['parent'] != invocation['wrapper_pid']
                or invocation['version'] != version
                or Path(invocation['release']).resolve() != self._package(version).resolve()):
            raise ValueError('running Windows role differs from selected package')
        config = json.loads((self.configuration / 'spoke.json').read_text(encoding='utf-8-sig'))
        import psycopg
        with psycopg.connect(Path(config['owner_dsn_file']).read_text().strip(), connect_timeout=5) as db:
            if db.execute('SELECT 1').fetchone() != (1,):
                raise ValueError('role database unavailable')
        journal = Path(config['root']) / 'work.sqlite'
        if journal.exists():
            with sqlite3.connect('file:' + str(journal) + '?mode=ro', uri=True) as db:
                if db.execute('PRAGMA quick_check').fetchone() != ('ok',):
                    raise ValueError('spoke journal failed integrity check')
        return {'local': True, 'state_compatible': True, 'peer': 'pending', 'version': version}

    def verify(self, version):
        for attempt in range(30):
            try:
                return self._local(version)
            except (ValueError, OSError, subprocess.SubprocessError):
                if attempt == 29:
                    raise
                time.sleep(.25)

    def peer_verify(self, version):
        try:
            self._local(version)
            health = None
            for line in (self.prefix / 'logs/spoke.log').read_text(encoding='utf-8-sig').splitlines():
                try:
                    value = json.loads(line)
                except ValueError:
                    continue
                if isinstance(value, dict) and 'status' in value:
                    health = value
            return 'ready' if health and health.get('status') == 'ready' and health.get('failures') == {} else 'pending'
        except (ValueError, OSError, subprocess.SubprocessError):
            return 'pending'
