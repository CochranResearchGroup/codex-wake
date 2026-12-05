"""Recovery through the owning application's incident-scoped interface."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
from contextlib import closing, nullcontext

from .process import process_start_time_ticks
from .shortcut_store import locked, read, write


OWNER_FIELDS = ('@codex-bots-owner', '@codex-bots-bot-id', '@codex-bots-thread-id')


def window_owner(marker, bot, thread):
    if marker != 'codex-bots-service':
        return None
    owner = {'application': 'codex-bots'}
    if re.fullmatch(r'[a-z0-9-]{1,128}', bot) and re.fullmatch(r'[a-zA-Z0-9_-]{1,128}', thread):
        owner.update(bot_id=bot, thread_id=thread)
    return owner


class OwnerUnavailable(ValueError):
    pass


def _request(port, path, payload=None):
    # A port from private local configuration cannot supply a URL, redirect,
    # shell command or proxy. Never use an endpoint from saved terminal data.
    with closing(http.client.HTTPConnection('127.0.0.1', port, timeout=3)) as connection:
        body = None if payload is None else json.dumps(payload).encode()
        connection.request('GET' if body is None else 'POST', path, body,
                           headers={'Content-Type': 'application/json'})
        response = connection.getresponse()
        data = response.read(262145)
        if response.status == 409:
            raise OwnerUnavailable('owner_request_conflict')
        if response.status != 200 or len(data) > 262144:
            raise OwnerUnavailable('owner_response_unavailable')
        return json.loads(data)


def _layout(local, tab, owner):
    try:
        runtime = local.runtime(tab)
    except FileNotFoundError as error:
        # Only the specifically configured tmux socket may be absent. A
        # missing tmux binary or another missing dependency is not evidence.
        if error.filename == tab['server']:
            return None, False
        raise
    if not runtime.session_id:
        return None, False
    context = runtime.context(tab['workspace'])
    windows = context['windows']
    matches = [w for w in windows if w.get('app_owner') == owner]
    conflict = any((w.get('app_owner') or {}).get('application') != owner['application']
                   for w in windows)
    overlapping = [w for w in windows if any(w.get('app_owner', {}).get(field) == owner[field]
                                              for field in ('bot_id', 'thread_id'))]
    if len(matches) == 1 and len(overlapping) == 1:
        window = matches[0]
        actual = dict(session=tab['session'], index=window['index'], title=window['name'],
                      window_id=window['window_id'], server_generation=context.get('server_generation'))
        if len(window['panes']) == 1:
            pane = window['panes'][0]
            actual.update(pane_id=pane['pane_id'], pid=pane['pid'],
                          start_ticks=process_start_time_ticks(pane['pid']))
        return actual, conflict
    return None, conflict or bool(overlapping)


def _local_binding(actual, thread):
    # The catalog verifies a qualified TUI in the owner's scope but does not
    # return its pane ID. Correlate the saved thread with this pane's process.
    if not actual.get('start_ticks'):
        return False
    process = Path('/proc') / str(actual['pid'])
    with (process / 'cmdline').open('rb') as stream:
        argv = stream.read(65537)
    if len(argv) > 65536 or process.stat().st_uid != os.geteuid():
        return False
    parts = argv.split(b'\0')
    return (Path(os.readlink(process / 'exe')).name == 'codex' and
            any(a == b'resume' and b == thread.encode() for a, b in zip(parts, parts[1:])) and
            process_start_time_ticks(actual['pid']) == actual['start_ticks'])


def reconcile_owner(local, tab, *, preview):
    owner = tab['app_owner']
    outcome = dict(session=tab['session'], title=tab['title'], index=tab['index'], app_owner=owner,
                   status='held', application_recovery='unavailable')
    try:
        if owner.get('application') != 'codex-bots' or tab['session'] != 'codex-bots':
            return dict(outcome, reason='unsupported_owner_target')
        bot, thread = owner.get('bot_id', ''), owner.get('thread_id', '')
        if not bot or not thread or owner != window_owner('codex-bots-service', bot, thread):
            return dict(outcome, reason='owner_binding_incomplete')
        identity = hashlib.sha256(json.dumps([tab['server'], bot, thread]).encode()).hexdigest()
        directory = local.directory / 'app-owners'
        receipt = directory / (identity + '.json')
        with nullcontext() if preview else locked(directory):
            return _reconcile(local, tab, owner, receipt, outcome, preview)
    except OwnerUnavailable as error:
        return dict(outcome, reason=str(error))
    except (OSError, ValueError, TypeError, AttributeError, KeyError, http.client.HTTPException,
            subprocess.SubprocessError):
        return dict(outcome, reason='owner_evidence_unavailable')


def _reconcile(local, tab, owner, receipt, outcome, preview):
    bot, thread = owner['bot_id'], owner['thread_id']
    try:
        pending = read(receipt)
        outcome.update(status='uncertain', request_id=pending['requestId'])
    except FileNotFoundError:
        pending = None
    actual, conflict = _layout(local, tab, owner)
    if conflict:
        return dict(outcome, reason='owner_layout_conflict')
    if actual:
        outcome.update(actual=actual, application_recovery='layout_only')
    try:
        config = read(local.root / 'restore-app-owners.json')
        port = config[tab['server']]['codex-bots-port']
    except (FileNotFoundError, KeyError):
        raise OwnerUnavailable('owner_not_configured') from None
    if type(port) is not int or not 1 <= port <= 65535:
        raise OwnerUnavailable('invalid_owner_configuration')
    route = '/api/bots/' + bot

    def selected():
        roster = _request(port, '/api/bots')
        return isinstance(roster, list) and [r.get('threadId') for r in roster
               if isinstance(r, dict) and r.get('id') == bot] == [thread]

    if not selected():
        return dict(outcome, reason='owner_thread_changed')
    incident = _request(port, route + '/recovery')['recovery']
    if not actual:
        event = incident.get('eventId')
        if pending and pending.get('expectedEventId') != event:
            return dict(outcome, reason='previous_owner_retry_unverified')
        if (incident.get('retryAvailable') is not True or incident.get('threadId') != thread
                or incident.get('state') not in ('failed', 'needs-review')
                or incident.get('reason') != 'controller_missing'
                or not isinstance(event, str) or not 0 < len(event) <= 160):
            return dict(outcome, reason='owner_retry_unavailable')
        if preview:
            return dict(outcome, status='uncertain' if pending else 'restoreable',
                        reason='previous_owner_retry_unverified' if pending else 'owner_retry_available')
        key = hashlib.sha256(json.dumps([tab['server'], bot, thread, event]).encode()).hexdigest()
        outcome.update(status='uncertain', request_id=key)
        # The owner journals this stable key and validates thread and event
        # at dispatch. A lost response cannot mint a second retry identity.
        request = dict(requestId=key, expectedThreadId=thread, expectedEventId=event)
        if pending and pending != request:
            return dict(outcome, reason='previous_owner_retry_unverified')
        write(receipt, request)
        incident = _request(port, route + '/recovery', request)['recovery']
        actual, conflict = _layout(local, tab, owner)
        if not actual or conflict:
            return dict(outcome, reason='owner_retry_unverified')
        outcome.update(actual=actual, application_recovery='layout_only')
    if (incident.get('state') not in ('healthy', 'recovered')
            or incident.get('threadId', thread) != thread):
        return dict(outcome, reason='owner_recovery_unverified')
    # This metadata-only capability validates a bound live native client
    # and its executable at the owner; no terminal contents are requested.
    catalog = _request(port, route + '/commands')
    if (not _local_binding(actual, thread) or not catalog.get('version') or not isinstance(catalog.get('commands'), list)
            or not selected() or _layout(local, tab, owner) != (actual, False)):
        return dict(outcome, reason='owner_binding_unverified')
    if not preview and 'request_id' in outcome:
        receipt.unlink(missing_ok=True)
    return dict(outcome, status='resumed' if not preview and 'request_id' in outcome else 'already_attached',
                application_recovery='verified',
                reason='owner_retry_verified' if 'request_id' in outcome else 'owner_reused')
