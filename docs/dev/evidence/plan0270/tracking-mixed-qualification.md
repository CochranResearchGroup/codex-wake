# Mixed SSH inventory and tracking qualification

## a2445731

The uninstrumented installed source was `a2445731a2dc17c98b5b4675d00a4f493f8fdfb9`. Both CPU pairs passed. The first change-burst peak exceeded the 8,388,608-byte incremental tree RSS limit. The first idle interval also failed the original per-phase comparison of SSH starts and destination census completions. The complete machine-readable result is `tracking-mixed-a2445731.json`. Earlier receipts and frozen limits remain in this directory.

| Pair | Phase | CPU disabled / enabled (%) | Upper added CPU (pp) | Tree RSS disabled / enabled (bytes) | Added RSS (bytes) | Writes disabled / enabled (bytes) | SSH starts disabled / enabled |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | idle | 1.937 / 1.599 | -0.319 | 55,832,576 / 57,094,144 | +1,261,568 | 4,780,032 / 3,457,024 | 0 / 2 |
| 1 | changes | 2.690 / 3.578 | +0.915 | 55,775,232 / 89,468,928 | +33,693,696 | 6,914,048 / 9,142,272 | 0 / 2 |
| 1 | outage | 2.470 / 2.087 | -0.359 | 56,098,816 / 50,950,144 | -5,148,672 | 10,018,816 / 9,977,856 | 0 / 2 |
| 2 | idle | 1.766 / 1.659 | -0.089 | 52,457,472 / 60,538,880 | +8,081,408 | 5,046,272 / 3,469,312 | 0 / 2 |
| 2 | changes | 3.444 / 3.181 | -0.229 | 86,900,736 / 57,077,760 | -29,822,976 | 7,467,008 / 8,388,608 | 0 / 1 |
| 2 | outage | 2.039 / 2.080 | +0.061 | 53,379,072 / 51,572,736 | -1,806,336 | 9,748,480 / 10,641,408 | 0 / 2 |

At the first enabled change peak, processes named Python accounted for 79,790,080 bytes and tmux clients for 9,678,848 bytes. The second disabled change peak also showed a transient Python image. All four arms reported zero remaining sampled processes. Both enabled arms made zero per-tab `thread/read` calls across all phases. In the first enabled arm, two SSH commands started and one destination `thread/loaded/list` completed during idle. Two more commands started and three censuses completed during changes. The strict original checker counts these phase totals independently.

The first attempt at the second enabled arm exited during outage when a child disappeared between its `stat` and `comm` reads. The original traceback is `tracking-mixed-a2445731-interrupted.txt`. ExitStack cleaned up the private fixture. A fresh process census found only the restarted arm. The last two arms ran again in their original relative order with the same unmodified driver. The completed first pair was retained.

Replay from the checkout with `python scripts/tracking_overhead_report.py --verify docs/dev/evidence/plan0270/tracking-mixed-a2445731.json`. The expected exit status is 1, listing `pair_1_idle_remote_probes` and `pair_1_changes_memory`.

## CPU and process-launch diagnosis

The private diagnostic used 46 valid local native bindings and four OpenSSH views. It instrumented the installed monitor and its explicitly launched SSH children. The uninstrumented four-arm experiment remains the qualification gate. Function counters, selected phase endpoints, launch stacks, elapsed launch times and PID-matched resident sizes are in `tracking-cpu-profile.json`.

- On source `d4b1673d`, the enabled idle monitor performed 11 whole-workspace inventory passes in 65 seconds, taking 0.544 seconds of monitor-thread CPU. Its eleven history checks together took 0.005 seconds. Separate SSH transport samples consumed 0.07–0.12 seconds of user and system CPU per authenticated connection. Burst history persistence took 0.251 seconds, including 0.174 in roster observation and 0.069 in former-tab observation.
- A qualified mixed frame reduced the idle full inventories to two, taking 0.099 seconds. Eleven scoped checks took 0.126 seconds. Each check validated the complete local process trees and requalified four SSH views against their shared destination observation. The 30-second full scan, control updates, activity, recently changed panes, failed identity checks and exhausted deadlines all use ordinary reconciliation.
- The faster independent process watcher identified 13 transient monitor-sized children before the launcher change. Eleven executed finite tmux formatting batches, one executed a capture batch and one started a retained control client. An executable-path experiment eliminated 17 unsuccessful `execve` calls from the child. The watcher still found full-size pre-exec images, so that experiment was discarded.
- With the finite-command launcher, the watcher found zero direct monitor-to-tmux launches for recurring formatting and capture. The only direct tmux children were the two retained control clients at startup. The launcher's 3,604,480-byte resident size and its finite children were included in the aggregate. The short change phase peaked at 63,791,104 bytes, compared with 90,628,096 before. The diagnostic also sampled an SSH child sharing the monitor image during initial binding. All sampled fixture processes exited.
- The installed launcher's regressions exercise NUL-delimited arguments larger than a pipe, Unicode, shell metacharacters, concurrent requests, isolated descriptors, output/error separation, source-directory changes, expired deadlines, termination of a SIGTERM-ignoring child and clearing ephemeral captured output. Each finite command has its own PID. The launcher owns no tmux server and its lifetime is bounded by the monitor.

