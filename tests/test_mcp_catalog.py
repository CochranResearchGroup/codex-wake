"""The MCP startup surface stays small while every operation stays reachable."""
import contextlib
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest

from mcp import Client, StdioServerParameters

from codex_wake.mcp_server import SPECS, CommandRunner, create_server

CATALOGUE = {'wake_catalog', 'wake_search', 'wake_schema', 'wake_read', 'wake_invoke'}
SPAWN = dict(profile='worker', intent='worker-report', name='worker', task='Report42',
             expires_at='2030-01-01T00:00:00Z',
             caller_thread_id='00000000-0000-7000-8000-000000000011')


@contextlib.asynccontextmanager
async def server(*extra):
    """A real stdio server whose CLI child records its arguments in `marker`."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        marker = root / 'called.json'
        cli = root / 'cli'
        cli.write_text(f'#!{sys.executable}\nimport json,sys,pathlib\n'
            f'pathlib.Path({str(marker)!r}).write_text(json.dumps(sys.argv[1:]))\n'
            'print(json.dumps({"argv":sys.argv[1:]}))\n')
        cli.chmod(0o700)
        args = ['-m', 'codex_wake.mcp_server', '--cli', str(cli),
                '--lifecycle-profiles', str(root / 'host-profiles.json'),
                '--wake-root', str(root / 'journal'), *extra]
        parameters = StdioServerParameters(command=sys.executable, args=args,
            env=dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1] / 'src')))
        async with Client(parameters, mode='legacy') as client:
            yield client, marker


def body(result):
    return json.loads(result.content[0].text)


class CatalogSurfaceTests(unittest.IsolatedAsyncioTestCase):
    async def test_default_surface_meets_the_startup_budget(self):
        async with server() as (client, _):
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            self.assertLessEqual(len(tools), 20)
            self.assertLessEqual(sum(map(len, tools)), 500)
            self.assertLessEqual(CATALOGUE, set(tools))
            self.assertLessEqual(set(tools) - CATALOGUE, set(SPECS))
            self.assertTrue(client.instructions)
            self.assertLessEqual(len(client.instructions), 1000)
            for name in CATALOGUE:
                self.assertIn(name, client.instructions)
            self.assertIn('Everything else is in the catalogue', client.instructions)
            for name in CATALOGUE - {'wake_invoke'}:
                self.assertTrue(tools[name].annotations.read_only_hint, name)
            self.assertFalse(tools['wake_invoke'].annotations.read_only_hint)
            self.assertTrue(tools['wake_invoke'].annotations.destructive_hint)

    async def test_embedded_default_matches_explicit_catalog(self):
        async with server('--tool-surface', 'catalog') as (client, _):
            expected = {tool.name for tool in (await client.list_tools()).tools}
        async with Client(create_server(CommandRunner()), mode='legacy') as client:
            names = {tool.name for tool in (await client.list_tools()).tools}
            self.assertEqual(len(names), 18)
            self.assertEqual(names, expected)

    def test_full_selector_is_rejected(self):
        result = subprocess.run([sys.executable, '-m', 'codex_wake.mcp_server',
            '--tool-surface', 'full'], input='', capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 2)
        for option in ('full', 'canonical', 'catalog'):
            self.assertIn(option, result.stderr)

    def assert_wide_instructions(self, text):
        self.assertLessEqual(len(text), 1000)
        self.assertIn('Every operation is listed as a tool', text)
        self.assertNotIn('Everything else is in the catalogue', text)
        for name in CATALOGUE:
            self.assertIn(name, text)

    async def test_canonical_surface_lists_one_name_per_operation(self):
        async with server('--tool-surface', 'canonical') as (client, _):
            names = {tool.name for tool in (await client.list_tools()).tools} - CATALOGUE
            self.assertEqual(names, set(SPECS))
            self.assert_wide_instructions(client.instructions)
            self.assertIn('wake_environment_tabs_list', names)
            self.assertNotIn('wake_tabs_list', names)
            self.assertIn('wake_messages_send', names)
            async def count(path):
                total = 0
                for child in body(await client.call_tool('wake_catalog', {'path': path}))['children']:
                    total += 1 if child['kind'] == 'operation' else await count(child['path'])
                return total
            self.assertEqual(await count(''), len(names))

    async def test_browsing_reaches_every_operation_at_exactly_one_path(self):
        async with server('--tool-surface', 'catalog') as (client, _):
            seen = []
            async def walk(path):
                listing = body(await client.call_tool('wake_catalog', {'path': path} if path else {}))
                for child in listing['children']:
                    self.assertLessEqual(len(child['summary']), 80, child)
                    if child['kind'] == 'operation':
                        self.assertIn(child['tool'], SPECS)
                        self.assertIn(child['effect'], ('read', 'effect'))
                        seen.append(child)
                    else:
                        self.assertGreater(child['operations'], 0)
                        await walk(child['path'])
            await walk('')
            tools = [child['tool'] for child in seen]
            self.assertEqual(len(tools), len(set(tools)))
            self.assertEqual(len({child['path'] for child in seen}), len(seen))
            # Each operation has exactly one native name.
            covered = set()
            for child in seen:
                self.assertEqual(child['names'], [child['tool']])
                covered.update(child['names'])
            self.assertEqual(covered, set(SPECS))
            unknown = await client.call_tool('wake_catalog', {'path': 'no.such.family'})
            self.assertTrue(unknown.is_error)
            self.assertEqual(body(unknown)['error']['code'], 'unknown_catalog_path')

    async def test_search_and_schema_describe_an_operation_before_use(self):
        async with server('--tool-surface', 'catalog') as (client, _):
            found = body(await client.call_tool('wake_search', {'query': 'schedules register'}))
            self.assertEqual(found['operations'][0]['path'], 'wakes.schedules.register')
            self.assertEqual(body(await client.call_tool('wake_search', {'query': 'zzzz-nothing'}))['operations'], [])
            direct = {tool.name: tool for tool in (await client.list_tools()).tools}['wake_wakes_schedules_register']
            for reference in ('wakes.schedules.register', 'wake_wakes_schedules_register'):
                schema = body(await client.call_tool('wake_schema', {'operation': reference}))
                self.assertEqual(schema['operation'], 'wakes.schedules.register')
                self.assertEqual(schema['tool'], 'wake_wakes_schedules_register')
                self.assertEqual(schema['input_schema'], direct.input_schema)
                self.assertEqual(schema['description'], direct.description)
                self.assertEqual(schema['call_with'], 'wake_invoke')
            self.assertEqual(body(await client.call_tool('wake_schema', {'operation': 'wake_list'}))['call_with'], 'wake_read')
            missing = await client.call_tool('wake_schema', {'operation': 'wake_no_such'})
            self.assertTrue(missing.is_error)
            self.assertEqual(body(missing)['error']['code'], 'unknown_operation')


class CatalogDispatchTests(unittest.IsolatedAsyncioTestCase):
    async def test_retired_names_never_dispatch(self):
        # Native names from 72514dcc. Refuse before validation or CLI dispatch.
        retired = Path(__file__).with_name('fixtures') / 'p297_retired_names.txt'
        names = retired.read_text().splitlines()
        self.assertEqual(len(set(names)), 222)
        async with server() as (client, marker):
            for name in names:
                for tool in (name, 'wake_schema', 'wake_read', 'wake_invoke'):
                    args = {} if tool == name else {'operation': name}
                    result = await client.call_tool(tool, args)
                    self.assertTrue(result.is_error, name)
                    error = body(result)['error']
                    self.assertEqual(error['code'], 'unknown_tool' if tool == name else 'unknown_operation', name)
                    self.assertIn('wake_search', error['message'])
            self.assertFalse(marker.exists())

    async def test_invoke_dispatches_exactly_like_the_direct_tool_under_any_name(self):
        async with server() as (client, marker):
            direct = await client.call_tool('wake_environment_discovery_spawn', SPAWN)
            self.assertFalse(direct.is_error)
            expected = json.loads(marker.read_text())
            for reference in ('environment.discovery.spawn', 'wake_environment_discovery_spawn'):
                marker.unlink()
                result = await client.call_tool('wake_invoke', {'operation': reference, 'arguments': SPAWN})
                self.assertFalse(result.is_error, reference)
                self.assertEqual(json.loads(marker.read_text()), expected, reference)
                self.assertEqual(body(result), body(direct))

    async def test_read_refuses_an_effect_operation_before_dispatch(self):
        async with server('--tool-surface', 'catalog') as (client, marker):
            refused = await client.call_tool('wake_read', {'operation': 'environment.discovery.spawn', 'arguments': SPAWN})
            self.assertTrue(refused.is_error)
            self.assertEqual(body(refused)['error']['code'], 'effect_operation_requires_invoke')
            self.assertFalse(marker.exists())
            # A read-only operation reaches the same owner and answer as its direct tool.
            direct = await client.call_tool('wake_environment_discovery_resolve', {'selector': 'amazon ads'})
            self.assertFalse(direct.is_error)
            expected = json.loads(marker.read_text())
            marker.unlink()
            through = await client.call_tool('wake_read', {'operation': 'environment.discovery.resolve',
                'arguments': {'selector': 'amazon ads'}})
            self.assertEqual(json.loads(marker.read_text()), expected)
            self.assertEqual((through.is_error, body(through)), (False, body(direct)))

    async def test_invoke_keeps_the_operation_schema_and_unknown_names_fail_closed(self):
        async with server('--tool-surface', 'catalog') as (client, marker):
            invalid = await client.call_tool('wake_invoke', {'operation': 'environment.discovery.spawn',
                'arguments': dict(SPAWN, profiles='/caller/override')})
            self.assertTrue(invalid.is_error)
            self.assertEqual(body(invalid)['error']['code'], 'invalid_argument')
            unknown = await client.call_tool('wake_invoke', {'operation': 'environment.discovery.nope', 'arguments': {}})
            self.assertEqual(body(unknown)['error']['code'], 'unknown_operation')
            nested = await client.call_tool('wake_invoke', {'operation': 'wake_invoke', 'arguments': {}})
            self.assertEqual(body(nested)['error']['code'], 'unknown_operation')
            extra = await client.call_tool('wake_invoke', {'operation': 'control.list', 'arguments': {}, 'wake_root': '/x'})
            self.assertEqual(body(extra)['error']['code'], 'invalid_argument')
            self.assertFalse(marker.exists())

    async def test_caller_runtime_refusal_is_the_same_through_the_catalogue(self):
        async with server('--tool-surface', 'catalog', '--actor-runtime', 'grok') as (client, marker):
            direct = await client.call_tool('wake_environment_discovery_spawn', SPAWN)
            through = await client.call_tool('wake_invoke', {'operation': 'environment.discovery.spawn', 'arguments': SPAWN})
            self.assertTrue(direct.is_error and through.is_error)
            self.assertEqual(body(direct)['error']['code'], 'native_caller_attestation_unavailable')
            self.assertEqual(body(through), body(direct))
            self.assertFalse(marker.exists())


if __name__ == '__main__':
    unittest.main()
