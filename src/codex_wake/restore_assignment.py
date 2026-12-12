"""Freeze one-to-one local destinations before a manual recovery batch."""
from collections import defaultdict, Counter
import subprocess

from .restore_local import capture_record,manual_receipt,scoped_record
from .tab_recovery import _load
from .wake_restore_placement import _panes


def intended_views(tabs):
    """Mark saved multiplicity over the whole server layout, before selection."""
    result=[dict(tab) for tab in tabs];keys={};counts=Counter()
    for i,tab in enumerate(result):
        try:
            record,reason=capture_record(tab)
            if reason or tab.get('app_owner'):continue
            key=(tab['server'],record['identity']['namespace'],record['identity']['conversation_id'])
            keys[i]=key
            selection=tab.get('binding_selection')
            # Current rows appended by recency discovery describe replacements,
            # not additional saved views requested by the operator.
            if not selection or selection.get('previous_conversation_id') is not None:
                counts[key]+=1
        except (ValueError,OSError,KeyError,subprocess.SubprocessError):continue
    for i,key in keys.items():result[i]['allow_mirror']=bool(result[i].get('allow_mirror') or counts[key]>1)
    return result


def assign(local, tabs):
    result = intended_views(tabs)
    groups = defaultdict(list)
    for index, tab in enumerate(result):
        try:
            record, reason = capture_record(tab)
        except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
            tab['assignment_reason'] = getattr(error, 'code', 'local_evidence_unavailable')
            continue
        if not reason and not tab.get('app_owner'):
            groups[(tab['server'], tab['session'])].append((index, tab, record))
    for members in groups.values():
        try:
            runtime = local.runtime(members[0][1])
            context = runtime.context(members[0][1]['workspace'])
            if not context['session_id']:
                continue
            rows = _panes(runtime.terminal, None, context['session_id'])
        except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
            for _, tab, _ in members:
                tab['assignment_reason'] = getattr(error, 'code', 'local_evidence_unavailable')
            continue
        windows = {}
        for row in rows:
            windows.setdefault(row['window_id'], []).append(row)
        used = set()
        pending = sorted(members, key=lambda item: (item[1]['index'], item[2]['identity']['conversation_id']))
        # Surviving exact conversations always reserve their own attachments.
        for index, tab, record in pending:
            try:
                intent,receipt=manual_receipt(local.directory,tab,record['identity'])
                prior = _load(receipt) if receipt.is_file() else None
                target = prior.get('target', {}).get('restore_target') if prior and prior['status'] != 'completed' else None
                if target:
                    tab['destination_window'] = target['window_id']
                    used.add(target['window_id'])
                    stage = (prior['rows'][0].get('placement') or {}).get('staging')
                    if stage:
                        used.add(stage['window_id'])
                    continue
                if tab.get('allow_mirror'):
                    stable=tab.get('window_id') if tab.get('server_generation')==context.get('server_generation') else None
                    choices=[p[0] for wid,p in windows.items() if wid not in used and (wid==stable or p[0]['window_name']==tab['title'])]
                    choices.sort(key=lambda p:(p['window_id']!=stable,int(p['window_index'])!=tab['index'],int(p['window_index'])))
                    if choices:
                        tab['destination_window']=choices[0]['window_id']
                        used.add(choices[0]['window_id'])
                    record=scoped_record(tab,record,context)
                binding = runtime.binding(record, context)
            except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
                tab['assignment_reason'] = getattr(error, 'code', 'local_evidence_unavailable')
                continue
            if binding['state'] == 'ready':
                tab['destination_window'] = binding['window_id']
                used.add(binding['window_id'])
        for index, tab, record in sorted(pending, key=lambda item: not bool(item[1].get('requested_destination'))):
            if 'destination_window' in tab or tab.get('assignment_reason'):
                continue
            requested = tab.get('requested_destination')
            if requested:
                matches = [panes[0] for panes in windows.values() if
                           int(panes[0]['window_index']) == requested['index'] and
                           panes[0]['window_name'] == requested['title']]
                if len(matches) != 1 or matches[0]['window_id'] in used:
                    tab['assignment_reason'] = 'restore_explicit_destination_unavailable'
                    continue
                tab['destination_window'] = matches[0]['window_id']
                used.add(matches[0]['window_id'])
                continue
            stable = (tab.get('window_id') if tab.get('server_generation') == context.get('server_generation')
                      and tab.get('server_generation') else None)
            candidates = [panes[0] for wid, panes in windows.items() if wid not in used and
                          (wid == stable or panes[0]['window_name'] == tab['title'])]
            ranked = sorted(candidates, key=lambda row: (
                row['window_id'] != stable,
                int(row['window_index']) != tab['index'],
                row['pane_current_path'] != record['identity']['root'],
                int(row['window_index'])))
            if ranked:
                tab['destination_window'] = ranked[0]['window_id']
                used.add(ranked[0]['window_id'])
            else:
                tab['destination_window'] = None
    return result
