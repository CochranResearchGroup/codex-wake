# Final installed tracking qualification

Issue #820 under #813. The unchanged D/E/E/D experiment passed all 36 checks on source `4c432ba44ab80e658576551ee5d0e1ad0384d466`, including product changes through `16a15461`. The installed Python 3.12 package matched all 401 source files with aggregate SHA-256 `25a9c073c6a893abfedf842e665fba7b10b84aa1f1b871c912d779ae3922f171`. The installed wheel SHA-256 was `a383f9047a188caa0a7e86cf258cf3fe164600eedaf5c6338da4fb5ce1678e60`.

All four arms used fresh private tmux and loopback SSH environments with 46 local conversations and four SSH views. CPU includes monitor-owned and reaped-child time. RSS includes the owned launcher and every sampled descendant. StableTime supplied all elapsed bounds. Guest clock elapsed time never supplied the CPU denominator.

The frozen added-cost limits remained +0.25 CPU percentage points at idle, +1.0 during changes, and +8,388,608 RSS bytes. Worst conservative idle addition was +0.063615 points, worst change addition +0.360730 points, and maximum added RSS 6,987,776 bytes.

| Pair | Phase | CPU disabled / enabled (%) | Upper added CPU (pp) | RSS disabled / enabled (bytes) | Added RSS (bytes) | Writes disabled / enabled | SSH starts disabled / enabled |
|---|---|---|---|---|---|---|---|
| 1 | idle | 1.752 / 1.798 | +0.063614 | 55689216 / 61247488 | +5558272 | 5365760 / 3551232 | 0 / 2 |
| 1 | changes | 2.446 / 2.675 | +0.253621 | 57880576 / 61333504 | +3452928 | 8269824 / 9076736 | 0 / 2 |
| 1 | outage | 2.247 / 1.903 | -0.322012 | 57815040 / 57225216 | -589824 | 10448896 / 11538432 | 0 / 2 |
| 2 | idle | 2.046 / 1.321 | -0.703908 | 54644736 / 61632512 | +6987776 | 5169152 / 3747840 | 0 / 2 |
| 2 | changes | 2.384 / 2.721 | +0.360729 | 57782272 / 61894656 | +4112384 | 9371648 / 8888320 | 0 / 2 |
| 2 | outage | 1.927 / 2.318 | +0.410080 | 54738944 / 58970112 | +4231168 | 11534336 / 10821632 | 0 / 2 |

Both enabled idle windows had zero recurring roster writes and zero per-tab remote reads. Source request identifiers were joined to the destination receiver and native peer across phase boundaries, requiring exactly one shared destination census per receiver. Both outage windows retained one retry schedule per destination scope. Every arm completed its original 65-second idle and change windows and 125-second outage without a restart. All sampled fixtures exited. Distinct process counts in execution order were 79, 74, 78 and 73.

The private installed package passed 46 focused tests before measurement. Stock, modded and direct native acceptance are recorded separately by the coordinator. Earlier failed reports remain reproducible.

Replay the checked-in raw report with `python scripts/tracking_overhead_report.py --verify docs/dev/evidence/plan0270/tracking-final-4c432ba4.json`. The expected exit status is zero with `passed` true and no failed checks.
