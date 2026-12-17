"""Coding-harness recognition and display facts shared by tab observation.

One entry per harness keeps process recognition and its short tab badge in a
single place. Recognition classifies a process image only; it grants no
conversation, activity, health, prompt or lifecycle capability.
"""
from pathlib import PurePosixPath
import ntpath

_NODE = frozenset(('node', 'nodejs'))
# executables: image basenames. node_packages: script path markers for npm
# launchers. node_titles: process titles an npm launcher writes over its argv.
# versioned_installs: `<name>/versions/<version>` native installers, whose
# running image is named after the version rather than the command.
# conversation_restore: whether saved tabs of this harness wait for an exact
# conversation; False keeps the ordinary layout-only restore of a plain tab.
CATALOG = {
    'codex': dict(badge='CX?', colour='colour238', executables=('codex',), node_packages=(),
                  node_titles=(), versioned_installs=(), conversation_restore=True),
    'grok': dict(badge='GK', colour='colour99', executables=('grok',), node_packages=('/@x-ai/grok/',),
                 node_titles=(), versioned_installs=(), conversation_restore=True),
    'claude': dict(badge='CC', colour='colour173', executables=('claude',),
                   node_packages=('/@anthropic-ai/claude-code/',), node_titles=('claude',),
                   versioned_installs=('claude',), conversation_restore=False),
}
HARNESSES = tuple(CATALOG)
LAYOUT_ONLY_RESTORE = frozenset(name for name, entry in CATALOG.items() if not entry['conversation_restore'])


def classify(executable, argv=()):
    """Return the harness owning one POSIX process image, or None."""
    path = PurePosixPath(str(executable))
    name = path.name.lower()
    node = name in _NODE
    # Node options may precede the script; a launcher may replace argv with a title.
    scripts = [value for value in argv[1:5] if isinstance(value, str)] if node else []
    title = PurePosixPath(argv[0]).name.lower() if node and argv and isinstance(argv[0], str) else ''
    for harness, entry in CATALOG.items():
        if name in entry['executables'] or title in entry['node_titles']:
            return harness
        if any(marker in script for script in scripts for marker in entry['node_packages']):
            return harness
        if path.parent.name == 'versions' and path.parent.parent.name in entry['versioned_installs']:
            return harness
    return None


def classify_windows(executable):
    """Return the harness owning one Windows process image name, or None."""
    name = ntpath.basename(executable or '').lower().removesuffix('.exe')
    return next((harness for harness, entry in CATALOG.items() if name in entry['executables']), None)
