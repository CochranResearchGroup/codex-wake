"""Compare counterbalanced installed tracking receipts to the previously frozen budgets."""
import argparse
import json
from pathlib import Path


def idle_remote_probes(arm, per_tab_limit):
    idle = arm['phases']['idle']
    if idle['inventories'] < 1 or idle['remote_native_methods'].get('thread/read', 0) != per_tab_limit:
        return False
    if 'remote_request_lifecycle' not in arm:
        # Replay the original gate exactly for archived experiments.
        return idle['remote_native_methods'].get('thread/loaded/list', 0) == idle['inventories']
    lifecycle = arm['remote_request_lifecycle']
    attempts = lifecycle['attempts']
    receivers = dict(lifecycle['receivers'])
    native = lifecycle['native_methods']
    if (len(set(attempts)) != len(attempts) or len(receivers) != len(lifecycle['receivers'])
            or len(set(receivers.values())) != len(receivers) or not receivers.keys() <= set(attempts)
            or set(native) != set(receivers.values())):
        return False
    phase_ids = []
    for name, phase in arm['phases'].items():
        ids = phase['request_ids']
        if len(ids) != phase['inventories']:
            return False
        phase_ids.extend(ids)
        if name in ('idle', 'changes') and not set(ids) <= receivers.keys():
            return False
    # An async SSH command can finish in the following phase. Every
    # destination invocation must still make exactly one shared native census.
    return (len(set(phase_ids)) == len(phase_ids) and set(phase_ids) <= set(attempts)
            and all(counts.get('thread/loaded/list', 0) == 1 for counts in native.values())
            and all(native[receivers[request]].get('thread/read', 0) == per_tab_limit
                    for request in idle['request_ids']))


def compare(arms, baseline):
    limits = baseline['budgets']
    pairs = []
    checks = {}
    for number in (1,2):
        off = arms[f'{number}-disabled']
        on = arms[f'{number}-enabled']
        label = f'pair_{number}'
        checks[label+'_population'] = (off['local_bound']==on['local_bound']==46
            and on['remote_bound']==4 and on['former_tab_rows']==46 and off['former_tab_rows']==0)
        checks[label+'_source'] = on['installed_source_sha256']==off['installed_source_sha256']
        checks[label+'_cleanup'] = not (off['remaining_fixture_processes'] or on['remaining_fixture_processes'])
        comparison = {}
        for phase in ('idle','changes','outage'):
            enabled = on['phases'][phase]
            disabled = off['phases'][phase]
            e_cpu = enabled['cpu_percent_one_core']
            d_cpu = disabled['cpu_percent_one_core']
            added_rss = enabled['peak_tree_rss_bytes']-disabled['peak_tree_rss_bytes']
            # Bound the maximum added CPU using the opposite endpoints of the
            # two StableTime intervals. Neither WSL guest elapsed time nor
            # rounding near a threshold can turn a failure into a pass.
            upper_added = e_cpu - 100*disabled['cpu_seconds']/disabled['elapsed_seconds'][1]
            comparison[phase] = dict(enabled_percent=e_cpu, disabled_percent=d_cpu,
                added_percentage_points=e_cpu-d_cpu, upper_added_percentage_points=upper_added,
                enabled_peak_rss_bytes=enabled['peak_tree_rss_bytes'],disabled_peak_rss_bytes=disabled['peak_tree_rss_bytes'],
                added_peak_rss_bytes=added_rss, enabled_write_bytes=enabled['disk_write_bytes'],
                disabled_write_bytes=disabled['disk_write_bytes'], enabled_requests=enabled['inventories'],
                disabled_requests=disabled['inventories'])
            checks[label+'_'+phase+'_memory'] = added_rss<=limits['max_added_rss_bytes']
            checks[label+'_'+phase+'_window'] = all(p['elapsed_seconds'][0]>=60 and p['monitor_publications']>1
                and len(p['sample_intervals'])>=5 for p in (enabled,disabled))
            checks[label+'_'+phase+'_disabled_baseline'] = disabled['inventories']==0 and not disabled['changed_tracking_files']
            if phase=='idle':
                checks[label+'_idle_cpu'] = upper_added<=limits['idle_cpu_added_percentage_points']
                checks[label+'_idle_roster_writes'] = sum(enabled['changed_tracking_files'].values())==limits['idle_recurring_roster_writes']
                checks[label+'_idle_remote_probes'] = idle_remote_probes(on, limits['idle_per_tab_remote_probes'])
            if phase=='changes':
                checks[label+'_changes_cpu'] = upper_added<=limits['change_burst_cpu_added_percentage_points']
                checks[label+'_changes_observed'] = (enabled['changed_tracking_files'].get('environment-roster/tabs',0)>0
                    and enabled['changed_tracking_files'].get('former-tabs',0)>0
                    and all(p['renamed_windows']>=50 for p in (enabled,disabled)))
            if phase=='outage':
                schedules = enabled['shared_observations']
                delays = [row[3] for row in schedules if row[1]=='stale']
                checks[label+'_outage_schedule'] = (len({s[0] for s in schedules})==limits['unreachable_destination_retry_schedules_per_scope']
                    and delays[:2]==[60,120] and enabled['inventories']==len(delays))
        pairs.append(comparison)
    return dict(passed=all(checks.values()), limits=limits, checks=checks, paired_costs=pairs, arms=arms)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--directory',type=Path)
    source.add_argument('--verify',type=Path,help='Recompute a checked-in report from its four embedded receipts.')
    parser.add_argument('--output',type=Path)
    args = parser.parse_args()
    if bool(args.directory) != bool(args.output):
        parser.error('--output is required with --directory and only with --directory')
    repo = Path(__file__).resolve().parents[1]
    baseline = json.loads((repo/'docs/dev/evidence/plan0270/roster-baseline.json').read_text())
    if args.verify:
        recorded = json.loads(args.verify.read_text())
        result = compare(recorded['arms'],baseline)
        if result != recorded:
            raise SystemExit('Archived summary disagrees with its receipts or the frozen budgets')
    else:
        arms = {key:json.loads((args.directory/(key+'.json')).read_text())
                for key in ('1-disabled','1-enabled','2-enabled','2-disabled')}
        result = compare(arms,baseline)
        with args.output.open('x') as out:
            json.dump(result,out,indent=2)
            out.write('\n')
    print(json.dumps({'passed':result['passed'],'failed_checks':[key for key,ok in result['checks'].items() if not ok]}))
    raise SystemExit(0 if result['passed'] else 1)
