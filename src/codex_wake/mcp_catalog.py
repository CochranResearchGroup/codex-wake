"""Browsable projection of the MCP tool table; the table keeps schema and dispatch authority."""
from __future__ import annotations

from dataclasses import dataclass
import json
import re

from .unified_contract import FAMILIES, canonical, native_operation, tool_name

SURFACES = ('full', 'canonical', 'catalog')

_PURPOSE = (
    'Codex Wake resumes and coordinates agent work on this host. Use it to wake a conversation '
    'after a delay, at a time, or when a file appears; to run recurring schedules; to send tracked '
    'messages to another agent and await the reply; to find, read or steer conversations and '
    'terminal tabs; and to run multi-step programs with limits. For ordinary immediate work use '
    'your native tools. ')
_RECEIPT = ' Inspect the returned receipt before claiming an effect happened.'
_SMALL = (
    'The listed tools cover daily use. Everything else is in the catalogue: '
    'call wake_catalog to browse families, wake_search to find an operation, wake_schema before '
    'first use, then wake_read (no effects) or wake_invoke (effects).')
_WIDE = (
    'Every operation is listed as a tool; call it directly. To find one, call wake_catalog to '
    'browse families or wake_search, and wake_schema before first use. wake_read (no effects) '
    'and wake_invoke (effects) run an operation by its catalogue path.')


def instructions(surface):
    """Server instructions that hold for what the surface lists."""
    if surface not in SURFACES:
        raise ValueError('unknown tool surface: ' + surface)
    return _PURPOSE + (_SMALL if surface == 'catalog' else _WIDE) + _RECEIPT

# Listed beside the catalogue tools on the `catalog` surface. Chosen from observed call
# counts (plan 0295): these operations carry about nine in ten calls.
DIRECT = (
    'wakes.intents.file', 'wakes.intents.at', 'wakes.intents.after',
    'wakes.schedules.show', 'wakes.schedules.list', 'wakes.schedules.register',
    'wakes.schedules.revise', 'wakes.schedules.cancel',
    'control.list', 'control.cancel', 'environment.discovery.current',
    'messages.send', 'messages.inbox')

_REFERENCE = {'type': 'string', 'minLength': 1, 'maxLength': 200,
              'description': 'Dotted catalogue path (wakes.schedules.register) or any Wake tool name.'}
_ARGUMENTS = {'type': 'object', 'description': 'Arguments exactly as wake_schema reports for the operation.'}
# name: (description, properties, required, read-only)
TOOLS = {
    'wake_catalog': (
        'Browse Wake operations as a tree. Without a path, lists the top-level families; with a '
        'path, lists its child families and operations with one summary line each.',
        {'path': {'type': 'string', 'maxLength': 200,
                  'description': 'Dotted family path such as environment.tabs. Omit for the top level.'}},
        [], True),
    'wake_search': (
        'Find Wake operations by words in their path, summary or description.',
        {'query': {'type': 'string', 'minLength': 1, 'maxLength': 200},
         'limit': {'type': 'integer', 'minimum': 1, 'maximum': 50}},
        ['query'], True),
    'wake_schema': (
        'Return one operation\'s full description, input schema and whether to call it with '
        'wake_read or wake_invoke. Read it before first use of an operation.',
        {'operation': _REFERENCE}, ['operation'], True),
    'wake_read': (
        'Run one read-only Wake operation. Refuses any operation that has effects; '
        'use wake_invoke for those.',
        {'operation': _REFERENCE, 'arguments': _ARGUMENTS}, ['operation'], True),
    'wake_invoke': (
        'Run one Wake operation, including operations with effects. The operation\'s own schema, '
        'caller identity, grants and idempotency rules apply exactly as when it is called directly.',
        {'operation': _REFERENCE, 'arguments': _ARGUMENTS}, ['operation'], False),
}

# Tool-name heads that are one word in the catalogue although they contain an underscore.
_COMPOUND_HEADS = ('goal_limits', 'task_briefs', 'grok_auth', 'grok_models')
_SUMMARY_LIMIT = 80


@dataclass(frozen=True)
class Operation:
    path: str
    tool: str          # the one name listed for this operation
    names: tuple       # every tool name that dispatches to it
    summary: str
    readonly: bool
    description: str

    def entry(self):
        return dict(kind='operation', path=self.path, tool=self.tool, names=list(self.names),
                    summary=self.summary, effect='read' if self.readonly else 'effect')


class CatalogError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code

    def payload(self):
        return {'error': {'code': self.code, 'message': str(self)}}


