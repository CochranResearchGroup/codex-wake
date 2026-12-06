# Reviewed-source tracking qualification

The unchanged 50-tab, four-arm experiment and frozen budgets are described in `tracking-overhead.md`. Each reviewed build had a fresh private installation. These receipts preserve the outcome of each build.

## 1a9260b6

**Failed**. Checks outside budget were pair_1_idle_cpu, pair_1_changes_memory.

The CPU columns are percentages of one core. The upper delta uses both StableTime elapsed bounds. RSS and writes are bytes.

| Pair | Phase | CPU disabled | CPU enabled | Upper CPU delta | RSS disabled | RSS enabled | RSS delta | Writes disabled / enabled | SSH requests disabled / enabled |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | idle | 1.400 | 2.168 | +0.782 | 50,024,448 | 57,397,248 | +7,372,800 | 4,882,432 / 4,870,144 | 0 / 2 |
| 1 | changes | 2.335 | 2.892 | +0.580 | 53,616,640 | 88,899,584 | +35,282,944 | 7,680,000 / 8,384,512 | 0 / 1 |
| 1 | outage | 2.614 | 1.799 | -0.789 | 56,242,176 | 54,767,616 | -1,474,560 | 12,222,464 / 10,477,568 | 0 / 2 |
| 2 | idle | 1.813 | 1.997 | +0.202 | 48,594,944 | 56,033,280 | +7,438,336 | 5,046,272 / 4,288,512 | 0 / 1 |
| 2 | changes | 2.366 | 3.226 | +0.883 | 53,186,560 | 57,176,064 | +3,989,504 | 7,663,616 / 9,650,176 | 0 / 2 |
| 2 | outage | 1.911 | 1.951 | +0.059 | 54,591,488 | 53,899,264 | -692,224 | 10,506,240 / 12,505,088 | 0 / 2 |

Replay with `python scripts/tracking_overhead_report.py --verify docs/dev/evidence/plan0270/tracking-review-1a9260b6.json`.

## c72e8ca0

**Failed**. Checks outside budget were pair_1_idle_cpu, pair_2_changes_cpu.

The CPU columns are percentages of one core. The upper delta uses both StableTime elapsed bounds. RSS and writes are bytes.

| Pair | Phase | CPU disabled | CPU enabled | Upper CPU delta | RSS disabled | RSS enabled | RSS delta | Writes disabled / enabled | SSH requests disabled / enabled |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | idle | 1.860 | 2.459 | +0.617 | 54,820,864 | 57,860,096 | +3,039,232 | 5,079,040 / 5,046,272 | 0 / 1 |
| 1 | changes | 3.443 | 3.594 | +0.185 | 55,201,792 | 58,023,936 | +2,822,144 | 8,609,792 / 9,187,328 | 0 / 3 |
| 1 | outage | 2.159 | 2.304 | +0.167 | 55,152,640 | 54,894,592 | -258,048 | 10,235,904 / 9,662,464 | 0 / 2 |
| 2 | idle | 2.260 | 2.230 | -0.007 | 51,351,552 | 57,749,504 | +6,397,952 | 5,046,272 / 4,587,520 | 0 / 2 |
| 2 | changes | 2.597 | 4.015 | +1.444 | 86,917,120 | 58,281,984 | -28,635,136 | 7,200,768 / 8,691,712 | 0 / 2 |
| 2 | outage | 2.063 | 2.062 | +0.019 | 87,834,624 | 53,579,776 | -34,254,848 | 9,269,248 / 9,891,840 | 0 / 2 |

Replay with `python scripts/tracking_overhead_report.py --verify docs/dev/evidence/plan0270/tracking-review-c72e8ca0.json`.