## 29de4091

The launcher build `29de40916431453fe90aca9a561bb20ebb19b09a` passed all six paired memory checks and both request-lifecycle checks. Pair 1 exceeded idle CPU and pair 2 exceeded change-burst CPU. Each enabled idle interval made two shared inventory requests and zero per-tab reads. The original D/E/E/D arm order completed without retries and each arm returned zero sampled fixture processes.

| Pair | Phase | CPU disabled / enabled (%) | Upper added CPU (pp) | Tree RSS disabled / enabled (bytes) | Added RSS (bytes) | Writes disabled / enabled (bytes) | SSH starts disabled / enabled |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | idle | 1.968 / 2.377 | +0.429 | 59,731,968 / 63,225,856 | +3,493,888 | 5,136,384 / 3,432,448 | 0 / 2 |
| 1 | changes | 2.136 / 2.719 | +0.605 | 55,373,824 / 63,242,240 | +7,868,416 | 6,725,632 / 8,896,512 | 0 / 2 |
| 1 | outage | 2.342 / 3.455 | +1.136 | 60,403,712 / 60,956,672 | +552,960 | 10,698,752 / 12,099,584 | 0 / 2 |
| 2 | idle | 2.367 / 1.490 | -0.854 | 55,758,848 / 61,128,704 | +5,369,856 | 5,046,272 / 3,469,312 | 0 / 2 |
| 2 | changes | 3.658 / 5.781 | +2.159 | 56,901,632 / 61,652,992 | +4,751,360 | 7,667,712 / 10,199,040 | 0 / 2 |
| 2 | outage | 3.798 / 2.703 | -1.057 | 58,068,992 / 59,822,080 | +1,753,088 | 10,219,520 / 9,592,832 | 0 / 2 |

Lightweight process reads near the boundaries of the second pair recorded 75 enabled versus 49 disabled finite tmux calls during changes. The enabled Bash process used 1.03 seconds of its own CPU and 0.53 seconds in reaped children. Its disabled counterpart used 0.49 and 0.31 seconds, respectively. The enabled idle interval used 0.03 seconds of Bash CPU and 0.06 seconds of reaped Bash-child CPU. The second enabled idle arm used 0.97 seconds measured by the frozen whole-tree sampler, compared with 1.55 seconds for the first enabled idle arm. Both had 92 local native thread reads, two remote destination censuses and seven monitor publications.

Replay with `python scripts/tracking_overhead_report.py --verify docs/dev/evidence/plan0270/tracking-mixed-29de4091.json`. The expected exit status is 1, listing `pair_1_idle_cpu` and `pair_2_changes_cpu`.

## d9d7b9a5

Failed frozen checks were pair_1_changes_cpu. All four arms used the same build, with 46 local and four OpenSSH views in the disabled/enabled/enabled/disabled order. The report includes the SSH request lifecycle and original measurement intervals.

| Pair | Phase | CPU disabled / enabled (%) | Upper added CPU (pp) | Tree RSS disabled / enabled (bytes) | Added RSS (bytes) | Writes disabled / enabled (bytes) | SSH starts disabled / enabled |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | idle | 2.520 / 1.538 | -0.957 | 59,260,928 / 61,677,568 | +2,416,640 | 4,882,432 / 3,182,592 | 0 / 2 |
| 1 | changes | 2.859 / 4.363 | +1.533 | 56,004,608 / 62,595,072 | +6,590,464 | 8,241,152 / 9,789,440 | 0 / 2 |
| 1 | outage | 1.703 / 2.167 | +0.482 | 54,849,536 / 56,913,920 | +2,064,384 | 10,043,392 / 9,420,800 | 0 / 2 |
| 2 | idle | 1.754 / 1.461 | -0.275 | 56,078,336 / 60,215,296 | +4,136,960 | 4,988,928 / 3,461,120 | 0 / 2 |
| 2 | changes | 2.536 / 3.045 | +0.535 | 53,628,928 / 61,902,848 | +8,273,920 | 7,012,352 / 8,396,800 | 0 / 2 |
| 2 | outage | 1.935 / 2.278 | +0.362 | 57,847,808 / 58,601,472 | +753,664 | 10,223,616 / 9,625,600 | 0 / 2 |

Replay with `python scripts/tracking_overhead_report.py --verify docs/dev/evidence/plan0270/tracking-mixed-d9d7b9a5.json`. The expected exit status is 1.
