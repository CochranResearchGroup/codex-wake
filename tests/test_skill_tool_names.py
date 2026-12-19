"""The Wake skill names only tools the small surface lists and catalogue paths that exist."""
from pathlib import Path
import re
import unittest

from codex_wake import mcp_catalog
from codex_wake.mcp_server import SPECS


SKILL = Path(__file__).resolve().parents[1] / 'skills/codex-wake'
CATALOG = mcp_catalog.Catalog(SPECS)
LISTED = set(mcp_catalog.TOOLS) | set(CATALOG.listed('catalog'))
# Argument names such as wake_id share the tool prefix and are not tools.
ARGUMENTS = {name for spec in SPECS.values() for name in spec[3]}
FAMILIES = {path.split('.')[0] for path in CATALOG.operations}

_TOOL = re.compile(r'(?<![A-Za-z0-9_.-])wake_[a-z0-9_-]*[a-z0-9]')
_PATH = re.compile(r'`([a-z_]+(?:\.[a-z_-]+)+)`')


def problems(text):
    """Tool names the small surface does not list, and catalogue paths that resolve to nothing."""
    found = []
    for name in _TOOL.findall(text):
        if name in LISTED or name in ARGUMENTS:
            continue
        if name in SPECS:
            found.append(f'{name}: not listed on the small surface; write `{CATALOG.resolve(name).path}`')
        else:
            found.append(f'{name}: no such tool')
    for path in _PATH.findall(text):
        if path.split('.')[0] not in FAMILIES or path in CATALOG.operations:
            continue
        try:
            CATALOG.browse(path)
        except mcp_catalog.CatalogError:
            found.append(f'{path}: no such catalogue path')
    return found


class SkillToolNameTests(unittest.TestCase):
    def test_skill_names_only_listed_tools_and_existing_catalogue_paths(self):
        files = sorted(path for path in SKILL.rglob('*') if path.is_file())
        self.assertTrue(files)
        found = [f'{path.relative_to(SKILL)}: {problem}'
                 for path in files for problem in problems(path.read_text())]
        self.assertEqual(found, [])

    def test_listed_tools_arguments_and_existing_paths_pass(self):
        text = ('Call wake_wakes_intents_after, wake_list or wake_schema; pass wake_id. '
                'Run `messages.reply` or browse `environment.tabs`; read `dispatch_result.turn_id`.')
        self.assertEqual(problems(text), [])

    def test_unlisted_and_unknown_names_are_reported(self):
        self.assertEqual(problems('Use wake_environment_discovery_spawn, then wake_nope and `wakes.intents.nope`.'), [
            'wake_environment_discovery_spawn: not listed on the small surface; write `environment.discovery.spawn`',
            'wake_nope: no such tool',
            'wakes.intents.nope: no such catalogue path'])


if __name__ == '__main__':
    unittest.main()
