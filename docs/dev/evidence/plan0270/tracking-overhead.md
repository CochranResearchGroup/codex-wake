# Tracking overhead at 50 tabs

Issue #820 under #813. The limits in `roster-baseline.json` predate these measurements. The historical 50-local-tab baseline was 1.049% of one CPU core at idle and 3.946% during changes. It lacked roster tracking, and its population and code differ from the paired SSH experiment.

## Combined installed result

**Passed all frozen limits** on integration commit `e97a47a3b1f210faaf1e3855b0f7e9b9d5833c0a`. Each arm verified 399 installed Python files against that checkout. The largest conservative CPU addition was 0.0984 percentage points at idle (limit 0.25) and 0.9505 during tab changes (limit 1.0). The largest sampled increase in aggregate RSS was 8,101,888 bytes (limit 8,388,608). Absolute idle CPU remained above the older 1% absolute threshold on this mixed local/SSH population.

CPU values are percentages of one core. The upper delta uses the enabled lower elapsed bound and the disabled upper elapsed bound. RSS values are bytes.

| Pair | Phase | CPU disabled | CPU enabled | CPU delta | Upper delta | Peak RSS disabled | Peak RSS enabled | RSS delta |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | idle | 2.169 | 2.246 | +0.077 | +0.098 | 88,465,408 | 57,892,864 | -30,572,544 |
| 1 | changes | 2.798 | 3.721 | +0.923 | +0.951 | 50,864,128 | 58,351,616 | +7,487,488 |
| 1 | outage | 2.158 | 2.190 | +0.032 | +0.054 | 51,212,288 | 55,193,600 | +3,981,312 |
| 2 | idle | 2.151 | 2.152 | +0.002 | +0.023 | 51,675,136 | 57,614,336 | +5,939,200 |
| 2 | changes | 2.922 | 3.318 | +0.396 | +0.426 | 49,512,448 | 57,614,336 | +8,101,888 |
| 2 | outage | 2.366 | 2.504 | +0.138 | +0.161 | 54,824,960 | 55,418,880 | +593,920 |

The first disabled idle peak included a sampled tmux launch inheriting the monitor’s RSS before exec. The second pair also passed the RSS gate, with the enabled arm running first.

| Pair | Phase | Write bytes disabled | Write bytes enabled | SSH inventories disabled | SSH inventories enabled | Monitor publications disabled / enabled |
|---:|---|---:|---:|---:|---:|---:|
| 1 | idle | 5,136,384 | 4,571,136 | 0 | 1 | 12 / 11 |
| 1 | changes | 6,447,104 | 8,970,240 | 0 | 2 | 13 / 16 |
| 1 | outage | 9,555,968 | 9,342,976 | 0 | 2 | 24 / 22 |
| 2 | idle | 4,988,928 | 4,870,144 | 0 | 2 | 12 / 12 |
| 2 | changes | 7,487,488 | 8,417,280 | 0 | 2 | 16 / 15 |
| 2 | outage | 9,560,064 | 10,743,808 | 0 | 2 | 24 / 26 |

Both enabled idle windows had zero recovery-object or former-tab database writes and zero per-tab remote thread reads. Each successful idle inventory made one destination-wide loaded-thread request for all four SSH views. In both modes, the existing local native feed independently refreshed the 46 local threads twice (92 local `thread/read` calls per idle window). Monitoring writes include normal snapshot and owner heartbeats. Each enabled change window recorded 65 changed tab objects. In both enabled outage windows, the source made two requests through one scheduler and one scope lease. Backoff advanced from 30 seconds while healthy to 60 and 120 seconds after the two failures.

The combined private install passed 33 focused tests and seven subtests across direct SSH, roster persistence, controller history, and monitor lifecycle, publication and policy. The 30 warnings concerned the existing WebSocket client deprecation.

All four arms recorded zero remaining fixture processes. The counts of distinct sampled process identities in run order were 72, 74, 75 and 75.

To replay the archived comparison, run the following from a checkout containing this report.

```sh
python scripts/tracking_overhead_report.py --verify docs/dev/evidence/plan0270/tracking-overhead.json
```

To repeat the measurement, use the recorded integration checkout with a private installed prefix and an empty output directory. The prefix needs the checkout’s package and dependencies. The fixture uses a loopback sshd, tmux, a C compiler and the configured StableTime service.

