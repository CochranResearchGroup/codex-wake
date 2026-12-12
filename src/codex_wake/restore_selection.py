"""Resolve operator selections against saved window numbers and exact titles."""
import re


def register(parser):
    parser.add_argument('--here', action='store_true', help='Restore the saved conversation in this invoking tab')
    parser.add_argument('--history', action='store_true', help='List complete saved layouts')
    parser.add_argument('--state', help='Select a saved layout by full ID, or latest')
    parser.add_argument('--abandon', action='store_true', help='Release the selected recovery without launching')
    parser.add_argument('selectors', nargs='*', metavar='TAB',
                        help='Saved number/range/title, or current INDEX:TITLE target')
    parser.add_argument('--title', action='append', default=[], help='Exact title, including numeric titles')
    parser.add_argument('--session', help='Exact saved terminal session')
    parser.add_argument('--all', action='store_true', help='Select all saved windows on this server')
    parser.add_argument('--rebuild-nested', action='store_true',
                        help='Rebuild a lost managed remote multiplexer for selected views')
    parser.add_argument('--preview', '--dry-run', action='store_true', help='Show expected outcomes without restoring')


def selected_server(sessions, session):
    servers = {group['server'] for group in sessions if group['name'] == session}
    if not servers:
        servers = {group['server'] for group in sessions}
    if len(servers) > 1:
        raise ValueError('Ambiguous terminal server. Select an exact --session or use an attached shell.')
    return next(iter(servers), None)


def _titles(tab):
    names={tab['title']}
    destination=tab.get('requested_destination')
    if destination and (tab.get('binding_selection') or {}).get('attachment'):
        names.add(destination['title'])
    return names


def select(sessions, args, default_session):
    tokens = []
    for token in args.selectors:
        if ',' in token and re.fullmatch(r'[0-9, -]+', token):
            tokens.extend((part.strip(), False) for part in token.split(','))
        else:
            tokens.append((token, False))
    tokens.extend((title, True) for title in args.title)
    if args.all and tokens:
        raise ValueError('--all cannot be combined with individual windows')
    scope = args.session or (None if args.all else default_session)
    if not scope and not args.all:
        raise ValueError('Containing session is unknown. Select an explicit --session.')
    groups = [group for group in sessions if scope is None or group['name'] == scope]
    if not groups:
        raise ValueError('No saved session matches this selection')
    if len({g['server'] for g in groups}) != 1 or len({g['name'] for g in groups}) != len(groups):
        raise ValueError('Ambiguous saved server or session. Select from an attached terminal.')
    rows = [tab for group in groups for tab in group['tabs']]
    if not tokens:
        return rows
    selected = set()
    targets = {}
    for token, literal in tokens:
        destination = None if literal else re.fullmatch(r'([0-9]+):(.+)', token)
        if destination:
            matches = [i for i, tab in enumerate(rows) if destination[2] in _titles(tab)]
            if len(matches) != 1:
                raise ValueError('Current INDEX:TITLE requires one saved conversation with that title; use saved numbers for duplicate titles.')
            target = dict(index=int(destination[1]), title=destination[2])
            if matches[0] in targets and targets[matches[0]] != target:
                raise ValueError('Conflicting current destinations for the same saved conversation')
            targets[matches[0]] = target
            selected.update(matches)
            continue
        numbers = None if literal else re.fullmatch(r'([0-9]+)(?:-([0-9]+))?', token)
        if numbers:
            lo = int(numbers[1])
            hi = int(numbers[2] or numbers[1])
            matches = [i for i, tab in enumerate(rows) if lo <= tab['index'] <= hi]
            if len({rows[i]['index'] for i in matches}) != len(matches):
                raise ValueError(f'Ambiguous saved number in {token!r}')
        else:
            matches = [i for i, tab in enumerate(rows) if token in _titles(tab)]
            if len(matches) > 1:
                raise ValueError(f'Ambiguous saved title {token!r}. Select a saved number.')
        if not matches:
            raise ValueError(f'No saved windows match {token!r}')
        selected.update(matches)
    return [dict(tab, requested_destination=targets[i]) if i in targets else tab
            for i, tab in enumerate(rows) if i in selected]