def _summary(description):
    text = ' '.join(description.split())
    sentence = re.split(r'(?<=[.;:])\s', text, maxsplit=1)[0].rstrip('.;:')
    if len(sentence) <= _SUMMARY_LIMIT:
        return sentence
    return sentence[:_SUMMARY_LIMIT - 1].rsplit(' ', 1)[0] + '…'


def _unfiled_path(name):
    """Operations outside the canonical families keep their published name as the path."""
    rest = name.removeprefix('wake_')
    for head in _COMPOUND_HEADS:
        if rest.startswith(head + '_'):
            return head + '.' + rest[len(head) + 1:]
    head, separator, tail = rest.partition('_')
    if not separator or head in ('pause', 'owner'):
        return 'control.' + rest
    return head + '.' + tail


class Catalog:
    """One path, one listed tool name and one summary per operation in a tool table."""

    def __init__(self, specs):
        grouped = {}
        for name, spec in specs.items():
            key = (spec[0], spec[1], json.dumps(spec[3], sort_keys=True, default=str),
                   json.dumps(spec[4]), spec[5])
            grouped.setdefault(key, []).append(name)
        self.operations, self._by_name = {}, {}
        for (group, verb, *_), names in grouped.items():
            operation = verb if group == 'unified' else canonical(native_operation(group, verb))
            if tool_name(operation) in names and operation.split('.')[0] in FAMILIES:
                path, tool = operation, tool_name(operation)
            elif len(names) == 1:
                path, tool = _unfiled_path(names[0]), names[0]
            else:
                raise ValueError('operation has several names and no canonical one: ' + ', '.join(names))
            if path in self.operations:
                raise ValueError('conflicting catalogue path: ' + path)
            spec = specs[tool]
            entry = Operation(path, tool, tuple(sorted(names)), _summary(spec[2]), spec[5], spec[2])
            self.operations[path] = entry
            for name in names:
                self._by_name[name] = entry
        for path in self.operations:
            parts = path.split('.')
            if any('.'.join(parts[:depth]) in self.operations for depth in range(1, len(parts))):
                raise ValueError('catalogue operation is also a family: ' + path)
        missing = [path for path in DIRECT if path not in self.operations]
        if missing:
            raise ValueError('direct tools are not operations: ' + ', '.join(missing))

    def resolve(self, reference):
        entry = self.operations.get(reference) or self._by_name.get(reference)
        if entry is None:
            raise CatalogError('unknown_operation',
                               'No such operation. Find one with wake_search or wake_catalog.')
        return entry

    def listed(self, surface):
        """Tool-table names a surface lists; every name stays callable on every surface."""
        if surface == 'full':
            return list(self._by_name)
        if surface == 'canonical':
            return [entry.tool for entry in self.operations.values()]
        if surface == 'catalog':
            return [self.operations[path].tool for path in DIRECT]
        raise ValueError('unknown tool surface: ' + surface)

    def browse(self, path=''):
        prefix = path + '.' if path else ''
        families, operations = {}, []
        for entry in self.operations.values():
            if not entry.path.startswith(prefix):
                continue
            head, _, tail = entry.path[len(prefix):].partition('.')
            if tail:
                counts = families.setdefault(head, [0, 0])
                counts[0 if entry.readonly else 1] += 1
            else:
                operations.append(entry.entry())
        if not families and not operations:
            raise CatalogError('unknown_catalog_path',
                               'No such family. Call wake_catalog without a path for the top level.')
        children = [dict(kind='family', path=prefix + name, operations=read + effect,
                         summary=f'{read} read, {effect} effect operations')
                    for name, (read, effect) in sorted(families.items())]
        return dict(path=path, children=children + sorted(operations, key=lambda item: item['path']))

    def search(self, query, limit=10):
        words = [word for word in re.split(r'[^a-z0-9]+', query.lower()) if word]
        scored = []
        for entry in self.operations.values():
            names = (entry.path + ' ' + ' '.join(entry.names)).lower()
            text = (entry.summary + ' ' + entry.description).lower()
            in_name = sum(word in names for word in words)
            in_text = sum(word in text for word in words if word not in names)
            if in_name + in_text == len(words) and words:
                scored.append((-in_name, len(entry.path), entry.path, entry))
        return dict(query=query, operations=[item[3].entry() for item in sorted(scored)[:limit]])

    def describe(self, reference, input_schema):
        entry = self.resolve(reference)
        return dict(operation=entry.path, tool=entry.tool, names=list(entry.names),
                    description=entry.description, input_schema=input_schema(entry.tool),
                    effect='read' if entry.readonly else 'effect',
                    call_with='wake_read' if entry.readonly else 'wake_invoke')
