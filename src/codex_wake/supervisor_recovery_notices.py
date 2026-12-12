"""Private configured outbound adapter; local recovery never depends on delivery."""
import json
import os
import stat
import subprocess


def configured_notifier(config):
    path = config.state_dir / 'recovery-notices.json'
    if not path.exists() and not path.is_symlink():
        return None

    def notify(event):
        # Read inside the attempt, so bad delivery configuration cannot prevent
        # local recovery or erase the incident. No shell, tokens or event in argv.
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            metadata = os.fstat(fd)
            if (not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.getuid()
                    or metadata.st_mode & 0o077 or metadata.st_size > 16384):
                raise ValueError('recovery_notice_configuration_not_private')
            with os.fdopen(fd, 'r', closefd=False) as handle:
                value = json.load(handle)
        finally:
            os.close(fd)
        argv = value.get('argv') if isinstance(value, dict) else None
        if (not isinstance(argv, list) or not argv or len(argv) > 32
                or any(not isinstance(a, str) or not a or len(a) > 4096 for a in argv)
                or not os.path.isabs(argv[0])):
            raise ValueError('recovery_notice_command_invalid')
        try:
            result = subprocess.run(argv, input=json.dumps(event), capture_output=True,
                                    text=True, check=True, timeout=15)
            if len(result.stdout) > 16384:
                raise ValueError('recovery_notice_response_invalid')
            receipt = json.loads(result.stdout)
            if not isinstance(receipt, dict) or receipt.get('status') not in ('sent', 'accepted', 'already_sent'):
                raise ValueError('recovery_notice_not_accepted')
            return {key: receipt[key] for key in ('status', 'id', 'ts') if key in receipt}
        except (subprocess.SubprocessError, json.JSONDecodeError) as exc:
            # Raw subprocess output can include credentials; retain only type.
            raise ValueError('recovery_notice_outcome_unknown:' + type(exc).__name__) from None
    return notify