```sh
uv venv "$prefix"
uv pip install -p "$prefix/bin/python" .
mkdir -p "$out"
for arm in 1-disabled 1-enabled 2-enabled 2-disabled; do
  env -u PYTHONPATH "$prefix/bin/python" scripts/tracking_overhead.py \
    --mode "${arm#*-}" --seconds 65 --outage-seconds 125 --receipt "$out/$arm.json" || exit 1
done
"$prefix/bin/python" scripts/tracking_overhead_report.py --directory "$out" --output "$out/comparison.json"
```

## Experiment

Each installed run used one disposable tmux server with 46 locally bound UUID conversations and four manually opened OpenSSH terminals connected to one loopback sshd. The four SSH views had distinct destination conversation UUIDs, processes and TTYs. Native metadata came from isolated WebSocket fixtures. The driver waited for all 50 rows, all local bindings, all four destination bindings and 46 persisted former-tab records before measuring the enabled arm. Both arms used the same deterministic population, route, binary, tmux and SSH configuration. Each arm created fresh private homes, server identities and roots.

The enabled arm used the installed monitor's `--serve` entry point. The disabled arm ran the same installed monitor with the roster/history persistence callback and direct SSH discovery bypassed in that process. The normal local native feed, tmux observation, formatting and monitor heartbeat continued in both arms. The driver verified the installed Python files against the measured checkout before every arm. The two pairs ran in disabled/enabled and enabled/disabled order.

Each idle and change window covered at least 65 seconds by StableTime's lower elapsed bound. During changes, the driver repeatedly renamed five local tabs about every five seconds. It then stopped the actual isolated SSH listener. The four existing terminal sessions were already established. The 125-second outage window covered two failed destination attempts and the first two backoff delays. No provider calls or production Wake sessions were required.

CPU includes the monitor, its live descendants and waited-child CPU, divided by StableTime elapsed seconds and expressed as a percentage of one core. Aggregate RSS sums resident pages reported by Linux for the sampled process tree approximately every 100 ms, including shared pages and sampled pre-exec children. Disk writes are kernel `write_bytes` deltas for the monitor, its waited children and readable live descendants. Linux withholds `/proc/PID/io` for the setgid tmux client while it is running. The driver separately counts source SSH attempts, native requests at each endpoint, file changes, publications and owned process identities. The fixture tmux server, application fixtures and destination sshd are outside the source monitor tree.

The host was WSL2 on Linux 6.18.58.1-microsoft-standard-WSL2, with 28 guest CPUs on an AMD Ryzen 9 7950X3D and 82,358,292 KiB RAM. The installed tools were tmux 3.4, OpenSSH 9.6p1 and CPython 3.12.13. Unrelated host workloads continued. The repository CI lane stayed idle for the paired runs.

## Retained diagnostics

The first two-pair report, `tracking-before-census-reuse.json`, measured source `1bb9afb57acc6a478dd12e17ff1f44c1e37ae5db`. Both pairs exceeded the 1.0 percentage-point change budget (+1.383 and +1.582). The second also exceeded idle CPU (+0.262), idle RSS (+9,572,352 bytes) and change RSS (+40,091,648 bytes). One burst sample caught a tmux launch inheriting the monitor's full RSS before exec.

In a separate 35-second burst profile, nine history updates consumed 0.253 seconds of monitor-thread CPU and 0.060 seconds of waited-child CPU. Roster persistence consumed 0.178 seconds, including 0.125 seconds across 49 writes, 0.012 seconds across 44 reads and 0.010 seconds across 485 hashes. Former-tab processing consumed 0.061 seconds, including 0.017 seconds across 450 eligibility checks. Sibling discovery consumed 0.013 seconds of monitor CPU and 0.060 seconds of child CPU. The monitor now reuses the all-session census already returned by its retained tmux feed when every session belongs to a configured workspace. Missing or incomplete census information keeps the separate discovery path.

A 40-second paired diagnostic after census reuse measured +0.126 percentage points at idle and +0.734 during changes. Burst RSS still exceeded the budget at +9,650,176 bytes.

Eighty consecutive read-only route checks exposed delayed release of SQLite connections. Before the repair, 40 checks grew the process from 6 to 46 file descriptors and from 25,240 to 31,228 KiB RSS. After explicit close, 80 checks held seven descriptors and RSS rose from 25,308 to 25,532 KiB. The source connection lookup also streams namespace TCP rows, and roster writers use compact JSON. Unchanged valid UUIDs skip SQLite UPSERT. The long-lived monitor shares its interpreter with up to two SSH inventory workers and retains the scope lease through each query. One-shot refreshes still use the detached helper.
