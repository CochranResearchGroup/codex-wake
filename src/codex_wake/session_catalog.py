"""Read-only native saved-session catalog, shared by discovery and recovery.

Discovery semantics originate in codex-util's codex-recent: newest numeric
native index, interactive sources, exact cwd and millisecond usage ordering.
"""
from base64 import urlsafe_b64decode, urlsafe_b64encode
import hashlib
import json
import os
from pathlib import Path
import shlex
import sqlite3
import time
from uuid import UUID

from .managed_inventory import InventoryError


def _scope(home):
    path = Path(home).expanduser().resolve(strict=True)
    if not path.is_dir() or path.stat().st_uid != os.getuid():
        raise ValueError('selected Codex home is unavailable or foreign')
    return path


def _source(database):
    files = []
    for path in (database, Path(str(database) + '-wal')):
        try:
            info = path.stat()
            files.append((path.name, info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns))
        except FileNotFoundError:
            files.append((path.name, None))
    return hashlib.sha256(json.dumps(files).encode()).hexdigest()


def _indexed_global_rows(db, name, conditions, values, after, size):
    """Merge indexed timestamp partitions without a whole-table COALESCE sort."""
    index = 'idx_threads_updated_at_ms'
    if (not any(row[1] == index and not row[4] for row in db.execute('PRAGMA index_list(threads)'))
            or [row[2] for row in db.execute('PRAGMA index_info(idx_threads_updated_at_ms)')]
            != ['updated_at_ms', 'id']):
        return None
    rows = []
    for stamp, predicate in (
            ('updated_at_ms', 'updated_at_ms IS NOT NULL'),
            ('updated_at * 1000', 'updated_at_ms IS NULL')):
        where, parameters = [*conditions, predicate], list(values)
        if after:
            if stamp == 'updated_at_ms':
                where.append('updated_at_ms <= ?'); parameters.append(after[0])
            where.append(f'({stamp} < ? OR ({stamp} = ? AND id < ?))')
            parameters.extend([after[0], after[0], after[1]])
        rows.extend(db.execute(
            f'SELECT id, {name} AS name, cwd, archived, {stamp} AS updated_ms '
            f'FROM threads INDEXED BY {index} WHERE {" AND ".join(where)} '
            f'ORDER BY {stamp} DESC, id DESC LIMIT ?', [*parameters, size]).fetchall())
    return sorted(rows, key=lambda row: (row['updated_ms'] is not None, row['updated_ms'], row['id']),
                  reverse=True)[:size]


def recent(home, *, cwd=None, archived=False, query='', limit=100, cursor=None, thread_id=None):
    """Return bounded native metadata; unavailable is never an empty complete store."""
    if (type(limit) is not int or not 1 <= limit <= 500 or type(archived) is not bool
            or not isinstance(query, str) or len(query) > 1024
            or cwd is not None and (not isinstance(cwd, str) or not Path(cwd).is_absolute())
            or cursor is not None and (not isinstance(cursor, str) or len(cursor) > 4096)):
        raise InventoryError('invalid_argument', 'Invalid native catalog scope or page')
    result = dict(status='unavailable', complete=False, sessions=[], next_cursor=None,
                  scope=dict(home=str(home), cwd=cwd, archived=archived, query=query))
    try:
        selected = _scope(home)
        candidates = [p for p in selected.glob('state_*.sqlite') if p.stem[6:].isdigit()]
        if not candidates:
            raise ValueError('native session index is missing')
        database = max(candidates, key=lambda p: int(p.stem[6:])).resolve(strict=True)
        if database.stat().st_uid != os.getuid():
            raise ValueError('native session index is foreign')
        source = _source(database)
        scope = dict(home=str(selected), cwd=cwd, archived=archived, query=query, thread_id=thread_id)
        after = None
        if cursor:
            page = json.loads(urlsafe_b64decode(cursor.encode()))
            if page['scope'] != scope or page['source'] != source:
                raise InventoryError('stale_cursor', 'Catalog source or selection changed; restart listing')
            after = page['after']
            if not isinstance(after, list) or len(after) != 2 or type(after[0]) is not int or not isinstance(after[1], str):
                raise ValueError('invalid catalog cursor')
        with sqlite3.connect(database.as_uri() + '?mode=ro', uri=True, timeout=.5) as db:
            deadline = time.monotonic() + 2
            db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
            db.row_factory = sqlite3.Row
            db.execute('BEGIN')
            columns = {row[1] for row in db.execute('PRAGMA table_info(threads)')}
            required = {'id', 'title', 'cwd', 'source', 'archived', 'updated_at'}
            if not required <= columns:
                raise ValueError('unsupported native session schema')
            name = "COALESCE(NULLIF(name, ''), title)" if 'name' in columns else 'title'
            updated = 'COALESCE(updated_at_ms, updated_at * 1000)' if 'updated_at_ms' in columns else 'updated_at * 1000'
            conditions, values = ["source IN ('cli', 'vscode')"], []
            if not archived:
                conditions.append('archived = 0')
            if cwd is not None:
                conditions.append('cwd = ?'); values.append(cwd)
            if thread_id:
                conditions.append('id = ?'); values.append(thread_id)
            searchable = ['id', 'title', 'cwd'] + [key for key in ('name', 'first_user_message', 'preview') if key in columns]
            for term in shlex.split(query):
                conditions.append('(' + ' OR '.join(f"instr(lower(COALESCE({key}, '')), lower(?)) > 0" for key in searchable) + ')')
                values.extend([term] * len(searchable))
            rows = None
            if 'updated_at_ms' in columns and cwd is None and not query and thread_id is None:
                rows = _indexed_global_rows(db, name, conditions, values, after, limit + 1)
            if rows is None:
                if after:
                    conditions.append(f'({updated} < ? OR ({updated} = ? AND id < ?))')
                    values.extend([after[0], after[0], after[1]])
                rows = db.execute(f'SELECT id, {name} AS name, cwd, archived, {updated} AS updated_ms FROM threads '
                                  f'WHERE {" AND ".join(conditions)} ORDER BY updated_ms DESC, id DESC LIMIT ?',
                                  [*values, limit + 1]).fetchall()
            sessions = [dict(row) for row in rows[:limit]]
        for row in sessions:
            if (str(UUID(row['id'])) != row['id'] or type(row['updated_ms']) is not int
                    or not isinstance(row['cwd'], str) or row['name'] is not None and not isinstance(row['name'], str)):
                raise ValueError('invalid native session metadata')
        # The read transaction already gives a coherent first-page snapshot.
        # Concurrent native writers invalidate continuation, not that snapshot.
        if cursor and _source(database) != source:
            raise InventoryError('stale_cursor', 'Catalog changed during observation; retry from the first page')
        next_cursor = None
        if len(rows) > limit:
            last = sessions[-1]
            next_cursor = urlsafe_b64encode(json.dumps(dict(scope=scope, source=source,
                after=[last['updated_ms'], last['id']]), sort_keys=True, separators=(',', ':')).encode()).decode()
        return dict(status='completed', complete=True, sessions=sessions, next_cursor=next_cursor,
                    scope={k:v for k,v in scope.items() if k != 'thread_id'},
                    source=dict(home=str(selected), database=database.name, revision=source))
    except InventoryError:
        raise
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as error:
        return dict(result, reason='native_catalog_unavailable', detail=str(error))
