"""Coding-harness recognition and display facts shared by tab observation.

One entry per harness keeps process recognition and its short tab badge in a
single place. Recognition classifies a process image only; it grants no
conversation, activity, health, prompt or lifecycle capability.
"""
from pathlib import PurePosixPath
import ntpath

_NODE = frozenset(('node', 'nodejs'))
# executables: image basenames. node_packages: argv[1] path markers for npm
# launchers. versioned_installs: `<name>/versions/<version>` native installers,
# whose running image is named after the version rather than the command.
CATALOG = {
    'codex': dict(badge='CX?', colour='colour238', executables=('codex',),
                  node_packages=(), versioned_installs=()),
    'grok': dict(badge='GK', colour='colour99', executables=('grok',),
                 node_packages=('/@x-ai/grok/',), versioned_installs=()),
    'claude': dict(badge='CC', colour='colour173', executables=('claude',),
                   node_packages=('/@anthropic-ai/claude-code/',), versioned_installs=('claude',)),
}
HARNESSES = tuple(CATALOG)


def classify(executable, argv=()):
    """Return the harness owning one POSIX process image, or None."""
    path = PurePosixPath(str(executable))
    name = path.name.lower()
    script = argv[1] if name in _NODE and len(argv) > 1 and isinstance(argv[1], str) else ''
    for harness, entry in CATALOG.items():
        if name in entry['executables']:
            return harness
        if script and any(marker in script for marker in entry['node_packages']):
            return harness
        if path.parent.name == 'versions' and path.parent.parent.name in entry['versioned_installs']:
            return harness
    return None


def classify_windows(executable):
    """Return the harness owning one Windows process image name, or None."""
    name = ntpath.basename(executable or '').lower().removesuffix('.exe')
    return next((harness for harness, entry in CATALOG.items() if name in entry['executables']), None)
