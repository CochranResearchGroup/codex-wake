# Sustained installed tracking qualification

The single predeclared sustained D/E/E/D experiment passed all 36 checks. The source was `59c0e24a2f8189e59fc8fcf206be320f9332434a`, an evidence-only successor to product `1f856ce04099b6b49de7b8c5ce8a95c1d5d1505a`. Every arm verified all 401 installed package-source files with aggregate SHA-256 `a2efba6d4ee4cf957e476e13dae22eb8c49075af232a8e714825b1eb5ba00beb`.

The earlier 65-second healthy-window comparison at the same product source failed first-pair change CPU. The paired identical-code disabled arms differed by about 0.94 CPU percentage points. Before this run, tracking-gated-profile.json declared one sustained comparison to measure the cost over more work and samples. Healthy windows increased from 65 to 130 seconds. The population, source package, 5-second change cadence, 125-second destination outage, D/E/E/D ordering and every numerical resource ceiling remained fixed. No unchanged run was retried. All failed reports remain available.

The frozen added-cost limits were +0.25 CPU percentage points at idle, +1.0 during changes, +8,388,608 RSS bytes, zero recurring idle tracking writes, zero idle per-tab remote reads and one backoff schedule per unreachable destination scope. The worst conservative idle addition was -0.484635 points, worst change addition +0.752311 points, and maximum added RSS 4,923,392 bytes. CPU is percent of one core. StableTime bounds supplied the denominators. Tree RSS and CPU include the monitor, owned launcher, live descendants and reaped child CPU.

| Pair | Phase | CPU disabled / enabled (%) | Upper added CPU (pp) | RSS disabled / enabled (bytes) | Added RSS (bytes) | Writes disabled / enabled | SSH starts disabled / enabled |
|---|---|---|---|---|---|---|---|
| 1 | idle | 2.260 / 1.753 | -0.484636 | 57458688 / 61304832 | +3846144 | 10993664 / 7495680 | 0 / 4 |
| 1 | changes | 3.652 / 4.368 | +0.752310 | 58138624 / 62013440 | +3874816 | 17567744 / 17973248 | 0 / 4 |
| 1 | outage | 2.359 / 2.831 | +0.494863 | 58155008 / 59305984 | +1150976 | 10854400 / 11681792 | 0 / 2 |
| 2 | idle | 2.842 / 2.222 | -0.592127 | 56569856 / 61493248 | +4923392 | 11657216 / 8814592 | 0 / 4 |
| 2 | changes | 3.413 / 3.998 | +0.618404 | 56840192 / 61718528 | +4878336 | 16863232 / 20672512 | 0 / 4 |
| 2 | outage | 2.542 / 2.756 | +0.239091 | 56942592 / 58773504 | +1830912 | 12013568 / 10428416 | 0 / 2 |

All four arms recorded 140 renamed windows during their change phase. Each enabled idle phase recorded zero recurring roster/database changes and zero per-tab remote reads. Request IDs joined each source SSH invocation with its destination receiver and native peer across phase boundaries, requiring exactly one shared census per receiver. Both outage phases kept one scope lease and their first two retry delays were 60 and 120 seconds. All sampled fixtures exited. Sampled process counts in execution order were 89, 106, 96 and 117.

A normal WebSocket close with code 1000 appeared in the last disabled fixture log. The arm completed successfully, retained its native metadata coverage and passed every comparator check. This diagnostic log is retained with the raw workstation receipts.

The installed product passed 51 focused tests in the coordinator lane and native acceptance is recorded separately. The previous 46-test package passed its full four-arm 65-second measurement at 4c432ba4. Subsequent product changes included partial observation reporting and launch serialization. This sustained result applies to the final serialized product source and does not rewrite predecessor verdicts.

Replay with `python scripts/tracking_overhead_report.py --verify docs/dev/evidence/plan0270/tracking-sustained-final.json`. Expected status is zero with all 36 checks true.
